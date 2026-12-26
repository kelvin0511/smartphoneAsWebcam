"""CLI entrypoint for PhoneCam."""

from __future__ import annotations

import argparse
import logging
import threading
import webbrowser
import uvicorn

from phonecam.cert_manager import ensure_certificates
from phonecam.config import PhoneCamConfig
from phonecam.network import (
    SessionAuth,
    build_phone_url,
    build_usb_localhost_url,
    generate_qr_ascii,
    get_lan_ip,
    get_local_ipv4_addresses,
    setup_adb_reverse,
)
from phonecam.server import create_app


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="phonecam",
        description="Use your iPhone or Android phone as a PC webcam over LAN or USB.",
    )
    parser.add_argument("--port", type=int, default=8443, help="HTTPS port (default: 8443)")
    parser.add_argument("--width", type=int, default=1280, help="Virtual cam width (default: 1280)")
    parser.add_argument("--height", type=int, default=720, help="Virtual cam height (default: 720)")
    parser.add_argument("--fps", type=int, default=30, help="Virtual cam FPS (default: 30)")
    parser.add_argument(
        "--backend",
        type=str,
        default=None,
        help="Optional pyvirtualcam backend (e.g., obs, unitycapture, v4l2loopback)",
    )
    parser.add_argument(
        "--usb",
        action="store_true",
        help="Attempt automatic `adb reverse` setup for Android USB connection",
    )
    parser.add_argument(
        "--no-ios-usb",
        action="store_true",
        help="Disable the iPhone USB link (PhoneCam iOS app over usbmuxd)",
    )
    parser.add_argument(
        "--mock-cam",
        action="store_true",
        help="Run without an OS virtual camera driver (for testing)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the PC dashboard in the browser",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    args = parse_args(argv)

    config = PhoneCamConfig(
        port=args.port,
        width=args.width,
        height=args.height,
        fps=args.fps,
        cam_backend=args.backend,
        mock_cam=args.mock_cam,
        ios_usb=not args.no_ios_usb,
    )

    lan_ip = get_lan_ip()
    extra_ips = [entry["ip"] for entry in get_local_ipv4_addresses(lan_ip)]
    auth = SessionAuth.generate()
    cert_path, key_path = ensure_certificates(config.cert_dir, lan_ip, extra_ips=extra_ips)
    phone_url = build_phone_url(lan_ip, config.port, auth.token)
    usb_url = build_usb_localhost_url(config.port, auth.token)
    dashboard_url = f"https://localhost:{config.port}"

    adb_result = None
    if args.usb:
        adb_result = setup_adb_reverse(config.port)

    print("\n" + "=" * 60)
    print("  PhoneCam — Smartphone Webcam (Wi-Fi & USB)")
    print("=" * 60)
    print(f"  PC Dashboard : {dashboard_url}")
    print(f"  Wi-Fi URL    : {phone_url}")
    print(f"  USB URL      : {usb_url}")
    print(f"  ADB Command  : adb reverse tcp:{config.port} tcp:{config.port}")
    if adb_result is not None:
        status_label = "READY" if adb_result["ok"] else "FAILED"
        print(f"  USB (ADB)    : [{status_label}] {adb_result['detail']}")
    print(f"  Pairing PIN  : {auth.pin}")
    print("=" * 60)
    print("\nScan this QR code with your iPhone or Android camera:\n")
    print(generate_qr_ascii(phone_url))
    print("Note: On first visit, accept the self-signed HTTPS certificate in your phone browser.\n")

    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(dashboard_url)).start()

    app = create_app(config, lan_ip=lan_ip, auth=auth)
    if adb_result is not None and adb_result.get("ok"):
        app.state.phonecam.adb_reverse_active = True
        app.state.phonecam.adb_reverse_serial = adb_result.get("serial")

    uvicorn.run(
        app,
        host=config.host,
        port=config.port,
        ssl_certfile=str(cert_path),
        ssl_keyfile=str(key_path),
        log_level="info",
        ws_per_message_deflate=False,
        ws_ping_interval=10.0,
        ws_ping_timeout=10.0,
        ws_max_queue=4,
    )


if __name__ == "__main__":
    main()
