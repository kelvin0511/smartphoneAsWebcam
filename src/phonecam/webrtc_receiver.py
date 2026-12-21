"""WebRTC receiver using aiortc to decode phone video and feed VirtualCameraOutput."""

from __future__ import annotations

import asyncio
import io
import logging
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

import av
from aiortc import RTCConfiguration, RTCIceCandidate, RTCPeerConnection, RTCSessionDescription
from aiortc.sdp import candidate_from_sdp

from phonecam.frame_processor import FramePipeline, FrameTransform, create_privacy_frame
from phonecam.virtual_cam import VirtualCameraOutput

logger = logging.getLogger(__name__)


@dataclass
class StreamStats:
    """Live telemetry shared with the PC dashboard."""

    connected: bool = False
    ice_state: str = "disconnected"
    incoming_width: int = 0
    incoming_height: int = 0
    fps: float = 0.0
    frames_received: int = 0
    paused: bool = False
    mirror: bool = False
    rotation: int = 90
    bitrate_kbps: float = 0.0
    rtt_ms: float = 0.0
    facing_mode: str = "environment"
    camera_id: str = ""
    camera_label: str = ""
    camera_count: int = 0
    quality: str = "1280x720x30"
    dimmed: bool = False
    cameras: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class WebRTCReceiver:
    """Manages the active phone RTCPeerConnection and video frame pipeline."""

    def __init__(
        self,
        virtual_cam: VirtualCameraOutput,
        on_stats_update: Callable[[dict[str, Any]], Any] | None = None,
    ) -> None:
        self.virtual_cam = virtual_cam
        self.on_stats_update = on_stats_update
        self.transform = FrameTransform()
        self.stats = StreamStats()
        self._pc: RTCPeerConnection | None = None
        self._consume_task: asyncio.Task[None] | None = None
        self._privacy_frame = create_privacy_frame(virtual_cam.width, virtual_cam.height)
        self._ws_window_start: float = time.monotonic()
        self._ws_window_frames: int = 0
        self._ws_window_bytes: int = 0
        self._pipeline = FramePipeline(virtual_cam.width, virtual_cam.height)
        self._jpeg_ctx: Any = None
        self._last_privacy_send: float = 0.0

    def _send_privacy(self) -> None:
        now = time.monotonic()
        if now - self._last_privacy_send >= 0.1:
            self._last_privacy_send = now
            self.virtual_cam.send_frame(self._privacy_frame)

    def _decode_jpeg(self, jpeg_bytes: bytes) -> Any:
        try:
            if self._jpeg_ctx is None:
                self._jpeg_ctx = av.CodecContext.create("mjpeg", "r")
            frames = self._jpeg_ctx.decode(av.Packet(jpeg_bytes))
            if frames:
                return frames[0]
        except Exception:
            self._jpeg_ctx = None
        with av.open(io.BytesIO(jpeg_bytes), format="mjpeg") as container:
            return next(container.decode(video=0))

    def handle_ws_jpeg_frame(self, jpeg_bytes: bytes, transport: str = "ws-fallback") -> None:
        """Fallback: decode a JPEG frame sent over WebSocket and feed virtual cam."""
        self.stats.connected = True
        self.stats.ice_state = transport
        self.stats.frames_received += 1
        self._ws_window_frames += 1
        self._ws_window_bytes += len(jpeg_bytes)

        if self.transform.paused:
            self._send_privacy()
        else:
            try:
                frame = self._decode_jpeg(jpeg_bytes)
                self.stats.incoming_height, self.stats.incoming_width = frame.height, frame.width
                self.virtual_cam.send_frame(self._pipeline.process(frame, self.transform))
            except Exception as exc:
                logger.debug("Dropped undecodable JPEG frame: %s", exc)

        now = time.monotonic()
        elapsed = now - self._ws_window_start
        if elapsed >= 1.0:
            self.stats.fps = round(self._ws_window_frames / elapsed, 1)
            self.stats.bitrate_kbps = round((self._ws_window_bytes * 8) / (elapsed * 1000), 1)
            self._ws_window_start = now
            self._ws_window_frames = 0
            self._ws_window_bytes = 0
            self._emit_stats()

    async def handle_offer(self, sdp: str, sdp_type: str = "offer") -> dict[str, str]:
        """Accept an SDP offer from the phone and return an SDP answer."""
        await self.close_peer()

        # LAN-only host candidates: no external STUN/TURN servers needed
        pc = RTCPeerConnection(configuration=RTCConfiguration(iceServers=[]))
        self._pc = pc

        @pc.on("connectionstatechange")
        async def on_connectionstatechange() -> None:
            state = pc.connectionState
            self.stats.ice_state = state
            self.stats.connected = state == "connected"
            logger.info("WebRTC connection state: %s", state)
            self._emit_stats()
            if state in ("failed", "closed", "disconnected"):
                if state == "failed":
                    await self.close_peer()

        @pc.on("track")
        def on_track(track: Any) -> None:
            logger.info("Received media track: kind=%s", track.kind)
            if track.kind == "video":
                if self._consume_task and not self._consume_task.done():
                    self._consume_task.cancel()
                self._consume_task = asyncio.create_task(self._consume_video(track))

        offer = RTCSessionDescription(sdp=sdp, type=sdp_type)
        await pc.setRemoteDescription(offer)
        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)

        return {
            "sdp": pc.localDescription.sdp,
            "type": pc.localDescription.type,
        }

    async def handle_ice_candidate(self, candidate_payload: dict[str, Any] | None) -> None:
        """Add a trickle ICE candidate from the phone."""
        if not self._pc or not candidate_payload:
            return
        cand_str = candidate_payload.get("candidate")
        if not cand_str:
            return
        try:
            # Browser candidate strings start with "candidate:"
            raw = cand_str.split(":", 1)[1] if cand_str.startswith("candidate:") else cand_str
            ice_cand: RTCIceCandidate = candidate_from_sdp(raw)
            ice_cand.sdpMid = candidate_payload.get("sdpMid")
            ice_cand.sdpMLineIndex = candidate_payload.get("sdpMLineIndex")
            await self._pc.addIceCandidate(ice_cand)
        except Exception as exc:
            logger.debug("Ignoring ICE candidate (%s): %s", cand_str, exc)

    def update_transform(
        self,
        *,
        rotation: int | None = None,
        mirror: bool | None = None,
        paused: bool | None = None,
    ) -> None:
        """Update frame transformation settings from phone control messages."""
        if rotation is not None:
            self.transform.rotation = int(rotation) % 360
            self.stats.rotation = self.transform.rotation
        if mirror is not None:
            self.transform.mirror = bool(mirror)
            self.stats.mirror = self.transform.mirror
        if paused is not None:
            self.transform.paused = bool(paused)
            self.stats.paused = self.transform.paused
            if self.transform.paused:
                self.virtual_cam.send_frame(self._privacy_frame)
        self._emit_stats()

    def update_phone_stats(self, bitrate_kbps: float = 0.0, rtt_ms: float = 0.0) -> None:
        """Store client-reported outbound bitrate and RTT."""
        self.stats.bitrate_kbps = round(float(bitrate_kbps), 1)
        self.stats.rtt_ms = round(float(rtt_ms), 1)
        self._emit_stats()

    def update_phone_state(
        self,
        *,
        facing_mode: str | None = None,
        camera_id: str | None = None,
        camera_label: str | None = None,
        quality: str | None = None,
        dimmed: bool | None = None,
        cameras: list[dict[str, Any]] | None = None,
        rotation: int | None = None,
        mirror: bool | None = None,
        paused: bool | None = None,
    ) -> None:
        """Sync camera and UI control state reported by the connected phone."""
        if facing_mode in ("user", "environment"):
            self.stats.facing_mode = facing_mode
        if camera_id is not None:
            self.stats.camera_id = str(camera_id)
        if camera_label is not None:
            self.stats.camera_label = str(camera_label)
        if quality is not None:
            self.stats.quality = str(quality)
        if dimmed is not None:
            self.stats.dimmed = bool(dimmed)
        if cameras is not None:
            sanitized: list[dict[str, str]] = []
            for cam in cameras:
                if not isinstance(cam, dict):
                    continue
                cam_id = str(cam.get("id", "")).strip()
                if not cam_id:
                    continue
                sanitized.append(
                    {
                        "id": cam_id,
                        "label": str(cam.get("label", "")),
                        "facingMode": str(cam.get("facingMode", "")),
                    }
                )
            self.stats.cameras = sanitized
            self.stats.camera_count = len(sanitized)
        if rotation is not None:
            self.transform.rotation = int(rotation) % 360
            self.stats.rotation = self.transform.rotation
        if mirror is not None:
            self.transform.mirror = bool(mirror)
            self.stats.mirror = self.transform.mirror
        if paused is not None:
            self.transform.paused = bool(paused)
            self.stats.paused = self.transform.paused
            if self.transform.paused:
                self.virtual_cam.send_frame(self._privacy_frame)
        self._emit_stats()

    async def _consume_video(self, track: Any) -> None:
        """Continuously read frames from the WebRTC video track and push to virtual cam."""
        window_start = time.monotonic()
        window_frames = 0

        try:
            while True:
                av_frame = await track.recv()
                self.stats.frames_received += 1
                window_frames += 1

                if self.transform.paused:
                    self._send_privacy()
                else:
                    self.stats.incoming_height = av_frame.height
                    self.stats.incoming_width = av_frame.width
                    self.virtual_cam.send_frame(self._pipeline.process(av_frame, self.transform))

                now = time.monotonic()
                elapsed = now - window_start
                if elapsed >= 1.0:
                    self.stats.fps = round(window_frames / elapsed, 1)
                    window_start = now
                    window_frames = 0
                    self._emit_stats()
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.info("Video track ended: %s", exc)
        finally:
            self.stats.fps = 0.0
            self._emit_stats()

    def _emit_stats(self) -> None:
        if self.on_stats_update:
            try:
                self.on_stats_update(self.stats.to_dict())
            except Exception:
                pass

    def reset_stream(self) -> None:
        """Mark the stream as ended (used when the iOS USB session closes)."""
        self.stats.connected = False
        self.stats.ice_state = "disconnected"
        self.stats.fps = 0.0
        self._emit_stats()

    async def close_peer(self) -> None:
        """Close any active peer connection and reset stream connection state."""
        if self._consume_task and not self._consume_task.done():
            self._consume_task.cancel()
            try:
                await self._consume_task
            except asyncio.CancelledError:
                pass
            self._consume_task = None

        if self._pc is not None:
            try:
                await self._pc.close()
            except Exception:
                pass
            self._pc = None

        self.stats.connected = False
        self.stats.ice_state = "disconnected"
        self.stats.fps = 0.0
        self._emit_stats()
