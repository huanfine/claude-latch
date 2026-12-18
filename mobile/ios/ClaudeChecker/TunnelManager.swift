import Foundation
import NetworkExtension

/// 全栈形态的隧道控制：向系统注册本 App 的 PacketTunnel 扩展（NETunnelProviderManager），
/// 启动/停止隧道，并读取扩展写在 App Group 里的状态文件（内核是否 running、TUN 是否建立、版本）。
@MainActor
final class TunnelManager: NSObject, ObservableObject {
    static let shared = TunnelManager()

    static let appGroup = "group.com.huanfine.claudechecker"
    static let extensionBundleID = "com.huanfine.claudechecker.packettunnel"
    private static let statusFile = "status.json"
    private static let configFile = "config.json"

    struct ExtensionStatus: Codable, Equatable {
        var state: String = "unknown"
        var tunUp: Bool = false
        var version: String = ""
        var error: String = ""
        var updatedAt: Double = 0
    }

    @Published private(set) var status: NEVPNStatus = .disconnected
    @Published private(set) var onDemandEnabled = false
    @Published private(set) var enabled = false
    @Published private(set) var extensionStatus: ExtensionStatus?
    @Published var lastError: String = ""

    private var manager: NETunnelProviderManager?
    private var loading = false

    private override init() {
        super.init()
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(vpnStatusChanged(_:)),
            name: .NEVPNStatusDidChange,
            object: nil
        )
    }

    @objc private nonisolated func vpnStatusChanged(_ notification: Notification) {
        Task { @MainActor [weak self] in
            self?.syncFromManager()
        }
    }

    var isConnected: Bool { status == .connected }
    var statusText: String {
        switch status {
        case .connected: return "已连接"
        case .connecting: return "连接中…"
        case .disconnecting: return "断开中…"
        case .reasserting: return "重连中…"
        case .invalid: return "已失效"
        case .disconnected: return "未开启"
        @unknown default: return "未知"
        }
    }

    private var containerURL: URL? {
        FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: Self.appGroup)
    }

    // MARK: - 加载 / 同步

    func reload() async {
        if loading { return }
        loading = true
        defer { loading = false }
        do {
            let managers = try await NETunnelProviderManager.loadAllFromPreferences()
            if let existing = managers.first(where: { manager in
                (manager.protocolConfiguration as? NETunnelProviderProtocol)?.providerBundleIdentifier == Self.extensionBundleID
            }) {
                manager = existing
            }
        } catch {
            lastError = "读取系统 VPN 配置失败：\(error.localizedDescription)"
        }
        syncFromManager()
    }

    private func syncFromManager() {
        status = manager?.connection.status ?? .disconnected
        enabled = manager?.isEnabled ?? false
        onDemandEnabled = manager?.isOnDemandEnabled ?? false
        extensionStatus = readExtensionStatus()
    }

    private func readExtensionStatus() -> ExtensionStatus? {
        guard let url = containerURL?.appendingPathComponent(Self.statusFile),
              let data = try? Data(contentsOf: url) else { return nil }
        if let payload = try? JSONDecoder().decode(ExtensionStatus.self, from: data) {
            return payload
        }
        guard let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
        var s = ExtensionStatus()
        s.state = obj["state"] as? String ?? "unknown"
        s.tunUp = (obj["tunUp"] as? Bool) ?? false
        s.version = obj["version"] as? String ?? ""
        s.error = obj["error"] as? String ?? ""
        s.updatedAt = (obj["updatedAt"] as? Double) ?? 0
        return s
    }

    // MARK: - 启动 / 停止

    /// 启动隧道：把配置同时写进 App Group（供 onDemand 自动拉起时读取）并随 startVPNTunnel 的 options 传入。
    func start(configContent: String) async {
        lastError = ""
        if let container = containerURL {
            try? Data(configContent.utf8).write(to: container.appendingPathComponent(Self.configFile), options: .atomic)
        }
        do {
            let m = try await prepareManager()
            m.isEnabled = true
            m.isOnDemandEnabled = true
            m.onDemandRules = [NEOnDemandRuleConnect()]
            try await m.saveToPreferences()
            manager = m
            guard let session = m.connection as? NETunnelProviderSession else {
                lastError = "系统未提供 NETunnelProviderSession"
                syncFromManager()
                return
            }
            try session.startVPNTunnel(options: ["configContent": NSString(string: configContent)])
            lastError = ""
            syncFromManager()
        } catch {
            lastError = "启动隧道失败：\(error.localizedDescription)"
            extensionStatus = readExtensionStatus()
            syncFromManager()
        }
    }

    func stop() async {
        guard let m = manager else { return }
        do {
            if m.isOnDemandEnabled {
                m.isOnDemandEnabled = false
                m.onDemandRules = []
                try await m.saveToPreferences()
            }
        } catch {
            lastError = "关闭常驻守护失败：\(error.localizedDescription)"
        }
        m.connection.stopVPNTunnel()
        syncFromManager()
    }

    private func prepareManager() async throws -> NETunnelProviderManager {
        let m: NETunnelProviderManager
        if let manager {
            m = manager
        } else {
            let managers = try await NETunnelProviderManager.loadAllFromPreferences()
            if let existing = managers.first(where: { manager in
                (manager.protocolConfiguration as? NETunnelProviderProtocol)?.providerBundleIdentifier == Self.extensionBundleID
            }) {
                m = existing
            } else {
                m = NETunnelProviderManager()
            }
        }

        let proto: NETunnelProviderProtocol
        if let existing = m.protocolConfiguration as? NETunnelProviderProtocol {
            proto = existing
        } else {
            proto = NETunnelProviderProtocol()
        }
        proto.providerBundleIdentifier = Self.extensionBundleID
        proto.serverAddress = "claude-checker-local"
        // 全路由：includeAllNetworks 把连接 scoped 进隧道，断线/切换网络时丢弃未走隧道的流量。
        proto.includeAllNetworks = true
        proto.excludeLocalNetworks = false
        if #available(iOS 16.4, *) {
            proto.excludeAPNs = true
            proto.excludeCellularServices = true
        }
        m.protocolConfiguration = proto
        m.localizedDescription = "Claude 环境检查器"
        return m
    }
}
