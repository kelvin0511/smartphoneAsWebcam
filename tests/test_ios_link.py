"""usbmuxd client + iOS USB link, tested against a fake usbmuxd / fake PhoneCam iOS app."""

from __future__ import annotations

import asyncio
import io
import json
import plistlib
import socket
import struct
import threading
import time

import av
import numpy as np
import pytest
from fastapi.testclient import TestClient

from phonecam import ios_link, usbmux
from phonecam.config import PhoneCamConfig
from phonecam.network import SessionAuth
from phonecam.server import create_app
from phonecam.virtual_cam import VirtualCameraOutput
from phonecam.webrtc_receiver import WebRTCReceiver

HDR = struct.Struct("<IIII")


def make_jpeg(w: int = 128, h: int = 72) -> bytes:
    buf = io.BytesIO()
    with av.open(buf, "w", format="mjpeg") as container:
        stream = container.add_stream("mjpeg")
        stream.width, stream.height, stream.pix_fmt = w, h, "yuvj420p"
        frame = av.VideoFrame.from_ndarray(np.full((h, w, 3), 90, dtype=np.uint8), format="rgb24")
        for pkt in stream.encode(frame):
            container.mux(pkt)
        for pkt in stream.encode(None):
            container.mux(pkt)
    return buf.getvalue()


def recv_exact(conn: socket.socket, n: int) -> bytes:
    out = b""
    while len(out) < n:
        chunk = conn.recv(n - len(out))
        if not chunk:
            raise EOFError
        out += chunk
    return out


def read_plist(conn: socket.socket) -> dict:
    length, *_ = HDR.unpack(recv_exact(conn, HDR.size))
    return plistlib.loads(recv_exact(conn, length - HDR.size))


def write_plist(conn: socket.socket, payload: dict) -> None:
    body = plistlib.dumps(payload)
    conn.sendall(HDR.pack(HDR.size + len(body), 1, 8, 1) + body)


class FakeUsbmuxd:
    """Fake usbmuxd that also plays the role of the app inside the phone."""

    def __init__(self, app_listening: bool = True, frames: int = 3) -> None:
        self.app_listening = app_listening
        self.frames = frames
        self.received_json: list[dict] = []
        self.connect_ports: list[int] = []
        self._server = socket.socket()
        self._server.bind(("127.0.0.1", 0))
        self._server.listen(8)
        self.address = f"127.0.0.1:{self._server.getsockname()[1]}"
        self._stop = False
        threading.Thread(target=self._serve, daemon=True).start()

    def close(self) -> None:
        self._stop = True
        self._server.close()

    def _serve(self) -> None:
        while not self._stop:
            try:
                conn, _ = self._server.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket) -> None:
        try:
            req = read_plist(conn)
            if req["MessageType"] == "ListDevices":
                write_plist(
                    conn,
                    {
                        "DeviceList": [
                            {"DeviceID": 7, "MessageType": "Attached",
                             "Properties": {"ConnectionType": "USB", "DeviceID": 7, "SerialNumber": "ABC123"}},
                            {"DeviceID": 8, "MessageType": "Attached",
                             "Properties": {"ConnectionType": "Network", "DeviceID": 8, "SerialNumber": "WIFI"}},
                        ]
                    },
                )
                conn.close()
                return
            port = ((req["PortNumber"] & 0xFF) << 8) | (req["PortNumber"] >> 8)
            self.connect_ports.append(port)
            if not self.app_listening:
                write_plist(conn, {"MessageType": "Result", "Number": 3})
                conn.close()
                return
            write_plist(conn, {"MessageType": "Result", "Number": 0})
            self._play_app(conn)
        except (EOFError, OSError):
            pass

    def _play_app(self, conn: socket.socket) -> None:
        conn.sendall(ios_link.encode_message(ios_link.T_JSON, json.dumps(
            {"type": "hello", "app": "PhoneCam iOS", "version": 1, "device": "iPhone"}).encode()))
        conn.sendall(ios_link.encode_message(ios_link.T_JSON, json.dumps(
            {"type": "state", "facingMode": "user", "quality": "1920x1080x30"}).encode()))
        jpeg = make_jpeg()
        for _ in range(self.frames):
            conn.sendall(ios_link.encode_message(ios_link.T_JPEG, jpeg))
        try:
            while True:
                header = recv_exact(conn, 5)
                payload = recv_exact(conn, int.from_bytes(header[1:], "big"))
                self.received_json.append(json.loads(payload))
        except (EOFError, OSError):
            pass


def wait_for(cond, timeout: float = 5.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def fake_usbmuxd(monkeypatch):
    fake = FakeUsbmuxd()
    monkeypatch.setenv("PHONECAM_USBMUXD", fake.address)
    yield fake
    fake.close()


def test_usbmux_lists_only_usb_devices_and_connects(fake_usbmuxd):
    devices = usbmux.list_devices()
    assert devices == [usbmux.UsbDevice(7, "ABC123", "USB")]
    sock = usbmux.connect(7, 47800)
    sock.close()
    assert fake_usbmuxd.connect_ports == [47800]


def test_usbmux_connection_refused_and_unavailable(monkeypatch):
    fake = FakeUsbmuxd(app_listening=False)
    monkeypatch.setenv("PHONECAM_USBMUXD", fake.address)
    with pytest.raises(usbmux.UsbmuxError) as err:
        usbmux.connect(7, 47800)
    assert err.value.code == usbmux.RESULT_REFUSED
    fake.close()
    monkeypatch.setenv("PHONECAM_USBMUXD", "127.0.0.1:1")
    with pytest.raises(usbmux.UsbmuxUnavailable):
        usbmux.list_devices()


def test_link_streams_frames_and_forwards_controls(fake_usbmuxd):
    async def scenario() -> None:
        receiver = WebRTCReceiver(virtual_cam=VirtualCameraOutput(mock=True, width=128, height=72))
        sessions: list[bool] = []
        messages: list[dict] = []
        link = ios_link.IosUsbLink(
            receiver,
            on_session=lambda ch: sessions.append(ch is not None),
            on_message=messages.append,
            poll_interval=0.05,
        )
        task = asyncio.create_task(link.run())
        for _ in range(200):
            if receiver.stats.frames_received >= 3:
                break
            await asyncio.sleep(0.02)
        assert receiver.stats.frames_received >= 3
        assert receiver.stats.ice_state == "usb-ios"
        assert (receiver.stats.incoming_width, receiver.stats.incoming_height) == (128, 72)
        assert link.connected and link.app_info.get("app") == "PhoneCam iOS"
        assert link.status()["devices"] == [{"id": 7, "serial": "ABC123"}]
        assert any(m.get("type") == "state" for m in messages)

        await link.channel.send_text(json.dumps({"type": "control", "action": "set_camera", "facingMode": "user"}))
        for _ in range(200):
            if any(m.get("action") == "set_camera" for m in fake_usbmuxd.received_json):
                break
            await asyncio.sleep(0.02)
        assert any(m.get("type") == "welcome" for m in fake_usbmuxd.received_json)
        assert any(m.get("action") == "set_camera" for m in fake_usbmuxd.received_json)

        task.cancel()
        await task
        assert sessions[0] is True

    asyncio.run(scenario())


def test_app_end_to_end_phone_connected_and_control(fake_usbmuxd):
    cfg = PhoneCamConfig(mock_cam=True, width=128, height=72)
    app = create_app(cfg, lan_ip="127.0.0.1", auth=SessionAuth.generate())
    app.state.phonecam.ios_link.poll_interval = 0.05
    with TestClient(app) as client:
        assert wait_for(lambda: client.get("/api/info").json()["phone_connected"])
        assert wait_for(lambda: client.get("/api/info").json()["stats"]["frames_received"] >= 3)
        info = client.get("/api/info").json()
        assert info["stats"]["rotation"] == 0
        assert info["stats"]["facing_mode"] == "user"
        assert info["stats"]["quality"] == "1920x1080x30"
        assert client.get("/api/usb/ios").json()["connected"] is True
        assert client.get("/api/usb/status").json()["ios"]["serial"] == "ABC123"

        res = client.post("/api/control", json={"action": "set_camera", "facingMode": "environment"})
        assert res.json()["delivered"] is True
        assert wait_for(lambda: any(m.get("facingMode") == "environment" for m in fake_usbmuxd.received_json))


def test_link_reports_unavailable_without_usbmuxd(monkeypatch):
    monkeypatch.setenv("PHONECAM_USBMUXD", "127.0.0.1:1")

    async def scenario() -> None:
        receiver = WebRTCReceiver(virtual_cam=VirtualCameraOutput(mock=True))
        link = ios_link.IosUsbLink(receiver, poll_interval=0.05)
        task = asyncio.create_task(link.run())
        await asyncio.sleep(0.3)
        assert link.available is False and not link.connected
        task.cancel()
        await task

    asyncio.run(scenario())
