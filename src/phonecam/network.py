"""LAN IP detection, session pairing authentication, and QR code helpers."""

from __future__ import annotations

import functools
import io
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import qrcode
import qrcode.image.svg


def _is_likely_usb_ip(ip: str) -> bool:
    """Heuristic for USB tethering subnet addresses."""
    return (
        ip.startswith("172.20.10.")  # iPhone USB Personal Hotspot
        or ip.startswith("192.168.42.")  # Android USB Tethering (RNDIS)
    )


def _is_likely_hotspot_ip(ip: str) -> bool:
    """Heuristic for Windows Mobile Hotspot / Direct Wi-Fi ICS subnet."""
    return ip.startswith("192.168.137.")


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
    """Return all detected non-loopback local IPv4 addresses with USB/hotspot hints."""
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

    for target in (
        "172.20.10.1",
        "192.168.42.129",
        "192.168.137.2",
        "192.168.255.255",
        "10.255.255.255",
    ):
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
        is_hotspot = _is_likely_hotspot_ip(ip)
        if is_hotspot:
            label = f"{ip} (Direct Wi-Fi / Hotspot)"
        elif is_usb:
            label = f"{ip} (USB)"
        else:
            label = ip
        results.append(
            {
                "ip": ip,
                "is_primary": ip == primary_ip,
                "is_likely_usb": is_usb,
                "is_likely_hotspot": is_hotspot,
                "label": label,
            }
        )

    return results


def _escape_wifi_qr_field(value: str) -> str:
    """Escape special characters per ZXing / iOS Wi-Fi QR payload syntax."""
    for ch in ("\\", ";", ",", ":", '"'):
        value = value.replace(ch, f"\\{ch}")
    return value


def build_wifi_qr_payload(
    ssid: str,
    passphrase: str | None = None,
    auth: str = "WPA",
) -> str:
    """Build a standard ``WIFI:`` QR payload string for one-tap phone Wi-Fi joining."""
    escaped_ssid = _escape_wifi_qr_field(ssid)
    if not passphrase:
        return f"WIFI:T:nopass;S:{escaped_ssid};;"
    escaped_pass = _escape_wifi_qr_field(passphrase)
    return f"WIFI:T:{auth};S:{escaped_ssid};P:{escaped_pass};;"


_WINDOWS_HOTSPOT_PS_SCRIPT = (
    "$ErrorActionPreference='Stop';"
    "Add-Type -AssemblyName System.Runtime.WindowsRuntime | Out-Null;"
    "[Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime] | Out-Null;"
    "[Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime] | Out-Null;"
    "$p=[Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile();"
    "if($null -eq $p){'{\"supported\":true,\"active\":false,\"ssid\":null,\"passphrase\":null}';exit 0};"
    "$m=[Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager]::CreateFromConnectionProfile($p);"
    "$c=$m.GetCurrentAccessPointConfiguration();"
    "$a=($m.TetheringOperationalState.ToString() -eq 'On');"
    "@{supported=$true;active=$a;ssid=$c.Ssid;passphrase=$c.Passphrase} | ConvertTo-Json -Compress"
)

_HOTSPOT_CACHE_TTL = 5.0
_hotspot_lock = threading.Lock()
_hotspot_cache: dict[str, Any] | None = None
_hotspot_cache_ts: float = 0.0
_hotspot_refreshing: bool = False


def _reset_hotspot_cache() -> None:
    """Reset the cached Windows Mobile Hotspot state (used by tests)."""
    global _hotspot_cache, _hotspot_cache_ts, _hotspot_refreshing
    with _hotspot_lock:
        _hotspot_cache = None
        _hotspot_cache_ts = 0.0
        _hotspot_refreshing = False


def _parse_windows_hotspot_json(stdout: str) -> dict[str, Any]:
    """Parse JSON returned by the Windows WinRT Mobile Hotspot query."""
    default = {"supported": True, "active": False, "ssid": None, "passphrase": None}
    text = (stdout or "").strip()
    if not text:
        return default
    try:
        data = json.loads(text)
    except ValueError:
        return default
    if not isinstance(data, dict):
        return default
    ssid = data.get("ssid")
    passphrase = data.get("passphrase")
    return {
        "supported": bool(data.get("supported", True)),
        "active": bool(data.get("active", False)),
        "ssid": str(ssid) if ssid else None,
        "passphrase": str(passphrase) if passphrase else None,
    }


def _query_windows_hotspot_sync() -> dict[str, Any]:
    """Query Windows Mobile Hotspot state via PowerShell/WinRT without requiring admin."""
    default = {"supported": True, "active": False, "ssid": None, "passphrase": None}
    try:
        ps_exe = shutil.which("powershell") or shutil.which("pwsh") or "powershell"
    except Exception:
        ps_exe = "powershell"
    try:
        proc = subprocess.run(
            [ps_exe, "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_HOTSPOT_PS_SCRIPT],
            capture_output=True,
            text=True,
            timeout=2.5,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return default
    if proc.returncode != 0:
        return default
    return _parse_windows_hotspot_json(proc.stdout)


def _refresh_windows_hotspot_bg() -> None:
    global _hotspot_cache, _hotspot_cache_ts, _hotspot_refreshing
    try:
        result = _query_windows_hotspot_sync()
    except Exception:
        result = {"supported": True, "active": False, "ssid": None, "passphrase": None}
    with _hotspot_lock:
        _hotspot_cache = result
        _hotspot_cache_ts = time.monotonic()
        _hotspot_refreshing = False


def get_windows_hotspot_info(force: bool = False) -> dict[str, Any]:
    """Return cached Windows Mobile Hotspot status/credentials without blocking HTTP handlers.

    On non-Windows platforms returns ``supported=False`` immediately. On Windows, refreshes
    asynchronously in a daemon thread when the cache is cold or stale unless ``force=True``.
    """
    global _hotspot_cache, _hotspot_cache_ts, _hotspot_refreshing
    if sys.platform != "win32":
        return {"supported": False, "active": False, "ssid": None, "passphrase": None}

    if force:
        result = _query_windows_hotspot_sync()
        with _hotspot_lock:
            _hotspot_cache = result
            _hotspot_cache_ts = time.monotonic()
            _hotspot_refreshing = False
        return dict(result)

    now = time.monotonic()
    should_spawn = False
    with _hotspot_lock:
        cached = dict(_hotspot_cache) if _hotspot_cache is not None else None
        stale = cached is None or (now - _hotspot_cache_ts) >= _HOTSPOT_CACHE_TTL
        if stale and not _hotspot_refreshing:
            _hotspot_refreshing = True
            should_spawn = True

    if should_spawn:
        threading.Thread(
            target=_refresh_windows_hotspot_bg,
            name="phonecam-hotspot-probe",
            daemon=True,
        ).start()

    if cached is not None:
        return cached
    return {"supported": True, "active": False, "ssid": None, "passphrase": None}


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
