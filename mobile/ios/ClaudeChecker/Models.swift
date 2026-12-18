import Foundation

/// 与桌面版核心 `CHECK_SPECS` 对齐的 16 个稳定检查 ID。
/// 显示名可以调整，rawValue 不能改；跨端报告用同一套 ID 对照。
enum CheckID: String, CaseIterable, Identifiable {
    case proxyCore = "proxy_core"
    case tun = "tun"
    case egressIP = "egress_ip"
    case ipStability = "ip_stability"
    case timezone = "timezone"
    case locale = "locale"
    case ipv6 = "ipv6"
    case dns = "dns"
    case webrtc = "webrtc"
    case bodyguard = "bodyguard"
    case rules = "rules"
    case clientLanguage = "client_language"
    case asn = "asn"
    case ipPurity = "ip_purity"
    case ecosystem = "ecosystem"
    case dnsLeak = "dns_leak"

    var id: String { rawValue }

    var title: String {
        switch self {
        case .proxyCore: return "代理内核"
        case .tun: return "TUN网卡"
        case .egressIP: return "出口IP"
        case .ipStability: return "IP一致"
        case .timezone: return "时区"
        case .locale: return "地区"
        case .ipv6: return "IPv6"
        case .dns: return "DNS"
        case .webrtc: return "WebRTC"
        case .bodyguard: return "保镖"
        case .rules: return "规则置顶"
        case .clientLanguage: return "客户端语言"
        case .asn: return "ASN属性"
        case .ipPurity: return "IP纯净度"
        case .ecosystem: return "生态可达性"
        case .dnsLeak: return "DNS泄露"
        }
    }

    /// 与桌面版 CHECK_SPECS 一致：关键项失败即判环境未通过。
    var critical: Bool {
        switch self {
        case .proxyCore, .tun, .egressIP, .timezone, .locale, .ipv6, .bodyguard, .rules:
            return true
        default:
            return false
        }
    }
}

enum Verdict: String {
    case ok
    case warn
    case fail
    case skip

    var label: String {
        switch self {
        case .ok: return "通过"
        case .warn: return "注意"
        case .fail: return "未通过"
        case .skip: return "跳过"
        }
    }
}

struct CheckResult: Identifiable {
    let id: CheckID
    var verdict: Verdict
    var detail: String

    var ident: String { id.rawValue }

    /// 与桌面版 `checkdetail` 文本行同构：名称=verdict:detail，可直接喂给 `report`。
    var line: String {
        "\(id.title)=\(verdict.rawValue):\(detail)"
    }
}

struct Target: Equatable {
    var country: String
    var timezone: String
    var locale: String
}
