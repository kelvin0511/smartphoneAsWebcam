(function () {
  const I18N = {
    en: {
      pageTitle: "PhoneCam — Mobile Camera",
      langBtn: "繁中",
      pinAria: "6-digit pairing PIN",
      qualityAria: "Resolution and FPS",
      transportLabel: "Mode",
      transportAria: "Stream transport mode",
      transportAuto: "Auto",
      transportWebrtc: "WebRTC",
      transportWs: "Adaptive WS",
      pinPrompt: "Enter the 6-digit pairing PIN shown on your PC dashboard.",
      connectBtn: "Connect",
      invalidPin: "Invalid PIN. Check your PC dashboard.",
      pausedBadge: "Camera Paused (Privacy Mode)",
      camFront: "Front Cam ⇄",
      camBack: "Back Cam ⇄",
      switchingCam: "Switching...",
      switchedFront: "Switched to Front Camera",
      switchedBack: "Switched to Back Camera",
      switchedCam: (label) => `Switched to ${label}`,
      switchCamFailed: "Could not switch camera on this device.",
      singleCamOnly: "Only one camera was detected on this device.",
      camApiUnavailable: "Camera API unavailable. Ensure you opened this page over HTTPS.",
      camRecovering: "Recovering camera...",
      rotate: (deg) => `Rotate ${deg}°`,
      mirrorOn: "Mirror: On",
      mirrorOff: "Mirror: Off",
      pause: "Pause",
      resume: "Resume",
      dimScreen: "Dim Screen",
      dimStreaming: "Streaming in Battery-Saver Mode",
      dimWake: "Tap anywhere to wake screen",
      connecting: "Connecting...",
      live: "Live",
      liveWs: "Live (WS)",
      liveAdb: "Live (USB)",
      disconnected: "Disconnected",
      reconnecting: "Reconnecting...",
      invalidToken: "Invalid Token / PIN",
      superseded: "Replaced by another tab",
      supersededToast: "Another browser tab took over this camera session.",
      camError: "Camera Error",
      wsFallbackToast: "Switched to Adaptive WS stream (firewall/hotspot safe)",
      wsAdbToast: "USB ADB detected — using Adaptive WS stream",
      wsModeToast: "Using Adaptive WebSocket stream",
      webrtcRetryToast: "WebRTC unavailable — retrying (or switch to Auto / Adaptive WS)",
      focusUpdated: "Focus updated",
      autoFocusActive: "Auto-focus active",
      remoteSynced: "Updated from PC dashboard",
    },
    "zh-Hant": {
      pageTitle: "PhoneCam — 手機攝影機",
      langBtn: "EN",
      pinAria: "6 位數配對 PIN 碼",
      qualityAria: "解析度與幀率",
      transportLabel: "傳輸",
      transportAria: "串流傳輸模式",
      transportAuto: "自動",
      transportWebrtc: "WebRTC",
      transportWs: "自適應 WS",
      pinPrompt: "請輸入電腦控制台顯示的 6 位數配對 PIN 碼。",
      connectBtn: "連線",
      invalidPin: "PIN 碼無效，請確認電腦控制台上的數字。",
      pausedBadge: "攝影機已暫停（隱私模式）",
      camFront: "前鏡頭 ⇄",
      camBack: "後鏡頭 ⇄",
      switchingCam: "切換中...",
      switchedFront: "已切換至前鏡頭",
      switchedBack: "已切換至後鏡頭",
      switchedCam: (label) => `已切換至 ${label}`,
      switchCamFailed: "此裝置無法切換鏡頭。",
      singleCamOnly: "此裝置僅偵測到一組可用鏡頭。",
      camApiUnavailable: "無法使用相機 API，請確認已透過 HTTPS 開啟此頁面。",
      camRecovering: "正在恢復攝影機...",
      rotate: (deg) => `旋轉 ${deg}°`,
      mirrorOn: "鏡像：開",
      mirrorOff: "鏡像：關",
      pause: "暫停",
      resume: "繼續",
      dimScreen: "省電暗屏",
      dimStreaming: "省電模式串流中",
      dimWake: "點擊螢幕任意處喚醒",
      connecting: "連線中...",
      live: "直播中",
      liveWs: "直播中 (WS)",
      liveAdb: "直播中 (USB)",
      disconnected: "已斷線",
      reconnecting: "重新連線中...",
      invalidToken: "權杖或 PIN 碼無效",
      superseded: "已由其他分頁接管",
      supersededToast: "已有其他分頁接管此攝影機連線。",
      camError: "相機錯誤",
      wsFallbackToast: "已切換至自適應 WS 串流（防火牆／熱點相容）",
      wsAdbToast: "偵測到 USB ADB — 已啟用自適應 WS 串流",
      wsModeToast: "已切換至自適應 WebSocket 串流",
      webrtcRetryToast: "WebRTC 連線失敗 — 重試中（可改選「自動」或「自適應 WS」）",
      focusUpdated: "已更新對焦",
      autoFocusActive: "自動對焦運作中",
      remoteSynced: "已由電腦控制台更新",
    },
  };

  const TRANSPORT_STORAGE_KEY = "phonecam_transport";
  const VALID_TRANSPORTS = new Set(["auto", "webrtc", "ws"]);
  const BACKOFF_STEPS_MS = [1000, 2000, 4000, 8000];
  const WS_SCALE_STEPS = [0.75, 0.85, 1.0];
  const HEARTBEAT_PING_MS = 4000;
  const HEARTBEAT_TIMEOUT_MS = 9000;
  const WEBRTC_AUTO_FALLBACK_MS = 5500;
  const WEBRTC_ONLY_TIMEOUT_MS = 9000;
  const ICE_DISCONNECT_GRACE_MS = 2500;
  const WS_MAX_BUFFERED_BYTES = 64 * 1024;
  const WS_ACK_STALL_MS = 600;

  function safeStorageGet(key) {
    try {
      return localStorage.getItem(key);
    } catch (_err) {
      return null;
    }
  }

  function safeStorageSet(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (_err) {
      // Ignore storage failures in private browsing modes
    }
  }

  function detectLang() {
    const saved = safeStorageGet("phonecam_lang");
    if (saved && I18N[saved]) return saved;
    const nav = (navigator.language || "").toLowerCase();
    return nav.startsWith("zh") ? "zh-Hant" : "en";
  }

  function loadTransportMode() {
    const saved = safeStorageGet(TRANSPORT_STORAGE_KEY);
    if (saved && VALID_TRANSPORTS.has(saved)) return saved;
    return "auto";
  }

  function isLocalhostAdb() {
    const host = (location.hostname || "").toLowerCase();
    return host === "localhost" || host === "127.0.0.1" || host === "::1" || host === "[::1]";
  }

  let currentLang = detectLang();
  function t() {
    return I18N[currentLang];
  }

  const pinScreen = document.getElementById("pin-screen");
  const cameraScreen = document.getElementById("camera-screen");
  const pinInput = document.getElementById("pin-input");
  const pinSubmitBtn = document.getElementById("pin-submit-btn");
  const pinError = document.getElementById("pin-error");
  const pinLangBtn = document.getElementById("pin-lang-btn");
  const camLangBtn = document.getElementById("cam-lang-btn");

  const videoEl = document.getElementById("preview");
  const videoStage = document.getElementById("video-stage");
  const focusRing = document.getElementById("focus-ring");
  const pausedOverlay = document.getElementById("paused-overlay");
  const statusBadge = document.getElementById("status-badge");
  const statsHud = document.getElementById("stats-hud");
  const toastEl = document.getElementById("toast");

  const transportGroup = document.getElementById("transport-group");
  const transportAutoBtn = document.getElementById("transport-auto-btn");
  const transportWebrtcBtn = document.getElementById("transport-webrtc-btn");
  const transportWsBtn = document.getElementById("transport-ws-btn");
  const transportButtons = [transportAutoBtn, transportWebrtcBtn, transportWsBtn];

  const qualitySelect = document.getElementById("quality-select");
  const flipCamBtn = document.getElementById("flip-cam-btn");
  const rotateBtn = document.getElementById("rotate-btn");
  const mirrorBtn = document.getElementById("mirror-btn");
  const pauseBtn = document.getElementById("pause-btn");
  const dimBtn = document.getElementById("dim-btn");
  const dimOverlay = document.getElementById("dim-overlay");

  let authQuery = "";
  let ws = null;
  let pc = null;
  let videoSender = null;
  let localStream = null;
  let facingMode = "environment";
  let currentDeviceId = "";
  let currentCameraLabel = "";
  let availableCameras = [];
  let isSwitchingCamera = false;
  let cameraRecoveryInFlight = false;
  let rotation = 90;
  let mirror = false;
  let paused = false;
  let dimmed = false;
  let wakeLock = null;
  let transportMode = loadTransportMode();
  let activeCodec = "";

  // Session & reconnection tracking
  let sessionGeneration = 0;
  let reconnectAttempt = 0;
  let reconnectTimer = null;
  let terminalCloseReason = "";
  let heartbeatTimer = null;
  let lastWsMessageAt = 0;
  let lastPingSentAt = 0;

  // WebRTC stats & ICE recovery state
  let lastBytesSent = 0;
  let lastStatsTime = 0;
  let statsTimer = null;
  let webrtcFallbackTimer = null;
  let iceDisconnectGraceTimer = null;
  let webrtcRetryTimer = null;
  let webrtcRetryCount = 0;
  let iceRestartAttempted = false;
  let pcFreshRetryAttempted = false;
  let pcOfferSent = false;
  let pcPendingIce = [];

  // Adaptive low-latency WebSocket streaming state
  let wsGeneration = 0;
  let wsServerCaps = { vcamWidth: 1280, vcamHeight: 720, vcamFps: 30 };
  const wsState = {
    active: false,
    encoding: false,
    timerId: null,
    inFlight: 0,
    sentTimes: [],
    lastSendTime: 0,
    lastAckTime: 0,
    lastFrameCaptureTime: 0,
    rttMs: 0,
    jpegQuality: 0.72,
    scaleIdx: 2,
    currentFps: 30,
    smoothSince: 0,
    lastAdaptDownAt: 0,
    lastAdaptUpAt: 0,
    windowFrames: 0,
    windowBytes: 0,
    windowStart: 0,
    lastOutWidth: 0,
    lastOutHeight: 0,
  };

  let statusKey = "connecting";
  const fallbackCanvas = document.createElement("canvas");
  const fallbackCtx = fallbackCanvas.getContext("2d");

  const FRONT_RE = /front|user|selfie|facetime|前置|前鏡頭|前相機|自拍/i;
  const BACK_RE = /back|rear|environment|world|後置|後鏡頭|後相機|主鏡頭/i;
  const AUX_BACK_RE = /ultra[\s-]?wide|telephoto|macro|depth|lidar|tof|wide\s*angle\s*2|超廣角|長焦|微距/i;

  function setStatus(key, cls = "") {
    statusKey = key;
    statusBadge.textContent = t()[key] || key;
    statusBadge.className = cls ? `status-badge ${cls}` : "status-badge";
  }

  function formatStatsHud({ height, fps, codec, rttMs, bitrateKbps }) {
    const parts = [];
    const resLabel = height > 0 ? `${height}p ` : "";
    parts.push(`${resLabel}${Math.round(fps || 0)} fps`);
    if (codec) {
      parts.push(codec);
    }
    if (rttMs > 0) {
      parts.push(`${Math.round(rttMs)} ms`);
    } else if (bitrateKbps > 0) {
      parts.push(`${Math.round(bitrateKbps)} kbps`);
    }
    return parts.join(" • ");
  }

  function updateFlipButtonLabel() {
    const dict = t();
    if (isSwitchingCamera) {
      flipCamBtn.textContent = dict.switchingCam;
      flipCamBtn.disabled = true;
      return;
    }
    flipCamBtn.disabled = false;
    flipCamBtn.textContent = facingMode === "user" ? dict.camFront : dict.camBack;
  }

  function syncTransportButtons() {
    for (const btn of transportButtons) {
      if (!btn) continue;
      const isSelected = btn.dataset.transport === transportMode;
      btn.classList.toggle("active", isSelected);
      btn.setAttribute("aria-pressed", String(isSelected));
    }
  }

  function syncControlUI() {
    const dict = t();
    rotateBtn.textContent = dict.rotate(rotation);
    mirrorBtn.textContent = mirror ? dict.mirrorOn : dict.mirrorOff;
    mirrorBtn.classList.toggle("active", mirror);
    pauseBtn.textContent = paused ? dict.resume : dict.pause;
    pauseBtn.classList.toggle("danger", paused);
    pausedOverlay.classList.toggle("hidden", !paused);
    dimOverlay.classList.toggle("hidden", !dimmed);
    syncTransportButtons();
    updateFlipButtonLabel();
  }

  function applyTranslations() {
    const dict = t();
    document.documentElement.lang = currentLang;
    document.title = dict.pageTitle;
    pinLangBtn.textContent = dict.langBtn;
    camLangBtn.textContent = dict.langBtn;
    pinInput.setAttribute("aria-label", dict.pinAria);
    qualitySelect.setAttribute("aria-label", dict.qualityAria);
    if (transportGroup) {
      transportGroup.setAttribute("aria-label", dict.transportAria);
    }
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      if (dict[key]) el.textContent = dict[key];
    });
    statusBadge.textContent = dict[statusKey] || statusBadge.textContent;
    syncControlUI();
  }

  function toggleLang() {
    currentLang = currentLang === "en" ? "zh-Hant" : "en";
    safeStorageSet("phonecam_lang", currentLang);
    applyTranslations();
  }

  pinLangBtn.addEventListener("click", toggleLang);
  camLangBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    toggleLang();
  });

  function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.remove("hidden");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => toastEl.classList.add("hidden"), 2500);
  }

  function applyPreviewTransform() {
    // Keep the phone's local preview natural; rotation & mirror apply only to the PC virtual camera.
    videoEl.style.transform = "";
  }

  function sendSignal(payload) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(payload));
    }
  }

  function sendTransform() {
    sendSignal({
      type: "transform",
      rotation,
      mirror,
      paused,
    });
  }

  function sendState() {
    sendSignal({
      type: "state",
      facingMode,
      cameraId: currentDeviceId,
      cameraLabel: currentCameraLabel,
      quality: qualitySelect.value,
      dimmed,
      rotation,
      mirror,
      paused,
      transportMode,
      cameras: availableCameras.map((c) => ({
        id: c.deviceId,
        label: c.label || "",
        facingMode: detectFacingFromLabel(c.label || ""),
      })),
    });
  }

  async function requestWakeLock() {
    if (!("wakeLock" in navigator) || document.visibilityState !== "visible") {
      return;
    }
    if (wakeLock && !wakeLock.released) {
      return;
    }
    try {
      wakeLock = await navigator.wakeLock.request("screen");
      if (wakeLock && typeof wakeLock.addEventListener === "function") {
        wakeLock.addEventListener("release", () => {
          wakeLock = null;
        });
      }
    } catch (_err) {
      // Ignore if battery saver / browser denies wake lock
    }
  }

  function detectFacingFromLabel(label) {
    if (!label) return "";
    if (FRONT_RE.test(label)) return "user";
    if (BACK_RE.test(label)) return "environment";
    return "";
  }

  function inferTrackFacing(track, fallbackFacing) {
    const settings = typeof track.getSettings === "function" ? track.getSettings() : {};
    if (settings.facingMode === "user" || settings.facingMode === "environment") {
      return settings.facingMode;
    }
    const fromTrackLabel = detectFacingFromLabel(track.label || "");
    if (fromTrackLabel) return fromTrackLabel;

    if (settings.deviceId) {
      const matched = availableCameras.find((d) => d.deviceId === settings.deviceId);
      if (matched) {
        const fromDevice = detectFacingFromLabel(matched.label || "");
        if (fromDevice) return fromDevice;
      }
    }
    return fallbackFacing;
  }

  async function refreshCameraList() {
    if (!navigator.mediaDevices || typeof navigator.mediaDevices.enumerateDevices !== "function") {
      return [];
    }
    try {
      const devices = await navigator.mediaDevices.enumerateDevices();
      availableCameras = devices.filter((d) => d.kind === "videoinput" && d.deviceId);
    } catch (_err) {
      // Keep previous list if enumeration fails
    }
    return availableCameras;
  }

  function getSelectedQuality() {
    const [w, h, fps] = qualitySelect.value.split("x").map(Number);
    return {
      width: w || 1280,
      height: h || 720,
      fps: fps || 30,
    };
  }

  function getTargetBitrateBps(width, height, fps) {
    if (height >= 1080 || width >= 1920) {
      return fps >= 50 ? 6_500_000 : 4_800_000;
    }
    return fps >= 50 ? 4_200_000 : 2_800_000;
  }

  async function applySenderParameters(sender) {
    if (!sender || typeof sender.getParameters !== "function" || typeof sender.setParameters !== "function") {
      return;
    }
    const { width, height, fps } = getSelectedQuality();
    const maxBitrate = getTargetBitrateBps(width, height, fps);
    try {
      const params = sender.getParameters() || {};
      if (!Array.isArray(params.encodings) || params.encodings.length === 0) {
        params.encodings = [{}];
      }
      params.encodings[0].maxBitrate = maxBitrate;
      params.encodings[0].maxFramerate = fps;
      params.degradationPreference = "maintain-framerate";
      await sender.setParameters(params);
    } catch (_err) {
      // Safari fallback if degradationPreference or maxFramerate is rejected
      try {
        const params = sender.getParameters() || {};
        if (!Array.isArray(params.encodings) || params.encodings.length === 0) {
          params.encodings = [{}];
        }
        params.encodings[0].maxBitrate = maxBitrate;
        await sender.setParameters(params);
      } catch (_err2) {
        // Ignore if browser rejects setParameters in current state
      }
    }
  }

  function applyPreferredVideoCodecs(peer) {
    if (!peer || typeof peer.getTransceivers !== "function") return;
    try {
      const senderCaps =
        typeof RTCRtpSender !== "undefined" && typeof RTCRtpSender.getCapabilities === "function"
          ? RTCRtpSender.getCapabilities("video")
          : null;
      const receiverCaps =
        typeof RTCRtpReceiver !== "undefined" && typeof RTCRtpReceiver.getCapabilities === "function"
          ? RTCRtpReceiver.getCapabilities("video")
          : null;
      const caps =
        senderCaps && Array.isArray(senderCaps.codecs) && senderCaps.codecs.length > 0
          ? senderCaps
          : receiverCaps;
      if (!caps || !Array.isArray(caps.codecs) || caps.codecs.length === 0) return;

      const h264Baseline = [];
      const h264Cbp = [];
      const h264Other = [];
      const vp8 = [];
      const rest = [];

      for (const codec of caps.codecs) {
        const mime = String(codec.mimeType || "").toLowerCase();
        const fmtp = String(codec.sdpFmtpLine || "").toLowerCase();
        if (mime === "video/h264") {
          if (fmtp.includes("profile-level-id=42e01f")) {
            h264Baseline.push(codec);
          } else if (fmtp.includes("profile-level-id=42e0")) {
            h264Cbp.push(codec);
          } else {
            h264Other.push(codec);
          }
        } else if (mime === "video/vp8") {
          vp8.push(codec);
        } else {
          rest.push(codec);
        }
      }

      const ordered = [...h264Baseline, ...h264Cbp, ...h264Other, ...vp8, ...rest];
      const videoTransceiver = peer
        .getTransceivers()
        .find(
          (tr) =>
            tr.sender === videoSender ||
            tr.sender?.track?.kind === "video" ||
            tr.receiver?.track?.kind === "video"
        );
      if (!videoTransceiver || typeof videoTransceiver.setCodecPreferences !== "function") return;

      try {
        videoTransceiver.setCodecPreferences(ordered);
      } catch (_err) {
        // Retry with core media codecs only if browser rejects auxiliary/decode-only codecs
        const coreOnly = [...h264Baseline, ...h264Cbp, ...h264Other, ...vp8];
        if (coreOnly.length > 0) {
          videoTransceiver.setCodecPreferences(coreOnly);
        }
      }
    } catch (_err) {
      // Ignore on browsers without setCodecPreferences / getCapabilities
    }
  }

  function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function getLiveVideoTrack() {
    if (!localStream) return null;
    const track = localStream.getVideoTracks()[0];
    if (track && track.readyState === "live") {
      return track;
    }
    return null;
  }

  function stopLocalStream() {
    if (!localStream) return;
    localStream.getTracks().forEach((track) => {
      try {
        track.onended = null;
        track.stop();
      } catch (_err) {
        // Ignore stop errors
      }
    });
    localStream = null;
  }

  function getActiveVideoSender() {
    if (!pc) return null;
    if (videoSender) return videoSender;
    const senders = pc.getSenders ? pc.getSenders() : [];
    const byKind = senders.find((s) => s.track && s.track.kind === "video");
    if (byKind) return byKind;
    if (pc.getTransceivers) {
      const trans = pc
        .getTransceivers()
        .find((tr) => tr.sender && (tr.sender.track?.kind === "video" || tr.receiver?.track?.kind === "video"));
      if (trans) return trans.sender;
    }
    return senders.find((s) => !s.track) || null;
  }

  function pickCandidateDevices(targetFacing, prevDeviceId) {
    const candidates = [];
    const seen = new Set();

    const push = (device) => {
      if (device && device.deviceId && !seen.has(device.deviceId)) {
        seen.add(device.deviceId);
        candidates.push(device);
      }
    };

    const matching = availableCameras.filter(
      (d) => detectFacingFromLabel(d.label || "") === targetFacing && d.deviceId !== prevDeviceId
    );

    // Prefer main camera over ultrawide/telephoto/macro when multiple back cameras exist
    if (targetFacing === "environment" && matching.length > 1) {
      const primary = matching.filter((d) => !AUX_BACK_RE.test(d.label || ""));
      primary.forEach(push);
    }
    matching.forEach(push);

    // Fallback: any other camera whose label doesn't clearly point to the opposite lens
    const opposite = targetFacing === "user" ? "environment" : "user";
    availableCameras
      .filter((d) => d.deviceId !== prevDeviceId && detectFacingFromLabel(d.label || "") !== opposite)
      .forEach(push);

    // Last resort: any camera different from prevDeviceId (helps devices with generic/empty labels)
    availableCameras.filter((d) => d.deviceId !== prevDeviceId).forEach(push);

    return candidates;
  }

  function buildConstraintTiers({ baseSelector, width, height, fps }) {
    return [
      { video: { ...baseSelector, width: { ideal: width }, height: { ideal: height }, frameRate: { ideal: fps } }, audio: false },
      { video: { ...baseSelector, width: { ideal: width }, height: { ideal: height } }, audio: false },
      { video: { ...baseSelector }, audio: false },
    ];
  }

  async function tryConstraintTiers(tiers) {
    let lastError = null;
    for (const constraints of tiers) {
      try {
        return await navigator.mediaDevices.getUserMedia(constraints);
      } catch (err) {
        lastError = err;
      }
    }
    throw lastError || new Error(t().switchCamFailed);
  }

  async function recoverCameraAfterInterruption() {
    if (cameraRecoveryInFlight || isSwitchingCamera || !authQuery) return;
    cameraRecoveryInFlight = true;
    try {
      showToast(t().camRecovering);
      await acquireCamera({
        targetFacing: facingMode,
        targetDeviceId: currentDeviceId,
        isSwitch: false,
      });
      if (ws && ws.readyState === WebSocket.OPEN && !wsState.active && !pc) {
        startSessionTransport(sessionGeneration);
      }
    } catch (err) {
      setStatus("camError", "error");
      showToast(err.message || t().camError);
    } finally {
      cameraRecoveryInFlight = false;
    }
  }

  async function attachNewStream(newStream, fallbackFacing) {
    const newTrack = newStream.getVideoTracks()[0];
    if (!newTrack) {
      newStream.getTracks().forEach((tr) => tr.stop());
      throw new Error(t().switchCamFailed);
    }

    try {
      if ("contentHint" in newTrack) {
        newTrack.contentHint = "motion";
      }
    } catch (_err) {
      // Ignore on browsers without contentHint support
    }

    stopLocalStream();
    localStream = newStream;
    videoEl.srcObject = localStream;
    if (typeof videoEl.play === "function") {
      videoEl.play().catch(() => {});
    }

    newTrack.onended = () => {
      if (isSwitchingCamera) return;
      const active = localStream && localStream.getVideoTracks()[0];
      if (active !== newTrack) return;
      if (document.visibilityState === "visible") {
        recoverCameraAfterInterruption();
      }
    };

    const settings = typeof newTrack.getSettings === "function" ? newTrack.getSettings() : {};
    await refreshCameraList();
    currentDeviceId = settings.deviceId || currentDeviceId;
    currentCameraLabel = newTrack.label || "";
    facingMode = inferTrackFacing(newTrack, fallbackFacing);

    const sender = getActiveVideoSender();
    if (sender && typeof sender.replaceTrack === "function") {
      videoSender = sender;
      await sender.replaceTrack(newTrack);
      await applySenderParameters(sender);
    }

    if (wsState.active) {
      wsState.currentFps = getSelectedQuality().fps;
    }

    return newTrack;
  }

  async function acquireCamera({ targetFacing = facingMode, targetDeviceId = "", isSwitch = false } = {}) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      throw new Error(t().camApiUnavailable);
    }
    if (isSwitchingCamera) {
      return null;
    }

    const prevFacing = facingMode;
    const prevDeviceId = currentDeviceId;
    const { width, height, fps } = getSelectedQuality();

    isSwitchingCamera = true;
    updateFlipButtonLabel();

    try {
      // Enumerate before stopping when switching so labels/IDs are fresh
      if (isSwitch || targetDeviceId) {
        await refreshCameraList();
        // Release the current hardware sensor BEFORE opening the other camera.
        // Many Android devices and some iOS versions lock single-camera pipelines
        // or silently return the already-open rear camera if tracks remain active.
        stopLocalStream();
        await delay(120);
      }

      let acquiredStream = null;
      let lastError = null;

      // 1) Explicit deviceId requested (e.g., from PC dashboard camera selector)
      if (targetDeviceId) {
        try {
          acquiredStream = await tryConstraintTiers(
            buildConstraintTiers({
              baseSelector: { deviceId: { exact: targetDeviceId } },
              width,
              height,
              fps,
            })
          );
        } catch (err) {
          lastError = err;
        }
      }

      // 2) Exact facingMode request (prevents silent fallback to rear camera when switching to front)
      if (!acquiredStream) {
        try {
          const candidateStream = await tryConstraintTiers(
            buildConstraintTiers({
              baseSelector: { facingMode: { exact: targetFacing } },
              width,
              height,
              fps,
            })
          );
          acquiredStream = candidateStream;
        } catch (err) {
          lastError = err;
        }
      }

      // 3) Enumerate & select by exact deviceId (handles phones where exact facingMode fails)
      if (!acquiredStream && isSwitch) {
        const candidates = pickCandidateDevices(targetFacing, prevDeviceId);
        for (const candidate of candidates) {
          try {
            acquiredStream = await tryConstraintTiers(
              buildConstraintTiers({
                baseSelector: { deviceId: { exact: candidate.deviceId } },
                width,
                height,
                fps,
              })
            );
            break;
          } catch (err) {
            lastError = err;
          }
        }
      }

      // 4) Soft ideal facingMode fallback
      if (!acquiredStream) {
        try {
          const candidateStream = await tryConstraintTiers(
            buildConstraintTiers({
              baseSelector: { facingMode: { ideal: targetFacing } },
              width,
              height,
              fps,
            })
          );
          const candidateTrack = candidateStream.getVideoTracks()[0];
          const settings =
            candidateTrack && typeof candidateTrack.getSettings === "function" ? candidateTrack.getSettings() : {};
          const sameAsPrev =
            isSwitch &&
            prevDeviceId &&
            settings.deviceId &&
            settings.deviceId === prevDeviceId &&
            availableCameras.length > 1;
          if (sameAsPrev) {
            candidateStream.getTracks().forEach((tr) => tr.stop());
            throw new Error(t().switchCamFailed);
          }
          acquiredStream = candidateStream;
        } catch (err) {
          lastError = err;
        }
      }

      if (!acquiredStream) {
        // Restore previous camera if switching failed after releasing the sensor
        if (isSwitch && (prevDeviceId || prevFacing)) {
          try {
            const restoreSelector = prevDeviceId
              ? { deviceId: { exact: prevDeviceId } }
              : { facingMode: { ideal: prevFacing } };
            const restored = await tryConstraintTiers(
              buildConstraintTiers({ baseSelector: restoreSelector, width, height, fps })
            );
            await attachNewStream(restored, prevFacing);
          } catch (_restoreErr) {
            // Best-effort restore
          }
        }
        if (isSwitch && availableCameras.length <= 1) {
          throw new Error(t().singleCamOnly);
        }
        throw lastError || new Error(t().switchCamFailed);
      }

      const newTrack = await attachNewStream(acquiredStream, targetFacing);
      if (isSwitch) {
        const msg =
          facingMode === "user"
            ? t().switchedFront
            : facingMode === "environment"
            ? t().switchedBack
            : t().switchedCam(currentCameraLabel || facingMode);
        showToast(msg);
      }
      sendState();
      return newTrack;
    } finally {
      isSwitchingCamera = false;
      updateFlipButtonLabel();
    }
  }

  async function ensureCamera() {
    const liveTrack = getLiveVideoTrack();
    if (liveTrack) {
      if (videoEl.srcObject !== localStream) {
        videoEl.srcObject = localStream;
      }
      if (typeof videoEl.play === "function" && videoEl.paused) {
        videoEl.play().catch(() => {});
      }
      return liveTrack;
    }
    return await acquireCamera({
      targetFacing: facingMode,
      targetDeviceId: currentDeviceId,
      isSwitch: false,
    });
  }

  async function handleFlipCamera(preferredFacing, preferredDeviceId) {
    const targetFacing =
      preferredFacing === "user" || preferredFacing === "environment"
        ? preferredFacing
        : facingMode === "environment"
        ? "user"
        : "environment";
    try {
      await acquireCamera({
        targetFacing,
        targetDeviceId: preferredDeviceId || "",
        isSwitch: true,
      });
    } catch (err) {
      showToast(err.message || t().switchCamFailed);
      sendState();
    }
  }

  // --- Peer Connection Lifecycle & Hardening ---

  function closePeerConnection() {
    clearTimeout(webrtcFallbackTimer);
    webrtcFallbackTimer = null;
    clearTimeout(iceDisconnectGraceTimer);
    iceDisconnectGraceTimer = null;
    clearTimeout(webrtcRetryTimer);
    webrtcRetryTimer = null;
    clearInterval(statsTimer);
    statsTimer = null;
    pcOfferSent = false;
    pcPendingIce = [];
    videoSender = null;
    if (!wsState.active) {
      activeCodec = "";
    }

    if (pc) {
      try {
        pc.onicecandidate = null;
        pc.onconnectionstatechange = null;
        pc.oniceconnectionstatechange = null;
        pc.onnegotiationneeded = null;
        pc.close();
      } catch (_err) {
        // Ignore close errors
      }
      pc = null;
    }
  }

  function flushPendingIceCandidates(peer, gen) {
    if (gen !== sessionGeneration || peer !== pc) {
      pcPendingIce.length = 0;
      return;
    }
    while (pcPendingIce.length > 0) {
      sendSignal(pcPendingIce.shift());
    }
  }

  function isPeerConnected(peer) {
    if (!peer) return false;
    return (
      peer.connectionState === "connected" ||
      peer.iceConnectionState === "connected" ||
      peer.iceConnectionState === "completed"
    );
  }

  function handleWebRtcFailure(gen, err) {
    if (gen !== sessionGeneration || wsState.active || !ws || ws.readyState !== WebSocket.OPEN) {
      return;
    }
    if (transportMode === "auto") {
      startWsFallback({ reason: "fallback" });
    } else if (transportMode === "webrtc") {
      scheduleWebRtcRetry(gen);
    } else if (err) {
      setStatus("camError", "error");
      showToast(err.message || t().camError);
    }
  }

  function scheduleWebRtcRetry(gen) {
    if (gen !== sessionGeneration || !ws || ws.readyState !== WebSocket.OPEN || transportMode !== "webrtc") {
      return;
    }
    closePeerConnection();
    setStatus("reconnecting", "warn");
    showToast(t().webrtcRetryToast);
    const delayMs = getReconnectDelayMs(webrtcRetryCount);
    webrtcRetryCount += 1;
    webrtcRetryTimer = setTimeout(() => {
      webrtcRetryTimer = null;
      if (gen !== sessionGeneration || !ws || ws.readyState !== WebSocket.OPEN || transportMode !== "webrtc") {
        return;
      }
      startPeerConnection(gen).catch((err) => {
        handleWebRtcFailure(gen, err);
      });
    }, delayMs);
  }

  async function attemptIceRestart(peer, gen) {
    if (gen !== sessionGeneration || peer !== pc || !ws || ws.readyState !== WebSocket.OPEN || wsState.active) {
      return;
    }
    iceRestartAttempted = true;
    clearTimeout(webrtcFallbackTimer);
    webrtcFallbackTimer = null;
    clearTimeout(iceDisconnectGraceTimer);
    iceDisconnectGraceTimer = null;

    try {
      // Server unconditionally creates a brand-new RTCPeerConnection (new DTLS fingerprint)
      // on each offer, so detach/close the old peer first and start a fresh RTCPeerConnection
      // reusing the live camera stream rather than racing an in-place iceRestart offer.
      await startPeerConnection(gen, { isRestart: true });
    } catch (err) {
      handleWebRtcFailure(gen, err);
    }
  }

  function handlePeerStateChange(peer, gen) {
    if (gen !== sessionGeneration || peer !== pc || wsState.active) return;
    const connState = peer.connectionState || "";
    const iceState = peer.iceConnectionState || "";

    if (connState === "connected" || iceState === "connected" || iceState === "completed") {
      clearTimeout(webrtcFallbackTimer);
      webrtcFallbackTimer = null;
      clearTimeout(iceDisconnectGraceTimer);
      iceDisconnectGraceTimer = null;
      iceRestartAttempted = false;
      pcFreshRetryAttempted = false;
      webrtcRetryCount = 0;
      setStatus("live", "live");
      applySenderParameters(videoSender).catch(() => {});
      sendTransform();
      sendState();
      return;
    }

    if (connState === "failed" || iceState === "failed") {
      clearTimeout(iceDisconnectGraceTimer);
      iceDisconnectGraceTimer = null;
      if (!iceRestartAttempted) {
        attemptIceRestart(peer, gen);
      } else if (transportMode === "auto") {
        startWsFallback({ reason: "fallback" });
      } else if (transportMode === "webrtc") {
        scheduleWebRtcRetry(gen);
      }
      return;
    }

    if (connState === "disconnected" || iceState === "disconnected") {
      setStatus("reconnecting", "warn");
      if (!iceDisconnectGraceTimer) {
        iceDisconnectGraceTimer = setTimeout(() => {
          iceDisconnectGraceTimer = null;
          if (gen !== sessionGeneration || peer !== pc || wsState.active) return;
          if (isPeerConnected(peer)) return;
          if (!iceRestartAttempted) {
            attemptIceRestart(peer, gen);
          } else if (transportMode === "auto") {
            startWsFallback({ reason: "fallback" });
          } else if (transportMode === "webrtc") {
            scheduleWebRtcRetry(gen);
          }
        }, ICE_DISCONNECT_GRACE_MS);
      }
    }
  }

  async function startPeerConnection(gen, { isRestart = false } = {}) {
    if (gen !== sessionGeneration || !ws || ws.readyState !== WebSocket.OPEN) return;
    stopWsFallback();
    closePeerConnection();
    if (!isRestart) {
      iceRestartAttempted = false;
      pcFreshRetryAttempted = false;
    }
    setStatus(isRestart ? "reconnecting" : "connecting", isRestart ? "warn" : "");

    const activeTrack = await ensureCamera();
    if (gen !== sessionGeneration || !ws || ws.readyState !== WebSocket.OPEN || !activeTrack) {
      return;
    }

    const peer = new RTCPeerConnection({ iceServers: [] });
    pc = peer;
    pcOfferSent = false;
    pcPendingIce = [];

    try {
      videoSender = peer.addTrack(activeTrack, localStream);

      // Prefer hardware H.264 (42e01f -> other H.264 -> VP8) before creating the offer
      applyPreferredVideoCodecs(peer);
      await applySenderParameters(videoSender);
      if (gen !== sessionGeneration || peer !== pc) return;

      peer.onicecandidate = (event) => {
        if (gen !== sessionGeneration || peer !== pc) return;
        const payload = event.candidate
          ? { type: "ice", candidate: event.candidate.toJSON() }
          : { type: "ice", candidate: null };
        if (!pcOfferSent) {
          pcPendingIce.push(payload);
        } else {
          sendSignal(payload);
        }
      };

      peer.onconnectionstatechange = () => handlePeerStateChange(peer, gen);
      peer.oniceconnectionstatechange = () => handlePeerStateChange(peer, gen);

      if (transportMode === "auto") {
        webrtcFallbackTimer = setTimeout(() => {
          if (gen !== sessionGeneration || peer !== pc || wsState.active) return;
          if (!isPeerConnected(peer)) {
            startWsFallback({ reason: "fallback" });
          }
        }, WEBRTC_AUTO_FALLBACK_MS);
      } else if (transportMode === "webrtc") {
        webrtcFallbackTimer = setTimeout(() => {
          if (gen !== sessionGeneration || peer !== pc || wsState.active) return;
          if (!isPeerConnected(peer)) {
            if (!iceRestartAttempted) {
              attemptIceRestart(peer, gen);
            } else {
              scheduleWebRtcRetry(gen);
            }
          }
        }, WEBRTC_ONLY_TIMEOUT_MS);
      }

      const offer = await peer.createOffer();
      if (gen !== sessionGeneration || peer !== pc) return;
      await peer.setLocalDescription(offer);
      if (gen !== sessionGeneration || peer !== pc) return;

      // Re-apply sender parameters after setLocalDescription (Safari populates encodings here)
      await applySenderParameters(videoSender);
      if (gen !== sessionGeneration || peer !== pc) return;

      sendSignal({
        type: "offer",
        sdp: peer.localDescription.sdp,
        sdpType: peer.localDescription.type,
      });
      pcOfferSent = true;
      flushPendingIceCandidates(peer, gen);

      sendState();
      startStatsLoop(peer, gen);
    } catch (err) {
      if (peer === pc) {
        closePeerConnection();
      }
      throw err;
    }
  }

  function startStatsLoop(peer, gen) {
    clearInterval(statsTimer);
    lastBytesSent = 0;
    lastStatsTime = performance.now();

    statsTimer = setInterval(async () => {
      if (gen !== sessionGeneration || peer !== pc || wsState.active) {
        clearInterval(statsTimer);
        statsTimer = null;
        return;
      }
      try {
        const report = await peer.getStats();
        let fps = 0;
        let width = 0;
        let height = 0;
        let bitrateKbps = 0;
        let rttMs = 0;
        let fallbackRttMs = 0;
        let codecId = "";
        let selectedPairId = "";
        const codecMap = new Map();
        const pairMap = new Map();

        report.forEach((stat) => {
          if (stat.type === "codec" && stat.id) {
            codecMap.set(stat.id, stat);
          }
          if (stat.type === "transport" && stat.selectedCandidatePairId) {
            selectedPairId = stat.selectedCandidatePairId;
          }
          if (stat.type === "candidate-pair" && stat.id) {
            pairMap.set(stat.id, stat);
            if (stat.state === "succeeded" && stat.currentRoundTripTime != null) {
              if (stat.nominated) {
                rttMs = stat.currentRoundTripTime * 1000;
              } else if (fallbackRttMs === 0) {
                fallbackRttMs = stat.currentRoundTripTime * 1000;
              }
            }
          }
          if (stat.type === "outbound-rtp" && (stat.kind === "video" || stat.mediaType === "video")) {
            fps = stat.framesPerSecond || 0;
            width = stat.frameWidth || 0;
            height = stat.frameHeight || 0;
            if (stat.codecId) codecId = stat.codecId;
            const now = performance.now();
            const dt = (now - lastStatsTime) / 1000;
            if (lastBytesSent > 0 && dt > 0 && (stat.bytesSent || 0) >= lastBytesSent) {
              bitrateKbps = ((stat.bytesSent - lastBytesSent) * 8) / (dt * 1000);
            }
            lastBytesSent = stat.bytesSent || 0;
            lastStatsTime = now;
          }
        });

        if (selectedPairId && pairMap.has(selectedPairId)) {
          const pair = pairMap.get(selectedPairId);
          if (pair && pair.currentRoundTripTime != null) {
            rttMs = pair.currentRoundTripTime * 1000;
          }
        }
        if (rttMs === 0 && fallbackRttMs > 0) {
          rttMs = fallbackRttMs;
        }

        let codec = activeCodec;
        if (codecId && codecMap.has(codecId)) {
          const codecStat = codecMap.get(codecId);
          const mime = String(codecStat.mimeType || "");
          const slash = mime.indexOf("/");
          const parsed = (slash >= 0 ? mime.slice(slash + 1) : mime).toUpperCase();
          if (parsed) {
            codec = parsed;
            activeCodec = parsed;
          }
        }

        const shortEdge = width > 0 && height > 0 ? Math.min(width, height) : height;
        statsHud.textContent = formatStatsHud({
          height: shortEdge,
          fps,
          codec,
          rttMs,
          bitrateKbps,
        });
        sendSignal({
          type: "stats",
          bitrateKbps: Math.round(bitrateKbps * 10) / 10,
          rttMs: Math.round(rttMs * 10) / 10,
          codec: codec || "",
        });
      } catch (_err) {
        // Ignore transient getStats errors
      }
    }, 1000);
  }

  // --- Adaptive Low-Latency WebSocket Streamer ---

  function stopWsFallback() {
    wsGeneration += 1;
    wsState.active = false;
    wsState.encoding = false;
    clearTimeout(wsState.timerId);
    wsState.timerId = null;
    wsState.inFlight = 0;
    wsState.sentTimes.length = 0;
    clearTimeout(webrtcFallbackTimer);
    webrtcFallbackTimer = null;
  }

  function computeWsCaptureDimensions(srcW, srcH) {
    const selected = getSelectedQuality();
    const adb = isLocalhostAdb();
    const scale = WS_SCALE_STEPS[wsState.scaleIdx] || 1.0;

    let baseLong;
    let baseShort;
    if (adb) {
      baseLong = Math.min(Math.max(selected.width, selected.height), 1920);
      baseShort = Math.min(Math.min(selected.width, selected.height), 1080);
    } else {
      const serverLong = Math.max(wsServerCaps.vcamWidth || 1280, wsServerCaps.vcamHeight || 720);
      const serverShort = Math.min(wsServerCaps.vcamWidth || 1280, wsServerCaps.vcamHeight || 720);
      const selLong = Math.max(selected.width, selected.height);
      const selShort = Math.min(selected.width, selected.height);
      baseLong = Math.min(serverLong, selLong);
      baseShort = Math.min(serverShort, selShort);
    }

    const capLong = baseLong * scale;
    const capShort = baseShort * scale;
    const srcLong = Math.max(srcW, srcH);
    const srcShort = Math.min(srcW, srcH);
    const ratio = Math.min(1, capLong / srcLong, capShort / srcShort);

    const outW = Math.max(2, Math.floor((srcW * ratio) / 2) * 2);
    const outH = Math.max(2, Math.floor((srcH * ratio) / 2) * 2);
    return { outW, outH };
  }

  function scheduleNextWsTick(delayMs) {
    if (!wsState.active) return;
    clearTimeout(wsState.timerId);
    wsState.timerId = setTimeout(runWsCaptureTick, Math.max(4, Math.round(delayMs)));
  }

  function emitWsStatsIfDue(now) {
    const dt = (now - wsState.windowStart) / 1000;
    if (dt < 1.0) return;

    const fps = wsState.windowFrames / dt;
    const bitrateKbps = (wsState.windowBytes * 8) / (dt * 1000);
    const rttMs = wsState.rttMs;
    const resP =
      wsState.lastOutWidth > 0 && wsState.lastOutHeight > 0
        ? Math.min(wsState.lastOutWidth, wsState.lastOutHeight)
        : Math.min(videoEl.videoWidth || 0, videoEl.videoHeight || 0);

    statsHud.textContent = formatStatsHud({
      height: resP,
      fps,
      codec: "MJPEG",
      rttMs,
      bitrateKbps,
    });
    sendSignal({
      type: "stats",
      bitrateKbps: Math.round(bitrateKbps * 10) / 10,
      rttMs: Math.round(rttMs * 10) / 10,
      codec: "MJPEG",
    });

    wsState.windowFrames = 0;
    wsState.windowBytes = 0;
    wsState.windowStart = now;
  }

  function handleWsFrameAck(msg) {
    if (!wsState.active) return;
    const now = performance.now();
    wsState.lastAckTime = now;
    if (wsState.inFlight > 0) {
      wsState.inFlight -= 1;
    }

    let sampleRtt = 0;
    if (wsState.sentTimes.length > 0) {
      sampleRtt = Math.max(0, now - wsState.sentTimes.shift());
      wsState.rttMs = wsState.rttMs > 0 ? wsState.rttMs * 0.7 + sampleRtt * 0.3 : sampleRtt;
    }

    const dropped = Boolean(msg.dropped);
    const buffered = ws ? ws.bufferedAmount : 0;
    const effectiveRtt = wsState.rttMs || sampleRtt;
    const selected = getSelectedQuality();
    const targetFps = selected.fps || 30;
    const maxQuality = isLocalhostAdb() ? 0.84 : 0.78;
    const minQuality = 0.45;
    const minFps = 12;

    // Ensure currentFps never exceeds newly lowered quality selection
    if (wsState.currentFps > targetFps) {
      wsState.currentFps = targetFps;
    }

    const congested = dropped || effectiveRtt > 65 || buffered > 32 * 1024;
    if (congested) {
      wsState.smoothSince = 0;
      if (now - wsState.lastAdaptDownAt >= 250) {
        wsState.lastAdaptDownAt = now;
        if (wsState.jpegQuality > minQuality) {
          wsState.jpegQuality = Math.max(minQuality, Math.round((wsState.jpegQuality - 0.05) * 100) / 100);
        }
        if (wsState.currentFps > minFps) {
          wsState.currentFps = Math.max(minFps, wsState.currentFps - 3);
        }
        if (effectiveRtt > 110 && wsState.scaleIdx > 0) {
          wsState.scaleIdx -= 1;
        }
      }
    } else if (!dropped && effectiveRtt < 30 && buffered <= 16 * 1024) {
      if (wsState.smoothSince === 0) {
        wsState.smoothSince = now;
      } else if (now - wsState.smoothSince >= 1500 && now - wsState.lastAdaptUpAt >= 1500) {
        wsState.lastAdaptUpAt = now;
        if (wsState.scaleIdx < WS_SCALE_STEPS.length - 1) {
          wsState.scaleIdx += 1;
        } else if (wsState.currentFps < targetFps) {
          wsState.currentFps = Math.min(targetFps, wsState.currentFps + 3);
        } else if (wsState.jpegQuality < maxQuality) {
          wsState.jpegQuality = Math.min(maxQuality, Math.round((wsState.jpegQuality + 0.03) * 100) / 100);
        }
      }
    } else {
      wsState.smoothSince = 0;
    }

    if (!wsState.encoding && !paused) {
      const frameIntervalMs = 1000 / Math.max(minFps, wsState.currentFps);
      const remaining = frameIntervalMs - (now - wsState.lastFrameCaptureTime);
      if (remaining <= 4) {
        scheduleNextWsTick(0);
      }
    }
  }

  function runWsCaptureTick() {
    if (!wsState.active || !ws || ws.readyState !== WebSocket.OPEN) {
      stopWsFallback();
      return;
    }

    const now = performance.now();
    const selected = getSelectedQuality();
    const targetFps = selected.fps || 30;
    if (wsState.currentFps > targetFps) {
      wsState.currentFps = targetFps;
    }

    // Stall recovery if an ACK went missing
    if (wsState.inFlight > 0 && now - wsState.lastSendTime > WS_ACK_STALL_MS) {
      wsState.inFlight = 0;
      wsState.sentTimes.length = 0;
    }

    if (wsState.encoding || paused || videoEl.readyState < 2 || videoEl.videoWidth === 0) {
      scheduleNextWsTick(50);
      return;
    }

    const maxInFlight = wsState.rttMs > 45 ? 1 : 2;
    if (wsState.inFlight >= maxInFlight || ws.bufferedAmount > WS_MAX_BUFFERED_BYTES) {
      scheduleNextWsTick(12);
      return;
    }

    const frameIntervalMs = 1000 / Math.max(12, wsState.currentFps);
    const elapsedSinceCapture = now - wsState.lastFrameCaptureTime;
    if (elapsedSinceCapture < frameIntervalMs) {
      scheduleNextWsTick(frameIntervalMs - elapsedSinceCapture);
      return;
    }

    const { outW, outH } = computeWsCaptureDimensions(videoEl.videoWidth, videoEl.videoHeight);
    if (fallbackCanvas.width !== outW) fallbackCanvas.width = outW;
    if (fallbackCanvas.height !== outH) fallbackCanvas.height = outH;
    fallbackCtx.imageSmoothingEnabled = true;
    fallbackCtx.imageSmoothingQuality = "medium";
    fallbackCtx.drawImage(videoEl, 0, 0, outW, outH);

    wsState.encoding = true;
    wsState.lastFrameCaptureTime = now;
    const encodeQuality = wsState.jpegQuality;
    const captureGen = sessionGeneration;
    const captureWsGen = wsGeneration;

    fallbackCanvas.toBlob(
      (blob) => {
        if (captureWsGen !== wsGeneration || captureGen !== sessionGeneration) {
          return;
        }
        wsState.encoding = false;
        if (!wsState.active || !ws || ws.readyState !== WebSocket.OPEN) {
          return;
        }
        if (!blob) {
          scheduleNextWsTick(50);
          return;
        }
        if (ws.bufferedAmount > WS_MAX_BUFFERED_BYTES) {
          scheduleNextWsTick(16);
          return;
        }

        ws.send(blob);
        const sendNow = performance.now();
        wsState.inFlight += 1;
        wsState.sentTimes.push(sendNow);
        if (wsState.sentTimes.length > 8) {
          wsState.sentTimes.shift();
        }
        wsState.lastSendTime = sendNow;
        wsState.windowFrames += 1;
        wsState.windowBytes += blob.size;
        wsState.lastOutWidth = outW;
        wsState.lastOutHeight = outH;

        emitWsStatsIfDue(sendNow);

        const nextInterval = 1000 / Math.max(12, wsState.currentFps);
        const remaining = nextInterval - (performance.now() - wsState.lastFrameCaptureTime);
        scheduleNextWsTick(remaining);
      },
      "image/jpeg",
      encodeQuality
    );
  }

  function startWsFallback({ reason = "fallback" } = {}) {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    if (wsState.active) return;

    // Always tear down WebRTC completely before streaming over WS so PC never leaks CPU/bandwidth
    closePeerConnection();

    const selected = getSelectedQuality();
    const adb = isLocalhostAdb();
    const now = performance.now();

    wsGeneration += 1;
    wsState.active = true;
    wsState.encoding = false;
    wsState.inFlight = 0;
    wsState.sentTimes.length = 0;
    wsState.lastSendTime = now;
    wsState.lastAckTime = now;
    wsState.lastFrameCaptureTime = 0;
    wsState.rttMs = 0;
    wsState.jpegQuality = adb ? 0.8 : 0.72;
    wsState.scaleIdx = WS_SCALE_STEPS.length - 1;
    wsState.currentFps = selected.fps || 30;
    wsState.smoothSince = 0;
    wsState.lastAdaptDownAt = 0;
    wsState.lastAdaptUpAt = 0;
    wsState.windowFrames = 0;
    wsState.windowBytes = 0;
    wsState.windowStart = now;
    wsState.lastOutWidth = 0;
    wsState.lastOutHeight = 0;
    activeCodec = "MJPEG";

    setStatus(adb ? "liveAdb" : "liveWs", "live");
    if (reason === "adb") {
      showToast(t().wsAdbToast);
    } else if (reason === "mode") {
      showToast(t().wsModeToast);
    } else {
      showToast(t().wsFallbackToast);
    }

    sendSignal({ type: "ws_config", ack: true });
    sendTransform();
    sendState();
    scheduleNextWsTick(0);
  }

  // --- Signaling, Heartbeat & Resilient Reconnect ---

  function getReconnectDelayMs(attempt) {
    const base = BACKOFF_STEPS_MS[Math.min(attempt, BACKOFF_STEPS_MS.length - 1)];
    const jitter = Math.round(Math.random() * 350);
    return base + jitter;
  }

  function stopHeartbeat() {
    clearInterval(heartbeatTimer);
    heartbeatTimer = null;
  }

  function startHeartbeat(socket, gen) {
    stopHeartbeat();
    lastWsMessageAt = Date.now();
    lastPingSentAt = Date.now();

    heartbeatTimer = setInterval(() => {
      if (gen !== sessionGeneration || socket !== ws || socket.readyState !== WebSocket.OPEN) {
        stopHeartbeat();
        return;
      }
      const now = Date.now();
      if (now - lastWsMessageAt >= HEARTBEAT_TIMEOUT_MS) {
        // Dead / half-open socket detected; tear down immediately and reconnect
        stopHeartbeat();
        stopWsFallback();
        closePeerConnection();
        try {
          socket.onopen = null;
          socket.onmessage = null;
          socket.onerror = null;
          socket.onclose = null;
          socket.close(4001, "Heartbeat timeout");
        } catch (_err) {
          // Ignore close errors
        }
        ws = null;
        statsHud.textContent = "— fps • — ms";
        setStatus("reconnecting", "warn");
        scheduleReconnect(gen, { immediate: true });
        return;
      }
      if (now - lastPingSentAt >= HEARTBEAT_PING_MS) {
        lastPingSentAt = now;
        sendSignal({ type: "ping", ts: now });
      }
    }, 1000);
  }

  function detachAndCloseSocket() {
    if (!ws) return;
    const oldSocket = ws;
    ws = null;
    try {
      oldSocket.onopen = null;
      oldSocket.onmessage = null;
      oldSocket.onerror = null;
      oldSocket.onclose = null;
      if (oldSocket.readyState === WebSocket.OPEN || oldSocket.readyState === WebSocket.CONNECTING) {
        oldSocket.close();
      }
    } catch (_err) {
      // Ignore close errors
    }
  }

  function scheduleReconnect(gen, { immediate = false } = {}) {
    if (gen !== sessionGeneration || terminalCloseReason || !authQuery) return;
    clearTimeout(reconnectTimer);
    const delayMs = immediate ? 150 : getReconnectDelayMs(reconnectAttempt);
    if (!immediate) {
      reconnectAttempt += 1;
    }
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      if (gen !== sessionGeneration || terminalCloseReason || !authQuery) return;
      connectSignaling().catch((err) => {
        setStatus("camError", "error");
        showToast(err.message || t().camError);
        scheduleReconnect(sessionGeneration);
      });
    }, delayMs);
  }

  function startSessionTransport(gen) {
    if (gen !== sessionGeneration || !ws || ws.readyState !== WebSocket.OPEN) return;
    if (transportMode === "ws") {
      startWsFallback({ reason: "mode" });
    } else if (transportMode === "auto" && isLocalhostAdb()) {
      startWsFallback({ reason: "adb" });
    } else {
      startPeerConnection(gen).catch((err) => {
        handleWebRtcFailure(gen, err);
      });
    }
  }

  async function connectSignaling({ resetBackoff = false } = {}) {
    sessionGeneration += 1;
    const gen = sessionGeneration;

    clearTimeout(reconnectTimer);
    reconnectTimer = null;
    stopHeartbeat();
    stopWsFallback();
    closePeerConnection();
    detachAndCloseSocket();

    if (resetBackoff) {
      reconnectAttempt = 0;
      terminalCloseReason = "";
    }

    setStatus("connecting");
    // Reuse live camera track if available; only open hardware if not live
    await ensureCamera();
    if (gen !== sessionGeneration) return;

    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const socket = new WebSocket(`${proto}//${location.host}/ws/signal?${authQuery}`);
    ws = socket;

    socket.onopen = () => {
      if (gen !== sessionGeneration || socket !== ws) {
        try {
          socket.close();
        } catch (_err) {
          // Ignore
        }
        return;
      }
      reconnectAttempt = 0;
      terminalCloseReason = "";
      startHeartbeat(socket, gen);
      sendTransform();
      sendState();
      startSessionTransport(gen);
    };

    socket.onmessage = async (event) => {
      if (gen !== sessionGeneration || socket !== ws) return;
      lastWsMessageAt = Date.now();

      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch (_err) {
        return;
      }

      if (msg.type === "answer" && pc) {
        const answerPeer = pc;
        try {
          await answerPeer.setRemoteDescription(new RTCSessionDescription({ sdp: msg.sdp, type: msg.sdpType }));
        } catch (err) {
          if (gen !== sessionGeneration || answerPeer !== pc || wsState.active) return;
          // If answer could not be applied (e.g. signaling/DTLS mismatch), recreate PC once;
          // otherwise fall back to Adaptive WS (auto) or schedule bounded retry (webrtc).
          if (!pcFreshRetryAttempted) {
            pcFreshRetryAttempted = true;
            startPeerConnection(gen, { isRestart: true }).catch((startErr) => {
              handleWebRtcFailure(gen, startErr);
            });
          } else {
            handleWebRtcFailure(gen, err);
          }
        }
      } else if (msg.type === "ws_config_ack") {
        wsServerCaps = {
          vcamWidth: Number(msg.vcamWidth) || 1280,
          vcamHeight: Number(msg.vcamHeight) || 720,
          vcamFps: Number(msg.vcamFps) || 30,
        };
      } else if (msg.type === "frame_ack") {
        handleWsFrameAck(msg);
      } else if (msg.type === "pong") {
        // Liveness already recorded via lastWsMessageAt
      } else if (msg.type === "control") {
        await handleRemoteControl(msg);
      }
    };

    socket.onclose = (event) => {
      if (gen !== sessionGeneration || socket !== ws) return;
      ws = null;
      stopHeartbeat();
      stopWsFallback();
      closePeerConnection();
      statsHud.textContent = "— fps • — ms";

      if (event.code === 4401) {
        terminalCloseReason = "invalidToken";
        setStatus("invalidToken", "error");
      } else if (event.code === 4000) {
        terminalCloseReason = "superseded";
        setStatus("superseded", "warn");
        showToast(t().supersededToast);
      } else {
        setStatus("reconnecting", "warn");
        scheduleReconnect(gen);
      }
    };
  }

  function setTransportMode(mode, { fromRemote = false } = {}) {
    if (!VALID_TRANSPORTS.has(mode)) return;
    const changed = transportMode !== mode;
    transportMode = mode;
    safeStorageSet(TRANSPORT_STORAGE_KEY, mode);
    syncControlUI();
    sendState();

    if (fromRemote) {
      showToast(t().remoteSynced);
    }

    if (!ws || ws.readyState !== WebSocket.OPEN) return;

    if (mode === "ws") {
      if (!wsState.active) {
        startWsFallback({ reason: "mode" });
      }
    } else if (mode === "webrtc") {
      if (wsState.active || !pc || !isPeerConnected(pc)) {
        stopWsFallback();
        const gen = sessionGeneration;
        startPeerConnection(gen).catch((err) => {
          handleWebRtcFailure(gen, err);
        });
      }
    } else if (mode === "auto") {
      if (isLocalhostAdb()) {
        if (!wsState.active) {
          startWsFallback({ reason: "adb" });
        }
      } else if (wsState.active || !pc) {
        stopWsFallback();
        const gen = sessionGeneration;
        startPeerConnection(gen).catch((err) => {
          handleWebRtcFailure(gen, err);
        });
      } else if (changed && !isPeerConnected(pc)) {
        const gen = sessionGeneration;
        startPeerConnection(gen).catch((err) => {
          handleWebRtcFailure(gen, err);
        });
      }
    }
  }

  async function handleRemoteControl(msg) {
    const action = msg.action;
    if (action === "flip_camera") {
      await handleFlipCamera();
    } else if (action === "set_camera") {
      await handleFlipCamera(msg.facingMode, msg.deviceId);
    } else if (action === "set_quality" && msg.quality) {
      const hasOption = Array.from(qualitySelect.options).some((opt) => opt.value === msg.quality);
      if (hasOption) {
        qualitySelect.value = msg.quality;
        try {
          await acquireCamera({ targetFacing: facingMode, targetDeviceId: currentDeviceId, isSwitch: false });
          showToast(t().remoteSynced);
        } catch (err) {
          showToast(err.message || t().camError);
        }
      }
    } else if (action === "set_transport" && msg.mode) {
      setTransportMode(String(msg.mode), { fromRemote: true });
    } else if (action === "set_transform") {
      if (msg.rotation != null) rotation = Number(msg.rotation) % 360;
      if (msg.mirror != null) mirror = Boolean(msg.mirror);
      if (msg.paused != null) paused = Boolean(msg.paused);
      applyPreviewTransform();
      syncControlUI();
      sendState();
    } else if (action === "set_dim") {
      dimmed = Boolean(msg.dimmed);
      syncControlUI();
      if (dimmed) requestWakeLock();
      sendState();
    } else if (action === "request_state") {
      sendState();
    }
  }

  // --- Visibility & Network Recovery (iOS Safari / Hotspot Polish) ---

  document.addEventListener("visibilitychange", async () => {
    if (document.visibilityState !== "visible" || !authQuery) return;
    requestWakeLock();

    const liveTrack = getLiveVideoTrack();
    if (!liveTrack) {
      try {
        await ensureCamera();
      } catch (err) {
        setStatus("camError", "error");
        showToast(err.message || t().camError);
        return;
      }
    } else if (videoEl.paused && typeof videoEl.play === "function") {
      videoEl.play().catch(() => {});
    }

    if (terminalCloseReason) return;

    const wsDeadOrStalled =
      !ws ||
      ws.readyState === WebSocket.CLOSED ||
      ws.readyState === WebSocket.CLOSING ||
      (ws.readyState === WebSocket.OPEN && Date.now() - lastWsMessageAt > 6000);

    if (wsDeadOrStalled) {
      connectSignaling({ resetBackoff: true }).catch((err) => {
        setStatus("camError", "error");
        showToast(err.message || t().camError);
      });
    } else if (ws.readyState === WebSocket.OPEN) {
      lastPingSentAt = Date.now();
      sendSignal({ type: "ping", ts: lastPingSentAt });
    }
  });

  window.addEventListener("online", () => {
    if (!authQuery || terminalCloseReason) return;
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      connectSignaling({ resetBackoff: true }).catch((err) => {
        setStatus("camError", "error");
        showToast(err.message || t().camError);
      });
    }
  });

  // --- UI Event Listeners ---

  // Tap-to-focus
  videoStage.addEventListener("click", async (e) => {
    if (e.target.closest("button")) return;

    const rect = videoStage.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width;
    const y = (e.clientY - rect.top) / rect.height;

    focusRing.style.left = `${e.clientX - rect.left}px`;
    focusRing.style.top = `${e.clientY - rect.top}px`;
    focusRing.classList.add("hidden");
    void focusRing.offsetWidth;
    focusRing.classList.remove("hidden");
    setTimeout(() => focusRing.classList.add("hidden"), 650);

    const track = localStream && localStream.getVideoTracks()[0];
    if (!track || typeof track.getCapabilities !== "function") {
      return;
    }
    const caps = track.getCapabilities();
    if (caps && caps.pointsOfInterest) {
      try {
        await track.applyConstraints({
          advanced: [{ focusMode: "manual", pointsOfInterest: [{ x, y }] }],
        });
        showToast(t().focusUpdated);
      } catch (_err) {
        showToast(t().autoFocusActive);
      }
    }
  });

  transportButtons.forEach((btn) => {
    if (!btn) return;
    btn.addEventListener("click", () => {
      setTransportMode(btn.dataset.transport);
    });
  });

  qualitySelect.addEventListener("change", () => {
    acquireCamera({ targetFacing: facingMode, targetDeviceId: currentDeviceId, isSwitch: false }).catch((err) =>
      showToast(err.message || t().camError)
    );
  });

  flipCamBtn.addEventListener("click", () => {
    handleFlipCamera();
  });

  rotateBtn.addEventListener("click", () => {
    rotation = (rotation + 90) % 360;
    applyPreviewTransform();
    syncControlUI();
    sendTransform();
    sendState();
  });

  mirrorBtn.addEventListener("click", () => {
    mirror = !mirror;
    applyPreviewTransform();
    syncControlUI();
    sendTransform();
    sendState();
  });

  pauseBtn.addEventListener("click", () => {
    paused = !paused;
    syncControlUI();
    sendTransform();
    sendState();
  });

  dimBtn.addEventListener("click", () => {
    dimmed = true;
    syncControlUI();
    requestWakeLock();
    sendState();
  });

  dimOverlay.addEventListener("click", () => {
    dimmed = false;
    syncControlUI();
    sendState();
  });

  async function bootWithAuth(query) {
    authQuery = query;
    pinScreen.classList.add("hidden");
    cameraScreen.classList.remove("hidden");
    requestWakeLock();
    try {
      await connectSignaling({ resetBackoff: true });
    } catch (err) {
      setStatus("camError", "error");
      showToast(err.message || t().camError);
    }
  }

  async function submitPin() {
    const pin = pinInput.value.trim();
    if (!pin) return;
    pinError.classList.add("hidden");
    try {
      const res = await fetch("/api/auth/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin }),
      });
      if (res.ok) {
        bootWithAuth(`pin=${encodeURIComponent(pin)}`);
      } else {
        pinError.textContent = t().invalidPin;
        pinError.classList.remove("hidden");
      }
    } catch (_err) {
      pinError.textContent = t().disconnected;
      pinError.classList.remove("hidden");
    }
  }

  pinSubmitBtn.addEventListener("click", submitPin);
  pinInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      submitPin();
    }
  });

  // Entrypoint
  applyTranslations();
  const params = new URLSearchParams(location.search);
  const token = params.get("token");
  if (token) {
    bootWithAuth(`token=${encodeURIComponent(token)}`);
  } else {
    pinScreen.classList.remove("hidden");
  }
})();
