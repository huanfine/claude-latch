import Foundation

enum IPClassKind {
    case residential
    case hosting
    case unknown
}

/// 移植自核心 `ip_key` / `ip_show` / `ip_class`，口径保持一致。
enum IPTools {
    /// 出口身份：v4 原样；v6 取 /64 前缀（前 4 段）。
    static func ipKey(_ ip: String) -> String {
        if ip.isEmpty { return "" }
        if ip.contains(":") {
            let parts = ip.split(separator: ":", omittingEmptySubsequences: false)
            return "v6:" + parts.prefix(4).joined(separator: ":")
        }
        return "v4:" + ip
    }

    static func ipShow(_ key: String) -> String {
        if key.hasPrefix("v4:") || key.hasPrefix("v6:") { return String(key.dropFirst(3)) }
        return key
    }

    // 与核心 ip_class 的 case 模式逐条对应（顺序：住宅白名单 → 机房关键词 → unknown）。
    private static let residentialPatterns: [String] = [
        "comcast", "at&t", "verizon", "spectrum", "charter", "cox", "t-mobile", "cable", "esidential",
        "centurylink", "frontier", "windstream", "mediacom", "suddenlink",
        "ntt", "kddi", "softbank", "iij", "ocn", "so-net",
        "koreatelecom", "ktcorp", "skbroadband", "sktelecom", "lgu+", "lgpowercomm", "dacom",
        "hinet", "chunghwa", "kbro", "taiwan", "fareastone", "datacommunication",
        "singtel", "starhub", "m1limited",
        "hkt", "pccw", "hkbn", "hgc",
        "britishtelecom", "btgroup", "skybroadband", "virginmedia", "talktalk", "vodafone",
        "deutschetelekom", "telefonicagermany", "o2germany",
        "bellcanada", "rogers", "telus", "shawcommunications",
        "telstra", "optus", "tpg", "iinet"
    ]

    private static let hostingPatterns: [String] = [
        "hosting", "datacenter", "datacentre", "colocation", "colocrossing", "server", "vps",
        "cloud", "dedicated", "backbone", "transit", "cdn", "telehouse", "equinix",
        "digitalocean", "linode", "vultr", "hetzner", "ovh", "leaseweb", "racknerd",
        "choopa", "contabo", "amazon", "google", "microsoft", "alibaba", "tencent"
    ]

    static func classify(_ org: String) -> IPClassKind {
        let normalized = org.lowercased().filter { $0 != " " && $0 != "," }
        if normalized.isEmpty { return .unknown }
        if residentialPatterns.contains(where: { normalized.contains($0) }) { return .residential }
        if hostingPatterns.contains(where: { normalized.contains($0) }) { return .hosting }
        return .unknown
    }

    static func jsonObject(_ body: String) -> [String: Any]? {
        guard let data = body.data(using: .utf8),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }
        return obj
    }

    /// 递归查找 key（对齐桌面端把多行 JSON 压平后取字段的做法）。
    static func field(_ obj: Any, _ key: String) -> Any? {
        if let dict = obj as? [String: Any] {
            if let value = dict[key] { return value }
            for (_, value) in dict {
                if let found = field(value, key) { return found }
            }
        } else if let arr = obj as? [Any] {
            for value in arr {
                if let found = field(value, key) { return found }
            }
        }
        return nil
    }

    static func boolField(_ obj: Any, _ key: String) -> Bool {
        if let v = field(obj, key) as? Bool { return v }
        if let v = field(obj, key) as? NSNumber { return v.boolValue }
        return false
    }

    static func stringField(_ obj: Any, _ key: String) -> String {
        if let v = field(obj, key) as? String { return v }
        if let v = field(obj, key) as? NSNumber { return v.stringValue }
        return ""
    }

    static func intField(_ obj: Any, _ key: String) -> Int? {
        if let v = field(obj, key) as? NSNumber { return v.intValue }
        if let v = field(obj, key) as? String { return Int(v) }
        return nil
    }
}
