import SwiftUI

struct ContentView: View {
    @StateObject private var coordinator = SyncCoordinator()

    var body: some View {
        NavigationStack {
            VStack(spacing: 24) {
                Image(systemName: "waveform.path.ecg")
                    .font(.system(size: 56))
                    .foregroundStyle(.tint)

                Text("Tessera")
                    .font(.largeTitle.bold())
                Text("Correlate your wearable signals with the people, places and activities in your life.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .padding(.horizontal)

                GroupBox {
                    LabeledContent("Status", value: coordinator.status)
                    LabeledContent("Last sync",
                                   value: coordinator.lastSync?.formatted(date: .abbreviated, time: .shortened) ?? "Never")
                }
                .padding(.horizontal)

                VStack(spacing: 12) {
                    Button("Authorize Health & Photos") {
                        Task { await coordinator.authorize() }
                    }
                    .buttonStyle(.bordered)

                    Button {
                        Task { await coordinator.syncNow() }
                    } label: {
                        if coordinator.isSyncing { ProgressView() } else { Text("Sync now") }
                    }
                    .buttonStyle(.borderedProminent)
                    .disabled(coordinator.isSyncing)
                }

                Spacer()
                Text("Face clustering runs entirely on-device. Only anonymous presence events are sent.")
                    .font(.caption2)
                    .foregroundStyle(.tertiary)
                    .multilineTextAlignment(.center)
                    .padding()
            }
            .padding()
            .navigationTitle("")
        }
    }
}

#Preview {
    ContentView()
}
