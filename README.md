# PhoneCam — Smartphone Webcam (Zero-Install Wi-Fi, Direct Wi-Fi & USB)

[繁體中文說明 (Traditional Chinese)](README.zh-TW.md)

Turn any **iPhone (Safari)** or **Android (Chrome)** into a smooth, low-latency PC webcam—**zero apps to install on your phone or PC**! Just scan the QR code over Wi-Fi or **Direct Wi-Fi (Windows Mobile Hotspot)**. Android ADB USB forwarding and an optional sideloaded iOS USB app are also supported.

## Features
- **Zero-Install iPhone & Android Browser Mode:** Scan a QR code and stream directly from **iOS Safari** or **Android Chrome**—no App Store download, no sideloading, and no companion PC driver software required.
- **Tuned H.264 WebRTC + Adaptive Low-Latency WebSocket:** Automatically prefers hardware-accelerated **H.264 WebRTC** (faster decode, lower CPU & heat on iPhone/Android), with an **Adaptive Low-Latency WebSocket (MJPEG)** fallback using ACK-paced congestion control and an off-loop latest-frame pipeline so lag never piles up.
- **Direct Wi-Fi via Windows Mobile Hotspot (Zero Apps, 1-Hop 5 GHz):** Connect your phone straight to your PC's built-in Windows 10/11 Mobile Hotspot (`192.168.137.1`)—your PC keeps its normal Wi-Fi/Ethernet internet, router congestion is eliminated, and the dashboard detects the hotspot and renders a **1-tap Wi-Fi Join QR code**.
- **USB Cable Support:** Zero-app **Android ADB USB forwarding** (`--usb` or one-click dashboard setup), USB tethering, and an optional/advanced **iPhone USB** mode via Apple's `usbmuxd` + PhoneCam iOS app.
- **100% Local HTTPS:** Auto-generated self-signed TLS certificate (`serverAuth` EKU) covering `localhost`, `<hostname>.local`, `192.168.137.1`, and all detected LAN/USB interfaces—preserving previously seen SAN IPs so Safari doesn't re-prompt when switching networks.
- **QR Code & PIN Pairing:** Session token embedded in the QR code (plus a 6-digit backup PIN) prevents unauthorized devices from connecting.
- **Own Virtual Webcam:** On Windows, PhoneCam installs and uses its own dedicated **SmartphoneWebcam** device (bundled MIT-licensed DirectShow filter) and never borrows OBS Virtual Camera. Linux uses `v4l2loopback` via `pyvirtualcam`.
- **Webpage Remote Controls & Live Telemetry (PC Dashboard):** Flip/select camera lens, change resolution & FPS, switch **Stream Mode** (`Auto` / `WebRTC` / `Adaptive WS`), rotate (`0°`/`90°`/`180°`/`270°`), toggle mirror, pause/privacy mode, and dim/wake the phone screen right from the PC dashboard—with live FPS, bitrate, RTT, active Transport/Codec, processing time, and dropped-frame stats.
- **Traditional Chinese & English UI:** Full bilingual UI across both the PC dashboard and mobile camera page with automatic browser language detection.
- **Mobile Camera Controls:**
  - Reliable Front / Back camera switching (releases sensor first with exact `facingMode` and `deviceId` fallbacks for Android & iOS)
  - Resolution & FPS selector (`720p`/`1080p`, `30`/`60fps`) and Stream Mode selector (`Auto` / `WebRTC` / `Adaptive WS`)
  - Rotate (`0°`/`90°`/`180°`/`270°`) & Mirror toggle
  - Tap-to-focus (on supported mobile browsers)
  - Pause / Privacy mode (displays a clean dark slate frame on PC)
  - Battery-Saver / Dim Screen mode with automatic Screen Wake Lock recovery on iOS Safari

---

## Quick Start (Windows — One Click)

- **Option A — Standalone `.exe` (No Python required):**
  1. Download `PhoneCam.exe` from the [Releases](../../releases) page.
  2. Double-click `PhoneCam.exe` — your browser will automatically open the QR code dashboard.
- **Option B — From Source (`launch.bat`):**
  1. Download & extract the repository.
  2. Double-click **`launch.bat`** (automatically installs `uv`, Python dependencies, and opens the dashboard).

---

## Windows Setup

### 1. Install a Virtual Camera Driver
- **Windows:** nothing to install manually. On first launch PhoneCam registers its own **SmartphoneWebcam** camera (one-time administrator prompt) and configures Windows Firewall rules. It then shows up as a normal webcam in Zoom, Discord, Teams, Meet, and as a **Video Capture Device** source inside OBS Studio.
  - Uses the bundled [UnityCapture](https://github.com/schellingb/UnityCapture) filter (MIT). To remove it, run `regsvr32 /u` on the DLLs in `%ProgramData%\PhoneCam\driver`.
- **Linux:** load `v4l2loopback` (e.g. `sudo modprobe v4l2loopback card_label=SmartphoneWebcam exclusive_caps=1`).

### 2. Install PhoneCam
Using `uv` (recommended) or `pip`:
```bash
cd phonecam
uv sync
```
Or with `pip`:
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
```

### 3. Allow Local Network & Mobile Hotspot Traffic in Windows Firewall
If you run from source or your phone cannot reach the PC's LAN / Mobile Hotspot IP (or WebRTC falls back to WS because UDP is blocked), run PowerShell as Administrator to allow **TCP 8443** and **WebRTC UDP** on both **Private** and **Public** profiles (Windows assigns the Mobile Hotspot adapter to the `Public` profile by default):
```powershell
New-NetFirewallRule -DisplayName "PhoneCam HTTPS (TCP 8443)" -Direction Inbound -Protocol TCP -LocalPort 8443 -RemoteAddress LocalSubnet,192.168.137.0/24 -Action Allow -Profile Private,Public
New-NetFirewallRule -DisplayName "PhoneCam WebRTC (UDP)" -Direction Inbound -Protocol UDP -RemoteAddress LocalSubnet,192.168.137.0/24 -Action Allow -Profile Private,Public
```

---

## Running PhoneCam

```bash
uv run phonecam
```
Or:
```bash
python -m phonecam --width 1280 --height 720 --fps 30
```

### Zero-Install Wi-Fi / LAN Mode (Recommended for iPhone & Android)
1. Open the **PC Dashboard** at `https://localhost:8443` (or scan the QR code printed in your terminal).
2. Scan the QR code with your **iPhone** or **Android** camera and open it in **Safari** or **Chrome** (no app install needed).
3. **First-time HTTPS prompt:** Because the certificate is self-signed locally, tap **Show Details → Visit this website** (iOS Safari) or **Advanced → Proceed** (Android Chrome).
4. Grant camera permission and select **SmartphoneWebcam** in Zoom, Discord, Teams, Google Meet, or OBS.

### Direct Wi-Fi via Windows Mobile Hotspot (Lowest Wireless Latency, Zero Apps)
If your home/office Wi-Fi router is congested, far away, or uses client isolation, use Windows' built-in **Mobile Hotspot** for a direct **1-hop 5 GHz** link—**no external apps on PC or phone**, and **your PC keeps its normal Ethernet or Wi-Fi internet**:
1. On Windows 10/11, open **Settings → Network & internet → Mobile hotspot**, choose the **5 GHz** network band, and turn it **On**.
2. Click **Refresh** next to the Network Interface selector on the dashboard's **Wi-Fi / LAN** tab.
3. The **Direct Wi-Fi** card highlights automatically (`192.168.137.1`): scan the **Wi-Fi Join QR code** with your iPhone/Android camera to join the hotspot in 1 tap (or connect manually to the SSID shown), click **Use Direct Wi-Fi**, and scan the PhoneCam QR code above.
4. Make sure the Windows Firewall rules in Step 3 above allow both `Private` and `Public` profiles (TCP 8443 + UDP).

> **Pro tip — Zero-App Wired iPhone (USB-C / Lightning Ethernet Adapter):** iOS natively supports standard USB Ethernet adapters (*Settings → Ethernet*). Plug a USB-C Ethernet adapter into an iPhone 15+ (or a powered Lightning-to-USB3 adapter on older iPhones) connected to the same router/switch, then open PhoneCam in **Safari** for `<2 ms` wired LAN streaming with zero apps on either device.

### USB Connection
- **Android (ADB USB Forwarding — Zero Phone App):**
  1. Enable **USB debugging** on your phone and connect it with a USB cable.
  2. Start with `uv run phonecam --usb`, **or** open the **USB Cable** tab on the PC dashboard and click **Enable USB Reverse** (runs `adb reverse tcp:8443 tcp:8443`).
  3. Open the `https://localhost:8443/phone?token=...` URL (or scan its QR code) in Chrome on your phone. On `localhost`, PhoneCam automatically selects **Adaptive WS** over USB TCP immediately without waiting on UDP.
- **Android / iPhone (USB Tethering):** Enable USB Tethering (Android) or Personal Hotspot via USB (iPhone) and pick the detected USB interface IP in the **USB Cable** or **Wi-Fi / LAN** tab. Note that tethering routes PC internet through the phone; ADB forwarding (Android) or Direct Wi-Fi / Mobile Hotspot avoids that.
- **iPhone USB (`usbmuxd` + PhoneCam iOS App — Optional / Advanced):** If you specifically want wired USB streaming on iPhone without a hotspot, router, or Ethernet adapter (works like Camo / EpocCam while your PC keeps its normal internet), this advanced option requires Apple's USB service and sideloading:
  1. Windows: install the **Apple Devices** app (Microsoft Store) or iTunes once (macOS has this built in; Linux: install `usbmuxd`).
  2. Install the optional **PhoneCam iOS app** from the [latest release](https://github.com/kelvin0511/smartphoneAsWebcam/releases/latest) (`PhoneCam-iOS.ipa`, unsigned: install with [AltStore](https://altstore.io) or [Sideloadly](https://sideloadly.io) using your Apple ID).
  3. Plug in the iPhone, tap **Trust**, open the PhoneCam app and keep it in the foreground. The dashboard's **USB Cable** tab shows **Connected**. All dashboard controls (camera flip, quality, rotate, mirror, pause, dim) work.
  *(If you prefer zero external apps or sideloading, use the zero-install Safari Wi-Fi / Direct Wi-Fi mode or a USB-C Ethernet adapter instead.)*

### Testing Without a Virtual Camera Driver
```bash
uv run phonecam --mock-cam
```

---

## FAQ

### Why isn't Bluetooth supported for webcam streaming?
- **iOS Safari blocks Web Bluetooth:** WebKit explicitly does not support Web Bluetooth on iOS/iPadOS, so browser-only Bluetooth is impossible on iPhone.
- **Bandwidth & OS/hardware limits:** Real-world BLE throughput from iOS is only ~0.2–0.55 Mbps (and Windows WinRT does not expose a user-mode BLE L2CAP CoC API), while Classic Bluetooth on iOS requires Apple MFi hardware authentication chips that PCs do not have (and still tops out around ~1–1.5 Mbps). Smooth 720p/1080p HD webcam video requires 2–6+ Mbps.
- **Direct 5 GHz Wi-Fi is 10–50× faster:** Tuned H.264 WebRTC over LAN or **Direct Wi-Fi (Windows Mobile Hotspot)** delivers HD 30/60fps video with low latency and zero Bluetooth pairing or app installs.

---

## Running Tests

```bash
uv run pytest
```
