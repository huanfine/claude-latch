import Foundation

/// 扩展与主 App 共享的状态通道：App Group 容器下的 status.json / config.json / libbox.log。
/// 共享常量与主 App 的 TunnelManager 保持一致（两处都写死同一个 App Group ID）。
enum ExtensionShared {
    static let appGroup = "group.com.huanfine.claudechecker"
    static let statusFile = "status.json"
    static let configFile = "config.json"
    /// 不能叫 libbox.log：libbox 自身也会在 basePath（App Group 根）写同名日志，会互相覆盖。
    static let logFile = "extension.log"

    static var containerURL: URL? {
        FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroup)
    }

    static func writeStatus(_ payload: [String: Any]) {
        guard let container = containerURL else { return }
        var merged = payload
        merged["updatedAt"] = Date().timeIntervalSince1970
        guard let data = try? JSONSerialization.data(withJSONObject: merged, options: []) else { return }
        try? data.write(to: container.appendingPathComponent(statusFile), options: .atomic)
    }

    static func readConfig() -> String? {
        guard let container = containerURL else { return nil }
        return try? String(contentsOf: container.appendingPathComponent(configFile), encoding: .utf8)
    }
}

enum ExtensionLog {
    private static let queue = DispatchQueue(label: "claudechecker.extension.log")
    private static let maxBytes = 128 * 1024

    static func append(_ message: String) {
        queue.async {
            guard let container = ExtensionShared.containerURL else { return }
            let url = container.appendingPathComponent(ExtensionShared.logFile)
            let line = "\(Date().timeIntervalSince1970) \(message)\n"
            if let handle = try? FileHandle(forWritingTo: url) {
                defer { try? handle.close() }
                _ = try? handle.seekToEnd()
                try? handle.write(contentsOf: Data(line.utf8))
                if let size = try? handle.offsetInFile, size > UInt64(maxBytes) {
                    try? handle.truncate(atOffset: 0)
                }
            } else {
                try? Data(line.utf8).write(to: url)
            }
        }
    }
}
