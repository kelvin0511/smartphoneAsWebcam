"""Minimal usbmuxd client (the same channel iTunes / Apple Devices use to talk to an iPhone).

usbmuxd tunnels a TCP connection from the PC to a port that an app listens on *inside* the
iPhone, over the USB cable. No Personal Hotspot, no network adapter and no Wi-Fi are involved,
so the PC's own internet connection is never touched.

* Windows: needs "Apple Mobile Device Service" (installed with iTunes or the Apple Devices app).
* macOS: built in.  Linux: install the ``usbmuxd`` package.
"""

from __future__ import annotations

import os
import plistlib
import socket
import struct
import sys
from dataclasses import dataclass

_HEADER = struct.Struct("<IIII")  # length, version, request, tag
_VERSION_PLIST = 1
_REQUEST_PLIST = 8
_CLIENT = {"ClientVersionString": "phonecam", "ProgName": "phonecam", "kLibUSBMuxVersion": 3}

RESULT_REFUSED = 3  # nothing is listening on that port inside the phone


class UsbmuxUnavailable(RuntimeError):
    """usbmuxd is not running / not installed."""


class UsbmuxError(RuntimeError):
    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class UsbDevice:
    device_id: int
    serial: str
    connection_type: str = "USB"


def _open_socket(timeout: float = 3.0) -> socket.socket:
    override = os.environ.get("PHONECAM_USBMUXD")
    try:
        if override and ":" in override and not override.startswith("/"):
            host, port = override.rsplit(":", 1)
            sock = socket.create_connection((host, int(port)), timeout=timeout)
        elif override:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            sock.connect(override)
        elif sys.platform == "win32":
            sock = socket.create_connection(("127.0.0.1", 27015), timeout=timeout)
        else:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            sock.connect("/var/run/usbmuxd")
    except OSError as exc:
        raise UsbmuxUnavailable(str(exc)) from exc
    return sock


def _recv_exact(sock: socket.socket, size: int) -> bytes:
    chunks: list[bytes] = []
    remaining = size
    while remaining:
        chunk = sock.recv(remaining)
        if not chunk:
            raise UsbmuxError("usbmuxd closed the connection")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _send_plist(sock: socket.socket, payload: dict, tag: int = 1) -> None:
    body = plistlib.dumps({**_CLIENT, **payload}, fmt=plistlib.FMT_XML)
    sock.sendall(_HEADER.pack(_HEADER.size + len(body), _VERSION_PLIST, _REQUEST_PLIST, tag) + body)


def _recv_plist(sock: socket.socket) -> dict:
    length, _version, _request, _tag = _HEADER.unpack(_recv_exact(sock, _HEADER.size))
    if length < _HEADER.size or length > 1 << 20:
        raise UsbmuxError("invalid usbmuxd response")
    body = _recv_exact(sock, length - _HEADER.size)
    data = plistlib.loads(body)
    return data if isinstance(data, dict) else {}


def list_devices() -> list[UsbDevice]:
    """Return iPhones/iPads currently attached **by USB cable**."""
    sock = _open_socket()
    try:
        _send_plist(sock, {"MessageType": "ListDevices"})
        reply = _recv_plist(sock)
    except (OSError, plistlib.InvalidFileException) as exc:
        raise UsbmuxError(str(exc)) from exc
    finally:
        sock.close()
    devices: list[UsbDevice] = []
    for entry in reply.get("DeviceList", []):
        props = entry.get("Properties", {}) if isinstance(entry, dict) else {}
        if props.get("ConnectionType", "USB") != "USB":
            continue
        device_id = props.get("DeviceID", entry.get("DeviceID"))
        if not isinstance(device_id, int):
            continue
        devices.append(UsbDevice(device_id, str(props.get("SerialNumber", "")), "USB"))
    return devices


def connect(device_id: int, port: int) -> socket.socket:
    """Open a TCP tunnel to ``port`` on the device. Raises UsbmuxError(code=3) if refused."""
    sock = _open_socket()
    try:
        # usbmuxd expects the port in network byte order
        net_port = ((port & 0xFF) << 8) | (port >> 8)
        _send_plist(sock, {"MessageType": "Connect", "DeviceID": device_id, "PortNumber": net_port})
        reply = _recv_plist(sock)
        number = reply.get("Number", -1)
        if number != 0:
            raise UsbmuxError(f"connect failed (code {number})", code=number)
        sock.settimeout(None)
        return sock
    except BaseException:
        sock.close()
        raise
