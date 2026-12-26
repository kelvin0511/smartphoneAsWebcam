# PhoneCam — 手機網路攝影機（免裝 App Wi-Fi、直連 Wi-Fi & USB）

[English Documentation](README.md)

將您的 **iPhone（Safari）** 或 **Android（Chrome）** 變成流暢低延遲的電腦視訊鏡頭——**手機與電腦皆完全免裝額外 App**！透過區域網路 Wi-Fi 或 **直連 Wi-Fi（Windows 行動熱點）** 掃碼即用；亦支援 Android ADB USB 轉發與選用的側載 iOS USB App。

## 功能特色
- **iPhone & Android 瀏覽器免裝 App 模式：** 直接使用 **iOS Safari** 或 **Android Chrome** 掃描 QR Code 開始串流，不需下載 App Store 程式、不需側載，也不需額外第三方電腦工具。
- **最佳化 H.264 WebRTC + 自適應低延遲 WebSocket：** 優先協商硬體加速 **H.264 WebRTC**（解碼更快、手機更低溫省電），並具備 ACK 節流與離線最新影格管線的 **自適應低延遲 WebSocket（MJPEG）** 備援，不累積延遲。
- **Windows 行動熱點「直連 Wi-Fi」（免裝 App、1 跳 5 GHz）：** 直接使用 Windows 10/11 內建行動熱點（`192.168.137.1`）——電腦維持原本 Wi-Fi／有線網路上網，避開路由器壅塞與雙跳延遲，控制台更會自動偵測熱點並產生 **一鍵加入 Wi-Fi QR Code**。
- **USB 連接線支援：** 支援免裝手機 App 的 **Android ADB USB 轉發**（`--usb` 或控制台一鍵啟用）、USB 網路共享，以及選用／進階的 **iPhone USB**（透過 Apple `usbmuxd` 與 PhoneCam iOS App）。
- **100% 本機 HTTPS：** 自動產生符合 `serverAuth` EKU 的自簽 TLS 憑證，涵蓋 `localhost`、`<主機名稱>.local`、`192.168.137.1` 及所有偵測到的區網／USB 介面，並保留既有 SAN IP，切換網路時減少 Safari 重複提示。
- **QR Code 與 PIN 碼配對：** 內建一次性權杖與 6 位數備用 PIN 碼，避免陌生裝置誤連。
- **專屬虛擬攝影機：** Windows 上 PhoneCam 會安裝並使用自己的 **SmartphoneWebcam** 裝置（內建 MIT 授權的 DirectShow 濾鏡），不再借用 OBS Virtual Camera。Linux 透過 `v4l2loopback`。
- **電腦網頁遠端控制與即時狀態監控：** 直接在電腦控制台網頁操作手機鏡頭，並即時檢視 FPS、位元率、RTT、目前**傳輸／編碼**與**處理耗時／丟幀**：
  - 前／後鏡頭切換與指定鏡頭選擇
  - 解析度與幀率（`720p`/`1080p`、`30`/`60fps`）
  - **串流模式**切換（`自動` / `WebRTC` / `自適應 WS`）
  - 畫面旋轉（`0°`/`90°`/`180°`/`270°`）與鏡像翻轉
  - 暫停／隱私模式（電腦端顯示深色待機畫面）
  - 省電暗屏開關／喚醒螢幕（支援 iOS Safari 自動恢復 Wake Lock）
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
- **Windows：** 無需手動安裝。首次啟動時 PhoneCam 會自動註冊自己的 **SmartphoneWebcam** 攝影機並設定 Windows 防火牆規則（僅需一次系統管理員授權），之後可在 Zoom、Discord、Teams、Meet 以及 OBS Studio 的**視訊擷取裝置**中使用。
  - 使用內建的 [UnityCapture](https://github.com/schellingb/UnityCapture) 濾鏡（MIT）。移除方式：對 `%ProgramData%\PhoneCam\driver` 內的 DLL 執行 `regsvr32 /u`。
- **Linux：** 載入 `v4l2loopback`（例如 `sudo modprobe v4l2loopback card_label=SmartphoneWebcam exclusive_caps=1`）。

### 2. 安裝相依套件
使用 `uv`（推薦）：
```bash
uv sync
```

### 3. 允許 Windows 防火牆（區網與行動熱點 TCP 8443 + WebRTC UDP）
若您從原始碼執行，或手機無法連線至電腦的區網／行動熱點 IP（或因 UDP 被阻擋而退回 WS 模式），請以系統管理員身分開啟 PowerShell 並執行下方指令，同時開放 **私人（Private）與公用（Public）** 設定檔的 **TCP 8443** 與 **WebRTC UDP**（Windows 預設會將行動熱點介面歸類為 `Public` 設定檔）：
```powershell
New-NetFirewallRule -DisplayName "PhoneCam HTTPS (TCP 8443)" -Direction Inbound -Protocol TCP -LocalPort 8443 -RemoteAddress LocalSubnet,192.168.137.0/24 -Action Allow -Profile Private,Public
New-NetFirewallRule -DisplayName "PhoneCam WebRTC (UDP)" -Direction Inbound -Protocol UDP -RemoteAddress LocalSubnet,192.168.137.0/24 -Action Allow -Profile Private,Public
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

### 免裝 App Wi-Fi / 區域網路模式（推薦給 iPhone 與 Android）
1. 開啟電腦控制台 `https://localhost:8443`。
2. 在「**Wi-Fi / 區網**」分頁直接用 **iPhone** 或 **Android** 相機掃描 QR Code，並以 **Safari** 或 **Chrome** 開啟（完全免裝 App）。
3. **首次開啟 HTTPS 憑證提示：** 點擊「**顯示詳細資訊 → 參訪此網站**」（iPhone Safari）或「**進階 → 繼續前往**」（Android Chrome）。
4. 允許相機權限，並在 OBS / Zoom / Discord / Meet 選擇 **SmartphoneWebcam** 虛擬攝影機。

### 透過 Windows 行動熱點「直連 Wi-Fi」（無線最低延遲、免裝 App）
若家中或辦公室的 Wi-Fi 路由器訊號差、壅塞或開啟用戶端隔離（AP Isolation），可直接使用 Windows 10/11 內建的**行動熱點**建立 **1 跳 5 GHz 直連**——**手機與電腦都不需安裝任何外部程式，且電腦仍維持原本的 Wi-Fi 或有線網路上網**：
1. 在 Windows 開啟「**設定 → 網路和網際網路 → 行動熱點**」，將網路頻段選為 **5 GHz** 並開啟。
2. 在控制台「**Wi-Fi / 區網**」分頁的網路介面旁點擊「**重新整理**」。
3. 下方「**直連 Wi-Fi**」卡片會自動亮起（`192.168.137.1`）：用手機相機掃描裡面的 **Wi-Fi 連線 QR Code** 一鍵加入電腦熱點（或手動連上顯示的 SSID），再點擊「**使用直連 Wi-Fi**」並掃描上方 PhoneCam QR Code 即可。
4. 請確認已完成上方步驟 3 的 Windows 防火牆設定（同時允許 `Private` 與 `Public` 設定檔的 TCP 8443 與 UDP）。

> **進階技巧 — iPhone 有線免裝 App（USB-C／Lightning 乙太網路轉接器）：** iOS 原生支援標準 USB 乙太網路轉接器（「設定 → 乙太網路」）。在 iPhone 15 以上（USB-C）接上一般 USB-C 乙太網路轉接器（舊款機型可使用供電版 Lightning 對 USB 3 轉接器）連至同一路由器或交換器，再用 **Safari** 開啟 PhoneCam，即可享受 `<2 ms` 有線低延遲串流且完全免裝 App。

### USB 連接線
- **Android（ADB USB 轉發 — 手機免裝 App）：**
  1. 在手機開啟「**USB 偵錯**」並接上 USB 傳輸線。
  2. 執行 `uv run phonecam --usb`，或在電腦控制台切換至「**USB 連接線**」分頁並點擊「**啟用 USB 轉發**」（等同執行 `adb reverse tcp:8443 tcp:8443`）。
  3. 用手機 Chrome 開啟 `https://localhost:8443/phone?token=...` 或掃描該分頁的 QR Code。在 `localhost` 模式下，PhoneCam 會直接啟用高速**自適應 WS** 走 USB TCP，不需等待 UDP。
- **Android / iPhone（USB 網路共享）：** 開啟「USB 網路共享」（Android）或「個人熱點透過 USB」（iPhone），並在「USB 連接線」或「Wi-Fi / 區網」分頁選擇偵測到的介面 IP。注意網路共享會讓電腦的網路改走手機，改用 ADB 轉發（Android）或直連 Wi-Fi（行動熱點）則不會影響電腦上網。
- **iPhone USB（`usbmuxd` + PhoneCam iOS App — 選用／進階）：** 若您特別需要不開熱點、不用路由器且不用乙太網路轉接器的純 USB 傳輸（運作方式與 Camo／EpocCam 相同，電腦維持原本上網），此進階模式需要 Apple USB 服務與側載 App：
  1. Windows 請先安裝 **Apple Devices**（Microsoft Store）或 iTunes（macOS 內建；Linux 請安裝 `usbmuxd`）。
  2. 從[最新版本](https://github.com/kelvin0511/smartphoneAsWebcam/releases/latest)下載選用的 `PhoneCam-iOS.ipa`（未簽署，需使用 [AltStore](https://altstore.io) 或 [Sideloadly](https://sideloadly.io) 搭配您的 Apple ID 側載安裝）。
  3. 接上 iPhone 並點選「**信任**」，開啟 PhoneCam App 並保持在前景。控制台「**USB 連接線**」分頁會顯示「**已連線**」，所有遠端控制（翻轉鏡頭、畫質、旋轉、鏡像、暫停、調暗）皆可使用。
  *（若不想安裝外部程式或側載，請直接使用上方的免裝 App Safari Wi-Fi／直連 Wi-Fi，或搭配 USB-C 乙太網路轉接器。）*

### 無虛擬攝影機測試模式
```bash
uv run phonecam --mock-cam
```

---

## 常見問題（FAQ）

### 為什麼不支援透過藍牙（Bluetooth）傳輸視訊鏡頭畫面？
- **iOS Safari 封鎖 Web Bluetooth：** WebKit 明確不支援 Web Bluetooth，因此在 iPhone／iPad 上無法透過瀏覽器使用藍牙連線。
- **頻寬與系統／硬體限制：** iOS 實際 BLE 傳輸速率僅約 0.2–0.55 Mbps（且 Windows WinRT 未開放使用者模式的 BLE L2CAP CoC API）；而 iOS 傳統藍牙（Classic BT）則受限於 Apple MFi 硬體認證晶片（一般電腦沒有 MFi 晶片）且實測上限也僅約 1–1.5 Mbps。流暢的 720p／1080p 視訊需要 2–6+ Mbps 頻寬，藍牙遠遠不足。
- **5 GHz 直連 Wi-Fi 快 10–50 倍：** 透過區域網路或 **Windows 行動熱點直連 Wi-Fi** 搭配 H.264 WebRTC，能提供穩定 30／60fps 高畫質與極低延遲，且完全不需要藍牙配對或安裝 App。

---

## 執行測試

```bash
uv run pytest
```
