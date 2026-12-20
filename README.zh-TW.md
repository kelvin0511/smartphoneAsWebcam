# PhoneCam — 手機網路攝影機（Wi-Fi & USB）

[English Documentation](README.md)

將您的 **iPhone（Safari）** 或 **Android（Chrome）** 變成電腦視訊鏡頭，支援區域網路 **Wi-Fi** 與 **USB 連接線**，完全不需要安裝手機 App。

## 功能特色
- **支援 Wi-Fi / 區網與 USB 連接線：** 透過 WebRTC 於區網無線串流，也支援 **Android ADB USB 轉發**（`--usb` 或控制台一鍵啟用）以及 **iPhone / Android USB 網路共享**。
- **100% 本機 HTTPS：** 自動產生自簽 TLS 憑證，涵蓋 `localhost`、區網 IP 與偵測到的 USB 網路共享介面。
- **QR Code 與 PIN 碼配對：** 內建一次性權杖與 6 位數備用 PIN 碼，避免陌生裝置誤連。
- **專屬虛擬攝影機：** Windows 上 PhoneCam 會安裝並使用自己的 **SmartphoneWebcam** 裝置（內建 MIT 授權的 DirectShow 濾鏡），不再借用 OBS Virtual Camera。Linux 透過 `v4l2loopback`。
- **電腦網頁遠端控制：** 直接在電腦控制台網頁操作手機鏡頭：
  - 前／後鏡頭切換與指定鏡頭選擇
  - 解析度與幀率（`720p`/`1080p`、`30`/`60fps`）
  - 畫面旋轉（`0°`/`90°`/`180°`/`270°`）與鏡像翻轉
  - 暫停／隱私模式（電腦端顯示深色待機畫面）
  - 省電暗屏開關／喚醒螢幕
- **完整繁體中文／英文介面：** 電腦控制台與手機端皆支援繁體中文與英文，自動偵測瀏覽器語言並可隨時切換。
- **可靠的手機前／後鏡頭切換：** 切換時先釋放相機硬體資源，並依序嘗試精確 `facingMode` 與 `deviceId` 備援，解決部分 Android / iOS 裝置無法切回前鏡頭的問題。

---

## 快速開始（Windows）

- **方式 A — 單一執行檔（不需安裝 Python）：**
  1. 前往 [Releases](../../releases) 頁面下載 `PhoneCam.exe`。
  2. 雙擊 `PhoneCam.exe`，瀏覽器將自動開啟控制台網頁。
- **方式 B — 從原始碼啟動（`launch.bat`）：**
  1. 下載並解壓縮專案。
  2. 雙擊 **`launch.bat`**（自動安裝 `uv`、相依套件並開啟控制台）。

---

## Windows 環境設定

### 1. 安裝虛擬攝影機驅動
- **Windows：** 無需手動安裝。首次啟動時 PhoneCam 會註冊自己的 **SmartphoneWebcam** 攝影機（僅需一次系統管理員授權），之後可在 Zoom、Discord、Teams、Meet 以及 OBS Studio 的**視訊擷取裝置**中使用。
  - 使用內建的 [UnityCapture](https://github.com/schellingb/UnityCapture) 濾鏡（MIT）。移除方式：對 `%ProgramData%\PhoneCam\driver` 內的 DLL 執行 `regsvr32 /u`。
- **Linux：** 載入 `v4l2loopback`（例如 `sudo modprobe v4l2loopback card_label=SmartphoneWebcam exclusive_caps=1`）。
### 2. 安裝相依套件
使用 `uv`（推薦）：
```bash
uv sync
```

### 3. 允許 Windows 防火牆連接埠（僅 Wi-Fi 模式需要）
若手機無法連線至電腦的區網 IP，請以系統管理員身分開啟 PowerShell 並執行：
```powershell
New-NetFirewallRule -DisplayName "PhoneCam HTTPS" -Direction Inbound -Protocol TCP -LocalPort 8443 -Action Allow -Profile Private
```

---

## 執行方式

```bash
uv run phonecam
```
或使用 USB 自動轉發模式啟動（Android）：
```bash
uv run phonecam --usb
```

### Wi-Fi / 區域網路連線
1. 開啟電腦控制台 `https://localhost:8443`。
2. 在「**Wi-Fi / 區網**」分頁用手機相機掃描 QR Code。
3. **首次開啟 HTTPS 憑證提示：** 點擊「**進階 → 繼續前往**」（Android Chrome）或「**顯示詳細資訊 → 參訪此網站**」（iPhone Safari）。
4. 允許相機權限，並在 OBS / Zoom / Discord / Meet 選擇虛擬攝影機。

### USB 連接線（更低延遲／免 Wi-Fi）
- **Android（ADB USB 轉發）：**
  1. 在手機開啟「**USB 偵錯**」並接上 USB 傳輸線。
  2. 執行 `uv run phonecam --usb`，或在電腦控制台切換至「**USB 連接線**」分頁並點擊「**啟用 USB 轉發**」（等同執行 `adb reverse tcp:8443 tcp:8443`）。
  3. 用手機 Chrome 開啟 `https://localhost:8443/phone?token=...` 或掃描該分頁的 QR Code。
- **iPhone / Android（USB 網路共享）：**
  1. iPhone 開啟「**個人熱點（透過 USB 連接）**」，或 Android 開啟「**USB 網路共享**」。
  2. 在控制台「**USB 連接線**」分頁點選偵測到的 USB 網路介面 IP（例如 `172.20.10.x` 或 `192.168.42.x`）。

### 無虛擬攝影機測試模式
```bash
uv run phonecam --mock-cam
```

---

## 執行測試

```bash
uv run pytest
```
