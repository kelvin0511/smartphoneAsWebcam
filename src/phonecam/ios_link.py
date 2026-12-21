"""USB link to the PhoneCam iOS app through usbmuxd (no hotspot, no Wi-Fi).

The iOS app listens on APP_PORT inside the phone. While a cable is attached, we keep trying to
open a tunnel to it. Once connected, the app streams JPEG frames and exchanges small JSON
control messages with the PC using a tiny length-prefixed framing:

    [type: 1 byte][length: 4 bytes big-endian][payload]
    type 1 = JPEG frame (phone -> PC), type 2 = UTF-8 JSON (both directions)
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable

from phonecam import usbmux

logger = logging.getLogger(__name__)

APP_PORT = 47800
T_JPEG = 1
T_JSON = 2
MAX_PAYLOAD = 16 * 1024 * 1024


def encode_message(msg_type: int, payload: bytes) -> bytes:
    return bytes([msg_type]) + len(payload).to_bytes(4, "big") + payload


class IosChannel:
    """Duck-typed stand-in for the phone WebSocket so dashboard controls reach the app."""

    def __init__(self, link: "IosUsbLink") -> None:
        self._link = link

    async def send_text(self, text: str) -> None:
        await self._link.send_text(text)


class IosUsbLink:
    def __init__(
        self,
        receiver: Any,
        on_session: Callable[[IosChannel | None], None] | None = None,
        on_message: Callable[[dict[str, Any]], None] | None = None,
        app_port: int = APP_PORT,
        poll_interval: float = 2.0,
    ) -> None:
        self.receiver = receiver
        self.on_session = on_session
        self.on_message = on_message
        self.app_port = app_port
        self.poll_interval = poll_interval
        self.available: bool | None = None  # None = not checked yet
        self.devices: list[usbmux.UsbDevice] = []
        self.connected_serial: str | None = None
        self.app_info: dict[str, Any] = {}
        self._writer: asyncio.StreamWriter | None = None
        self.channel = IosChannel(self)

    @property
    def connected(self) -> bool:
        return self._writer is not None

    def status(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "devices": [{"id": d.device_id, "serial": d.serial} for d in self.devices],
            "connected": self.connected,
            "serial": self.connected_serial,
            "app": self.app_info,
            "app_port": self.app_port,
        }

    async def send_text(self, text: str) -> None:
        writer = self._writer
        if writer is None:
            raise ConnectionError("iOS app not connected")
        writer.write(encode_message(T_JSON, text.encode("utf-8")))
        await writer.drain()

    async def run(self) -> None:
        try:
            while True:
                try:
                    self.devices = await asyncio.to_thread(usbmux.list_devices)
                    self.available = True
                except usbmux.UsbmuxUnavailable:
                    self.available = False
                    self.devices = []
                except usbmux.UsbmuxError as exc:
                    logger.debug("usbmuxd error: %s", exc)
                    self.devices = []

                for device in self.devices:
                    try:
                        sock = await asyncio.to_thread(usbmux.connect, device.device_id, self.app_port)
                    except usbmux.UsbmuxError as exc:
                        if exc.code != usbmux.RESULT_REFUSED:
                            logger.debug("usb connect failed: %s", exc)
                        continue
                    except usbmux.UsbmuxUnavailable:
                        break
                    await self._session(sock, device)
                    break
                await asyncio.sleep(self.poll_interval)
        except asyncio.CancelledError:
            pass

    async def _session(self, sock: Any, device: usbmux.UsbDevice) -> None:
        reader, writer = await asyncio.open_connection(sock=sock)
        self._writer = writer
        self.connected_serial = device.serial
        self.app_info = {}
        logger.info("iPhone %s connected over USB", device.serial or device.device_id)
        if self.on_session:
            self.on_session(self.channel)
        try:
            await self.send_text(json.dumps({"type": "welcome", "server": "phonecam", "version": 1}))
            while True:
                header = await reader.readexactly(5)
                msg_type = header[0]
                size = int.from_bytes(header[1:], "big")
                if size > MAX_PAYLOAD:
                    raise ValueError("frame too large")
                payload = await reader.readexactly(size) if size else b""
                if msg_type == T_JPEG:
                    self.receiver.handle_ws_jpeg_frame(payload, transport="usb-ios")
                elif msg_type == T_JSON:
                    try:
                        msg = json.loads(payload.decode("utf-8"))
                    except ValueError:
                        continue
                    if isinstance(msg, dict):
                        if msg.get("type") == "hello":
                            self.app_info = {
                                k: msg[k] for k in ("app", "version", "device") if k in msg
                            }
                        elif msg.get("type") == "ping":
                            await self.send_text(json.dumps({"type": "pong"}))
                        if self.on_message:
                            self.on_message(msg)
        except (asyncio.IncompleteReadError, ConnectionError, ValueError, OSError):
            pass
        finally:
            self._writer = None
            self.connected_serial = None
            writer.close()
            logger.info("iPhone USB session ended")
            if self.on_session:
                self.on_session(None)
