import Foundation

/// 手机端本地状态：目标环境三件套 + 固定出口基线 + 7 天出口历史。
/// 键名与桌面版无耦合（桌面在 env.json / ip-baseline 文件里），这里用 UserDefaults。
final class Store {
    static let shared = Store()

    private let defaults = UserDefaults.standard

    static let countries: [String] = ["US", "JP", "TW", "HK", "SG", "GB", "DE", "FR", "KR", "AU", "CA"]

    /// 与核心 `default_tz_for` 一致。
    static func defaultTimezone(for country: String) -> String {
        switch country {
        case "US": return "America/New_York"
        case "JP": return "Asia/Tokyo"
        case "TW": return "Asia/Taipei"
        case "HK": return "Asia/Hong_Kong"
        case "SG": return "Asia/Singapore"
        case "GB": return "Europe/London"
        case "DE": return "Europe/Berlin"
        case "FR": return "Europe/Paris"
        case "KR": return "Asia/Seoul"
        case "AU": return "Australia/Sydney"
        case "CA": return "America/Toronto"
        default: return "America/New_York"
        }
    }

    /// 与核心 `locale_for` 一致。
    static func defaultLocale(for country: String) -> String {
        switch country {
        case "US": return "en_US"
        case "JP": return "ja_JP"
        case "TW": return "zh_TW"
        case "HK": return "zh_HK"
        case "SG": return "en_SG"
        case "GB": return "en_GB"
        case "DE": return "de_DE"
        case "FR": return "fr_FR"
        case "KR": return "ko_KR"
        case "AU": return "en_AU"
        case "CA": return "en_CA"
        default: return "en_US"
        }
    }

    var target: Target {
        get {
            let country = defaults.string(forKey: "target.country") ?? "US"
            let timezone = defaults.string(forKey: "target.timezone") ?? Store.defaultTimezone(for: country)
            let locale = defaults.string(forKey: "target.locale") ?? Store.defaultLocale(for: country)
            return Target(country: country, timezone: timezone, locale: locale)
        }
        set {
            defaults.set(newValue.country, forKey: "target.country")
            defaults.set(newValue.timezone, forKey: "target.timezone")
            defaults.set(newValue.locale, forKey: "target.locale")
        }
    }

    /// 全栈形态的节点出站：单个 sing-box outbound JSON（用户粘贴）。
    var outboundJSON: String {
        get { defaults.string(forKey: "proxy.outbound") ?? "" }
        set { defaults.set(newValue, forKey: "proxy.outbound") }
    }

    var baselineKey: String? { defaults.string(forKey: "baseline.key") }
    var baselineIP: String? { defaults.string(forKey: "baseline.ip") }
    var baselineSince: TimeInterval { defaults.double(forKey: "baseline.since") }

    func setBaseline(key: String, ip: String, now: TimeInterval) {
        defaults.set(key, forKey: "baseline.key")
        defaults.set(ip, forKey: "baseline.ip")
        defaults.set(now, forKey: "baseline.since")
    }

    func resetBaseline() {
        defaults.removeObject(forKey: "baseline.key")
        defaults.removeObject(forKey: "baseline.ip")
        defaults.removeObject(forKey: "baseline.since")
    }

    private var history: [String: TimeInterval] {
        get {
            guard let data = defaults.data(forKey: "egress.history"),
                  let obj = try? JSONDecoder().decode([String: TimeInterval].self, from: data) else {
                return [:]
            }
            return obj
        }
        set {
            if let data = try? JSONEncoder().encode(newValue) {
                defaults.set(data, forKey: "egress.history")
            }
        }
    }

    /// 记录 7 天内的出口身份，返回窗口内去重个数（含本次）。
    @discardableResult
    func recordEgress(key: String, now: TimeInterval) -> Int {
        var map = history
        let cutoff = now - 7 * 86400
        map = map.filter { $0.value >= cutoff }
        map[key] = now
        history = map
        return map.keys.count
    }
}
