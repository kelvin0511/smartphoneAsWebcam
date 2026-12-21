import SwiftUI

@main
struct PhoneCamApp: App {
    @StateObject private var model = StreamModel()
    @Environment(\.scenePhase) private var scenePhase

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(model)
                .onAppear { model.activate() }
                .onChange(of: scenePhase) { phase in
                    if phase == .active {
                        model.activate()
                    } else if phase == .background {
                        model.deactivate()
                    }
                }
        }
    }
}
