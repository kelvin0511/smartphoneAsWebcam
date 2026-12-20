"""LAN IP detection, session pairing authentication, and QR code helpers."""

from __future__ import annotations

import functools

import io
import os
import secrets
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import qrcode
import qrcode.image.svg


def _is_likely_usb_ip(ip: str) -> bool:
    """Heuristic for USB tethering / hotspot subnet addresses."""
    return (
        ip.startswith("172.20.10.")  # iPhone USB Personal Hotspot
        or ip.startswith("192.168.42.")  # Android USB Tethering (RNDIS)
        or ip.startswith("192.168.137.")  # Windows ICS / USB link
    )


def get_lan_ip() -> str:
    """Detect the PC's primary LAN IPv4 address without requiring internet access."""
    for target in ("10.255.255.255", "192.168.255.255", "172.16.0.1"):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect((target, 1))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
        except OSError:
            continue
        finally:
            sock.close()

    try:
        hostname_ip = socket.gethostbyname(socket.gethostname())
        if hostname_ip and not hostname_ip.startswith("127."):
            return hostname_ip
    except OSError:
        pass

    return "127.0.0.1"


def get_local_ipv4_addresses(primary_ip: str | None = None) -> list[dict[str, Any]]:
    """Return all detected non-loopback local IPv4 addresses with USB heuristic hints."""
    seen: list[str] = []

    def _add(ip: str) -> None:
        if not ip or ip.startswith("127.") or ip.startswith("169.254.") or ip == "0.0.0.0":
            return
        if ip not in seen:
            seen.append(ip)

    if primary_ip:
        _add(primary_ip)

    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, family=socket.AF_INET):
            _add(info[4][0])
    except OSError:
        pass

    for target in ("172.20.10.1", "192.168.42.129", "192.168.255.255", "10.255.255.255"):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect((target, 1))
            _add(sock.getsockname()[0])
        except OSError:
            continue
        finally:
            sock.close()

    results: list[dict[str, Any]] = []
    for ip in seen:
        is_usb = _is_likely_usb_ip(ip)
        results.append(
            {
                "ip": ip,
                "is_primary": ip == primary_ip,
                "is_likely_usb": is_usb,
                "label": f"{ip} (USB)" if is_usb else ip,
            }
        )

    return results


@dataclass
class SessionAuth:
    """Manages the per-session pairing token (QR) and 6-digit backup PIN."""

    token: str
    pin: str

    @classmethod
    def generate(cls) -> SessionAuth:
        token = secrets.token_urlsafe(16)
        pin = f"{secrets.randbelow(1_000_000):06d}"
        return cls(token=token, pin=pin)

    def verify_token(self, candidate: str | None) -> bool:
        if not candidate:
            return False
        return secrets.compare_digest(self.token, candidate.strip())

    def verify_pin(self, candidate: str | None) -> bool:
        if not candidate:
            return False
        return secrets.compare_digest(self.pin, candidate.strip())

    def verify_any(self, token: str | None = None, pin: str | None = None) -> bool:
        return self.verify_token(token) or self.verify_pin(pin)


def build_phone_url(lan_ip: str, port: int, token: str) -> str:
    """Build the HTTPS pairing URL for the phone browser."""
    return f"https://{lan_ip}:{port}/phone?token={token}"


def build_usb_localhost_url(port: int, token: str) -> str:
    """Build the HTTPS pairing URL for USB ADB reverse port forwarding."""
    return f"https://localhost:{port}/phone?token={token}"


def find_adb_executable() -> str | None:
    """Locate the Android Debug Bridge (adb) executable if installed."""
    found = shutil.which("adb")
    if found:
        return found

    candidates: list[Path] = []
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            candidates.append(Path(local_app_data) / "Android" / "Sdk" / "platform-tools" / "adb.exe")
        candidates.append(Path("C:/platform-tools/adb.exe"))
    else:
        home = Path.home()
        candidates.extend(
            [
                home / "Android" / "Sdk" / "platform-tools" / "adb",
                home / "Library" / "Android" / "sdk" / "platform-tools" / "adb",
                Path("/opt/homebrew/bin/adb"),
                Path("/usr/local/bin/adb"),
            ]
        )

    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def parse_adb_devices_output(stdout: str) -> list[dict[str, str]]:
    """Parse `adb devices` output into a list of connected device descriptors."""
    devices: list[dict[str, str]] = []
    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            devices.append({"serial": parts[0], "state": parts[1]})
    return devices


def get_adb_devices(adb_path: str | None = None) -> list[dict[str, str]]:
    """List Android devices currently visible to ADB without raising exceptions."""
    exe = adb_path or find_adb_executable()
    if not exe:
        return []
    try:
        proc = subprocess.run(
            [exe, "devices"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0:
        return []
    return parse_adb_devices_output(proc.stdout)


def setup_adb_reverse(
    port: int,
    serial: str | None = None,
    adb_path: str | None = None,
) -> dict[str, Any]:
    """Configure `adb reverse tcp:<port> tcp:<port>` for USB phone connection."""
    exe = adb_path or find_adb_executable()
    command = f"adb reverse tcp:{port} tcp:{port}"
    if not exe:
        return {
            "ok": False,
            "code": "adb_not_found",
            "command": command,
            "detail": "ADB executable not found on PATH or standard SDK locations.",
            "devices": [],
        }

    devices = get_adb_devices(exe)
    authorized = [d for d in devices if d["state"] == "device"]
    if not authorized:
        unauthorized = [d for d in devices if d["state"] == "unauthorized"]
        if unauthorized:
            return {
                "ok": False,
                "code": "adb_unauthorized",
                "command": command,
                "detail": "Please unlock your phone and allow USB debugging.",
                "devices": devices,
            }
        return {
            "ok": False,
            "code": "adb_no_device",
            "command": command,
            "detail": "No Android device detected over USB.",
            "devices": devices,
        }

    target_serial = serial or authorized[0]["serial"]
    args = [exe, "-s", target_serial, "reverse", f"tcp:{port}", f"tcp:{port}"]
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "ok": False,
            "code": "adb_failed",
            "command": command,
            "detail": str(exc),
            "devices": devices,
        }

    if proc.returncode != 0:
        return {
            "ok": False,
            "code": "adb_failed",
            "command": command,
            "detail": (proc.stderr or proc.stdout or "adb reverse failed").strip(),
            "devices": devices,
        }

    return {
        "ok": True,
        "code": "adb_reverse_ready",
        "command": command,
        "serial": target_serial,
        "detail": f"USB forwarding active on tcp:{port} ({target_serial}).",
        "devices": devices,
    }


@functools.lru_cache(maxsize=32)
def generate_qr_svg(data: str) -> str:
    """Generate a scalable SVG QR code string for the PC dashboard."""
    factory = qrcode.image.svg.SvgPathImage
    img = qrcode.make(data, image_factory=factory, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def generate_qr_ascii(data: str) -> str:
    """Generate a terminal-friendly ASCII QR code string."""
    qr = qrcode.QRCode(border=1)
    qr.add_data(data)
    qr.make(fit=True)
    buf = io.StringIO()
    qr.print_ascii(out=buf, invert=True)
    return buf.getvalue()
