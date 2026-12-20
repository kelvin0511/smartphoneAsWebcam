# PhoneCam — Smartphone Webcam (Wi-Fi & USB)

[繁體中文說明 (Traditional Chinese)](README.zh-TW.md)

Turn any **iPhone (Safari)** or **Android (Chrome)** into a PC webcam over your local Wi-Fi network **or USB cable**—no mobile app installation required.

## Features
- **Wi-Fi / LAN & USB Support:** Connect wirelessly via WebRTC over LAN, or via **USB cable** using Android ADB reverse forwarding (`--usb` / one-click dashboard setup) or iPhone/Android USB tethering.
- **100% Local HTTPS:** Auto-generated self-signed TLS certificate covering `localhost`, your LAN IP, and detected USB tethering interfaces.
- **QR Code & PIN Pairing:** Session token embedded in the QR code (plus a 6-digit backup PIN) prevents unauthorized devices from connecting.
- **Virtual Webcam Output:** Streams directly to **OBS Virtual Camera** or **UnityCapture** on Windows (and `v4l2loopback` / OBS on Linux/macOS) via `pyvirtualcam`.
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
- **[UnityCapture](https://github.com/schellingb/UnityCapture)** (**Recommended**): Registers a standalone **Unity Video Capture** webcam device on Windows so you can add your phone as a **Video Capture Device** source *inside* OBS Studio (as well as Zoom, Discord, Teams, and Google Meet).
  - Download UnityCapture, extract it, and run `Install\Install.bat` as Administrator.
- **[OBS Studio](https://obsproject.com/)** (Alternative): Includes *OBS Virtual Camera* for Zoom/Discord/Meet, though it cannot be added as a separate input device inside OBS itself.

PhoneCam automatically prefers `unitycapture` on Windows when installed, and falls back to `obs` if not. You can also force a backend with `--backend unitycapture`.

> **Want the device name in OBS to say `SmartphoneWebcam`?**
> Windows camera device names come from the driver's Registry `FriendlyName` (Python/`pyvirtualcam` cannot rename a driver at runtime). After installing UnityCapture, you can rename `Unity Video Capture` to `SmartphoneWebcam` in `regedit` under `HKEY_LOCAL_MACHINE\SOFTWARE\Classes\CLSID\{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance\` (search for `Unity Video Capture` and edit its `FriendlyName` value).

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
4. Grant camera permission and select **OBS Virtual Camera** (or your virtual cam device) in Zoom, Discord, Teams, Google Meet, or OBS.

### USB Connection (Lower Latency / No Wi-Fi)
- **Android (ADB USB Forwarding):**
  1. Enable **USB debugging** on your phone and connect it with a USB cable.
  2. Start with `uv run phonecam --usb`, **or** open the **USB Cable** tab on the PC dashboard and click **Enable USB Reverse** (runs `adb reverse tcp:8443 tcp:8443`).
  3. Open the `https://localhost:8443/phone?token=...` URL (or scan its QR code) in Chrome on your phone.
- **iPhone / Android (USB Tethering):**
  1. Enable **Personal Hotspot via USB** (iPhone) or **USB Tethering** (Android).
  2. Open the **USB Cable** tab on the PC dashboard and select the detected USB interface IP (e.g., `172.20.10.x` or `192.168.42.x`).

### Testing Without a Virtual Camera Driver
```bash
uv run phonecam --mock-cam
```

---

## Running Tests

```bash
uv run pytest
```
