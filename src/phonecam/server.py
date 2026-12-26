"""FastAPI HTTPS server, WebSocket signaling, and PC dashboard endpoints."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from phonecam.config import PhoneCamConfig
from phonecam.network import (
    SessionAuth,
    build_phone_url,
    build_usb_localhost_url,
    build_wifi_qr_payload,
    find_adb_executable,
    generate_qr_svg,
    get_adb_devices,
    get_lan_ip,
    get_local_ipv4_addresses,
    get_windows_hotspot_info,
    setup_adb_reverse,
)
from phonecam.ios_link import IosChannel, IosUsbLink
from phonecam.virtual_cam import VirtualCameraOutput
from phonecam.webrtc_receiver import WebRTCReceiver

logger = logging.getLogger(__name__)


ALLOWED_CONTROL_ACTIONS = {
    "transform",
    "set_transform",
    "flip_camera",
    "set_camera",
    "set_quality",
    "set_dim",
    "set_transport",
    "request_state",
}


class AppState:
    """Shared runtime state attached to FastAPI."""

    def __init__(self, config: PhoneCamConfig, lan_ip: str, auth: SessionAuth) -> None:
        self.config = config
        self.lan_ip = lan_ip
        self.auth = auth
        self.phone_url = build_phone_url(lan_ip, config.port, auth.token)
        self.qr_svg = generate_qr_svg(self.phone_url)
        self.usb_phone_url = build_usb_localhost_url(config.port, auth.token)
        self.usb_qr_svg = generate_qr_svg(self.usb_phone_url)
        self.adb_reverse_active: bool = False
        self.adb_reverse_serial: str | None = None
        self.virtual_cam = VirtualCameraOutput(
            width=config.width,
            height=config.height,
            fps=config.fps,
            backend=config.cam_backend,
            mock=config.mock_cam,
        )
        self.dashboard_clients: set[WebSocket] = set()
        self.phone_ws: WebSocket | None = None
        self.receiver = WebRTCReceiver(
            virtual_cam=self.virtual_cam,
            on_stats_update=self.schedule_dashboard_broadcast,
            lan_ip=lan_ip,
        )
        self._loop: asyncio.AbstractEventLoop | None = None
        self.ios_link = IosUsbLink(
            self.receiver,
            on_session=self._on_ios_session,
            on_message=self._on_ios_message,
        )

    def _on_ios_session(self, channel: IosChannel | None) -> None:
        """The PhoneCam iOS app connected / disconnected over the USB cable."""
        if channel is not None:
            self.phone_ws = channel  # type: ignore[assignment]
            # The app already delivers upright frames; start without the web page's default turn.
            self.receiver.update_transform(rotation=0, mirror=False)
        else:
            if isinstance(self.phone_ws, IosChannel):
                self.phone_ws = None
            self.receiver.reset_stream()
        self.schedule_dashboard_broadcast(self.receiver.stats.to_dict())

    def _on_ios_message(self, msg: dict[str, Any]) -> None:
        self.handle_phone_message(msg.get("type"), msg)

    def handle_phone_message(self, msg_type: str | None, msg: dict[str, Any]) -> None:
        """Apply state/transform/stats messages sent by the phone (web page or iOS app)."""
        if msg_type == "transform":
            self.receiver.update_transform(
                rotation=msg.get("rotation"),
                mirror=msg.get("mirror"),
                paused=msg.get("paused"),
            )
        elif msg_type == "state":
            self.receiver.update_phone_state(
                facing_mode=msg.get("facingMode"),
                camera_id=msg.get("cameraId"),
                camera_label=msg.get("cameraLabel"),
                quality=msg.get("quality"),
                dimmed=msg.get("dimmed"),
                cameras=msg.get("cameras"),
                rotation=msg.get("rotation"),
                mirror=msg.get("mirror"),
                paused=msg.get("paused"),
                transport_mode=msg.get("transportMode"),
            )
        elif msg_type == "stats":
            self.receiver.update_phone_stats(
                bitrate_kbps=msg.get("bitrateKbps", 0.0),
                rtt_ms=msg.get("rttMs", 0.0),
                codec=msg.get("codec"),
            )

    def get_interfaces_payload(self) -> list[dict[str, Any]]:
        interfaces = get_local_ipv4_addresses(self.lan_ip)
        payload: list[dict[str, Any]] = []
        for entry in interfaces:
            url = build_phone_url(entry["ip"], self.config.port, self.auth.token)
            payload.append(
                {
                    **entry,
                    "phone_url": url,
                    "qr_svg": generate_qr_svg(url),
                }
            )
        return payload

    def get_hotspot_payload(
        self,
        interfaces: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Build the Direct Wi-Fi / Windows Mobile Hotspot status payload."""
        iface_list = interfaces if interfaces is not None else self.get_interfaces_payload()
        win_info = get_windows_hotspot_info()
        hotspot_entry = next((i for i in iface_list if i.get("is_likely_hotspot")), None)

        hotspot_ip: str | None = None
        phone_url: str | None = None
        qr_svg: str | None = None

        if hotspot_entry is not None:
            hotspot_ip = hotspot_entry["ip"]
            phone_url = hotspot_entry["phone_url"]
            qr_svg = hotspot_entry["qr_svg"]
        elif win_info.get("active"):
            hotspot_ip = "192.168.137.1"
            phone_url = build_phone_url(hotspot_ip, self.config.port, self.auth.token)
            qr_svg = generate_qr_svg(phone_url)

        active = bool(win_info.get("active") or hotspot_ip is not None)
        ssid = win_info.get("ssid")
        passphrase = win_info.get("passphrase")
        wifi_qr_svg = (
            generate_qr_svg(build_wifi_qr_payload(ssid, passphrase)) if ssid else None
        )

        return {
            "supported": bool(win_info.get("supported", False)),
            "active": active,
            "ip": hotspot_ip,
            "phone_url": phone_url,
            "qr_svg": qr_svg,
            "ssid": ssid,
            "passphrase": passphrase,
            "wifi_qr_svg": wifi_qr_svg,
        }

    def get_usb_status_payload(self) -> dict[str, Any]:
        adb_path = find_adb_executable()
        adb_devices = get_adb_devices(adb_path) if adb_path else []
        interfaces = self.get_interfaces_payload()
        usb_interfaces = [i for i in interfaces if i.get("is_likely_usb")]
        hotspot = self.get_hotspot_payload(interfaces=interfaces)
        return {
            "usb_phone_url": self.usb_phone_url,
            "usb_qr_svg": self.usb_qr_svg,
            "adb_available": adb_path is not None,
            "adb_command": f"adb reverse tcp:{self.config.port} tcp:{self.config.port}",
            "adb_devices": adb_devices,
            "adb_reverse_active": self.adb_reverse_active,
            "adb_reverse_serial": self.adb_reverse_serial,
            "interfaces": interfaces,
            "usb_interfaces": usb_interfaces,
            "hotspot": hotspot,
            "ios": self.ios_link.status(),
        }

    def _create_broadcast_task(self, stats: dict[str, Any]) -> None:
        if self._loop and self._loop.is_running() and self.dashboard_clients:
            self._loop.create_task(self.broadcast_dashboard(stats))

    def schedule_dashboard_broadcast(self, stats: dict[str, Any]) -> None:
        loop = self._loop
        if not loop or not loop.is_running() or not self.dashboard_clients:
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            loop.create_task(self.broadcast_dashboard(stats))
        else:
            try:
                loop.call_soon_threadsafe(self._create_broadcast_task, stats)
            except RuntimeError:
                pass

    async def broadcast_dashboard(self, stats: dict[str, Any]) -> None:
        payload = json.dumps(
            {
                "type": "stats",
                "stats": stats,
                "phone_connected": self.phone_ws is not None,
            }
        )
        dead: list[WebSocket] = []
        for ws in list(self.dashboard_clients):
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.dashboard_clients.discard(ws)

    async def apply_control_command(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Apply a remote control command from the PC dashboard and forward to the phone."""
        action = str(payload.get("action") or payload.get("type") or "").strip()
        if action not in ALLOWED_CONTROL_ACTIONS:
            return {
                "ok": False,
                "error": "unsupported_action",
                "delivered": False,
                "stats": self.receiver.stats.to_dict(),
            }

        outbound: dict[str, Any] = {"type": "control", "action": action}

        if action in ("transform", "set_transform"):
            rotation = payload.get("rotation")
            mirror = payload.get("mirror")
            paused = payload.get("paused")
            self.receiver.update_transform(
                rotation=int(rotation) if rotation is not None else None,
                mirror=bool(mirror) if mirror is not None else None,
                paused=bool(paused) if paused is not None else None,
            )
            outbound["action"] = "set_transform"
            outbound["rotation"] = self.receiver.stats.rotation
            outbound["mirror"] = self.receiver.stats.mirror
            outbound["paused"] = self.receiver.stats.paused
        elif action == "set_camera":
            facing = payload.get("facingMode")
            device_id = payload.get("deviceId")
            if facing in ("user", "environment"):
                outbound["facingMode"] = facing
            if device_id:
                outbound["deviceId"] = str(device_id)
        elif action == "set_quality":
            quality = str(payload.get("quality", "")).strip()
            if quality:
                outbound["quality"] = quality
                self.receiver.update_phone_state(quality=quality)
        elif action == "set_dim":
            dimmed = bool(payload.get("dimmed", False))
            outbound["dimmed"] = dimmed
            self.receiver.update_phone_state(dimmed=dimmed)
        elif action == "set_transport":
            mode = str(payload.get("mode", "")).strip().lower()
            if mode not in ("auto", "webrtc", "ws"):
                return {
                    "ok": False,
                    "error": "invalid_transport_mode",
                    "delivered": False,
                    "stats": self.receiver.stats.to_dict(),
                }
            outbound["mode"] = mode
            self.receiver.update_phone_state(transport_mode=mode)

        delivered = False
        if self.phone_ws is not None:
            try:
                await self.phone_ws.send_text(json.dumps(outbound))
                delivered = True
            except Exception as exc:
                logger.debug("Failed to forward control command to phone: %s", exc)
                self.phone_ws = None

        return {
            "ok": True,
            "action": outbound["action"],
            "delivered": delivered,
            "phone_connected": self.phone_ws is not None,
            "stats": self.receiver.stats.to_dict(),
        }


def create_app(
    config: PhoneCamConfig | None = None,
    *,
    lan_ip: str | None = None,
    auth: SessionAuth | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = config or PhoneCamConfig()
    resolved_ip = lan_ip or get_lan_ip()
    session_auth = auth or SessionAuth.generate()
    state = AppState(cfg, resolved_ip, session_auth)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        state._loop = asyncio.get_running_loop()
        state.virtual_cam.open()
        ios_task = asyncio.create_task(state.ios_link.run()) if cfg.ios_usb else None
        yield
        if ios_task is not None:
            ios_task.cancel()
            try:
                await ios_task
            except asyncio.CancelledError:
                pass
        await state.receiver.close_peer()
        state.receiver.shutdown()
        state.virtual_cam.close()

    app = FastAPI(title="PhoneCam", lifespan=lifespan)
    app.state.phonecam = state

    static_dir = cfg.static_dir
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/")
    async def dashboard_index() -> FileResponse:
        return FileResponse(static_dir / "dashboard" / "index.html")

    @app.get("/phone")
    async def phone_index() -> FileResponse:
        return FileResponse(static_dir / "phone" / "index.html")

    @app.get("/api/info")
    def api_info() -> JSONResponse:
        usb_payload = state.get_usb_status_payload()
        return JSONResponse(
            {
                "lan_ip": state.lan_ip,
                "port": state.config.port,
                "phone_url": state.phone_url,
                "pin": state.auth.pin,
                "qr_svg": state.qr_svg,
                "phone_connected": state.phone_ws is not None,
                "usb": usb_payload,
                "hotspot": usb_payload["hotspot"],
                "virtual_cam": {
                    "device_name": state.virtual_cam.device_name,
                    "is_ready": state.virtual_cam.is_ready,
                    "error_message": state.virtual_cam.error_message,
                    "error_code": state.virtual_cam.error_code,
                    "error_detail": state.virtual_cam.error_detail,
                    "warning_message": state.virtual_cam.warning_message,
                    "warning_code": state.virtual_cam.warning_code,
                    "width": state.virtual_cam.width,
                    "height": state.virtual_cam.height,
                    "fps": state.virtual_cam.fps,
                },
                "stats": state.receiver.stats.to_dict(),
            }
        )

    @app.get("/api/usb/status")
    def api_usb_status() -> JSONResponse:
        return JSONResponse(state.get_usb_status_payload())

    @app.get("/api/usb/ios")
    async def api_usb_ios() -> JSONResponse:
        return JSONResponse(state.ios_link.status())

    @app.post("/api/usb/adb-reverse")
    def api_usb_adb_reverse(payload: dict[str, Any] | None = None) -> JSONResponse:
        serial = payload.get("serial") if isinstance(payload, dict) else None
        result = setup_adb_reverse(state.config.port, serial=serial)
        state.adb_reverse_active = bool(result.get("ok"))
        state.adb_reverse_serial = result.get("serial") if state.adb_reverse_active else None
        result["usb_phone_url"] = state.usb_phone_url
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/control")
    async def api_control(payload: dict[str, Any]) -> JSONResponse:
        result = await state.apply_control_command(payload)
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @app.post("/api/auth/verify")
    async def verify_auth(payload: dict[str, Any]) -> JSONResponse:
        token = payload.get("token")
        pin = payload.get("pin")
        valid = state.auth.verify_any(token=token, pin=pin)
        return JSONResponse({"valid": valid}, status_code=200 if valid else 401)

    @app.websocket("/ws/dashboard")
    async def ws_dashboard(websocket: WebSocket) -> None:
        await websocket.accept()
        state.dashboard_clients.add(websocket)
        try:
            await websocket.send_text(
                json.dumps(
                    {
                        "type": "stats",
                        "stats": state.receiver.stats.to_dict(),
                        "phone_connected": state.phone_ws is not None,
                    }
                )
            )
            while True:
                raw = await websocket.receive_text()
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if msg.get("type") == "control":
                    result = await state.apply_control_command(msg)
                    await websocket.send_text(json.dumps({"type": "control_ack", **result}))
        except WebSocketDisconnect:
            pass
        finally:
            state.dashboard_clients.discard(websocket)

    @app.websocket("/ws/signal")
    async def ws_signal(
        websocket: WebSocket,
        token: str | None = Query(default=None),
        pin: str | None = Query(default=None),
    ) -> None:
        if not state.auth.verify_any(token=token, pin=pin):
            await websocket.close(code=4401, reason="Invalid pairing token or PIN")
            return

        await websocket.accept()

        prev_ws = state.phone_ws
        state.phone_ws = websocket
        if prev_ws is not None and prev_ws is not websocket and not isinstance(prev_ws, IosChannel):
            try:
                await prev_ws.close(code=4000, reason="Superseded by newer phone connection")
            except Exception:
                pass
            if state.receiver.has_active_peer:
                await state.receiver.close_peer(reset_stats=True)

        state.schedule_dashboard_broadcast(state.receiver.stats.to_dict())
        logger.info("Phone signaling WebSocket connected")

        client_ip = websocket.client.host if websocket.client else None
        loop = asyncio.get_running_loop()
        bg_tasks: set[asyncio.Task[Any]] = set()
        ws_ack_enabled = False
        frame_seq = 0

        def _track(coro: Any) -> None:
            task = asyncio.create_task(coro)
            bg_tasks.add(task)
            task.add_done_callback(bg_tasks.discard)

        def _schedule_frame_ack(seq: int, proc_ms: float, dropped: bool) -> None:
            if state.phone_ws is not websocket:
                return
            ack_payload = json.dumps(
                {
                    "type": "frame_ack",
                    "seq": seq,
                    "procMs": round(float(proc_ms), 1),
                    "dropped": bool(dropped),
                }
            )

            async def _send_ack() -> None:
                if state.phone_ws is not websocket:
                    return
                try:
                    await websocket.send_text(ack_payload)
                except Exception:
                    pass

            def _dispatch_ack() -> None:
                if state.phone_ws is not websocket:
                    return
                _track(_send_ack())

            try:
                loop.call_soon_threadsafe(_dispatch_ack)
            except RuntimeError:
                pass

        try:
            while True:
                ws_msg = await websocket.receive()
                if ws_msg.get("type") == "websocket.disconnect":
                    break
                if state.phone_ws is not websocket:
                    continue

                if ws_msg.get("bytes") is not None:
                    if state.receiver.has_active_peer:
                        await state.receiver.close_peer(reset_stats=False)
                    if ws_ack_enabled:
                        frame_seq += 1
                        seq = frame_seq
                        state.receiver.submit_ws_jpeg(
                            ws_msg["bytes"],
                            on_complete=lambda proc_ms=0.0, dropped=False, _s=seq: _schedule_frame_ack(
                                _s, proc_ms, dropped
                            ),
                        )
                    else:
                        state.receiver.submit_ws_jpeg(ws_msg["bytes"])
                    continue

                raw = ws_msg.get("text")
                if not raw:
                    continue
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                msg_type = msg.get("type")

                if msg_type == "offer":
                    answer = await state.receiver.handle_offer(
                        sdp=msg["sdp"],
                        sdp_type=msg.get("sdpType", "offer"),
                        client_ip=client_ip,
                    )
                    await websocket.send_text(
                        json.dumps({"type": "answer", "sdp": answer["sdp"], "sdpType": answer["type"]})
                    )
                elif msg_type == "ice":
                    _track(
                        state.receiver.handle_ice_candidate(
                            msg.get("candidate"),
                            client_ip=client_ip,
                        )
                    )
                elif msg_type == "ws_config":
                    ws_ack_enabled = bool(msg.get("ack", False))
                    await state.receiver.close_peer(reset_stats=False)
                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": "ws_config_ack",
                                "vcamWidth": state.virtual_cam.width,
                                "vcamHeight": state.virtual_cam.height,
                                "vcamFps": state.virtual_cam.fps,
                            }
                        )
                    )
                elif msg_type in ("transform", "state", "stats"):
                    state.handle_phone_message(msg_type, msg)
                elif msg_type == "ping":
                    if not ws_ack_enabled:
                        await asyncio.to_thread(state.receiver.wait_idle, 0.5)
                    pong: dict[str, Any] = {"type": "pong"}
                    if "ts" in msg and msg["ts"] is not None:
                        pong["ts"] = msg["ts"]
                    await websocket.send_text(json.dumps(pong))
        except WebSocketDisconnect:
            logger.info("Phone signaling WebSocket disconnected")
        except Exception as exc:
            logger.warning("Signaling error: %s", exc)
        finally:
            for task in list(bg_tasks):
                if not task.done():
                    task.cancel()
            if bg_tasks:
                await asyncio.gather(*list(bg_tasks), return_exceptions=True)
            if state.phone_ws is websocket:
                state.phone_ws = None
                await state.receiver.close_peer()

    return app
