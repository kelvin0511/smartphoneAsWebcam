(function () {
  const I18N = {
    en: {
      pageTitle: "PhoneCam — PC Dashboard",
      badge: "Wi-Fi & USB Smartphone Webcam",
      langBtn: "繁體中文",
      tabListAria: "Connection method",
      tabWifi: "Wi-Fi / LAN",
      tabUsb: "USB Cable",
      step1Title: "1. Connect Your Phone",
      step1Desc: "Scan this QR code with your iPhone or Android camera on the same Wi-Fi network.",
      ifaceLabel: "Network Interface",
      ifacePrimary: "Primary",
      ifaceUsb: "USB",
      copy: "Copy",
      copied: "Copied!",
      pinLabel: "Manual Pairing PIN:",
      httpsHint:
        '<strong>First-time HTTPS notice:</strong> Because this runs 100% locally without internet, tap <em>"Advanced → Proceed"</em> (Android Chrome) or <em>"Show Details → Visit this website"</em> (iPhone Safari).',
      usbIntro: "Connect directly with a USB cable for lower latency and no Wi-Fi required.",
      usbAndroidTitle: "Android (ADB USB Forwarding)",
      usbAndroidDesc:
        "Enable USB debugging on your Android phone, connect via USB, then click Enable USB Reverse (or run the command below) and open the URL in Chrome.",
      adbChecking: "Checking...",
      adbNotInstalled: "ADB not installed",
      adbNoDevice: "No USB device",
      adbUnauthorized: "Authorize on phone",
      adbReady: (n) => `${n} device(s) ready`,
      adbActive: "Forwarding active",
      adbEnableBtn: "Enable USB Reverse",
      refresh: "Refresh",
      usbTetherTitle: "iPhone / Android (USB Tethering)",
      usbTetherDesc:
        "Turn on USB Hotspot (iPhone: Personal Hotspot via USB) or USB Tethering (Android). Then pick the detected USB network interface below or in the Wi-Fi / LAN tab.",
      usbNoTether: "No USB tethering subnet detected yet.",
      iosUsbTitle: "iPhone (USB cable + PhoneCam app)",
      iosUsbDesc:
        "Works like Camo or EpocCam: no hotspot and no Wi-Fi, so your PC keeps its normal internet. Install the free PhoneCam iOS app, plug in the cable, tap Trust, then open the app.",
      iosGetApp: "Get the PhoneCam iOS app",
      iosPillConnected: "Connected",
      iosPillOpenApp: "Open the app",
      iosPillNoDevice: "No iPhone",
      iosPillNoService: "Apple USB service missing",
      iosDetailConnected: (serial) => `Streaming over USB${serial ? ` (${serial})` : ""}.`,
      iosDetailOpenApp: "iPhone detected. Open the PhoneCam app on the phone and keep the screen on.",
      iosDetailNoDevice: "Plug in your iPhone with a USB cable and tap Trust on the phone.",
      iosDetailNoService:
        "Install the Apple Devices app (Microsoft Store) or iTunes so Windows can talk to your iPhone over USB. On Linux install usbmuxd.",
      useThisIp: "Use",
      adbMsg_adb_not_found: "ADB executable not found. Install Android Platform-Tools or use USB Tethering instead.",
      adbMsg_adb_unauthorized: "Please unlock your phone and tap Allow on the USB debugging prompt.",
      adbMsg_adb_no_device: "No Android device detected over USB. Check the cable and USB debugging setting.",
      adbMsg_adb_reverse_ready: (port, serial) => `USB forwarding active on port ${port}${serial ? ` (${serial})` : ""}. Open the localhost URL on your phone.`,
      adbMsg_adb_failed: (detail) => `ADB reverse failed: ${detail}`,
      step2Title: "2. Virtual Webcam & Stream",
      statRes: "Incoming Resolution",
      statFps: "Live FPS",
      statBitrate: "Bitrate",
      statRtt: "Latency (RTT)",
      statFrames: "Frames Received",
      statTransform: "Transform",
      usageTitle: "Using in Zoom / Discord / OBS",
      usageDesc: (dev) =>
        `Select <strong>${dev}</strong> as your camera input in Zoom, Microsoft Teams, Discord, Google Meet, or OBS Studio.`,
      step3Title: "3. Remote Camera Controls",
      controlDesc: "Control your phone camera directly from this webpage. Changes sync immediately with the phone.",
      controlOnline: "Phone synced",
      controlOffline: "Transform ready • Phone offline",
      ctrlCamera: "Camera Lens",
      ctrlQuality: "Resolution & FPS",
      ctrlRotate: "Rotation",
      ctrlQuick: "Quick Actions",
      camFront: "Front Cam ⇄",
      camBack: "Back Cam ⇄",
      camAuto: "Default Camera",
      camLabelFront: "Front",
      camLabelBack: "Back",
      mirrorOn: "Mirror: On",
      mirrorOff: "Mirror: Off",
      pause: "Pause",
      resume: "Resume",
      dimOn: "Wake Screen",
      dimOff: "Dim Screen",
      controlSent: "Control command sent to phone.",
      controlSaved: "Transform updated (applies to stream).",
      controlError: "Failed to send control command.",
      waiting: "Waiting for phone...",
      connected: "Phone Connected",
      paused: "Connected (Paused)",
      mirrored: "Mirrored",
      activeCam: (name, w, h, fps) => `Active: ${name} (${w}×${h} @ ${fps}fps)`,
      obsWarning:
        "Using 'OBS Virtual Camera'. To add your phone as a new webcam source inside OBS Studio, install UnityCapture (https://github.com/schellingb/UnityCapture).",
      vcamOpenFailed: (detail) =>
        `Could not open virtual camera (${detail}). On Windows, install UnityCapture (recommended for OBS input) or OBS Studio.`,
      vcamUnavail: "Virtual camera unavailable.",
      loadingQr: "Loading QR...",
      checkingVcam: "Checking virtual camera...",
    },
    "zh-Hant": {
      pageTitle: "PhoneCam — 電腦控制台",
      badge: "Wi-Fi／USB 手機攝影機",
      langBtn: "English",
      tabListAria: "連線方式",
      tabWifi: "Wi-Fi / 區網",
      tabUsb: "USB 連接線",
      step1Title: "1. 連接您的手機",
      step1Desc: "請在同一個 Wi-Fi 網路下，使用 iPhone 或 Android 相機掃描此 QR Code。",
      ifaceLabel: "網路介面",
      ifacePrimary: "主要",
      ifaceUsb: "USB",
      copy: "複製",
      copied: "已複製！",
      pinLabel: "手動配對 PIN 碼：",
      httpsHint:
        "<strong>首次連線 HTTPS 提示：</strong>因本程式完全於區域網路離線執行，手機瀏覽器首次開啟時請點擊<em>「進階 → 繼續前往」</em>（Android Chrome）或<em>「顯示詳細資訊 → 參訪此網站」</em>（iPhone Safari）。",
      usbIntro: "使用 USB 連接線直連，可降低延遲且不需 Wi-Fi 網路。",
      usbAndroidTitle: "Android（ADB USB 轉發）",
      usbAndroidDesc:
        "請先在 Android 手機開啟「USB 偵錯」並接上 USB 線，接著點擊「啟用 USB 轉發」（或手動執行下方指令），再於手機 Chrome 開啟下方網址。",
      adbChecking: "檢查中...",
      adbNotInstalled: "未安裝 ADB",
      adbNoDevice: "未偵測到 USB 裝置",
      adbUnauthorized: "請在手機上允許授權",
      adbReady: (n) => `已偵測 ${n} 台裝置`,
      adbActive: "USB 轉發已啟用",
      adbEnableBtn: "啟用 USB 轉發",
      refresh: "重新整理",
      usbTetherTitle: "iPhone / Android（USB 網路共享）",
      usbTetherDesc:
        "開啟 USB 熱點（iPhone：個人熱點透過 USB 連接）或 Android「USB 網路共享」，再從下方或「Wi-Fi / 區網」分頁選擇偵測到的 USB 介面網址。",
      usbNoTether: "目前尚未偵測到 USB 網路共享介面。",
      iosUsbTitle: "iPhone（USB 連接線 + PhoneCam App）",
      iosUsbDesc:
        "與 Camo、EpocCam 相同的做法：不需要熱點也不需要 Wi-Fi，電腦可繼續使用原本的網路。請安裝免費的 PhoneCam iOS App，接上傳輸線並點選「信任」，再開啟 App。",
      iosGetApp: "取得 PhoneCam iOS App",
      iosPillConnected: "已連線",
      iosPillOpenApp: "請開啟 App",
      iosPillNoDevice: "未偵測到 iPhone",
      iosPillNoService: "缺少 Apple USB 服務",
      iosDetailConnected: (serial) => `正透過 USB 傳輸影像${serial ? `（${serial}）` : ""}。`,
      iosDetailOpenApp: "已偵測到 iPhone，請在手機開啟 PhoneCam App 並保持螢幕開啟。",
      iosDetailNoDevice: "請用 USB 線連接 iPhone，並在手機上點選「信任」。",
      iosDetailNoService:
        "請安裝 Apple Devices（Microsoft Store）或 iTunes，讓 Windows 能透過 USB 與 iPhone 溝通；Linux 請安裝 usbmuxd。",
      useThisIp: "使用",
      adbMsg_adb_not_found: "找不到 ADB 執行檔，請安裝 Android Platform-Tools，或改用「USB 網路共享」。",
      adbMsg_adb_unauthorized: "請解鎖手機螢幕，並在「允許 USB 偵錯」視窗點擊允許。",
      adbMsg_adb_no_device: "未偵測到透過 USB 連接的 Android 裝置，請確認傳輸線與 USB 偵錯設定。",
      adbMsg_adb_reverse_ready: (port, serial) => `已啟用連接埠 ${port} 的 USB 轉發${serial ? `（${serial}）` : ""}，請在手機開啟下方 localhost 網址。`,
      adbMsg_adb_failed: (detail) => `ADB 轉發失敗：${detail}`,
      step2Title: "2. 虛擬攝影機與串流狀態",
      statRes: "輸入解析度",
      statFps: "即時幀率 (FPS)",
      statBitrate: "位元率",
      statRtt: "網路延遲 (RTT)",
      statFrames: "已接收影格數",
      statTransform: "畫面轉換",
      usageTitle: "在 OBS / Zoom / Discord 中使用",
      usageDesc: (dev) =>
        `請在 OBS Studio（視訊擷取裝置）、Zoom、Microsoft Teams、Discord 或 Google Meet 中選擇 <strong>${dev}</strong> 作為攝影機來源。`,
      step3Title: "3. 網頁遠端控制",
      controlDesc: "直接從此網頁控制手機攝影機，設定會即時同步至手機端。",
      controlOnline: "手機已同步連線",
      controlOffline: "畫面設定就緒 • 手機未連線",
      ctrlCamera: "攝影機鏡頭",
      ctrlQuality: "解析度與幀率",
      ctrlRotate: "畫面旋轉",
      ctrlQuick: "快速操作",
      camFront: "前鏡頭 ⇄",
      camBack: "後鏡頭 ⇄",
      camAuto: "預設鏡頭",
      camLabelFront: "前鏡頭",
      camLabelBack: "後鏡頭",
      mirrorOn: "鏡像：開",
      mirrorOff: "鏡像：關",
      pause: "暫停",
      resume: "繼續",
      dimOn: "喚醒螢幕",
      dimOff: "省電暗屏",
      controlSent: "已將控制指令同步至手機。",
      controlSaved: "已更新畫面轉換設定。",
      controlError: "無法傳送控制指令。",
      waiting: "等待手機連線中...",
      connected: "手機已連線",
      paused: "已連線（已暫停）",
      mirrored: "已鏡像",
      activeCam: (name, w, h, fps) => `運作中：${name} (${w}×${h} @ ${fps}fps)`,
      obsWarning:
        "目前使用「OBS Virtual Camera」。若想在 OBS Studio 內將手機新增為獨立視訊擷取裝置，建議安裝 UnityCapture（https://github.com/schellingb/UnityCapture）。",
      vcamOpenFailed: (detail) =>
        `無法開啟虛擬攝影機（${detail}）。在 Windows 上請安裝 UnityCapture（推薦用於 OBS 來源）或 OBS Studio。`,
      vcamUnavail: "虛擬攝影機無法使用。",
      loadingQr: "載入 QR Code 中...",
      checkingVcam: "檢查虛擬攝影機中...",
    },
  };

  function detectLang() {
    const saved = localStorage.getItem("phonecam_lang");
    if (saved && I18N[saved]) return saved;
    const nav = (navigator.language || "").toLowerCase();
    return nav.startsWith("zh") ? "zh-Hant" : "en";
  }

  let currentLang = detectLang();
  let lastStats = null;
  let lastVcam = null;
  let lastUsb = null;
  let currentPort = 8443;
  let phoneConnected = false;
  let dashboardWs = null;
  let selectedIfaceIp = "";

  const tablist = document.getElementById("conn-tablist");
  const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));
  const panels = tabs.map((tab) => document.querySelector(`[aria-labelledby="${tab.id}"]`));

  const qrContainer = document.getElementById("qr-container");
  const phoneUrlInput = document.getElementById("phone-url");
  const copyBtn = document.getElementById("copy-url-btn");
  const pairingPin = document.getElementById("pairing-pin");
  const ifaceRow = document.getElementById("iface-row");
  const ifaceSelect = document.getElementById("iface-select");

  const adbStatusPill = document.getElementById("adb-status-pill");
  const adbCmdInput = document.getElementById("adb-cmd-input");
  const copyAdbBtn = document.getElementById("copy-adb-btn");
  const adbEnableBtn = document.getElementById("adb-enable-btn");
  const usbRefreshBtn = document.getElementById("usb-refresh-btn");
  const adbFeedback = document.getElementById("adb-feedback");
  const usbQrContainer = document.getElementById("usb-qr-container");
  const usbPhoneUrlInput = document.getElementById("usb-phone-url");
  const copyUsbUrlBtn = document.getElementById("copy-usb-url-btn");
  const usbIfaceList = document.getElementById("usb-iface-list");
  const iosStatusPill = document.getElementById("ios-status-pill");
  const iosUsbDetail = document.getElementById("ios-usb-detail");

  const vcamBanner = document.getElementById("vcam-banner");
  const connectionPill = document.getElementById("connection-pill");
  const langToggleBtn = document.getElementById("lang-toggle-btn");
  const httpsHint = document.getElementById("https-hint");
  const usageDesc = document.getElementById("usage-desc");

  const statRes = document.getElementById("stat-res");
  const statFps = document.getElementById("stat-fps");
  const statBitrate = document.getElementById("stat-bitrate");
  const statRtt = document.getElementById("stat-rtt");
  const statFrames = document.getElementById("stat-frames");
  const statTransform = document.getElementById("stat-transform");

  const controlStatus = document.getElementById("control-status");
  const ctrlFlipBtn = document.getElementById("ctrl-flip-btn");
  const ctrlCameraSelect = document.getElementById("ctrl-camera-select");
  const ctrlQualitySelect = document.getElementById("ctrl-quality-select");
  const ctrlRotateButtons = Array.from(document.querySelectorAll("#ctrl-rotate-group .seg-btn"));
  const ctrlMirrorBtn = document.getElementById("ctrl-mirror-btn");
  const ctrlPauseBtn = document.getElementById("ctrl-pause-btn");
  const ctrlDimBtn = document.getElementById("ctrl-dim-btn");
  const controlToast = document.getElementById("control-toast");

  function t() {
    return I18N[currentLang];
  }

  function showInlineMessage(el, msg, kind = "") {
    el.textContent = msg;
    el.className = kind ? `usb-feedback ${kind}` : "usb-feedback";
    el.classList.remove("hidden");
    clearTimeout(el._timer);
    if (el === controlToast) {
      el._timer = setTimeout(() => el.classList.add("hidden"), 2200);
    }
  }

  async function copyText(text, btn) {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
    } catch (_err) {
      const tmp = document.createElement("textarea");
      tmp.value = text;
      document.body.appendChild(tmp);
      tmp.select();
      document.execCommand("copy");
      tmp.remove();
    }
    btn.textContent = t().copied;
    setTimeout(() => {
      btn.textContent = t().copy;
    }, 1500);
  }

  // Accessible tabs with roving tabindex + hidden="until-found" sync
  function selectTab(targetTab, moveFocus = false) {
    tabs.forEach((tab, idx) => {
      const active = tab === targetTab;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      const panel = panels[idx];
      if (active) {
        panel.removeAttribute("hidden");
      } else {
        panel.hidden = "until-found";
      }
    });
    if (moveFocus) {
      targetTab.focus();
    }
    targetTab.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => selectTab(tab));
    tab.addEventListener("keydown", (e) => {
      let nextIdx = index;
      if (e.key === "ArrowRight") nextIdx = (index + 1) % tabs.length;
      else if (e.key === "ArrowLeft") nextIdx = (index - 1 + tabs.length) % tabs.length;
      else if (e.key === "Home") nextIdx = 0;
      else if (e.key === "End") nextIdx = tabs.length - 1;
      else return;
      e.preventDefault();
      selectTab(tabs[nextIdx], true);
    });
  });

  panels.forEach((panel, idx) => {
    panel.addEventListener("beforematch", () => selectTab(tabs[idx]));
  });

  function applyTranslations() {
    const dict = t();
    document.documentElement.lang = currentLang;
    document.title = dict.pageTitle;
    langToggleBtn.textContent = dict.langBtn;
    tablist.setAttribute("aria-label", dict.tabListAria);
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      if (dict[key]) el.textContent = dict[key];
    });
    httpsHint.innerHTML = dict.httpsHint;
    const devName = (lastVcam && lastVcam.device_name) || "SmartphoneWebcam";
    usageDesc.innerHTML = dict.usageDesc(devName);
    renderVcamBanner();
    renderUsbSection();
    updateStats(lastStats);
  }

  function renderVcamBanner() {
    const dict = t();
    if (!lastVcam) {
      vcamBanner.className = "vcam-banner";
      vcamBanner.textContent = dict.checkingVcam;
      return;
    }
    if (!lastVcam.is_ready) {
      vcamBanner.className = "vcam-banner error";
      if (lastVcam.error_code === "open_failed" && lastVcam.error_detail) {
        vcamBanner.textContent = dict.vcamOpenFailed(lastVcam.error_detail);
      } else {
        vcamBanner.textContent = lastVcam.error_message || dict.vcamUnavail;
      }
    } else if (lastVcam.warning_message || lastVcam.warning_code) {
      vcamBanner.className = "vcam-banner warn";
      vcamBanner.textContent =
        lastVcam.warning_code === "obs_unitycapture_hint"
          ? dict.obsWarning
          : lastVcam.warning_message;
    } else {
      vcamBanner.className = "vcam-banner";
      vcamBanner.textContent = dict.activeCam(
        lastVcam.device_name,
        lastVcam.width,
        lastVcam.height,
        lastVcam.fps
      );
    }
  }

  function applySelectedInterface(ip) {
    if (!lastUsb || !Array.isArray(lastUsb.interfaces)) return;
    const found =
      lastUsb.interfaces.find((entry) => entry.ip === ip) ||
      lastUsb.interfaces.find((entry) => entry.is_primary) ||
      lastUsb.interfaces[0];
    if (!found) return;
    selectedIfaceIp = found.ip;
    qrContainer.innerHTML = found.qr_svg;
    phoneUrlInput.value = found.phone_url;
    ifaceSelect.value = found.ip;
  }

  function renderUsbSection() {
    const dict = t();
    if (!lastUsb) {
      usbQrContainer.textContent = dict.loadingQr;
      return;
    }

    // Network interface selector on Wi-Fi / LAN tab
    const interfaces = lastUsb.interfaces || [];
    if (interfaces.length > 1) {
      ifaceRow.classList.remove("hidden");
      ifaceSelect.innerHTML = "";
      interfaces.forEach((entry) => {
        const opt = document.createElement("option");
        opt.value = entry.ip;
        const tags = [];
        if (entry.is_primary) tags.push(dict.ifacePrimary);
        if (entry.is_likely_usb) tags.push(dict.ifaceUsb);
        opt.textContent = tags.length > 0 ? `${entry.ip} (${tags.join(", ")})` : entry.ip;
        ifaceSelect.appendChild(opt);
      });
      applySelectedInterface(selectedIfaceIp);
    } else {
      ifaceRow.classList.add("hidden");
    }

    // USB localhost QR & URL
    usbQrContainer.innerHTML = lastUsb.usb_qr_svg || "";
    usbPhoneUrlInput.value = lastUsb.usb_phone_url || "";
    adbCmdInput.value = lastUsb.adb_command || `adb reverse tcp:${currentPort} tcp:${currentPort}`;

    // ADB status pill
    const devices = lastUsb.adb_devices || [];
    const readyDevices = devices.filter((d) => d.state === "device");
    const unauthDevices = devices.filter((d) => d.state === "unauthorized");

    if (lastUsb.adb_reverse_active && readyDevices.length > 0) {
      adbStatusPill.textContent = dict.adbActive;
      adbStatusPill.className = "mini-pill ok";
    } else if (!lastUsb.adb_available) {
      adbStatusPill.textContent = dict.adbNotInstalled;
      adbStatusPill.className = "mini-pill warn";
    } else if (readyDevices.length > 0) {
      adbStatusPill.textContent = dict.adbReady(readyDevices.length);
      adbStatusPill.className = "mini-pill ok";
    } else if (unauthDevices.length > 0) {
      adbStatusPill.textContent = dict.adbUnauthorized;
      adbStatusPill.className = "mini-pill warn";
    } else {
      adbStatusPill.textContent = dict.adbNoDevice;
      adbStatusPill.className = "mini-pill";
    }

    // USB tethering interfaces list
    const usbIfaces = lastUsb.usb_interfaces || [];
    usbIfaceList.innerHTML = "";
    if (usbIfaces.length === 0) {
      const empty = document.createElement("span");
      empty.className = "muted small";
      empty.textContent = dict.usbNoTether;
      usbIfaceList.appendChild(empty);
    } else {
      usbIfaces.forEach((entry) => {
        const row = document.createElement("div");
        row.className = "usb-iface-item";
        const label = document.createElement("span");
        label.textContent = `${entry.ip} (${dict.ifaceUsb})`;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn btn-secondary";
        btn.textContent = dict.useThisIp;
        btn.addEventListener("click", () => {
          applySelectedInterface(entry.ip);
          selectTab(tabs[0]);
        });
        row.appendChild(label);
        row.appendChild(btn);
        usbIfaceList.appendChild(row);
      });
    }
    renderIosUsb();
  }

  function renderIosUsb() {
    const dict = t();
    const ios = lastUsb && lastUsb.ios;
    if (!ios) return;
    let pill = dict.iosPillNoDevice;
    let kind = "mini-pill";
    let detail = dict.iosDetailNoDevice;
    if (ios.connected) {
      pill = dict.iosPillConnected;
      kind = "mini-pill ok";
      detail = dict.iosDetailConnected(ios.serial || "");
    } else if (ios.available === false) {
      pill = dict.iosPillNoService;
      kind = "mini-pill warn";
      detail = dict.iosDetailNoService;
    } else if ((ios.devices || []).length > 0) {
      pill = dict.iosPillOpenApp;
      kind = "mini-pill warn";
      detail = dict.iosDetailOpenApp;
    }
    iosStatusPill.removeAttribute("data-i18n");
    iosStatusPill.textContent = pill;
    iosStatusPill.className = kind;
    iosUsbDetail.textContent = detail;
  }

  async function pollIosStatus() {
    const usbPanel = document.getElementById("panel-usb");
    if (document.visibilityState !== "visible" || usbPanel.hasAttribute("hidden")) return;
    try {
      const res = await fetch("/api/usb/ios");
      if (!res.ok) return;
      const ios = await res.json();
      lastUsb = Object.assign({}, lastUsb || {}, { ios });
      renderIosUsb();
    } catch (err) {
      /* dashboard offline; next poll retries */
    }
  }

  function renderCameraControls(stats) {
    const dict = t();
    const isConnected = Boolean(stats && stats.connected) || phoneConnected;
    const facing = (stats && stats.facing_mode) || "environment";
    const rotation = stats ? Number(stats.rotation ?? 90) : 90;
    const mirror = Boolean(stats && stats.mirror);
    const paused = Boolean(stats && stats.paused);
    const dimmed = Boolean(stats && stats.dimmed);
    const quality = (stats && stats.quality) || "1280x720x30";
    const cameras = (stats && Array.isArray(stats.cameras) && stats.cameras) || [];

    controlStatus.textContent = isConnected ? dict.controlOnline : dict.controlOffline;
    controlStatus.className = isConnected ? "mini-pill ok" : "mini-pill";

    ctrlFlipBtn.disabled = !isConnected;
    ctrlFlipBtn.textContent = facing === "user" ? dict.camFront : dict.camBack;

    ctrlQualitySelect.disabled = !isConnected;
    if (Array.from(ctrlQualitySelect.options).some((opt) => opt.value === quality)) {
      ctrlQualitySelect.value = quality;
    }

    ctrlDimBtn.disabled = !isConnected;
    ctrlDimBtn.textContent = dimmed ? dict.dimOn : dict.dimOff;
    ctrlDimBtn.classList.toggle("active", dimmed);
    ctrlDimBtn.setAttribute("aria-pressed", String(dimmed));

    ctrlCameraSelect.innerHTML = "";
    if (cameras.length > 0) {
      ctrlCameraSelect.disabled = !isConnected;
      cameras.forEach((cam, idx) => {
        const opt = document.createElement("option");
        opt.value = cam.id;
        let label = cam.label || `Camera ${idx + 1}`;
        if (cam.facingMode === "user") {
          label = `${dict.camLabelFront} — ${label}`;
        } else if (cam.facingMode === "environment") {
          label = `${dict.camLabelBack} — ${label}`;
        }
        opt.textContent = label;
        if (stats && stats.camera_id && cam.id === stats.camera_id) {
          opt.selected = true;
        }
        ctrlCameraSelect.appendChild(opt);
      });
    } else {
      ctrlCameraSelect.disabled = true;
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = dict.camAuto;
      ctrlCameraSelect.appendChild(opt);
    }

    ctrlRotateButtons.forEach((btn) => {
      const active = Number(btn.getAttribute("data-rot")) === rotation;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", String(active));
    });

    ctrlMirrorBtn.textContent = mirror ? dict.mirrorOn : dict.mirrorOff;
    ctrlMirrorBtn.classList.toggle("active", mirror);
    ctrlMirrorBtn.setAttribute("aria-pressed", String(mirror));

    ctrlPauseBtn.textContent = paused ? dict.resume : dict.pause;
    ctrlPauseBtn.classList.toggle("danger", paused);
    ctrlPauseBtn.setAttribute("aria-pressed", String(paused));
  }

  function updateStats(stats) {
    lastStats = stats;
    const dict = t();
    if (!stats) {
      connectionPill.textContent = dict.waiting;
      connectionPill.className = "pill pill-idle";
      renderCameraControls(null);
      return;
    }

    const isOnline = Boolean(stats.connected) || phoneConnected;
    if (isOnline && stats.paused) {
      connectionPill.textContent = dict.paused;
      connectionPill.className = "pill pill-paused";
    } else if (isOnline) {
      connectionPill.textContent = dict.connected;
      connectionPill.className = "pill pill-connected";
    } else {
      connectionPill.textContent = dict.waiting;
      connectionPill.className = "pill pill-idle";
    }

    statRes.textContent =
      stats.incoming_width > 0
        ? `${stats.incoming_width} × ${stats.incoming_height}`
        : "—";
    statFps.textContent = Number(stats.fps || 0).toFixed(1);
    statBitrate.textContent = `${Math.round(stats.bitrate_kbps || 0)} kbps`;
    statRtt.textContent = `${Math.round(stats.rtt_ms || 0)} ms`;
    statFrames.textContent = String(stats.frames_received || 0);
    statTransform.textContent = `${stats.rotation ?? 90}°${stats.mirror ? ` • ${dict.mirrored}` : ""}`;
    renderCameraControls(stats);
  }

  async function sendControl(payload) {
    const dict = t();
    if (dashboardWs && dashboardWs.readyState === WebSocket.OPEN) {
      dashboardWs.send(JSON.stringify({ type: "control", ...payload }));
      return;
    }
    try {
      const res = await fetch("/api/control", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (data.stats) updateStats(data.stats);
      showInlineMessage(
        controlToast,
        data.delivered ? dict.controlSent : dict.controlSaved,
        data.ok ? "ok" : "err"
      );
    } catch (_err) {
      showInlineMessage(controlToast, dict.controlError, "err");
    }
  }

  async function refreshUsbStatus() {
    try {
      const res = await fetch("/api/usb/status");
      if (!res.ok) return;
      lastUsb = await res.json();
      renderUsbSection();
    } catch (err) {
      console.error("Failed to refresh USB status", err);
    }
  }

  async function enableAdbReverse() {
    const dict = t();
    adbEnableBtn.disabled = true;
    try {
      const res = await fetch("/api/usb/adb-reverse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const data = await res.json();
      const key = `adbMsg_${data.code}`;
      let msg = data.detail || "";
      if (typeof dict[key] === "function") {
        msg = data.code === "adb_reverse_ready"
          ? dict[key](currentPort, data.serial || "")
          : dict[key](data.detail || "");
      } else if (dict[key]) {
        msg = dict[key];
      }
      showInlineMessage(adbFeedback, msg, data.ok ? "ok" : "err");
      await refreshUsbStatus();
    } catch (err) {
      showInlineMessage(adbFeedback, dict.adbMsg_adb_failed(String(err)), "err");
    } finally {
      adbEnableBtn.disabled = false;
    }
  }

  async function loadInfo() {
    try {
      const res = await fetch("/api/info");
      const data = await res.json();
      currentPort = data.port || 8443;
      qrContainer.innerHTML = data.qr_svg;
      phoneUrlInput.value = data.phone_url;
      pairingPin.textContent = data.pin;
      phoneConnected = Boolean(data.phone_connected);
      lastVcam = data.virtual_cam;
      lastUsb = data.usb;
      selectedIfaceIp = data.lan_ip || "";
      lastStats = data.stats;
      applyTranslations();
    } catch (err) {
      console.error("Failed to load /api/info", err);
    }
  }

  function connectDashboardWs() {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws/dashboard`);
    dashboardWs = ws;
    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "stats") {
          if (typeof msg.phone_connected === "boolean") {
            phoneConnected = msg.phone_connected;
          }
          updateStats(msg.stats);
        } else if (msg.type === "control_ack") {
          if (typeof msg.phone_connected === "boolean") {
            phoneConnected = msg.phone_connected;
          }
          if (msg.stats) {
            updateStats(msg.stats);
          }
          const dict = t();
          showInlineMessage(
            controlToast,
            msg.delivered ? dict.controlSent : dict.controlSaved,
            msg.ok ? "ok" : "err"
          );
        }
      } catch (e) {
        console.error(e);
      }
    };
    ws.onclose = () => {
      if (dashboardWs === ws) dashboardWs = null;
      setTimeout(connectDashboardWs, 2000);
    };
  }

  langToggleBtn.addEventListener("click", () => {
    currentLang = currentLang === "en" ? "zh-Hant" : "en";
    localStorage.setItem("phonecam_lang", currentLang);
    applyTranslations();
  });

  copyBtn.addEventListener("click", () => copyText(phoneUrlInput.value, copyBtn));
  copyAdbBtn.addEventListener("click", () => copyText(adbCmdInput.value, copyAdbBtn));
  copyUsbUrlBtn.addEventListener("click", () => copyText(usbPhoneUrlInput.value, copyUsbUrlBtn));
  ifaceSelect.addEventListener("change", () => applySelectedInterface(ifaceSelect.value));
  adbEnableBtn.addEventListener("click", enableAdbReverse);
  usbRefreshBtn.addEventListener("click", refreshUsbStatus);

  // Remote camera control handlers
  ctrlFlipBtn.addEventListener("click", () => {
    sendControl({ action: "flip_camera" });
  });

  ctrlCameraSelect.addEventListener("change", () => {
    const deviceId = ctrlCameraSelect.value;
    if (!deviceId) return;
    sendControl({ action: "set_camera", deviceId });
  });

  ctrlQualitySelect.addEventListener("change", () => {
    sendControl({ action: "set_quality", quality: ctrlQualitySelect.value });
  });

  ctrlRotateButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const rotation = Number(btn.getAttribute("data-rot"));
      sendControl({ action: "set_transform", rotation });
    });
  });

  ctrlMirrorBtn.addEventListener("click", () => {
    const mirror = !(lastStats && lastStats.mirror);
    sendControl({ action: "set_transform", mirror });
  });

  ctrlPauseBtn.addEventListener("click", () => {
    const paused = !(lastStats && lastStats.paused);
    sendControl({ action: "set_transform", paused });
  });

  ctrlDimBtn.addEventListener("click", () => {
    const dimmed = !(lastStats && lastStats.dimmed);
    sendControl({ action: "set_dim", dimmed });
  });

  applyTranslations();
  setInterval(pollIosStatus, 2500);
  loadInfo();
  connectDashboardWs();
})();
