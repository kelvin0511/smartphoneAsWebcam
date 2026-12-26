"""WebRTC receiver using aiortc to decode phone video and feed VirtualCameraOutput."""

from __future__ import annotations

import asyncio
import io
import ipaddress
import logging
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

import av
from aiortc import (
    RTCConfiguration,
    RTCIceCandidate,
    RTCPeerConnection,
    RTCRtpReceiver,
    RTCSessionDescription,
)
from aiortc.sdp import candidate_from_sdp

from phonecam.frame_processor import FramePipeline, FrameTransform, create_privacy_frame
from phonecam.virtual_cam import VirtualCameraOutput

logger = logging.getLogger(__name__)

_AUX_CODECS = frozenset({"RTX", "RED", "ULPFEC", "FLEXFEC-03"})
_MAX_HOST_PRIORITY = 2130706431
_MDNS_RESOLVE_TIMEOUT = 0.5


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
    codec: str = ""
    transport_mode: str = "auto"
    frames_dropped: int = 0
    proc_ms: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class _FrameJob:
    """Single unit of frame decode/transform/output work for LatestFrameWorker."""

    kind: str  # "av_frame" or "jpeg"
    payload: Any
    transport: str = "ws-fallback"
    on_complete: Callable[..., Any] | None = None


def _invoke_complete(cb: Callable[..., Any], *, proc_ms: float, dropped: bool) -> None:
    try:
        cb(proc_ms=proc_ms, dropped=dropped)
    except Exception as exc:
        logger.debug("Frame completion callback failed: %s", exc)


class LatestFrameWorker:
    """Single daemon thread with a 1-slot overwriting mailbox for latest-frame processing.

    Decodes and processes incoming video frames off the asyncio event loop so RTP/RTCP/REMB
    and WebSocket signaling never stall. When a newer frame arrives before the previous
    pending frame has been picked up, the older slot is overwritten, ``on_drop`` is called,
    and the replaced job's ``on_complete(proc_ms=0.0, dropped=True)`` callback is still
    invoked so client ACK windows never hang.
    """

    def __init__(
        self,
        process_fn: Callable[[_FrameJob], float],
        on_drop: Callable[[_FrameJob], None] | None = None,
    ) -> None:
        self._process_fn = process_fn
        self._on_drop = on_drop
        self._cond = threading.Condition()
        self._pending: _FrameJob | None = None
        self._busy: bool = False
        self._stopped: bool = False
        self._thread = threading.Thread(
            target=self._run,
            name="phonecam-frame-worker",
            daemon=True,
        )
        self._thread.start()

    def submit(self, job: _FrameJob) -> bool:
        """Enqueue a frame job, overwriting any unread pending job."""
        replaced: _FrameJob | None = None
        rejected = False
        with self._cond:
            if self._stopped:
                rejected = True
            else:
                replaced = self._pending
                self._pending = job
                self._cond.notify_all()

        if rejected:
            if job.on_complete is not None:
                _invoke_complete(job.on_complete, proc_ms=0.0, dropped=True)
            return False

        if replaced is not None:
            if self._on_drop is not None:
                try:
                    self._on_drop(replaced)
                except Exception:
                    pass
            if replaced.on_complete is not None:
                _invoke_complete(replaced.on_complete, proc_ms=0.0, dropped=True)
        return True

    def _run(self) -> None:
        while True:
            leftover: _FrameJob | None = None
            with self._cond:
                while self._pending is None and not self._stopped:
                    self._cond.wait()
                if self._stopped:
                    leftover = self._pending
                    self._pending = None
                    self._cond.notify_all()
                else:
                    job = self._pending
                    self._pending = None
                    self._busy = True

            if leftover is not None:
                if leftover.on_complete is not None:
                    _invoke_complete(leftover.on_complete, proc_ms=0.0, dropped=True)
                return
            if self._stopped:
                return

            proc_ms = 0.0
            try:
                proc_ms = float(self._process_fn(job) or 0.0)
            except Exception as exc:
                logger.debug("Frame worker error: %s", exc)
            finally:
                if job.on_complete is not None:
                    _invoke_complete(job.on_complete, proc_ms=proc_ms, dropped=False)
                with self._cond:
                    self._busy = False
                    if self._pending is None or self._stopped:
                        self._cond.notify_all()

    def wait_idle(self, timeout: float = 0.5) -> bool:
        """Block until the pending slot is empty and any active frame finishes."""
        deadline = time.monotonic() + max(0.0, timeout)
        with self._cond:
            while (self._pending is not None or self._busy) and not self._stopped:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._cond.wait(timeout=remaining)
            return self._pending is None and not self._busy

    def shutdown(self, timeout: float = 1.0) -> None:
        """Stop the worker thread cleanly, releasing any unpicked pending job."""
        leftover: _FrameJob | None = None
        with self._cond:
            self._stopped = True
            leftover = self._pending
            self._pending = None
            self._cond.notify_all()
        if leftover is not None and leftover.on_complete is not None:
            _invoke_complete(leftover.on_complete, proc_ms=0.0, dropped=True)
        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout=timeout)

    def is_alive(self) -> bool:
        return self._thread.is_alive()


def _is_valid_non_loopback_ip(ip_str: str | None) -> str | None:
    """Return normalized IP string if ``ip_str`` is a valid non-loopback IPv4/IPv6 address."""
    if not ip_str:
        return None
    cleaned = ip_str.strip()
    if cleaned.startswith("[") and cleaned.endswith("]"):
        cleaned = cleaned[1:-1]
    if cleaned.lower().startswith("::ffff:"):
        cleaned = cleaned[7:]
    try:
        addr = ipaddress.ip_address(cleaned)
    except ValueError:
        return None
    if addr.is_loopback or addr.is_unspecified:
        return None
    return str(addr)


def _detect_negotiated_video_codec(sdp: str) -> str:
    """Extract the primary negotiated video codec (e.g., ``H264``, ``VP8``) from an SDP."""
    in_video = False
    payload_types: list[str] = []
    rtpmap: dict[str, str] = {}

    for raw_line in sdp.splitlines():
        line = raw_line.strip()
        if line.startswith("m="):
            if line.startswith("m=video "):
                in_video = True
                parts = line.split()
                payload_types = parts[3:]
            else:
                if in_video:
                    break
                in_video = False
        elif in_video and line.startswith("a=rtpmap:"):
            body = line[len("a=rtpmap:") :]
            parts = body.split(None, 1)
            if len(parts) == 2:
                pt = parts[0]
                codec_name = parts[1].split("/", 1)[0].strip().upper()
                rtpmap[pt] = codec_name

    for pt in payload_types:
        name = rtpmap.get(pt, "")
        if name and name not in _AUX_CODECS:
            return name
    return ""


def _optimize_answer_sdp(
    sdp: str,
    client_ip: str | None = None,
    lan_ip: str | None = None,
) -> str:
    """Filter ``169.254.*`` link-local candidates and prioritize matching LAN/subnet candidates."""
    newline = "\r\n" if "\r\n" in sdp else "\n"
    trailing_nl = sdp.endswith("\n")
    lines = sdp.splitlines()

    client_v4_net: ipaddress.IPv4Network | None = None
    norm_client = _is_valid_non_loopback_ip(client_ip)
    if norm_client:
        try:
            c_addr = ipaddress.ip_address(norm_client)
            if isinstance(c_addr, ipaddress.IPv4Address):
                client_v4_net = ipaddress.ip_network(f"{c_addr}/24", strict=False)
        except ValueError:
            client_v4_net = None

    norm_lan = _is_valid_non_loopback_ip(lan_ip)

    # Split into session header + per-media sections so candidate ordering stays within each m= block.
    sections: list[list[str]] = [[]]
    for line in lines:
        if line.startswith("m="):
            sections.append([line])
        else:
            sections[-1].append(line)

    out_lines: list[str] = []
    for sec in sections:
        cand_indices = [idx for idx, ln in enumerate(sec) if ln.startswith("a=candidate:")]
        if not cand_indices:
            out_lines.extend(sec)
            continue

        parsed_cands: list[tuple[int, int, str, list[str], str]] = []
        raw_cands: list[str] = [sec[idx] for idx in cand_indices]

        # Drop 169.254.* link-local APIPA candidates unless doing so would remove all candidates.
        non_link_local = []
        for ln in raw_cands:
            parts = ln[len("a=candidate:") :].split()
            cand_ip = parts[4] if len(parts) >= 8 else ""
            if not cand_ip.startswith("169.254."):
                non_link_local.append(ln)
        kept_cands = non_link_local if non_link_local else raw_cands

        for orig_pos, ln in enumerate(kept_cands):
            parts = ln[len("a=candidate:") :].split()
            if len(parts) < 8:
                parsed_cands.append((4, orig_pos, "", parts, ln))
                continue
            cand_ip = parts[4]
            cand_type = parts[7]
            rank = 3
            try:
                addr = ipaddress.ip_address(cand_ip)
                if isinstance(addr, ipaddress.IPv4Address):
                    if client_v4_net is not None and addr in client_v4_net and cand_type == "host":
                        rank = 0
                    elif norm_lan and str(addr) == norm_lan and cand_type == "host":
                        rank = 1
                    elif cand_type == "host" and not addr.is_loopback:
                        rank = 2
                elif norm_client and str(addr) == norm_client and cand_type == "host":
                    rank = 0
            except ValueError:
                rank = 3
            parsed_cands.append((rank, orig_pos, cand_ip, parts, ln))

        parsed_cands.sort(key=lambda item: (item[0], item[1]))

        has_preferred = any(item[0] in (0, 1) for item in parsed_cands)
        preferred_ipv4: str | None = None
        rebuilt_cands: list[str] = []
        for rank, _orig_pos, cand_ip, parts, orig_ln in parsed_cands:
            if preferred_ipv4 is None and cand_ip:
                try:
                    addr = ipaddress.ip_address(cand_ip)
                    if isinstance(addr, ipaddress.IPv4Address) and not addr.is_link_local:
                        preferred_ipv4 = cand_ip
                except ValueError:
                    pass
            if len(parts) >= 8 and has_preferred:
                try:
                    prio = int(parts[3])
                except ValueError:
                    rebuilt_cands.append(orig_ln)
                    continue
                if rank == 0:
                    new_prio = _MAX_HOST_PRIORITY
                elif rank == 1:
                    new_prio = _MAX_HOST_PRIORITY - 100
                else:
                    new_prio = min(prio, _MAX_HOST_PRIORITY - 100_000)
                    if new_prio < 1:
                        new_prio = 1
                parts = list(parts)
                parts[3] = str(new_prio)
                rebuilt_cands.append("a=candidate:" + " ".join(parts))
            else:
                rebuilt_cands.append(orig_ln)

        first_cand_idx = cand_indices[0]
        cand_idx_set = set(cand_indices)
        rebuilt_sec: list[str] = []
        for idx, ln in enumerate(sec):
            if idx == first_cand_idx:
                rebuilt_sec.extend(rebuilt_cands)
            elif idx in cand_idx_set:
                continue
            elif preferred_ipv4 and ln.startswith("c=IN IP4 169.254."):
                rebuilt_sec.append(f"c=IN IP4 {preferred_ipv4}")
            else:
                rebuilt_sec.append(ln)
        out_lines.extend(rebuilt_sec)

    result = newline.join(out_lines)
    if trailing_nl:
        result += newline
    return result


class WebRTCReceiver:
    """Manages the active phone RTCPeerConnection and video frame pipeline."""

    def __init__(
        self,
        virtual_cam: VirtualCameraOutput,
        on_stats_update: Callable[[dict[str, Any]], Any] | None = None,
        *,
        lan_ip: str | None = None,
    ) -> None:
        self.virtual_cam = virtual_cam
        self.on_stats_update = on_stats_update
        self._lan_ip = lan_ip
        self.transform = FrameTransform()
        self.stats = StreamStats()
        self._pc: RTCPeerConnection | None = None
        self._consume_task: asyncio.Task[None] | None = None
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._privacy_frame = create_privacy_frame(virtual_cam.width, virtual_cam.height)
        self._ws_window_start: float = time.monotonic()
        self._ws_window_frames: int = 0
        self._ws_window_bytes: int = 0
        self._rtc_window_start: float = time.monotonic()
        self._rtc_window_frames: int = 0
        self._pipeline = FramePipeline(virtual_cam.width, virtual_cam.height)
        self._jpeg_ctx: Any = None
        self._last_privacy_send: float = 0.0
        self._send_lock = threading.Lock()
        self._proc_lock = threading.Lock()
        self._mdns_timeout: float = _MDNS_RESOLVE_TIMEOUT
        self._worker = LatestFrameWorker(
            self._process_worker_job,
            on_drop=self._on_worker_drop,
        )

    @property
    def has_active_peer(self) -> bool:
        return self._pc is not None

    def _send_to_vcam(self, rgb_frame: Any) -> None:
        with self._send_lock:
            self.virtual_cam.send_frame(rgb_frame)

    def _send_privacy(self) -> None:
        now = time.monotonic()
        if now - self._last_privacy_send >= 0.1:
            self._last_privacy_send = now
            self._send_to_vcam(self._privacy_frame)

    def _update_proc_ms(self, elapsed_ms: float) -> None:
        if self.stats.proc_ms <= 0.0:
            self.stats.proc_ms = round(elapsed_ms, 2)
        else:
            self.stats.proc_ms = round(self.stats.proc_ms * 0.8 + elapsed_ms * 0.2, 2)

    def _on_worker_drop(self, _job: _FrameJob) -> None:
        self.stats.frames_dropped += 1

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

    def _process_worker_job(self, job: _FrameJob) -> float:
        t0 = time.perf_counter()
        tf = FrameTransform(
            rotation=self.transform.rotation,
            mirror=self.transform.mirror,
            paused=self.transform.paused,
        )

        if job.kind == "jpeg":
            self.stats.connected = True
            self.stats.ice_state = job.transport
            self.stats.codec = "MJPEG"
            if tf.paused:
                self._send_privacy()
            else:
                try:
                    with self._proc_lock:
                        frame = self._decode_jpeg(job.payload)
                        self.stats.incoming_height, self.stats.incoming_width = (
                            frame.height,
                            frame.width,
                        )
                        processed = self._pipeline.process(frame, tf)
                        self._send_to_vcam(processed)
                except Exception as exc:
                    logger.debug("Dropped undecodable JPEG frame: %s", exc)

            self._ws_window_frames += 1
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self._update_proc_ms(elapsed_ms)

            now = time.monotonic()
            window_elapsed = now - self._ws_window_start
            if window_elapsed >= 1.0:
                self.stats.fps = round(self._ws_window_frames / window_elapsed, 1)
                self.stats.bitrate_kbps = round(
                    (self._ws_window_bytes * 8) / (window_elapsed * 1000), 1
                )
                self._ws_window_start = now
                self._ws_window_frames = 0
                self._ws_window_bytes = 0
                self._emit_stats()
            return elapsed_ms

        # WebRTC av.VideoFrame job
        if tf.paused:
            self._send_privacy()
        else:
            with self._proc_lock:
                av_frame = job.payload
                self.stats.incoming_height = av_frame.height
                self.stats.incoming_width = av_frame.width
                processed = self._pipeline.process(av_frame, tf)
                self._send_to_vcam(processed)

        self._rtc_window_frames += 1
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self._update_proc_ms(elapsed_ms)

        now = time.monotonic()
        window_elapsed = now - self._rtc_window_start
        if window_elapsed >= 1.0:
            self.stats.fps = round(self._rtc_window_frames / window_elapsed, 1)
            self._rtc_window_start = now
            self._rtc_window_frames = 0
            self._emit_stats()
        return elapsed_ms

    def handle_ws_jpeg_frame(self, jpeg_bytes: bytes, transport: str = "ws-fallback") -> None:
        """Synchronous JPEG decode & output path (kept compatible for iOS USB link)."""
        t0 = time.perf_counter()
        self.stats.connected = True
        self.stats.ice_state = transport
        self.stats.codec = "MJPEG"
        self.stats.frames_received += 1
        self._ws_window_frames += 1
        self._ws_window_bytes += len(jpeg_bytes)

        tf = FrameTransform(
            rotation=self.transform.rotation,
            mirror=self.transform.mirror,
            paused=self.transform.paused,
        )

        if tf.paused:
            self._send_privacy()
        else:
            try:
                with self._proc_lock:
                    frame = self._decode_jpeg(jpeg_bytes)
                    self.stats.incoming_height, self.stats.incoming_width = (
                        frame.height,
                        frame.width,
                    )
                    processed = self._pipeline.process(frame, tf)
                    self._send_to_vcam(processed)
            except Exception as exc:
                logger.debug("Dropped undecodable JPEG frame: %s", exc)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self._update_proc_ms(elapsed_ms)

        now = time.monotonic()
        elapsed = now - self._ws_window_start
        if elapsed >= 1.0:
            self.stats.fps = round(self._ws_window_frames / elapsed, 1)
            self.stats.bitrate_kbps = round((self._ws_window_bytes * 8) / (elapsed * 1000), 1)
            self._ws_window_start = now
            self._ws_window_frames = 0
            self._ws_window_bytes = 0
            self._emit_stats()

    def submit_ws_jpeg(
        self,
        jpeg_bytes: bytes,
        transport: str = "ws-fallback",
        on_complete: Callable[..., Any] | None = None,
    ) -> None:
        """Submit a JPEG frame from /ws/signal to LatestFrameWorker off the asyncio loop."""
        self.stats.connected = True
        self.stats.ice_state = transport
        self.stats.codec = "MJPEG"
        self.stats.frames_received += 1
        self._ws_window_bytes += len(jpeg_bytes)
        self._worker.submit(
            _FrameJob(
                kind="jpeg",
                payload=jpeg_bytes,
                transport=transport,
                on_complete=on_complete,
            )
        )

    def wait_idle(self, timeout: float = 0.5) -> bool:
        """Wait until the off-loop frame worker finishes any pending/in-flight frame."""
        return self._worker.wait_idle(timeout=timeout)

    def shutdown(self, timeout: float = 1.0) -> None:
        """Cleanly terminate the background frame worker thread."""
        self._worker.shutdown(timeout=timeout)

    @staticmethod
    def _apply_video_codec_preferences(transceiver: Any) -> None:
        """Prefer H.264 (42e01f first, then other H.264) over VP8 before setRemoteDescription."""
        try:
            caps = RTCRtpReceiver.getCapabilities("video")
        except Exception:
            return
        if not caps or not caps.codecs:
            return
        h264_42e01f = [
            c
            for c in caps.codecs
            if c.mimeType.lower() == "video/h264"
            and str(c.parameters.get("profile-level-id", "")).lower() == "42e01f"
        ]
        h264_other = [
            c
            for c in caps.codecs
            if c.mimeType.lower() == "video/h264" and c not in h264_42e01f
        ]
        vp8 = [c for c in caps.codecs if c.mimeType.lower() == "video/vp8"]
        rtx = [c for c in caps.codecs if c.mimeType.lower() == "video/rtx"]
        preferred = h264_42e01f + h264_other + vp8 + rtx
        if preferred:
            transceiver.setCodecPreferences(preferred)

    async def handle_offer(
        self,
        sdp: str,
        sdp_type: str = "offer",
        client_ip: str | None = None,
    ) -> dict[str, str]:
        """Accept an SDP offer from the phone and return an optimized SDP answer."""
        await self.close_peer(reset_stats=True)

        # LAN-only host candidates: no external STUN/TURN servers needed
        pc = RTCPeerConnection(configuration=RTCConfiguration(iceServers=[]))
        self._pc = pc

        # Pre-create recvonly video transceiver and set codec preferences BEFORE
        # setRemoteDescription (calling setCodecPreferences afterward is a silent no-op in aiortc).
        tr = pc.addTransceiver("video", direction="recvonly")
        self._apply_video_codec_preferences(tr)

        @pc.on("connectionstatechange")
        async def on_connectionstatechange() -> None:
            if self._pc is not pc:
                return
            state = pc.connectionState
            self.stats.ice_state = state
            self.stats.connected = state == "connected"
            logger.info("WebRTC connection state: %s", state)
            self._emit_stats()
            if state == "failed":
                await self.close_peer(reset_stats=True)

        @pc.on("track")
        def on_track(track: Any) -> None:
            if self._pc is not pc:
                return
            logger.info("Received media track: kind=%s", track.kind)
            if track.kind == "video":
                if self._consume_task and not self._consume_task.done():
                    self._consume_task.cancel()
                self._consume_task = asyncio.create_task(self._consume_video(track, pc))

        offer = RTCSessionDescription(sdp=sdp, type=sdp_type)
        await pc.setRemoteDescription(offer)
        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)

        raw_sdp = pc.localDescription.sdp
        optimized_sdp = _optimize_answer_sdp(raw_sdp, client_ip=client_ip, lan_ip=self._lan_ip)
        negotiated = _detect_negotiated_video_codec(optimized_sdp)
        if negotiated:
            self.stats.codec = negotiated
            self._emit_stats()

        return {
            "sdp": optimized_sdp,
            "type": pc.localDescription.type,
        }

    async def handle_ice_candidate(
        self,
        candidate_payload: dict[str, Any] | None,
        client_ip: str | None = None,
    ) -> None:
        """Add a trickle ICE candidate (or end-of-candidates) from the phone."""
        pc = self._pc
        if not pc:
            return

        if candidate_payload is None or not candidate_payload.get("candidate"):
            try:
                await pc.addIceCandidate(None)
            except Exception as exc:
                logger.debug("Ignoring end-of-candidates: %s", exc)
            return

        cand_str = str(candidate_payload.get("candidate"))
        try:
            # Browser candidate strings start with "candidate:"
            raw = cand_str.split(":", 1)[1] if cand_str.startswith("candidate:") else cand_str
            ice_cand: RTCIceCandidate = candidate_from_sdp(raw)
            ice_cand.sdpMid = candidate_payload.get("sdpMid")
            ice_cand.sdpMLineIndex = candidate_payload.get("sdpMLineIndex")
            if ice_cand.sdpMid is None and ice_cand.sdpMLineIndex is None:
                ice_cand.sdpMLineIndex = 0
        except Exception as exc:
            logger.debug("Ignoring malformed ICE candidate (%s): %s", cand_str, exc)
            return

        if ice_cand.ip.lower().endswith(".local"):
            resolved_ip = _is_valid_non_loopback_ip(client_ip)
            if resolved_ip:
                companion = RTCIceCandidate(
                    component=ice_cand.component,
                    foundation=f"{ice_cand.foundation}c",
                    ip=resolved_ip,
                    port=ice_cand.port,
                    priority=ice_cand.priority,
                    protocol=ice_cand.protocol,
                    type=ice_cand.type,
                    relatedAddress=ice_cand.relatedAddress,
                    relatedPort=ice_cand.relatedPort,
                    sdpMid=ice_cand.sdpMid,
                    sdpMLineIndex=ice_cand.sdpMLineIndex,
                    tcpType=ice_cand.tcpType,
                )
                try:
                    await pc.addIceCandidate(companion)
                except Exception as exc:
                    logger.debug("Ignoring companion ICE candidate (%s): %s", resolved_ip, exc)

            # Still attempt mDNS resolution concurrently with a short timeout without blocking WS.
            async def _resolve_mdns() -> None:
                if self._pc is not pc:
                    return
                try:
                    await asyncio.wait_for(
                        pc.addIceCandidate(ice_cand),
                        timeout=self._mdns_timeout,
                    )
                except (asyncio.TimeoutError, asyncio.CancelledError):
                    pass
                except Exception as exc:
                    logger.debug("Ignoring mDNS ICE candidate (%s): %s", cand_str, exc)

            task = asyncio.create_task(_resolve_mdns())
            self._bg_tasks.add(task)
            task.add_done_callback(self._bg_tasks.discard)
            return

        try:
            await pc.addIceCandidate(ice_cand)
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
                self._send_to_vcam(self._privacy_frame)
        self._emit_stats()

    def update_phone_stats(
        self,
        bitrate_kbps: float = 0.0,
        rtt_ms: float = 0.0,
        codec: str | None = None,
    ) -> None:
        """Store client-reported outbound bitrate, RTT, and optional active codec."""
        self.stats.bitrate_kbps = round(float(bitrate_kbps), 1)
        self.stats.rtt_ms = round(float(rtt_ms), 1)
        if codec is not None:
            cleaned = str(codec).strip()
            if cleaned:
                self.stats.codec = cleaned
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
        transport_mode: str | None = None,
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
        if transport_mode in ("auto", "webrtc", "ws"):
            self.stats.transport_mode = transport_mode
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
                self._send_to_vcam(self._privacy_frame)
        self._emit_stats()

    async def _consume_video(self, track: Any, pc: RTCPeerConnection | None = None) -> None:
        """Read the newest frame from the WebRTC track and submit it to LatestFrameWorker."""
        self._rtc_window_start = time.monotonic()
        self._rtc_window_frames = 0

        try:
            while True:
                av_frame = await track.recv()
                ended = False
                queue = getattr(track, "_queue", None)
                if isinstance(queue, asyncio.Queue):
                    while True:
                        try:
                            newer = queue.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                        if newer is None:
                            if hasattr(track, "stop"):
                                track.stop()
                            ended = True
                            break
                        self.stats.frames_received += 1
                        self.stats.frames_dropped += 1
                        av_frame = newer

                self.stats.frames_received += 1
                self._worker.submit(_FrameJob(kind="av_frame", payload=av_frame))
                if ended:
                    break
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.info("Video track ended: %s", exc)
        finally:
            if (pc is None or self._pc is pc) and self.stats.ice_state not in (
                "ws-fallback",
                "usb-ios",
            ):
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
        self.stats.codec = ""
        self._emit_stats()

    async def close_peer(self, reset_stats: bool = True) -> None:
        """Close any active peer connection, optionally preserving active WS-fallback stats."""
        for task in list(self._bg_tasks):
            if not task.done():
                task.cancel()
        if self._bg_tasks:
            await asyncio.gather(*list(self._bg_tasks), return_exceptions=True)
            self._bg_tasks.clear()

        pc = self._pc
        self._pc = None

        if self._consume_task and not self._consume_task.done():
            self._consume_task.cancel()
            try:
                await self._consume_task
            except asyncio.CancelledError:
                pass
        self._consume_task = None

        if pc is not None:
            try:
                await pc.close()
            except Exception:
                pass

        if reset_stats:
            self.stats.connected = False
            self.stats.ice_state = "disconnected"
            self.stats.fps = 0.0
            self.stats.codec = ""
            self._emit_stats()
