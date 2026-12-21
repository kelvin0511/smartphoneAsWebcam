import AVFoundation
import SwiftUI

struct CameraPreview: UIViewRepresentable {
    let session: AVCaptureSession

    final class PreviewView: UIView {
        override class var layerClass: AnyClass { AVCaptureVideoPreviewLayer.self }
        var previewLayer: AVCaptureVideoPreviewLayer { layer as! AVCaptureVideoPreviewLayer }
    }

    func makeUIView(context: Context) -> PreviewView {
        let view = PreviewView()
        view.previewLayer.session = session
        view.previewLayer.videoGravity = .resizeAspect
        view.backgroundColor = .black
        return view
    }

    func updateUIView(_ uiView: PreviewView, context: Context) {}
}

struct ContentView: View {
    @EnvironmentObject var model: StreamModel

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            CameraPreview(session: model.streamer.session).ignoresSafeArea()

            VStack(spacing: 12) {
                statusBanner
                Spacer()
                controls
            }
            .padding()

            if model.dimmed {
                Color.black.ignoresSafeArea()
                    .onTapGesture { model.setDimmed(false) }
                    .overlay(
                        Text("Screen dimmed by PC. Tap to wake.")
                            .font(.footnote).foregroundColor(.gray)
                    )
            }
        }
        .preferredColorScheme(.dark)
    }

    private var statusBanner: some View {
        VStack(spacing: 6) {
            HStack(spacing: 8) {
                Circle().fill(model.pcConnected ? Color.green : Color.orange).frame(width: 10, height: 10)
                Text(model.pcConnected ? "Streaming to PC over USB" : "Waiting for PC… keep this screen open")
                    .font(.subheadline.weight(.semibold))
            }
            if model.cameraDenied {
                Text("Camera access is off. Enable it in Settings > PhoneCam.")
                    .font(.footnote).foregroundColor(.red)
            }
            if let host = model.rejectedHost {
                Text("Blocked a non-USB connection from \(host).")
                    .font(.footnote).foregroundColor(.yellow)
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 10)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 14))
    }

    private var controls: some View {
        VStack(spacing: 12) {
            HStack {
                Button {
                    model.toggleFacing()
                } label: {
                    Label(model.facing == "user" ? "Front camera" : "Back camera",
                          systemImage: "arrow.triangle.2.circlepath.camera")
                }
                .buttonStyle(.borderedProminent)

                Spacer()

                Picker("Quality", selection: Binding(
                    get: { model.quality },
                    set: { model.setQuality($0) }
                )) {
                    ForEach(StreamModel.qualities, id: \.value) { item in
                        Text(item.label).tag(item.value)
                    }
                }
                .pickerStyle(.menu)
            }

            Toggle("Allow non-USB connections (less secure)", isOn: $model.allowAnyHost)
                .font(.footnote)
        }
        .padding(14)
        .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 14))
    }
}
