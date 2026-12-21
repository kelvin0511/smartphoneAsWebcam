# PhoneCam — Smartphone Webcam (Wi-Fi & USB)

[繁體中文說明 (Traditional Chinese)](README.zh-TW.md)

Turn any **iPhone (Safari)** or **Android (Chrome)** into a PC webcam over your local Wi-Fi network **or USB cable**—no app needed for Wi-Fi or Android (an optional free iOS app adds a true USB mode for iPhone).

## Features
- **Wi-Fi / LAN & USB Support:** Connect wirelessly via WebRTC over LAN, or via **USB cable** using Android ADB reverse forwarding (`--usb` / one-click dashboard setup) or **iPhone USB** through the free PhoneCam iOS app (no hotspot needed).
- **100% Local HTTPS:** Auto-generated self-signed TLS certificate covering `localhost`, your LAN IP, and detected USB tethering interfaces.
- **QR Code & PIN Pairing:** Session token embedded in the QR code (plus a 6-digit backup PIN) prevents unauthorized devices from connecting.
- **Own Virtual Webcam:** On Windows PhoneCam installs and uses its own dedicated **SmartphoneWebcam** device (bundled MIT-licensed DirectShow filter) and never borrows OBS Virtual Camera. Linux uses `v4l2loopback` via `pyvirtualcam`.
- **Webpage Remote Controls (PC Dashboard):** Flip/select camera lens, change resolution & FPS, rotate (`0°`/`90°`/`180°`/`270°`), toggle mirror, pause/privacy mode, and dim/wake the phone screen right from the PC dashboard.
- **Traditional Chinese & English UI:** Full bilingual UI across both the PC dashboard and mobile camera page with automatic browser language detection.
- **Mobile Camera Controls:**
  - Reliable Front / Back camera switching (releases sensor first with exact `facingMode` and `deviceId` fallbacks for Android & iOS)
  - Resolution & FPS selector (`720p`/`1080p`, `30`/`60fps`)
  - Rotate (`0°`/`90°`/`180°`/`270°`) & Mirror toggle
  - Tap-to-focus (on supported mobile browsers)
  - Pause / Privacy mode (displays a clean dark slate frame on PC)
  - Battery-Saver / Dim Screen mode with Screen Wake Lock
  - Live FPS, bitrate, and latency stats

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
- **Windows:** nothing to install manually. On first launch PhoneCam registers its own **SmartphoneWebcam** camera (one-time administrator prompt). It then shows up as a normal webcam in Zoom, Discord, Teams, Meet, and as a **Video Capture Device** source inside OBS Studio.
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

### 3. Allow Local Network Port in Windows Firewall
Run PowerShell as Administrator if your phone cannot reach the PC's LAN IP:
```powershell
New-NetFirewallRule -DisplayName "PhoneCam HTTPS" -Direction Inbound -Protocol TCP -LocalPort 8443 -Action Allow -Profile Private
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

1. Open the **PC Dashboard** at `https://localhost:8443` (or scan the QR code printed in your terminal).
2. Scan the QR code with your iPhone or Android camera.
3. **First-time HTTPS prompt:** Because the certificate is self-signed locally, tap **Show Details → Visit this website** (iOS Safari) or **Advanced → Proceed** (Android Chrome).
4. Grant camera permission and select **SmartphoneWebcam** in Zoom, Discord, Teams, Google Meet, or OBS.

### USB Connection (Lower Latency / No Wi-Fi)
- **Android (ADB USB Forwarding):**
  1. Enable **USB debugging** on your phone and connect it with a USB cable.
  2. Start with `uv run phonecam --usb`, **or** open the **USB Cable** tab on the PC dashboard and click **Enable USB Reverse** (runs `adb reverse tcp:8443 tcp:8443`).
  3. Open the `https://localhost:8443/phone?token=...` URL (or scan its QR code) in Chrome on your phone.
- **iPhone (USB cable, no hotspot):** works like Camo / EpocCam, over Apple's `usbmuxd` channel, so your PC keeps its normal Wi-Fi/Ethernet internet.
  1. Windows: install the **Apple Devices** app (Microsoft Store) or iTunes once (macOS has this built in; Linux: install `usbmuxd`).
  2. Install the **PhoneCam iOS app** from the [latest release](https://github.com/kelvin0511/smartphoneAsWebcam/releases/latest) (`PhoneCam-iOS.ipa`, unsigned: install it with [AltStore](https://altstore.io) or [Sideloadly](https://sideloadly.io) using your Apple ID).
  3. Plug in the iPhone, tap **Trust**, open the PhoneCam app and keep it in the foreground. The dashboard's **USB Cable** tab shows **Connected**. All dashboard controls (camera flip, quality, rotate, mirror, pause, dim) work.
- **Android (USB Tethering):** enable USB Tethering and pick the detected interface IP (e.g. `192.168.42.x`) in the **USB Cable** tab. Note that tethering moves your PC's internet to the phone; ADB forwarding above avoids that.

> iPhone **Personal Hotspot** over USB still works with the browser page, but Windows may switch all web traffic to the phone, so the iOS app is recommended.

### Testing Without a Virtual Camera Driver
```bash
uv run phonecam --mock-cam
```

---

## Running Tests

```bash
uv run pytest
```
