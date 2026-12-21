import AVFoundation
import SwiftUI

/// Glue between the camera, the USB link to the PC and the SwiftUI screen.
final class StreamModel: ObservableObject {
    @Published var pcConnected = false
    @Published var facing = "environment"      // "environment" (back) or "user" (front)
    @Published var quality = "1280x720x30"
    @Published var dimmed = false
    @Published var cameraDenied = false
    @Published var rejectedHost: String?
    @Published var allowAnyHost: Bool {
        didSet {
            UserDefaults.standard.set(allowAnyHost, forKey: "allowAnyHost")
            server.allowAnyHost = allowAnyHost
        }
    }

    let streamer = CameraStreamer()
    private let server = USBServer()
    private var savedBrightness: CGFloat?
    private var started = false

    static let qualities: [(label: String, value: String)] = [
        ("720p 30", "1280x720x30"),
        ("720p 60", "1280x720x60"),
        ("1080p 30", "1920x1080x30"),
        ("1080p 60", "1920x1080x60"),
    ]

    init() {
        allowAnyHost = UserDefaults.standard.bool(forKey: "allowAnyHost")
        server.allowAnyHost = allowAnyHost
        server.onConnection = { [weak self] connected in
            guard let self = self else { return }
            self.pcConnected = connected
            self.streamer.wantsFrames = connected
            if connected {
                self.rejectedHost = nil
                self.sendState()
            }
        }
        server.onMessage = { [weak self] message in self?.handle(message) }
        server.onRejected = { [weak self] host in self?.rejectedHost = host }
        streamer.onFrame = { [weak self] jpeg in self?.server.sendFrame(jpeg) }

        UIDevice.current.beginGeneratingDeviceOrientationNotifications()
        NotificationCenter.default.addObserver(
            forName: UIDevice.orientationDidChangeNotification, object: nil, queue: .main
        ) { [weak self] _ in self?.updateOrientation() }
        updateOrientation()
    }

    // MARK: Lifecycle

    func activate() {
        UIApplication.shared.isIdleTimerDisabled = true
        server.restart()
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized:
            startCamera()
        case .notDetermined:
            AVCaptureDevice.requestAccess(for: .video) { granted in
                DispatchQueue.main.async {
                    self.cameraDenied = !granted
                    if granted { self.startCamera() }
                }
            }
        default:
            cameraDenied = true
        }
    }

    func deactivate() {
        // iOS suspends the camera in the background; the PC reconnects when we return.
        streamer.stop()
        server.stop()
        UIApplication.shared.isIdleTimerDisabled = false
        restoreBrightness()
    }

    private func startCamera() {
        cameraDenied = false
        streamer.start(position: facing == "user" ? .front : .back)
        started = true
    }

    private func updateOrientation() {
        // Device orientation -> rotation angle that makes the video upright.
        switch UIDevice.current.orientation {
        case .portrait: streamer.setRotationAngle(90)
        case .landscapeLeft: streamer.setRotationAngle(0)
        case .landscapeRight: streamer.setRotationAngle(180)
        case .portraitUpsideDown: streamer.setRotationAngle(270)
        default: break
        }
    }

    // MARK: Controls (also driven by the PC dashboard)

    func setFacing(_ newFacing: String) {
        guard newFacing == "user" || newFacing == "environment" else { return }
        let wantFront = newFacing == "user"
        if wantFront && !CameraStreamer.hasFrontCamera { return }
        if !wantFront && !CameraStreamer.hasBackCamera { return }
        facing = newFacing
        streamer.switchCamera(to: wantFront ? .front : .back)
        sendState()
    }

    func toggleFacing() { setFacing(facing == "user" ? "environment" : "user") }

    func setQuality(_ newQuality: String) {
        guard Self.qualities.contains(where: { $0.value == newQuality }) else { return }
        quality = newQuality
        streamer.setQuality(newQuality)
        sendState()
    }

    func setDimmed(_ value: Bool) {
        dimmed = value
        if value {
            if savedBrightness == nil { savedBrightness = UIScreen.main.brightness }
            UIScreen.main.brightness = 0.0
        } else {
            restoreBrightness()
        }
        sendState()
    }

    private func restoreBrightness() {
        if let saved = savedBrightness {
            UIScreen.main.brightness = saved
            savedBrightness = nil
        }
    }

    private func handle(_ message: [String: Any]) {
        switch message["type"] as? String {
        case "welcome":
            sendState()
        case "control":
            switch message["action"] as? String {
            case "set_camera":
                if let facing = message["facingMode"] as? String {
                    setFacing(facing)
                } else if let id = message["deviceId"] as? String {
                    setFacing(id == "front" ? "user" : "environment")
                }
            case "flip_camera": toggleFacing()
            case "set_quality":
                if let q = message["quality"] as? String { setQuality(q) }
            case "set_dim":
                setDimmed(message["dimmed"] as? Bool ?? false)
            case "request_state": sendState()
            default: break  // rotation / mirror / pause are applied on the PC
            }
        default: break
        }
    }

    func sendState() {
        var cameras: [[String: String]] = []
        if CameraStreamer.hasBackCamera {
            cameras.append(["id": "back", "label": "Back Camera", "facingMode": "environment"])
        }
        if CameraStreamer.hasFrontCamera {
            cameras.append(["id": "front", "label": "Front Camera", "facingMode": "user"])
        }
        server.sendJSON([
            "type": "state",
            "facingMode": facing,
            "cameraId": facing == "user" ? "front" : "back",
            "cameraLabel": facing == "user" ? "Front Camera" : "Back Camera",
            "quality": quality,
            "dimmed": dimmed,
            "cameras": cameras,
        ])
    }
}
