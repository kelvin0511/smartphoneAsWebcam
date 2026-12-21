import Foundation
import Network
import UIKit

/// TCP server that the PC reaches through usbmuxd (over the USB cable).
///
/// Framing (both directions): [type: 1 byte][length: 4 bytes big-endian][payload]
///   type 1 = JPEG frame (phone -> PC), type 2 = UTF-8 JSON (both directions).
final class USBServer {
    static let port: UInt16 = 47800

    /// Called on the main queue when a PC connects / disconnects.
    var onConnection: ((Bool) -> Void)?
    /// Called on the main queue for every JSON message received from the PC.
    var onMessage: (([String: Any]) -> Void)?
    /// Called on the main queue when a non-local connection was refused.
    var onRejected: ((String) -> Void)?
    /// Debug switch: accept connections that do not come from the loopback interface.
    var allowAnyHost = false

    private let queue = DispatchQueue(label: "phonecam.usb")
    private var listener: NWListener?
    private var connection: NWConnection?
    private var buffer = Data()
    private var pendingFrames = 0
    private let deviceName = UIDevice.current.name

    var isConnected: Bool { connection != nil }

    func start() {
        queue.async { self.startListener() }
    }

    func restart() {
        queue.async {
            self.listener?.cancel()
            self.listener = nil
            self.startListener()
        }
    }

    func stop() {
        queue.async {
            self.dropConnection()
            self.listener?.cancel()
            self.listener = nil
        }
    }

    private func startListener() {
        guard listener == nil else { return }
        do {
            let params = NWParameters.tcp
            params.allowLocalEndpointReuse = true
            guard let port = NWEndpoint.Port(rawValue: Self.port) else { return }
            let l = try NWListener(using: params, on: port)
            l.newConnectionHandler = { [weak self] conn in self?.accept(conn) }
            l.stateUpdateHandler = { [weak self] state in
                guard let self = self else { return }
                if case .failed = state {
                    self.listener?.cancel()
                    self.listener = nil
                    self.queue.asyncAfter(deadline: .now() + 1) { self.startListener() }
                }
            }
            l.start(queue: queue)
            listener = l
        } catch {
            queue.asyncAfter(deadline: .now() + 1) { self.startListener() }
        }
    }

    private static func isLoopback(_ endpoint: NWEndpoint) -> Bool {
        guard case let .hostPort(host, _) = endpoint else { return false }
        switch host {
        case .ipv4(let addr): return addr.isLoopback
        case .ipv6(let addr): return addr.isLoopback
        case .name(let name, _): return name == "localhost"
        @unknown default: return false
        }
    }

    private func accept(_ conn: NWConnection) {
        if !allowAnyHost && !Self.isLoopback(conn.endpoint) {
            let description = "\(conn.endpoint)"
            conn.cancel()
            DispatchQueue.main.async { self.onRejected?(description) }
            return
        }
        dropConnection()
        connection = conn
        buffer.removeAll()
        pendingFrames = 0
        conn.stateUpdateHandler = { [weak self, weak conn] state in
            guard let self = self, let conn = conn, conn === self.connection else { return }
            switch state {
            case .ready:
                DispatchQueue.main.async { self.onConnection?(true) }
                self.sendJSON([
                    "type": "hello", "app": "PhoneCam iOS", "version": 1, "device": self.deviceName,
                ])
                self.receive(conn)
            case .failed, .cancelled:
                self.dropConnection()
            default:
                break
            }
        }
        conn.start(queue: queue)
    }

    private func dropConnection() {
        guard let conn = connection else { return }
        connection = nil
        conn.stateUpdateHandler = nil
        conn.cancel()
        buffer.removeAll()
        DispatchQueue.main.async { self.onConnection?(false) }
    }

    private func receive(_ conn: NWConnection) {
        conn.receive(minimumIncompleteLength: 1, maximumLength: 65536) { [weak self] data, _, complete, error in
            guard let self = self, conn === self.connection else { return }
            if let data = data, !data.isEmpty {
                self.buffer.append(data)
                self.drain()
            }
            if complete || error != nil {
                self.dropConnection()
            } else {
                self.receive(conn)
            }
        }
    }

    private func drain() {
        while buffer.count >= 5 {
            let base = buffer.startIndex
            let type = buffer[base]
            var length = 0
            for i in 1...4 { length = (length << 8) | Int(buffer[base + i]) }
            if length > 1_048_576 {
                dropConnection()
                return
            }
            guard buffer.count >= 5 + length else { return }
            let payload = buffer.subdata(in: (base + 5)..<(base + 5 + length))
            buffer.removeSubrange(base..<(base + 5 + length))
            if type == 2,
               let obj = try? JSONSerialization.jsonObject(with: payload) as? [String: Any] {
                DispatchQueue.main.async { self.onMessage?(obj) }
            }
        }
    }

    // MARK: Sending

    func sendJSON(_ object: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: object) else { return }
        send(type: 2, payload: data, droppable: false)
    }

    func sendFrame(_ jpeg: Data) {
        send(type: 1, payload: jpeg, droppable: true)
    }

    private func send(type: UInt8, payload: Data, droppable: Bool) {
        queue.async {
            guard let conn = self.connection else { return }
            if droppable {
                // Never queue more than two frames: drop instead, so latency stays low.
                if self.pendingFrames >= 2 { return }
                self.pendingFrames += 1
            }
            var message = Data([type])
            var length = UInt32(payload.count).bigEndian
            withUnsafeBytes(of: &length) { message.append(contentsOf: $0) }
            message.append(payload)
            conn.send(content: message, completion: .contentProcessed { [weak self] _ in
                guard droppable, let self = self else { return }
                self.queue.async { self.pendingFrames = max(0, self.pendingFrames - 1) }
            })
        }
    }
}
