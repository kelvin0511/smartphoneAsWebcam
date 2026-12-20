(function () {
  const I18N = {
    en: {
      pageTitle: "PhoneCam — Mobile Camera",
      langBtn: "繁中",
      pinAria: "6-digit pairing PIN",
      qualityAria: "Resolution and FPS",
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
      disconnected: "Disconnected",
      reconnecting: "Reconnecting...",
      invalidToken: "Invalid Token / PIN",
      camError: "Camera Error",
      wsFallbackToast: "Switched to WebSocket stream (firewall/hotspot safe)",
      focusUpdated: "Focus updated",
      autoFocusActive: "Auto-focus active",
      remoteSynced: "Updated from PC dashboard",
    },
    "zh-Hant": {
      pageTitle: "PhoneCam — 手機攝影機",
      langBtn: "EN",
      pinAria: "6 位數配對 PIN 碼",
      qualityAria: "解析度與幀率",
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
      disconnected: "已斷線",
      reconnecting: "重新連線中...",
      invalidToken: "權杖或 PIN 碼無效",
      camError: "相機錯誤",
      wsFallbackToast: "已切換至 WebSocket 串流（防火牆／熱點相容）",
      focusUpdated: "已更新對焦",
      autoFocusActive: "自動對焦運作中",
      remoteSynced: "已由電腦控制台更新",
    },
  };

  function detectLang() {
    const saved = localStorage.getItem("phonecam_lang");
    if (saved && I18N[saved]) return saved;
    const nav = (navigator.language || "").toLowerCase();
    return nav.startsWith("zh") ? "zh-Hant" : "en";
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
  let rotation = 90;
  let mirror = false;
  let paused = false;
  let dimmed = false;
  let wakeLock = null;
  let lastBytesSent = 0;
  let lastStatsTime = 0;
  let statsTimer = null;
  let webrtcFallbackTimer = null;
  let wsFallbackTimer = null;
  let wsFallbackActive = false;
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

  function syncControlUI() {
    const dict = t();
    rotateBtn.textContent = dict.rotate(rotation);
    mirrorBtn.textContent = mirror ? dict.mirrorOn : dict.mirrorOff;
    mirrorBtn.classList.toggle("active", mirror);
    pauseBtn.textContent = paused ? dict.resume : dict.pause;
    pauseBtn.classList.toggle("danger", paused);
    pausedOverlay.classList.toggle("hidden", !paused);
    dimOverlay.classList.toggle("hidden", !dimmed);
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
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      if (dict[key]) el.textContent = dict[key];
    });
    statusBadge.textContent = dict[statusKey] || statusBadge.textContent;
    syncControlUI();
  }

  function toggleLang() {
    currentLang = currentLang === "en" ? "zh-Hant" : "en";
    localStorage.setItem("phonecam_lang", currentLang);
    applyTranslations();
  }

  pinLangBtn.addEventListener("click", toggleLang);
  camLangBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    toggleLang();
  });

  function stopWsFallback() {
    wsFallbackActive = false;
    clearTimeout(webrtcFallbackTimer);
    clearInterval(wsFallbackTimer);
    webrtcFallbackTimer = null;
    wsFallbackTimer = null;
  }

  function startWsFallback() {
    if (wsFallbackActive || !ws || ws.readyState !== WebSocket.OPEN) return;
    wsFallbackActive = true;
    clearInterval(statsTimer);
    setStatus("liveWs", "live");
    showToast(t().wsFallbackToast);
    sendTransform();
    sendState();

    let sending = false;
    let frameCount = 0;
    let bytesCount = 0;
    let winStart = performance.now();

    const [, , targetFps] = qualitySelect.value.split("x").map(Number);
    const intervalMs = Math.max(16, Math.round(1000 / Math.min(targetFps || 30, 30)));

    wsFallbackTimer = setInterval(() => {
      if (!wsFallbackActive || !ws || ws.readyState !== WebSocket.OPEN) {
        stopWsFallback();
        return;
      }
      if (sending || paused || videoEl.readyState < 2 || videoEl.videoWidth === 0) {
        return;
      }
      if (ws.bufferedAmount > 512 * 1024) {
        return; // Backpressure guard
      }

      if (fallbackCanvas.width !== videoEl.videoWidth) fallbackCanvas.width = videoEl.videoWidth;
      if (fallbackCanvas.height !== videoEl.videoHeight) fallbackCanvas.height = videoEl.videoHeight;
      fallbackCtx.drawImage(videoEl, 0, 0);
      sending = true;
      fallbackCanvas.toBlob(
        (blob) => {
          sending = false;
          if (!blob || !wsFallbackActive || !ws || ws.readyState !== WebSocket.OPEN) return;
          ws.send(blob);
          frameCount += 1;
          bytesCount += blob.size;

          const now = performance.now();
          const dt = (now - winStart) / 1000;
          if (dt >= 1.0) {
            const fps = Math.round(frameCount / dt);
            const kbps = Math.round((bytesCount * 8) / (dt * 1000));
            statsHud.textContent = `${videoEl.videoHeight}p ${fps} fps • ${kbps} kbps`;
            frameCount = 0;
            bytesCount = 0;
            winStart = now;
          }
        },
        "image/jpeg",
        0.8
      );
    }, intervalMs);
  }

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
      cameras: availableCameras.map((c) => ({
        id: c.deviceId,
        label: c.label || "",
        facingMode: detectFacingFromLabel(c.label || ""),
      })),
    });
  }

  async function requestWakeLock() {
    if ("wakeLock" in navigator) {
      try {
        wakeLock = await navigator.wakeLock.request("screen");
      } catch (_err) {
        // Ignore if battery saver / browser denies wake lock
      }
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

  function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function stopLocalStream() {
    if (!localStream) return;
    localStream.getTracks().forEach((track) => {
      try {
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

  async function attachNewStream(newStream, fallbackFacing) {
    const newTrack = newStream.getVideoTracks()[0];
    if (!newTrack) {
      newStream.getTracks().forEach((tr) => tr.stop());
      throw new Error(t().switchCamFailed);
    }

    stopLocalStream();
    localStream = newStream;
    videoEl.srcObject = localStream;
    if (typeof videoEl.play === "function") {
      videoEl.play().catch(() => {});
    }

    const settings = typeof newTrack.getSettings === "function" ? newTrack.getSettings() : {};
    await refreshCameraList();
    currentDeviceId = settings.deviceId || currentDeviceId;
    currentCameraLabel = newTrack.label || "";
    facingMode = inferTrackFacing(newTrack, fallbackFacing);

    const sender = getActiveVideoSender();
    if (sender && typeof sender.replaceTrack === "function") {
      videoSender = sender;
      await sender.replaceTrack(newTrack);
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
          const settings = candidateTrack && typeof candidateTrack.getSettings === "function" ? candidateTrack.getSettings() : {};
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

  async function startWebRTC() {
    stopWsFallback();
    setStatus("connecting");

    const track = await acquireCamera({ targetFacing: facingMode, isSwitch: false });

    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${proto}//${location.host}/ws/signal?${authQuery}`);

    ws.onopen = async () => {
      pc = new RTCPeerConnection({ iceServers: [] });
      const activeTrack = (localStream && localStream.getVideoTracks()[0]) || track;
      videoSender = pc.addTrack(activeTrack, localStream);

      pc.onicecandidate = (event) => {
        if (event.candidate) {
          sendSignal({ type: "ice", candidate: event.candidate.toJSON() });
        }
      };

      pc.onconnectionstatechange = () => {
        if (!pc) return;
        if (pc.connectionState === "connected") {
          stopWsFallback();
          setStatus("live", "live");
          sendTransform();
          sendState();
        } else if (pc.connectionState === "failed") {
          startWsFallback();
        } else if (pc.connectionState === "disconnected" && !wsFallbackActive) {
          setStatus("disconnected", "error");
        }
      };

      // If WebRTC UDP ICE cannot connect within 3.5s (e.g., iPhone Hotspot mDNS or Windows Firewall),
      // automatically switch to binary WebSocket frame streaming over the open WSS connection.
      webrtcFallbackTimer = setTimeout(() => {
        if (pc && pc.connectionState !== "connected" && !wsFallbackActive) {
          startWsFallback();
        }
      }, 3500);

      const offer = await pc.createOffer();
      await pc.setLocalDescription(offer);
      sendSignal({
        type: "offer",
        sdp: pc.localDescription.sdp,
        sdpType: pc.localDescription.type,
      });

      sendState();
      startStatsLoop();
    };

    ws.onmessage = async (event) => {
      const msg = JSON.parse(event.data);
      if (msg.type === "answer" && pc) {
        await pc.setRemoteDescription(new RTCSessionDescription({ sdp: msg.sdp, type: msg.sdpType }));
      } else if (msg.type === "control") {
        await handleRemoteControl(msg);
      }
    };

    ws.onclose = (event) => {
      clearInterval(statsTimer);
      stopWsFallback();
      videoSender = null;
      if (event.code === 4401) {
        setStatus("invalidToken", "error");
      } else {
        setStatus("reconnecting");
        setTimeout(() => {
          if (pc) {
            pc.close();
            pc = null;
          }
          startWebRTC().catch(console.error);
        }, 2000);
      }
    };
  }

  function startStatsLoop() {
    clearInterval(statsTimer);
    lastBytesSent = 0;
    lastStatsTime = performance.now();

    statsTimer = setInterval(async () => {
      if (!pc) return;
      try {
        const report = await pc.getStats();
        let fps = 0;
        let width = 0;
        let height = 0;
        let bitrateKbps = 0;
        let rttMs = 0;

        report.forEach((stat) => {
          if (stat.type === "outbound-rtp" && stat.kind === "video") {
            fps = stat.framesPerSecond || 0;
            width = stat.frameWidth || 0;
            height = stat.frameHeight || 0;
            const now = performance.now();
            const dt = (now - lastStatsTime) / 1000;
            if (lastBytesSent > 0 && dt > 0) {
              bitrateKbps = ((stat.bytesSent - lastBytesSent) * 8) / (dt * 1000);
            }
            lastBytesSent = stat.bytesSent || 0;
            lastStatsTime = now;
          }
          if (stat.type === "candidate-pair" && stat.state === "succeeded" && stat.currentRoundTripTime != null) {
            rttMs = stat.currentRoundTripTime * 1000;
          }
        });

        const resLabel = width > 0 ? `${height}p ` : "";
        statsHud.textContent = `${resLabel}${Math.round(fps)} fps • ${Math.round(bitrateKbps)} kbps`;
        sendSignal({ type: "stats", bitrateKbps, rttMs });
      } catch (_err) {
        // Ignore transient getStats errors
      }
    }, 1000);
  }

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
      await startWebRTC();
    } catch (err) {
      setStatus("camError", "error");
      showToast(err.message || t().camError);
    }
  }

  async function submitPin() {
    const pin = pinInput.value.trim();
    if (!pin) return;
    pinError.classList.add("hidden");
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
