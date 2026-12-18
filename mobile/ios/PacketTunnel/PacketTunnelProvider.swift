import Foundation
import Libbox
import NetworkExtension

/// PacketTunnel 扩展入口：把 App 传入的 sing-box JSON 配置交给内嵌 libbox 内核，接管系统全部流量。
/// 启动序列与失败语义对照 sing-box-for-apple（GPL-3.0-or-later）的 ExtensionProvider。
final class PacketTunnelProvider: NEPacketTunnelProvider {
    private var commandServer: LibboxCommandServer?
    private lazy var platformInterface = PlatformInterface(self)

    override func startTunnel(options: [String: NSObject]?) async throws {
        do {
            try await startTunnel0(options: options)
        } catch {
            ExtensionShared.writeStatus([
                "state": "failed",
                "tunUp": platformInterface.tunUp,
                "error": error.localizedDescription,
            ])
            ExtensionLog.append("startTunnel failed: \(error.localizedDescription)")
            throw error
        }
    }

    private func startTunnel0(options: [String: NSObject]?) async throws {
        // 启动配置来源：startVPNTunnel(options:) 传入优先；onDemand 自动拉起时没有 options，回落到 App 预先写入的 config.json。
        var configContent = options?["configContent"] as? String
        if configContent == nil || configContent?.isEmpty == true {
            configContent = ExtensionShared.readConfig()
        }
        guard let configContent, !configContent.isEmpty else {
            throw NSError(domain: "PacketTunnelProvider", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: "缺少内核配置：先在 App 设置里填写出站 JSON 并开启隧道"])
        }

        // basePath 必须直接用 App Group 容器根目录：libbox 会在 basePath 下建 command.sock，
        // Darwin 的 sun_path 上限 104 字节（含结尾 NUL），容器路径已 83 字节，
        // 再加 "/singbox/command.sock" 正好 104 → bind 报 invalid argument。
        // 与官方 sing-box-for-apple 的 FilePath.sharedDirectory 取法一致。
        let base: URL
        if let container = ExtensionShared.containerURL {
            base = container
        } else {
            base = URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true)
                .appendingPathComponent("cc", isDirectory: true)
            try? FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
        }
        let cacheDir = base.appendingPathComponent("Library", isDirectory: true)
            .appendingPathComponent("Caches", isDirectory: true)
        let working = cacheDir.appendingPathComponent("Working", isDirectory: true)
        let temp = cacheDir
        try? FileManager.default.createDirectory(at: working, withIntermediateDirectories: true)

        ExtensionShared.writeStatus(["state": "starting", "tunUp": false])

        let setupOptions = LibboxSetupOptions()
        setupOptions.basePath = base.path
        setupOptions.workingPath = working.path
        setupOptions.tempPath = temp.path
        setupOptions.logMaxLines = 2000
        var setupError: NSError?
        LibboxSetup(setupOptions, &setupError)
        if let setupError { throw setupError }

        var stderrError: NSError?
        LibboxRedirectStderr(temp.appendingPathComponent("stderr.log").path, &stderrError)
        if let stderrError { throw stderrError }

        // NE 内存上限约 50 MiB：开内存看门狗（45 MiB Go 运行时限 + GC 收紧）。
        LibboxSetMemoryLimit(true)

        var serverError: NSError?
        commandServer = LibboxNewCommandServer(platformInterface, platformInterface, &serverError)
        if let serverError { throw serverError }
        guard let commandServer else {
            throw NSError(domain: "PacketTunnelProvider", code: 2, userInfo: [NSLocalizedDescriptionKey: "内核命令服务创建失败"])
        }
        try commandServer.start()

        let overrideOptions = LibboxOverrideOptions()
        try commandServer.startOrReloadService(configContent, options: overrideOptions)

        ExtensionShared.writeStatus([
            "state": "running",
            "tunUp": platformInterface.tunUp,
            "version": LibboxVersion(),
        ])
        ExtensionLog.append("tunnel started, libbox \(LibboxVersion()), tunUp=\(platformInterface.tunUp)")
    }

    override func stopTunnel(with reason: NEProviderStopReason) async {
        ExtensionLog.append("stopTunnel reason=\(reason.rawValue)")
        ExtensionShared.writeStatus(["state": "stopping", "tunUp": platformInterface.tunUp])
        try? commandServer?.closeService()
        platformInterface.reset()
        try? await Task.sleep(nanoseconds: 100_000_000)
        commandServer?.close()
        commandServer = nil
        ExtensionShared.writeStatus(["state": "stopped", "tunUp": false])
    }

    override func handleAppMessage(_ messageData: Data) async -> Data? {
        guard let container = ExtensionShared.containerURL else { return nil }
        return try? Data(contentsOf: container.appendingPathComponent(ExtensionShared.statusFile))
    }

    override func sleep() async {
        commandServer?.pause()
    }

    override func wake() {
        commandServer?.wake()
    }
}
