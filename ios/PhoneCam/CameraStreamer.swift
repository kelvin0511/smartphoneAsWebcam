import AVFoundation
import CoreImage
import ImageIO
import UIKit

/// Captures camera frames and hands them out as JPEG data.
final class CameraStreamer: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate {
    let session = AVCaptureSession()

    /// JPEG frames (called on a background queue).
    var onFrame: ((Data) -> Void)?
    /// Only encode frames while a PC is connected.
    var wantsFrames = false
    var jpegQuality: CGFloat = 0.75

    private(set) var position: AVCaptureDevice.Position = .back
    private(set) var width = 1280
    private(set) var height = 720
    private(set) var fps = 30
    private var rotationAngle: CGFloat = 90

    private let output = AVCaptureVideoDataOutput()
    private let sessionQueue = DispatchQueue(label: "phonecam.session")
    private let frameQueue = DispatchQueue(label: "phonecam.frames")
    private let ciContext = CIContext()
    private var input: AVCaptureDeviceInput?

    static func device(for position: AVCaptureDevice.Position) -> AVCaptureDevice? {
        AVCaptureDevice.default(.builtInWideAngleCamera, for: .video, position: position)
    }

    static var hasFrontCamera: Bool { device(for: .front) != nil }
    static var hasBackCamera: Bool { device(for: .back) != nil }

    func start(position: AVCaptureDevice.Position) {
        sessionQueue.async {
            self.configure(position: position)
            if !self.session.isRunning { self.session.startRunning() }
        }
    }

    func stop() {
        sessionQueue.async {
            if self.session.isRunning { self.session.stopRunning() }
        }
    }

    func switchCamera(to position: AVCaptureDevice.Position) {
        sessionQueue.async { self.configure(position: position) }
    }

    /// Quality strings use the same format as the web page: "1280x720x30".
    func setQuality(_ quality: String) {
        let parts = quality.split(separator: "x").compactMap { Int($0) }
        guard parts.count == 3 else { return }
        sessionQueue.async {
            self.width = parts[0]
            self.height = parts[1]
            self.fps = parts[2]
            self.configure(position: self.position)
        }
    }

    /// angle: rotation (degrees) needed for upright frames, derived from the device orientation.
    func setRotationAngle(_ angle: CGFloat) {
        sessionQueue.async {
            self.rotationAngle = angle
            self.applyOrientation()
        }
    }

    // MARK: Configuration (sessionQueue only)

    private func configure(position newPosition: AVCaptureDevice.Position) {
        guard let device = Self.device(for: newPosition) ?? Self.device(for: position),
              let newInput = try? AVCaptureDeviceInput(device: device) else { return }

        session.beginConfiguration()
        if let old = input { session.removeInput(old) }
        if session.canAddInput(newInput) {
            session.addInput(newInput)
            input = newInput
            position = device.position
        }
        if !session.outputs.contains(output) {
            output.videoSettings = [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA]
            output.alwaysDiscardsLateVideoFrames = true
            output.setSampleBufferDelegate(self, queue: frameQueue)
            if session.canAddOutput(output) { session.addOutput(output) }
        }
        let preset: AVCaptureSession.Preset = height >= 1080 ? .hd1920x1080 : (height >= 720 ? .hd1280x720 : .vga640x480)
        session.sessionPreset = session.canSetSessionPreset(preset) ? preset : .high
        applyOrientation()
        session.commitConfiguration()
        applyFrameRate(device)
    }

    private func applyOrientation() {
        guard let connection = output.connection(with: .video) else { return }
        if #available(iOS 17.0, *) {
            if connection.isVideoRotationAngleSupported(rotationAngle) {
                connection.videoRotationAngle = rotationAngle
            }
        } else if connection.isVideoOrientationSupported {
            switch Int(rotationAngle) {
            case 0: connection.videoOrientation = .landscapeRight
            case 180: connection.videoOrientation = .landscapeLeft
            case 270: connection.videoOrientation = .portraitUpsideDown
            default: connection.videoOrientation = .portrait
            }
        }
        if connection.isVideoMirroringSupported {
            connection.automaticallyAdjustsVideoMirroring = false
            connection.isVideoMirrored = false  // mirroring is a PC-side control
        }
    }

    private func applyFrameRate(_ device: AVCaptureDevice) {
        let maxFps = device.activeFormat.videoSupportedFrameRateRanges.map { $0.maxFrameRate }.max() ?? 30
        let target = Int32(min(Double(fps), maxFps))
        guard target > 0, (try? device.lockForConfiguration()) != nil else { return }
        let duration = CMTime(value: 1, timescale: target)
        device.activeVideoMinFrameDuration = duration
        device.activeVideoMaxFrameDuration = duration
        device.unlockForConfiguration()
    }

    // MARK: Frames

    func captureOutput(
        _ output: AVCaptureOutput,
        didOutput sampleBuffer: CMSampleBuffer,
        from connection: AVCaptureConnection
    ) {
        guard wantsFrames, let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
        let image = CIImage(cvPixelBuffer: pixelBuffer)
        let options: [CIImageRepresentationOption: Any] = [
            CIImageRepresentationOption(rawValue: kCGImageDestinationLossyCompressionQuality as String): jpegQuality,
        ]
        guard let jpeg = ciContext.jpegRepresentation(
            of: image,
            colorSpace: CGColorSpaceCreateDeviceRGB(),
            options: options
        ) else { return }
        onFrame?(jpeg)
    }
}
