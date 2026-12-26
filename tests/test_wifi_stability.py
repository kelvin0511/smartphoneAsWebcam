"""Tests for Wi-Fi streaming stability, H.264 preference, off-loop worker, TLS, and Direct Wi-Fi."""

from __future__ import annotations

import asyncio
import io
import json
import subprocess
import sys
import threading
import time
from typing import Any

import av
import numpy as np
import pytest
from aiortc import MediaStreamTrack, RTCPeerConnection, RTCRtpReceiver
from cryptography import x509
from cryptography.x509.oid import ExtendedKeyUsageOID
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from phonecam import cert_manager, driver_installer, network
from phonecam.config import PhoneCamConfig
from phonecam.frame_processor import FramePipeline, FrameTransform, process_rgb_frame
from phonecam.server import create_app
from phonecam.virtual_cam import VirtualCameraOutput
from phonecam.webrtc_receiver import (
    LatestFrameWorker,
    WebRTCReceiver,
    _FrameJob,
    _detect_negotiated_video_codec,
    _optimize_answer_sdp,
)


def _make_jpeg(width: int = 128, height: int = 72, value: int = 100) -> bytes:
    arr = np.full((height, width, 3), value, dtype=np.uint8)
    buf = io.BytesIO()
    with av.open(buf, "w", format="mjpeg") as container:
        stream = container.add_stream("mjpeg")
        stream.width = width
        stream.height = height
        stream.pix_fmt = "yuvj420p"
        frame = av.VideoFrame.from_ndarray(arr, format="rgb24")
        for pkt in stream.encode(frame):
            container.mux(pkt)
        for pkt in stream.encode(None):
            container.mux(pkt)
    return buf.getvalue()


def _make_app(lan_ip: str = "192.168.1.10"):
    cfg = PhoneCamConfig(mock_cam=True, ios_usb=False)
    auth = network.SessionAuth(token="wifi-token-123", pin="112233")
    return create_app(cfg, lan_ip=lan_ip, auth=auth)


SAFARI_STYLE_OFFER = (
    "v=0\r\n"
    "o=- 123456789 2 IN IP4 127.0.0.1\r\n"
    "s=-\r\n"
    "t=0 0\r\n"
    "a=group:BUNDLE video\r\n"
    "a=msid-semantic: WMS stream1\r\n"
    "m=video 9 UDP/TLS/RTP/SAVPF 96 97 102 103 104 105\r\n"
    "c=IN IP4 0.0.0.0\r\n"
    "a=rtcp:9 IN IP4 0.0.0.0\r\n"
    "a=ice-ufrag:abcd\r\n"
    "a=ice-pwd:abcdefghijklmnopqrstuvwx\r\n"
    "a=ice-options:trickle\r\n"
    "a=fingerprint:sha-256 00:11:22:33:44:55:66:77:88:99:AA:BB:CC:DD:EE:FF:"
    "00:11:22:33:44:55:66:77:88:99:AA:BB:CC:DD:EE:FF\r\n"
    "a=setup:actpass\r\n"
    "a=mid:video\r\n"
    "a=sendonly\r\n"
    "a=rtcp-mux\r\n"
    "a=rtpmap:96 VP8/90000\r\n"
    "a=rtpmap:97 rtx/90000\r\n"
    "a=fmtp:97 apt=96\r\n"
    "a=rtpmap:102 H264/90000\r\n"
    "a=fmtp:102 level-asymmetry-allowed=1;packetization-mode=1;profile-level-id=42001f\r\n"
    "a=rtpmap:103 rtx/90000\r\n"
    "a=fmtp:103 apt=102\r\n"
    "a=rtpmap:104 H264/90000\r\n"
    "a=fmtp:104 level-asymmetry-allowed=1;packetization-mode=1;profile-level-id=42e01f\r\n"
    "a=rtpmap:105 rtx/90000\r\n"
    "a=fmtp:105 apt=104\r\n"
)


class _DummyVideoTrack(MediaStreamTrack):
    kind = "video"

    async def recv(self):
        await asyncio.sleep(10)


# ---------------------------------------------------------------------------
# 1. H.264 codec preference before setRemoteDescription (VP8-first, Safari, VP8-only)
# ---------------------------------------------------------------------------


def test_webrtc_prefers_h264_42e01f_and_falls_back_to_vp8():
    async def scenario():
        vcam = VirtualCameraOutput(mock=True, width=128, height=72)
        receiver = WebRTCReceiver(vcam, lan_ip="192.168.1.10")
        try:
            # Case A: Chrome-like VP8-first offer -> must negotiate H264 (42e01f first)
            offerer = RTCPeerConnection()
            tr_out = offerer.addTransceiver(_DummyVideoTrack(), direction="sendonly")
            caps = RTCRtpReceiver.getCapabilities("video").codecs
            vp8 = [c for c in caps if c.mimeType.lower() == "video/vp8"]
            h264 = [c for c in caps if c.mimeType.lower() == "video/h264"]
            rtx = [c for c in caps if c.mimeType.lower() == "video/rtx"]
            tr_out.setCodecPreferences(vp8 + h264 + rtx)
            offer = await offerer.createOffer()
            await offerer.setLocalDescription(offer)

            ans = await receiver.handle_offer(offer.sdp, offer.type, client_ip="192.168.1.50")
            assert _detect_negotiated_video_codec(ans["sdp"]) == "H264"
            assert receiver.stats.codec == "H264"
            # Verify 42e01f payload type comes first in m=video line
            m_video = next(l for l in ans["sdp"].splitlines() if l.startswith("m=video "))
            first_pt = m_video.split()[3]
            assert any(
                l.startswith(f"a=fmtp:{first_pt} ") and "42e01f" in l.lower()
                for l in ans["sdp"].splitlines()
            )
            await offerer.close()

            # Case B: Safari-style offer with a=mid:video & VP8 listed before H264 42e01f
            ans_safari = await receiver.handle_offer(SAFARI_STYLE_OFFER, "offer", client_ip="192.168.1.55")
            assert _detect_negotiated_video_codec(ans_safari["sdp"]) == "H264"
            assert receiver.stats.codec == "H264"
            assert "a=mid:video" in ans_safari["sdp"]
            m_safari = next(l for l in ans_safari["sdp"].splitlines() if l.startswith("m=video "))
            assert m_safari.split()[3] == "104"  # 42e01f

            # Case C: VP8-only offer -> cleanly falls back to VP8
            vp8_offerer = RTCPeerConnection()
            tr_vp8 = vp8_offerer.addTransceiver(_DummyVideoTrack(), direction="sendonly")
            tr_vp8.setCodecPreferences(vp8)
            vp8_offer = await vp8_offerer.createOffer()
            await vp8_offerer.setLocalDescription(vp8_offer)

            ans_vp8 = await receiver.handle_offer(vp8_offer.sdp, vp8_offer.type)
            assert _detect_negotiated_video_codec(ans_vp8["sdp"]) == "VP8"
            assert receiver.stats.codec == "VP8"
            await vp8_offerer.close()
        finally:
            await receiver.close_peer()
            receiver.shutdown()

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# 2. SDP candidate filtering (169.254.*) and subnet/LAN prioritization
# ---------------------------------------------------------------------------


def test_optimize_answer_sdp_filters_link_local_and_prioritizes_subnet():
    raw_sdp = (
        "v=0\r\n"
        "m=video 50000 UDP/TLS/RTP/SAVPF 102\r\n"
        "c=IN IP4 169.254.12.34\r\n"
        "a=candidate:1 1 udp 2130706431 172.28.0.1 50000 typ host\r\n"
        "a=candidate:2 1 udp 2130706430 169.254.12.34 50000 typ host\r\n"
        "a=candidate:3 1 udp 2130706428 192.168.1.10 50000 typ host\r\n"
        "a=candidate:4 1 udp 2130706429 192.168.137.1 50000 typ host\r\n"
        "a=end-of-candidates\r\n"
    )
    opt = _optimize_answer_sdp(raw_sdp, client_ip="::ffff:192.168.137.42", lan_ip="192.168.1.10")
    cand_lines = [l for l in opt.splitlines() if l.startswith("a=candidate:")]

    # 169.254.* must be stripped
    assert not any("169.254." in l for l in cand_lines)
    assert "c=IN IP4 192.168.137.1" in opt
    assert len(cand_lines) == 3

    # Matching client_ip subnet (192.168.137.1) must be FIRST with strictly highest priority
    first_parts = cand_lines[0].split()
    second_parts = cand_lines[1].split()
    third_parts = cand_lines[2].split()
    assert first_parts[4] == "192.168.137.1"
    assert second_parts[4] == "192.168.1.10"  # lan_ip ranked second
    assert third_parts[4] == "172.28.0.1"
    assert int(first_parts[3]) > int(second_parts[3]) > int(third_parts[3])

    # Defensive guard: if only 169.254.* exists, keep it rather than returning 0 candidates
    only_apipa = (
        "v=0\r\n"
        "m=video 50000 UDP/TLS/RTP/SAVPF 102\r\n"
        "a=candidate:2 1 udp 2130706430 169.254.12.34 50000 typ host\r\n"
    )
    kept = _optimize_answer_sdp(only_apipa, client_ip="192.168.1.50")
    assert "169.254.12.34" in kept


# ---------------------------------------------------------------------------
# 3. Non-blocking .local mDNS + companion candidate + end-of-candidates
# ---------------------------------------------------------------------------


def test_ice_mdns_companion_candidate_and_end_of_candidates():
    async def scenario():
        vcam = VirtualCameraOutput(mock=True)
        receiver = WebRTCReceiver(vcam)
        receiver._mdns_timeout = 0.08
        added: list[Any] = []

        class FakePC:
            async def addIceCandidate(self, cand):
                if cand is not None and getattr(cand, "ip", "").endswith(".local"):
                    added.append(("mdns_start", cand.ip))
                    await asyncio.sleep(1.0)
                added.append(cand)

            async def close(self):
                pass

        receiver._pc = FakePC()  # type: ignore[assignment]
        try:
            payload = {
                "candidate": "candidate:1 1 udp 2122260223 12345678-abcd.local 54321 typ host",
                "sdpMid": "0",
                "sdpMLineIndex": 0,
            }
            t0 = time.perf_counter()
            await receiver.handle_ice_candidate(payload, client_ip="192.168.1.88")
            elapsed = time.perf_counter() - t0
            assert elapsed < 0.05  # Must never wait for mDNS!

            # Companion candidate added immediately with client_ip + same port
            companions = [c for c in added if not isinstance(c, tuple) and c is not None]
            assert len(companions) == 1
            assert companions[0].ip == "192.168.1.88"
            assert companions[0].port == 54321
            assert companions[0].sdpMid == "0"

            # Loopback client_ip must NOT produce a companion candidate
            added.clear()
            await receiver.handle_ice_candidate(payload, client_ip="127.0.0.1")
            assert [c for c in added if not isinstance(c, tuple) and c is not None] == []

            # End-of-candidates: both None and empty candidate string pass None
            added.clear()
            await receiver.handle_ice_candidate(None)
            await receiver.handle_ice_candidate({"candidate": ""})
            assert added == [None, None]
        finally:
            await receiver.close_peer()
            receiver.shutdown()

    asyncio.run(scenario())


# ---------------------------------------------------------------------------
# 4. LatestFrameWorker non-blocking loop, drop accounting, callbacks, and track draining
# ---------------------------------------------------------------------------


def test_latest_frame_worker_non_blocking_and_latest_frame_semantics():
    async def scenario():
        class SlowVirtualCam(VirtualCameraOutput):
            def send_frame(self, rgb_frame):
                time.sleep(0.015)
                super().send_frame(rgb_frame)

        vcam = SlowVirtualCam(mock=True, width=128, height=72)
        receiver = WebRTCReceiver(vcam)
        jpeg = _make_jpeg(128, 72)

        completions: list[tuple[int, float, bool]] = []
        tick_latencies_ms: list[float] = []

        async def measure_loop_ticks(stop_event: asyncio.Event):
            while not stop_event.is_set():
                t0 = time.perf_counter()
                await asyncio.sleep(0.002)
                jitter_ms = (time.perf_counter() - t0 - 0.002) * 1000.0
                tick_latencies_ms.append(max(0.0, jitter_ms))

        stop = asyncio.Event()
        monitor = asyncio.create_task(measure_loop_ticks(stop))
        try:
            for idx in range(60):
                receiver.submit_ws_jpeg(
                    jpeg,
                    on_complete=lambda proc_ms=0.0, dropped=False, _i=idx: completions.append(
                        (_i, proc_ms, dropped)
                    ),
                )
                await asyncio.sleep(0.001)

            await asyncio.to_thread(receiver.wait_idle, 2.0)
            stop.set()
            await monitor

            # Every single submitted frame MUST trigger on_complete so ACK windows never hang
            assert len(completions) == 60
            dropped_count = sum(1 for _, _, d in completions if d)
            processed_count = sum(1 for _, _, d in completions if not d)
            assert dropped_count > 0
            assert processed_count >= 1
            assert receiver.stats.frames_dropped == dropped_count
            assert receiver.stats.frames_received == 60
            assert receiver.stats.proc_ms >= 10.0

            # Event loop was never blocked by the 15ms virtual_cam.send_frame()!
            median_jitter = sorted(tick_latencies_ms)[len(tick_latencies_ms) // 2]
            assert median_jitter < 5.0
        finally:
            stop.set()
            receiver.shutdown()
            assert not receiver._worker.is_alive()

    asyncio.run(scenario())


def test_consume_video_drains_track_queue_and_handles_sentinel():
    async def scenario():
        vcam = VirtualCameraOutput(mock=True, width=128, height=72)
        receiver = WebRTCReceiver(vcam)

        class FakeRemoteTrack:
            kind = "video"

            def __init__(self):
                self._queue: asyncio.Queue[Any] = asyncio.Queue()
                self.stopped = False

            def stop(self):
                self.stopped = True

            async def recv(self):
                item = await self._queue.get()
                if item is None:
                    self.stop()
                    raise RuntimeError("ended")
                return item

        track = FakeRemoteTrack()
        frames = [
            av.VideoFrame.from_ndarray(np.full((72, 128, 3), v, dtype=np.uint8), format="rgb24")
            for v in (10, 20, 30, 40)
        ]
        for f in frames:
            track._queue.put_nowait(f)
        track._queue.put_nowait(None)

        try:
            await receiver._consume_video(track)
            await asyncio.to_thread(receiver.wait_idle, 1.0)
            assert track.stopped is True
            # 3 stale frames drained before submitting the 4th (newest) frame
            assert receiver.stats.frames_received == 4
            assert receiver.stats.frames_dropped >= 3
            assert vcam.frames_sent == 1
        finally:
            receiver.shutdown()

    asyncio.run(scenario())


def test_latest_frame_worker_unit_drop_and_shutdown():
    seen: list[int] = []
    callbacks: list[tuple[int, float, bool]] = []
    gate = threading.Event()

    def process(job: _FrameJob) -> float:
        seen.append(job.payload)
        if job.payload == 1:
            gate.wait(timeout=1.0)
        return 3.5

    dropped_jobs: list[int] = []
    worker = LatestFrameWorker(process, on_drop=lambda j: dropped_jobs.append(j.payload))
    try:
        worker.submit(_FrameJob(kind="jpeg", payload=1, on_complete=lambda proc_ms=0.0, dropped=False: callbacks.append((1, proc_ms, dropped))))
        # Wait briefly so job 1 is picked up by worker thread and blocked on gate
        time.sleep(0.03)
        worker.submit(_FrameJob(kind="jpeg", payload=2, on_complete=lambda proc_ms=0.0, dropped=False: callbacks.append((2, proc_ms, dropped))))
        worker.submit(_FrameJob(kind="jpeg", payload=3, on_complete=lambda proc_ms=0.0, dropped=False: callbacks.append((3, proc_ms, dropped))))
        gate.set()
        assert worker.wait_idle(timeout=1.0) is True

        assert dropped_jobs == [2]
        assert seen == [1, 3]
        cb_map = {idx: (ms, dr) for idx, ms, dr in callbacks}
        assert cb_map[1] == (3.5, False)
        assert cb_map[2] == (0.0, True)
        assert cb_map[3] == (3.5, False)
    finally:
        worker.shutdown()
        assert not worker.is_alive()


# ---------------------------------------------------------------------------
# 5, 6, 7, 8. Server WS signaling: ws_config/frame_ack, ping ts, supersede 4000, set_transport
# ---------------------------------------------------------------------------


def test_ws_config_frame_ack_closes_stale_pc_without_dropping_connected():
    jpeg = _make_jpeg(128, 72)
    app = _make_app()
    with TestClient(app) as client:
        state = app.state.phonecam
        with client.websocket_connect("/ws/signal?token=wifi-token-123") as ws:
            # First negotiate an offer so _pc exists
            ws.send_json({"type": "offer", "sdp": SAFARI_STYLE_OFFER, "sdpType": "offer"})
            ans = ws.receive_json()
            assert ans["type"] == "answer"
            assert state.receiver.has_active_peer is True

            # Simulate connected WebRTC state before switching to Adaptive WS
            state.receiver.stats.connected = True
            state.receiver.stats.ice_state = "connected"

            # Enable ws_config ack flow
            ws.send_json({"type": "ws_config", "ack": True})
            cfg_ack = ws.receive_json()
            assert cfg_ack == {
                "type": "ws_config_ack",
                "vcamWidth": state.virtual_cam.width,
                "vcamHeight": state.virtual_cam.height,
                "vcamFps": state.virtual_cam.fps,
            }
            assert state.receiver.has_active_peer is False
            assert state.receiver.stats.connected is True

            # Send 2 JPEG frames -> must receive monotonic seq frame_acks
            ws.send_bytes(jpeg)
            ack1 = ws.receive_json()
            assert ack1["type"] == "frame_ack"
            assert ack1["seq"] == 1
            assert isinstance(ack1["procMs"], (int, float))
            assert isinstance(ack1["dropped"], bool)

            ws.send_bytes(jpeg)
            ack2 = ws.receive_json()
            assert ack2["type"] == "frame_ack"
            assert ack2["seq"] == 2

            # Verify stats updated
            info = client.get("/api/info").json()
            assert info["stats"]["codec"] == "MJPEG"
            assert info["stats"]["ice_state"] == "ws-fallback"
            assert info["stats"]["frames_received"] >= 2


def test_ws_ping_with_and_without_ts_and_nonblocking_mdns():
    app = _make_app()
    with TestClient(app) as client:
        with client.websocket_connect("/ws/signal?token=wifi-token-123") as ws:
            # Legacy ping without ts -> exact {"type": "pong"}
            ws.send_json({"type": "ping"})
            assert ws.receive_json() == {"type": "pong"}

            # New ping with ts -> echoes ts
            ws.send_json({"type": "ping", "ts": 1735228800123})
            assert ws.receive_json() == {"type": "pong", "ts": 1735228800123}

            # Sending .local ICE candidate must not block subsequent ping/pong
            ws.send_json({"type": "offer", "sdp": SAFARI_STYLE_OFFER, "sdpType": "offer"})
            assert ws.receive_json()["type"] == "answer"
            t0 = time.perf_counter()
            ws.send_json(
                {
                    "type": "ice",
                    "candidate": {
                        "candidate": "candidate:1 1 udp 2122260223 nonexistent-mdns.local 51111 typ host",
                        "sdpMid": "video",
                        "sdpMLineIndex": 0,
                    },
                }
            )
            ws.send_json({"type": "ping", "ts": 42})
            assert ws.receive_json() == {"type": "pong", "ts": 42}
            assert (time.perf_counter() - t0) < 0.35


def test_superseded_ws_closed_with_code_4000():
    app = _make_app()
    with TestClient(app) as client:
        with client.websocket_connect("/ws/signal?token=wifi-token-123") as ws1:
            ws1.send_json({"type": "ping"})
            assert ws1.receive_json() == {"type": "pong"}

            with client.websocket_connect("/ws/signal?token=wifi-token-123") as ws2:
                # ws1 must be closed with code 4000
                with pytest.raises(WebSocketDisconnect) as exc_info:
                    ws1.receive_json()
                assert exc_info.value.code == 4000

                # ws2 owns the session and stays alive
                ws2.send_json({"type": "ping", "ts": 99})
                assert ws2.receive_json() == {"type": "pong", "ts": 99}
                assert client.get("/api/info").json()["phone_connected"] is True


def test_set_transport_control_and_state_codec_sync():
    app = _make_app()
    with TestClient(app) as client:
        # Invalid transport mode rejected
        bad = client.post("/api/control", json={"action": "set_transport", "mode": "bluetooth"})
        assert bad.status_code == 400
        assert bad.json()["error"] == "invalid_transport_mode"

        with client.websocket_connect("/ws/signal?token=wifi-token-123") as ws:
            # Valid set_transport updates stats and forwards to phone
            res = client.post("/api/control", json={"action": "set_transport", "mode": "ws"})
            assert res.status_code == 200
            body = res.json()
            assert body["ok"] is True
            assert body["delivered"] is True
            assert body["stats"]["transport_mode"] == "ws"
            assert ws.receive_json() == {
                "type": "control",
                "action": "set_transport",
                "mode": "ws",
            }

            # Phone syncs transportMode in state and codec in stats
            ws.send_json({"type": "state", "transportMode": "webrtc"})
            ws.send_json({"type": "stats", "bitrateKbps": 3450.5, "rttMs": 9.2, "codec": "H264"})
            ws.send_json({"type": "ping"})
            assert ws.receive_json() == {"type": "pong"}

            info = client.get("/api/info").json()
            assert info["stats"]["transport_mode"] == "webrtc"
            assert info["stats"]["codec"] == "H264"
            assert info["stats"]["bitrate_kbps"] == 3450.5
            assert info["stats"]["rtt_ms"] == 9.2


# ---------------------------------------------------------------------------
# 9. FramePipeline zero-alloc rot0 canvas reuse
# ---------------------------------------------------------------------------


def test_frame_pipeline_reuses_full_canvas_on_rot0_mirror():
    rng = np.random.default_rng(7)
    rgb = rng.integers(0, 255, (72, 128, 3), dtype=np.uint8)
    frame = av.VideoFrame.from_ndarray(rgb, format="rgb24")
    pipe = FramePipeline(128, 72)
    tf_mirror = FrameTransform(rotation=0, mirror=True)

    out1 = pipe.process(frame, tf_mirror)
    assert out1.flags["C_CONTIGUOUS"]
    assert pipe._full_canvas is not None
    assert out1 is pipe._full_canvas
    want = process_rgb_frame(rgb, 128, 72, tf_mirror)
    assert np.array_equal(out1, want)

    # Second call must reuse the exact same preallocated full canvas object
    out2 = pipe.process(frame, tf_mirror)
    assert out2 is out1

    # Non-mirrored rot=0 is already C-contiguous and matches process_rgb_frame
    tf_plain = FrameTransform(rotation=0, mirror=False)
    out_plain = pipe.process(frame, tf_plain)
    assert out_plain.flags["C_CONTIGUOUS"]
    assert np.array_equal(out_plain, process_rgb_frame(rgb, 128, 72, tf_plain))


# ---------------------------------------------------------------------------
# 10. TLS cert_manager: EKU, KeyUsage, 192.168.137.1, <hostname>.local, SAN preservation
# ---------------------------------------------------------------------------


def test_cert_manager_eku_key_usage_hotspot_mdns_and_san_preservation(tmp_path, monkeypatch):
    monkeypatch.setattr(cert_manager.socket, "gethostname", lambda: "My-Workstation")

    cert1_path, _ = cert_manager.ensure_certificates(tmp_path, "192.168.1.42")
    bytes1 = cert1_path.read_bytes()
    cert1 = x509.load_pem_x509_certificate(bytes1)

    eku = cert1.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert ExtendedKeyUsageOID.SERVER_AUTH in eku

    ku = cert1.extensions.get_extension_for_class(x509.KeyUsage).value
    assert ku.digital_signature is True
    assert ku.key_encipherment is True

    san1 = cert1.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    dns1 = set(san1.get_values_for_type(x509.DNSName))
    ips1 = {str(ip) for ip in san1.get_values_for_type(x509.IPAddress)}
    assert "localhost" in dns1
    assert "my-workstation.local" in dns1
    assert {"127.0.0.1", "192.168.137.1", "192.168.1.42"}.issubset(ips1)

    # Switch to a new IP -> regenerates and PRESERVES the previous IP!
    cert2_path, _ = cert_manager.ensure_certificates(tmp_path, "192.168.1.99")
    bytes2 = cert2_path.read_bytes()
    assert bytes2 != bytes1
    cert2 = x509.load_pem_x509_certificate(bytes2)
    san2 = cert2.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    ips2 = {str(ip) for ip in san2.get_values_for_type(x509.IPAddress)}
    assert {"127.0.0.1", "192.168.137.1", "192.168.1.42", "192.168.1.99"}.issubset(ips2)

    # Switching back to 192.168.1.42 reuses cert2 without churning!
    cert3_path, _ = cert_manager.ensure_certificates(tmp_path, "192.168.1.42")
    assert cert3_path.read_bytes() == bytes2


# ---------------------------------------------------------------------------
# 11. Network hotspot helpers, Wi-Fi QR escaping, and /api/info + /api/usb/status hotspot payload
# ---------------------------------------------------------------------------


def test_network_hotspot_heuristics_wifi_qr_and_windows_query(monkeypatch):
    assert network._is_likely_hotspot_ip("192.168.137.1") is True
    assert network._is_likely_hotspot_ip("192.168.1.10") is False
    assert network._is_likely_usb_ip("192.168.137.1") is False

    # Wi-Fi QR escaping
    qr_wpa = network.build_wifi_qr_payload(r'My;Net:Name,"1"\x', r'p@ss;w:o,r"d\!')
    assert qr_wpa == r'WIFI:T:WPA;S:My\;Net\:Name\,\"1\"\\x;P:p@ss\;w\:o\,r\"d\\!;;'
    assert network.build_wifi_qr_payload("OpenNet", None) == "WIFI:T:nopass;S:OpenNet;;"

    # Non-Windows returns supported=False cleanly
    network._reset_hotspot_cache()
    monkeypatch.setattr(network.sys, "platform", "linux")
    assert network.get_windows_hotspot_info() == {
        "supported": False,
        "active": False,
        "ssid": None,
        "passphrase": None,
    }

    # Mocked Windows WinRT PowerShell response + cache reuse
    network._reset_hotspot_cache()
    monkeypatch.setattr(network.sys, "platform", "win32")
    calls = {"n": 0}

    def fake_run(cmd, **_kwargs):
        calls["n"] += 1
        out = json.dumps(
            {
                "supported": True,
                "active": True,
                "ssid": "PC-Direct-5G",
                "passphrase": "secret;pass",
            }
        )
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

    monkeypatch.setattr(network.subprocess, "run", fake_run)
    info1 = network.get_windows_hotspot_info(force=True)
    assert info1 == {
        "supported": True,
        "active": True,
        "ssid": "PC-Direct-5G",
        "passphrase": "secret;pass",
    }
    assert calls["n"] == 1

    # Cached call does not re-run subprocess
    info2 = network.get_windows_hotspot_info(force=False)
    assert info2 == info1
    assert calls["n"] == 1
    network._reset_hotspot_cache()


def test_api_info_and_usb_status_expose_hotspot_object(monkeypatch):
    from phonecam import server

    monkeypatch.setattr(
        server,
        "get_local_ipv4_addresses",
        lambda primary_ip=None: [
            {
                "ip": "192.168.1.10",
                "is_primary": True,
                "is_likely_usb": False,
                "is_likely_hotspot": False,
                "label": "192.168.1.10",
            },
            {
                "ip": "192.168.137.1",
                "is_primary": False,
                "is_likely_usb": False,
                "is_likely_hotspot": True,
                "label": "192.168.137.1 (Direct Wi-Fi / Hotspot)",
            },
        ],
    )
    monkeypatch.setattr(
        server,
        "get_windows_hotspot_info",
        lambda force=False: {
            "supported": True,
            "active": True,
            "ssid": "PhoneCam-Hotspot",
            "passphrase": "pass1234",
        },
    )

    app = _make_app()
    with TestClient(app) as client:
        info = client.get("/api/info").json()
        usb_status = client.get("/api/usb/status").json()

        for hs in (info["hotspot"], usb_status["hotspot"]):
            assert set(hs.keys()) == {
                "supported",
                "active",
                "ip",
                "phone_url",
                "qr_svg",
                "ssid",
                "passphrase",
                "wifi_qr_svg",
            }
            assert hs["supported"] is True
            assert hs["active"] is True
            assert hs["ip"] == "192.168.137.1"
            assert hs["phone_url"].startswith("https://192.168.137.1:")
            assert "<svg" in hs["qr_svg"]
            assert hs["ssid"] == "PhoneCam-Hotspot"
            assert hs["passphrase"] == "pass1234"
            assert "<svg" in hs["wifi_qr_svg"]


# ---------------------------------------------------------------------------
# 12. Driver installer Windows Firewall rule commands
# ---------------------------------------------------------------------------


def test_driver_installer_firewall_commands(monkeypatch):
    monkeypatch.setattr(driver_installer.sys, "executable", r"C:\PhoneCam\PhoneCam.exe")
    monkeypatch.setattr(driver_installer.sys, "frozen", True, raising=False)
    cmds = driver_installer._firewall_commands(port=8443)
    joined = "\n".join(cmds)
    assert "netsh advfirewall firewall delete rule" in joined
    assert (
        "protocol=TCP localport=8443 remoteip=localsubnet,192.168.137.0/24 profile=private,public"
        in joined
    )
    assert (
        r'protocol=TCP program="C:\PhoneCam\PhoneCam.exe" remoteip=localsubnet,192.168.137.0/24 profile=private,public'
        in joined
    )
    assert (
        r'protocol=UDP program="C:\PhoneCam\PhoneCam.exe" remoteip=localsubnet,192.168.137.0/24 profile=private,public'
        in joined
    )
    add_cmds = [c for c in cmds if " add rule " in c]
    assert len(add_cmds) == 3
    assert all("remoteip=localsubnet,192.168.137.0/24" in c for c in add_cmds)
    assert all(c.endswith(">nul 2>&1") for c in cmds)


def test_build_firewall_commands_batch_escaping_and_rejection():
    # Non-frozen Python interpreter with % in path -> % escaped as %% and LAN/Hotspot remoteip set
    cmds = driver_installer._build_firewall_commands(
        port=8443,
        executable=r"C:\Users\100%Dev\%TEMP%\python.exe",
        is_frozen=False,
    )
    add_cmds = [c for c in cmds if " add rule " in c]
    assert len(add_cmds) == 2
    assert all("remoteip=localsubnet,192.168.137.0/24" in c for c in add_cmds)
    assert (
        r'protocol=UDP program="C:\Users\100%%Dev\%%TEMP%%\python.exe" remoteip=localsubnet,192.168.137.0/24 profile=private,public'
        in add_cmds[1]
    )

    # Quotes, CR, LF, NUL, and non-ASCII executable paths must skip program= rules safely
    unsafe_paths = [
        r'C:\Bad"Path\PhoneCam.exe',
        "C:\\Bad\rPath\\PhoneCam.exe",
        "C:\\Bad\nPath\\PhoneCam.exe",
        "C:\\Bad\r\n& calc.exe",
        "C:\\Bad\x00Path\\PhoneCam.exe",
        r"C:\Users\使用者\PhoneCam.exe",
    ]
    for bad_exe in unsafe_paths:
        for frozen in (False, True):
            safe_cmds = driver_installer._build_firewall_commands(
                port=8443,
                executable=bad_exe,
                is_frozen=frozen,
            )
            assert len(safe_cmds) == 2
            assert not any("program=" in c for c in safe_cmds)
            assert "remoteip=localsubnet,192.168.137.0/24" in safe_cmds[1]
            assert all("\r" not in c and "\n" not in c and c.isascii() for c in safe_cmds)


# ---------------------------------------------------------------------------
# 13. __main__.py uvicorn.run WebSocket kwargs
# ---------------------------------------------------------------------------


def test_main_passes_tuned_uvicorn_ws_kwargs(monkeypatch, tmp_path):
    from phonecam import __main__ as cli_main

    captured: dict[str, Any] = {}

    def fake_uvicorn_run(app, **kwargs):
        captured["app"] = app
        captured["kwargs"] = kwargs

    monkeypatch.setattr(cli_main.uvicorn, "run", fake_uvicorn_run)
    monkeypatch.setattr(cli_main, "get_lan_ip", lambda: "192.168.1.10")
    monkeypatch.setattr(
        cli_main,
        "get_local_ipv4_addresses",
        lambda ip: [{"ip": ip, "is_primary": True, "is_likely_usb": False, "is_likely_hotspot": False, "label": ip}],
    )
    monkeypatch.setattr(
        cli_main,
        "ensure_certificates",
        lambda cert_dir, lan_ip, extra_ips=None: (tmp_path / "phonecam.crt", tmp_path / "phonecam.key"),
    )

    cli_main.main(["--mock-cam", "--no-browser", "--no-ios-usb", "--port", "9443"])

    kw = captured["kwargs"]
    assert kw["port"] == 9443
    assert kw["ws_per_message_deflate"] is False
    assert kw["ws_ping_interval"] == 10.0
    assert kw["ws_ping_timeout"] == 10.0
    assert kw["ws_max_queue"] == 4
