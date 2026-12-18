import Foundation

/// 手机端（全栈形态）的判定：本文件放 9 项与隧道无关的探测（出口 / ASN / 纯净度 / 生态 / 时区 / 地区 / 语言 / IPv6 / IP 一致）；
/// 7 项依赖自带隧道的严格检查（代理内核 / TUN / DNS / WebRTC / 保镖 / 规则置顶 / DNS 泄露）在 StrictChecks.swift。
/// 口径来源：core/claude-switch.sh checkdetail / probe_egress / ip_purity / ip_class。
enum Checks {

    // MARK: - 出口 IP（串行三次采样，跨时间）

    struct EgressOutcome {
        let result: CheckResult
        let ip: String
        let loc: String
    }

    static func traceField(_ body: String, _ name: String) -> String {
        for line in body.split(separator: "\n", omittingEmptySubsequences: true) {
            let text = String(line)
            if text.hasPrefix(name + "=") {
                return String(text.dropFirst(name.count + 1))
            }
        }
        return ""
    }

    static func egress(target: Target) async -> EgressOutcome {
        let url = "https://www.cloudflare.com/cdn-cgi/trace"
        let budget: TimeInterval = 10
        let start = Date()

        var firstIP = ""
        var firstLoc = ""
        var key4 = ""
        var key6 = ""
        var seen4 = ""
        var seen6 = ""
        var attempts = 0

        while attempts < 3 {
            let elapsed = Date().timeIntervalSince(start)
            if elapsed >= budget { break }
            let per = max(2, min(6, budget - elapsed))
            attempts += 1
            let outcome = await Prober.get(url, timeout: per)
            guard outcome.status == 200 else { continue }
            let ip = traceField(outcome.body, "ip")
            if ip.isEmpty { continue }
            let loc = traceField(outcome.body, "loc")
            if firstIP.isEmpty {
                firstIP = ip
                firstLoc = loc
            }
            let key = IPTools.ipKey(ip)
            if key.hasPrefix("v6:") {
                if !key6.isEmpty && key != key6 {
                    return EgressOutcome(
                        result: CheckResult(id: .egressIP, verdict: .fail,
                                            detail: "出口在多次采样间漂移(\(seen6)／\(ip)) · 换到 \(target.country) 固定节点"),
                        ip: ip, loc: loc)
                }
                key6 = key
                seen6 = ip
            } else {
                if !key4.isEmpty && key != key4 {
                    return EgressOutcome(
                        result: CheckResult(id: .egressIP, verdict: .fail,
                                            detail: "出口在多次采样间漂移(\(seen4)／\(ip)) · 换到 \(target.country) 固定节点"),
                        ip: ip, loc: loc)
                }
                key4 = key
                seen4 = ip
            }
        }

        if firstIP.isEmpty {
            return EgressOutcome(
                result: CheckResult(id: .egressIP, verdict: .fail, detail: "未获取到出口IP · 检查网络后重新检查"),
                ip: "", loc: "")
        }
        if firstLoc == target.country {
            return EgressOutcome(
                result: CheckResult(id: .egressIP, verdict: .ok, detail: "\(firstIP)/\(firstLoc)"),
                ip: firstIP, loc: firstLoc)
        }
        let shownLoc = firstLoc.isEmpty ? "未知" : firstLoc
        return EgressOutcome(
            result: CheckResult(id: .egressIP, verdict: .fail,
                                detail: "当前 \(firstIP)/\(shownLoc)，期望 \(target.country) · 换到 \(target.country) 节点"),
            ip: firstIP, loc: firstLoc)
    }

    // MARK: - IP 一致（固定出口基线）

    static func ageText(_ seconds: TimeInterval) -> String {
        let value = Int(max(0, seconds))
        if value >= 86400 { return "\(value / 86400) 天" }
        if value >= 3600 { return "\(value / 3600) 小时" }
        return "\(max(1, value / 60)) 分钟"
    }

    static func ipStability(ip: String, now: Date = Date()) -> CheckResult {
        guard !ip.isEmpty else {
            return CheckResult(id: .ipStability, verdict: .fail, detail: "未获取到出口IP · 检查网络后重新检查")
        }
        let store = Store.shared
        let key = IPTools.ipKey(ip)
        let t = now.timeIntervalSince1970

        if let baseline = store.baselineKey, !baseline.isEmpty {
            if baseline == key {
                store.recordEgress(key: key, now: t)
                let age = t - store.baselineSince
                return CheckResult(id: .ipStability, verdict: .ok,
                                   detail: "与固定出口一致(已固定 \(ageText(age)))")
            }
            let count = store.recordEgress(key: key, now: t)
            let baselineShown = store.baselineIP ?? IPTools.ipShow(baseline)
            var detail = "当前 \(IPUtils.show(key))，固定出口 \(baselineShown) · 若确认换了出口，到「设置」重置基线"
            if count >= 2 { detail += "(7 天内见过 \(count) 个出口)" }
            return CheckResult(id: .ipStability, verdict: .warn, detail: detail)
        }

        store.setBaseline(key: key, ip: ip, now: t)
        store.recordEgress(key: key, now: t)
        return CheckResult(id: .ipStability, verdict: .ok,
                           detail: "已把 \(ip) 记为固定出口（之后按此比对）")
    }

    // MARK: - 时区 / 地区 / 语言

    static func timezone(target: Target) -> CheckResult {
        let current = TimeZone.current.identifier
        if current == target.timezone {
            return CheckResult(id: .timezone, verdict: .ok, detail: current)
        }
        return CheckResult(id: .timezone, verdict: .fail,
                           detail: "当前 \(current)，期望 \(target.timezone) · 到 设置 › 通用 › 日期与时间 手动对齐")
    }

    /// 系统首选语言拼成的 lang_REGION（对齐桌面 AppleLocale 口径，如 en_US）。
    static func preferredLocale() -> String {
        let preferred = Locale.preferredLanguages.first ?? ""
        let parts = preferred.split(separator: "-").map(String.init)
        let lang = parts.first ?? ""
        let region = parts.reversed().first(where: { $0.count == 2 && $0.allSatisfy { $0.isUppercase } })
            ?? (Locale.current.region?.identifier ?? "")
        return region.isEmpty ? lang : "\(lang)_\(region)"
    }

    static func locale(target: Target) -> CheckResult {
        let current = preferredLocale()
        if current == target.locale {
            return CheckResult(id: .locale, verdict: .ok, detail: current)
        }
        return CheckResult(id: .locale, verdict: .fail,
                           detail: "当前 \(current.isEmpty ? "未知" : current)，期望 \(target.locale) · 到 设置 › 通用 › 语言与地区 手动对齐")
    }

    static func clientLanguage() -> CheckResult {
        let preferred = Locale.preferredLanguages.first ?? "未知"
        if preferred.lowercased().hasPrefix("en") {
            return CheckResult(id: .clientLanguage, verdict: .ok, detail: "系统首选 \(preferred)")
        }
        return CheckResult(id: .clientLanguage, verdict: .warn,
                           detail: "系统首选 \(preferred) · 到 设置 › 通用 › 语言与地区 把英文置前；或确认 Claude App 内语言为 English（其它 App 的单独语言设置读不到）")
    }

    // MARK: - IPv6（行为检测：v6 是否直通）

    static func ipv6() async -> CheckResult {
        let outcome = await Prober.get("https://api6.ipify.org", timeout: 5)
        if outcome.status == 200 {
            let ip = outcome.body.trimmingCharacters(in: .whitespacesAndNewlines)
            if ip.contains(":") {
                return CheckResult(id: .ipv6, verdict: .warn,
                                   detail: "IPv6 可直通(\(ip)) · 未经隧道，建议在代理客户端关闭 IPv6")
            }
        }
        return CheckResult(id: .ipv6, verdict: .ok, detail: "未检测到 IPv6 直通出口")
    }

    // MARK: - ASN / IP 纯净度

    /// 与核心 ip_org 同序：ipinfo → ipquery → ipwho.is（全程 HTTPS，iOS ATS 不放行明文）。
    static func ipOrg(_ ip: String) async -> String {
        let ipinfo = await Prober.get("https://ipinfo.io/\(ip)/json", timeout: 6)
        if ipinfo.status == 200, let obj = IPTools.jsonObject(ipinfo.body) {
            let org = IPTools.stringField(obj, "org")
            if !org.isEmpty { return org }
        }
        let ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)"
        let ipquery = await Prober.get("https://api.ipquery.io/\(ip)", timeout: 6, ua: ua)
        if ipquery.status == 200, let obj = IPTools.jsonObject(ipquery.body) {
            for key in ["org", "isp"] {
                let value = IPTools.stringField(obj, key)
                if !value.isEmpty { return value }
            }
        }
        // ip-api.com 免费档只提供 http，iOS ATS 会直接拦截明文（NSURLError -1022）；改用 HTTPS 的 ipwho.is。
        let ipwho = await Prober.get("https://ipwho.is/\(ip)", timeout: 6)
        if ipwho.status == 200, let obj = IPTools.jsonObject(ipwho.body) {
            for key in ["org", "isp"] {
                let value = IPTools.stringField(obj, key)
                if !value.isEmpty { return value }
            }
        }
        return ""
    }

    static func asn(org: String) -> CheckResult {
        if org.isEmpty {
            return CheckResult(id: .asn, verdict: .warn, detail: "未获取")
        }
        switch IPTools.classify(org) {
        case .residential:
            return CheckResult(id: .asn, verdict: .ok, detail: org)
        case .hosting:
            return CheckResult(id: .asn, verdict: .warn, detail: "疑似机房(\(org)) · 建议换住宅节点")
        case .unknown:
            return CheckResult(id: .asn, verdict: .ok, detail: "\(org) · 运营商未归类（未命中机房名单）")
        }
    }

    /// 简化版纯净度：基于 ipquery + proxycheck（HTTPS）+ ipinfo widget 的代理/机房/ Tor 标志做证据判定。
    /// 不产出 0-100 分（桌面版的评分口径未完整移植），结论只用 ok/warn/fail + 证据。
    static func purity(ip: String, org: String) async -> CheckResult {
        let ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)"
        async let ipqueryTask = Prober.get("https://api.ipquery.io/\(ip)", timeout: 6, ua: ua)
        async let proxycheckTask = Prober.get("https://proxycheck.io/v2/\(ip)?vpn=1&asn=1", timeout: 6)
        async let widgetTask = Prober.get("https://ipinfo.io/widget/demo/\(ip)", timeout: 6, ua: ua)
        let ipquery = await ipqueryTask
        let proxycheck = await proxycheckTask
        let widget = await widgetTask

        let obj1 = ipquery.status == 200 ? IPTools.jsonObject(ipquery.body) : nil
        // proxycheck 返回 {"status":"ok","<ip>":{...}}；status 非 ok 视为该源不可用。
        let obj2: [String: Any]? = {
            guard proxycheck.status == 200, let o = IPTools.jsonObject(proxycheck.body),
                  IPTools.stringField(o, "status") == "ok" else { return nil }
            return o
        }()
        let obj3 = widget.status == 200 ? IPTools.jsonObject(widget.body) : nil
        guard obj1 != nil || obj2 != nil || obj3 != nil else {
            return CheckResult(id: .ipPurity, verdict: .warn, detail: "未评级（信誉源不可达，稍后重查）")
        }

        var tor = false
        var proxySources = 0
        var widgetProxy = false
        var datacenter = false
        var widgetAsnType = ""
        var riskText = ""
        if let o = obj1 {
            if IPTools.boolField(o, "is_tor") { tor = true }
            if IPTools.boolField(o, "is_vpn") || IPTools.boolField(o, "is_proxy") { proxySources += 1 }
            if IPTools.boolField(o, "is_datacenter") { datacenter = true }
            if let risk = IPTools.intField(o, "risk_score") { riskText = " · 风险分 \(risk)" }
        }
        if let o = obj2 {
            // proxycheck：proxy 为 "yes"/"no" 字符串；type 为 Residential/Business/Hosting/VPN/Tor/Proxy 等。
            if IPTools.stringField(o, "proxy").lowercased() == "yes" { proxySources += 1 }
            let type = IPTools.stringField(o, "type").lowercased()
            if type.contains("hosting") || type.contains("datacenter") { datacenter = true }
            if type == "tor" { tor = true }
        }
        if let o = obj3 {
            // widget 是权威隐私库：它说 vpn/proxy/tor 时不需要第二家印证。
            if IPTools.boolField(o, "vpn") || IPTools.boolField(o, "proxy") || IPTools.boolField(o, "tor") {
                widgetProxy = true
            }
            if IPTools.boolField(o, "tor") { tor = true }
            if IPTools.boolField(o, "hosting") { datacenter = true }
            if let asn = o["asn"] as? [String: Any], let type = asn["type"] as? String {
                widgetAsnType = type
            }
        }
        let kind = IPTools.classify(org)
        if kind == .hosting { datacenter = true }
        let shownOrg = org.isEmpty ? "未取到运营商" : org

        if tor {
            return CheckResult(id: .ipPurity, verdict: .fail, detail: "Tor 出口\(riskText) · 换住宅节点")
        }
        if widgetProxy || proxySources >= 2 {
            return CheckResult(id: .ipPurity, verdict: .fail, detail: "代理/VPN 特征\(riskText) · 换住宅节点")
        }
        if proxySources == 1 {
            return CheckResult(id: .ipPurity, verdict: .warn, detail: "1 个源标注代理特征\(riskText) · 证据不足，未评级")
        }
        if datacenter {
            return CheckResult(id: .ipPurity, verdict: .warn, detail: "疑似机房(\(shownOrg))\(riskText) · 建议换住宅节点")
        }
        let ipquerySaysCleanDC = obj1 != nil && IPTools.field(obj1!, "is_datacenter") != nil
            && !IPTools.boolField(obj1!, "is_datacenter")
        let positiveEvidence = kind == .residential || widgetAsnType == "isp" || ipquerySaysCleanDC
        if positiveEvidence {
            return CheckResult(id: .ipPurity, verdict: .ok,
                               detail: "住宅/ISP 线路(\(shownOrg))\(riskText) · 机房/代理标志均为否（简化判定）")
        }
        return CheckResult(id: .ipPurity, verdict: .warn, detail: "未评级（类型证据不足）\(riskText)")
    }

    // MARK: - 生态可达性

    static func probeOne(_ url: String) async -> (code: Int, ms: Int) {
        var outcome = await Prober.get(url, timeout: 8)
        if outcome.status == 0 {
            try? await Task.sleep(nanoseconds: 1_000_000_000)
            outcome = await Prober.get(url, timeout: 5)
        }
        return (outcome.status, outcome.status == 0 ? 0 : outcome.elapsedMs)
    }

    static func ecosystem() async -> CheckResult {
        async let first = probeOne("https://claude.ai/")
        async let second = probeOne("https://api.anthropic.com/v1/models")
        let r1 = await first
        let r2 = await second
        var detail = "claude.ai:\(r1.code) api:\(r2.code)"
        if r2.ms > 0 { detail += " · api 耗时 \(r2.ms)ms" }
        if r1.code != 0 || r2.code != 0 {
            return CheckResult(id: .ecosystem, verdict: .ok, detail: detail)
        }
        return CheckResult(id: .ecosystem, verdict: .fail, detail: detail + " · 换条线路后重新检查")
    }
}

/// 私有辅助：展示用，和 IPTools.ipShow 等价（单独命名避免与 CheckResult.id 混淆）。
enum IPUtils {
    static func show(_ key: String) -> String {
        if key.hasPrefix("v4:") || key.hasPrefix("v6:") { return String(key.dropFirst(3)) }
        return key
    }
}
