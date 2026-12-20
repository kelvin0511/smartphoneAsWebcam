from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from phonecam.config import PhoneCamConfig
from phonecam.network import SessionAuth
from phonecam.server import create_app


def _make_client():
    cfg = PhoneCamConfig(mock_cam=True)
    auth = SessionAuth(token="test-token-123", pin="654321")
    app = create_app(cfg, lan_ip="192.168.1.10", auth=auth)
    return TestClient(app)


def test_dashboard_and_phone_routes():
    with _make_client() as client:
        res_dash = client.get("/")
        assert res_dash.status_code == 200
        assert "PhoneCam" in res_dash.text

        res_phone = client.get("/phone")
        assert res_phone.status_code == 200
        assert "PhoneCam" in res_phone.text

        res_info = client.get("/api/info")
        assert res_info.status_code == 200
        data = res_info.json()
        assert data["lan_ip"] == "192.168.1.10"
        assert data["pin"] == "654321"
        assert data["virtual_cam"]["is_ready"] is True


def test_auth_verify_and_websocket_rejection():
    with _make_client() as client:
        assert client.post("/api/auth/verify", json={"pin": "654321"}).status_code == 200
        assert client.post("/api/auth/verify", json={"pin": "000000"}).status_code == 401

        # Invalid token should be rejected
        try:
            with client.websocket_connect("/ws/signal?token=bad"):
                assert False, "Expected WebSocketDisconnect"
        except WebSocketDisconnect as exc:
            assert exc.code == 4401

        # Valid token connects and responds to ping + transform
        with client.websocket_connect("/ws/signal?token=test-token-123") as ws:
            ws.send_json({"type": "ping"})
            assert ws.receive_json() == {"type": "pong"}
            ws.send_json({"type": "transform", "rotation": 90, "mirror": True, "paused": True})


def test_ws_binary_jpeg_fallback():
    import io
    import av
    import numpy as np

    arr = np.zeros((72, 128, 3), dtype=np.uint8)
    buf = io.BytesIO()
    with av.open(buf, "w", format="mjpeg") as container:
        stream = container.add_stream("mjpeg")
        stream.width = 128
        stream.height = 72
        stream.pix_fmt = "yuvj420p"
        frame = av.VideoFrame.from_ndarray(arr, format="rgb24")
        for pkt in stream.encode(frame):
            container.mux(pkt)
        for pkt in stream.encode(None):
            container.mux(pkt)
    jpeg_bytes = buf.getvalue()

    with _make_client() as client:
        with client.websocket_connect("/ws/signal?token=test-token-123") as ws:
            ws.send_bytes(jpeg_bytes)
            ws.send_json({"type": "ping"})
            assert ws.receive_json() == {"type": "pong"}

            info = client.get("/api/info").json()
            assert info["stats"]["frames_received"] >= 1
            assert info["stats"]["ice_state"] == "ws-fallback"
            assert info["stats"]["incoming_width"] == 128
            assert info["stats"]["incoming_height"] == 72


def test_remote_control_and_phone_state_sync():
    with _make_client() as client:
        # Unsupported action rejected
        bad = client.post("/api/control", json={"action": "unknown"})
        assert bad.status_code == 400

        # Transform works even before phone connects
        pre = client.post("/api/control", json={"action": "set_transform", "rotation": 180, "mirror": True, "paused": False})
        assert pre.status_code == 200
        assert pre.json()["delivered"] is False
        assert pre.json()["stats"]["rotation"] == 180
        assert pre.json()["stats"]["mirror"] is True

        with client.websocket_connect("/ws/signal?token=test-token-123") as phone_ws:
            # Phone reports its state and available cameras
            phone_ws.send_json(
                {
                    "type": "state",
                    "facingMode": "user",
                    "cameraId": "cam-front",
                    "cameraLabel": "Front Camera",
                    "quality": "1920x1080x30",
                    "dimmed": False,
                    "cameras": [
                        {"id": "cam-back", "label": "Back Camera", "facingMode": "environment"},
                        {"id": "cam-front", "label": "Front Camera", "facingMode": "user"},
                    ],
                }
            )
            phone_ws.send_json({"type": "ping"})
            assert phone_ws.receive_json() == {"type": "pong"}

            info = client.get("/api/info").json()
            assert info["phone_connected"] is True
            assert info["stats"]["facing_mode"] == "user"
            assert info["stats"]["camera_count"] == 2
            assert info["stats"]["quality"] == "1920x1080x30"

            # Dashboard sends flip_camera over WS and phone receives it
            with client.websocket_connect("/ws/dashboard") as dash_ws:
                init_msg = dash_ws.receive_json()
                assert init_msg["type"] == "stats"
                assert init_msg["phone_connected"] is True

                dash_ws.send_json({"type": "control", "action": "flip_camera"})
                forwarded = phone_ws.receive_json()
                assert forwarded == {"type": "control", "action": "flip_camera"}
                ack = dash_ws.receive_json()
                assert ack["type"] == "control_ack"
                assert ack["delivered"] is True

                # REST control forwards set_dim to phone
                dim_res = client.post("/api/control", json={"action": "set_dim", "dimmed": True})
                assert dim_res.status_code == 200
                assert dim_res.json()["delivered"] is True
                assert phone_ws.receive_json() == {"type": "control", "action": "set_dim", "dimmed": True}


def test_usb_status_and_adb_reverse_endpoint(monkeypatch):
    from phonecam import server

    monkeypatch.setattr(
        server,
        "setup_adb_reverse",
        lambda port, serial=None: {
            "ok": True,
            "code": "adb_reverse_ready",
            "command": f"adb reverse tcp:{port} tcp:{port}",
            "serial": "EMU01",
            "detail": "USB forwarding active",
            "devices": [{"serial": "EMU01", "state": "device"}],
        },
    )

    with _make_client() as client:
        info = client.get("/api/info").json()
        assert "usb" in info
        assert info["usb"]["usb_phone_url"].startswith("https://localhost:")
        assert "<svg" in info["usb"]["usb_qr_svg"]

        status = client.get("/api/usb/status")
        assert status.status_code == 200
        assert status.json()["adb_command"].startswith("adb reverse tcp:")

        rev = client.post("/api/usb/adb-reverse", json={})
        assert rev.status_code == 200
        assert rev.json()["ok"] is True
        assert rev.json()["serial"] == "EMU01"

