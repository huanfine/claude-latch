import Foundation

/// 全栈形态的内核配置生成器与静态自审。
///
/// 输入：用户提供的单个 sing-box 出站 JSON（节点）。
/// 输出：一份完整的 sing-box 1.13 配置（TUN 入站 + fake-ip DNS + 加密 DoH + Claude 域名置顶规则 + 全流量走代理），
/// 并给出与桌面 `dns_audit` / `expected_rules` 同构的静态审计结论，供「规则置顶」「DNS泄露」两项做第一层证据。
enum ConfigBuilder {
    static let fakeIPPrefix = "198.18."
    static let proxyTag = "proxy"
    static let directTag = "direct"
    static let dnsCNTag = "dns-cn"

    /// 与桌面 route_ok 的三个探测域名一致。
    static let claudeProbeDomains = ["claude.ai", "api.anthropic.com", "claudeusercontent.com"]
    /// Claude 域名置顶规则的 domain_suffix（含子域）。
    static let claudeRuleSuffixes = ["claude.ai", "anthropic.com", "claudeusercontent.com"]
    /// 经代理的海外加密 DoH（与桌面 dns_audit 的海外加密上游口径一致）。
    static let proxyDoHServers = [("doh-cloudflare", "1.1.1.1"), ("doh-google", "8.8.8.8")]
    /// 仅用于解析节点域名（对应桌面 proxy-server-nameserver：国内 DoH 直连，避免解析节点要走代理的死锁）。
    static let nodeResolveDoHServer = ("dns-cn", "223.5.5.5")

    struct BuildResult {
        let json: String?
        let error: String?
    }

    /// 与 TunnelManager.appGroup 相同；单独写一份字面量，便于 ConfigBuilder 脱离 NetworkExtension 在宿主机做单测。
    static let appGroupID = "group.com.huanfine.claudechecker"

    private static var containerURL: URL? {
        FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: appGroupID)
    }

    /// 最近一次写入 App Group 的配置（= 当前隧道运行的配置）。
    static func readStoredConfig() -> String? {
        guard let url = containerURL?.appendingPathComponent("config.json") else { return nil }
        return try? String(contentsOf: url, encoding: .utf8)
    }

    // MARK: - 生成配置

    static func build(outboundJSON: String) -> BuildResult {
        let trimmed = outboundJSON.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            return BuildResult(json: nil, error: "未配置节点：到「设置」粘贴 sing-box 出站 JSON")
        }
        guard let data = trimmed.data(using: .utf8),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return BuildResult(json: nil, error: "出站 JSON 解析失败：需为单个 sing-box outbound 对象（如 {\"type\":\"vless\",...}）")
        }
        guard let type = obj["type"] as? String, !type.isEmpty else {
            return BuildResult(json: nil, error: "出站 JSON 缺少 type 字段")
        }
        let nonProxy: Set<String> = ["direct", "block", "dns", "selector", "urltest", "tor"]
        if nonProxy.contains(type) {
            return BuildResult(json: nil, error: "type=\(type) 不是代理出站，请填入节点出站（vless / vmess / trojan / shadowsocks / hysteria2 等）")
        }
        guard let server = obj["server"] as? String, !server.isEmpty, obj["server_port"] != nil else {
            return BuildResult(json: nil, error: "出站 JSON 缺少 server / server_port")
        }

        var outbound = obj
        outbound["tag"] = proxyTag
        if outbound["domain_resolver"] == nil {
            outbound["domain_resolver"] = dnsCNTag
        }

        let dnsServers: [[String: Any]] = [
            ["type": "https", "tag": proxyDoHServers[0].0, "server": proxyDoHServers[0].1, "detour": proxyTag],
            ["type": "https", "tag": proxyDoHServers[1].0, "server": proxyDoHServers[1].1, "detour": proxyTag],
            // 不设 detour：不写 detour 的 DNS 服务器走默认直连 dialer；写 detour=direct 会被 sing-box 拒绝
            //（"detour to an empty direct outbound makes no sense"，direct 出站未配置任何 dialer 选项即视为空）。
            ["type": "https", "tag": nodeResolveDoHServer.0, "server": nodeResolveDoHServer.1],
            ["type": "fakeip", "tag": "fakeip", "inet4_range": "198.18.0.0/15", "inet6_range": "fc00::/18"],
        ]

        let config: [String: Any] = [
            "log": ["level": "warn"],
            "dns": [
                "servers": dnsServers,
                "rules": [
                    ["query_type": ["A", "AAAA"], "server": "fakeip"],
                ],
                "final": proxyDoHServers[0].0,
                "strategy": "prefer_ipv4",
            ],
            "inbounds": [
                [
                    "type": "tun",
                    "tag": "tun-in",
                    "address": ["172.19.0.1/30", "fdfe:dcba:9876::1/126"],
                    "mtu": 9000,
                    "auto_route": true,
                ] as [String: Any],
            ],
            "outbounds": [
                outbound,
                ["type": "direct", "tag": directTag],
            ],
            "route": [
                "rules": [
                    ["domain_suffix": claudeRuleSuffixes, "outbound": proxyTag],
                    ["ip_is_private": true, "outbound": directTag],
                ],
                "final": proxyTag,
                "default_domain_resolver": dnsCNTag,
            ] as [String: Any],
        ]

        guard let out = try? JSONSerialization.data(withJSONObject: config, options: [.prettyPrinted, .sortedKeys]),
              let json = String(data: out, encoding: .utf8) else {
            return BuildResult(json: nil, error: "配置序列化失败")
        }
        return BuildResult(json: json, error: nil)
    }

    // MARK: - 静态审计

    struct AuditResult {
        var hasConfig = false
        var issues: [String] = []
        var rulesOK = false
        var rulesDetail = "未配置"
        var dnsOK = false
        var dnsDetail = "未配置"
    }

    static func audit(configJSON: String?) -> AuditResult {
        var result = AuditResult()
        guard let configJSON, !configJSON.isEmpty,
              let data = configJSON.data(using: .utf8),
              let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return result
        }
        result.hasConfig = true
        let route = root["route"] as? [String: Any] ?? [:]
        let rules = route["rules"] as? [[String: Any]] ?? []
        let routeFinal = route["final"] as? String
        let outbounds = root["outbounds"] as? [[String: Any]] ?? []
        let firstOutboundTag = outbounds.first?["tag"] as? String

        // —— 规则置顶：对每个 Claude 探测域名求值「第一条命中的规则」——
        var ruleMisses: [String] = []
        var hits: [String] = []
        for domain in claudeProbeDomains {
            var matchedTag: String?
            for rule in rules {
                if ruleMatchesDomain(rule, domain: domain) {
                    matchedTag = (rule["outbound"] as? String) ?? routeFinal ?? firstOutboundTag
                    break
                }
            }
            if matchedTag == nil {
                matchedTag = routeFinal ?? firstOutboundTag
            }
            if matchedTag == proxyTag {
                hits.append(domain)
            } else {
                ruleMisses.append("\(domain)→\(matchedTag ?? "无")")
            }
        }
        result.rulesOK = ruleMisses.isEmpty
        result.rulesDetail = ruleMisses.isEmpty
            ? "Claude 域名首条命中规则 → \(proxyTag)（\(hits.joined(separator: " / "))）"
            : "域名未命中代理规则：\(ruleMisses.joined(separator: "、"))"

        // —— DNS 泄露静态审计：同构于桌面 dns_audit（无明文上游 / 无 fallback 并发 / 有经代理的海外加密上游）——
        var issues: [String] = []
        let dns = root["dns"] as? [String: Any] ?? [:]
        if dns["fallback"] != nil {
            issues.append("存在 fallback 并发查询（泄露源头）")
        }
        let servers = dns["servers"] as? [[String: Any]] ?? []
        if servers.isEmpty { issues.append("dns.servers 为空") }
        var hasFakeIP = false
        var hasProxyEncrypted = false
        var serverTags = Set<String>()
        for server in servers {
            let tag = server["tag"] as? String ?? "?"
            serverTags.insert(tag)
            let type = server["type"] as? String ?? ""
            let detour = server["detour"] as? String
            switch type {
            case "fakeip":
                hasFakeIP = true
            case "https", "tls", "quic", "h3":
                if tag == dnsCNTag {
                    // 仅解析节点域名：直连国内 DoH（对应桌面 proxy-server-nameserver），不算泄露上游。
                    // 必须不设 detour：sing-box 1.13 禁止 detour 指向空的 direct 出站。
                    let detour = server["detour"] as? String ?? ""
                    if !detour.isEmpty {
                        issues.append("\(tag) 不应设 detour（直连解析节点域名）")
                    }
                } else if detour == proxyTag {
                    hasProxyEncrypted = true
                } else {
                    issues.append("\(tag) 未走代理（detour=\(detour ?? "无")）")
                }
            default:
                issues.append("\(tag) 明文/本地上游（type=\(type.isEmpty ? "legacy" : type)）")
            }
        }
        if !hasFakeIP { issues.append("缺 fake-ip 服务器（查询未被隧道接管）") }
        if !hasProxyEncrypted { issues.append("无经代理的海外加密上游（nameserver）") }
        let dnsRules = dns["rules"] as? [[String: Any]] ?? []
        let hijacked = dnsRules.contains { ($0["server"] as? String) == "fakeip" }
        if !hijacked { issues.append("DNS 规则未把查询指向 fake-ip") }
        let dnsFinal = (dns["final"] as? String) ?? (servers.first?["tag"] as? String) ?? ""
        if !proxyDoHServers.map({ $0.0 }).contains(dnsFinal) {
            issues.append("dns.final 未指向经代理的加密上游（\(dnsFinal.isEmpty ? "空" : dnsFinal)）")
        }
        result.issues = issues
        result.dnsOK = issues.isEmpty
        result.dnsDetail = issues.isEmpty
            ? "上游仅加密 DoH（经代理）· 无 fallback 并发 · 查询走 fake-ip"
            : issues.joined(separator: "；")
        return result
    }

    private static func ruleMatchesDomain(_ rule: [String: Any], domain: String) -> Bool {
        // 生成器只产生非逻辑规则；其他字段（ip_cidr 等）对域名不匹配，忽略。
        if let domains = rule["domain"] as? [String], domains.contains(domain) {
            return true
        }
        if let suffixes = rule["domain_suffix"] as? [String] {
            for suffix in suffixes {
                let normalized = suffix.hasPrefix(".") ? String(suffix.dropFirst()) : suffix
                if domain == normalized || domain.hasSuffix("." + normalized) {
                    return true
                }
            }
        }
        return false
    }
}
