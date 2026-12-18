import Foundation
import Darwin

/// 全栈形态下的 7 项严格检查（替换只读形态的 skip）。
/// 前提：App 自己就是那条系统隧道（TunnelManager），内核状态、DNS、规则、泄露都按真实证据判定；隧道没开就按 fail 报，不降级成 skip。
@MainActor
enum StrictChecks {

    // MARK: - 工具：系统解析器查询 IPv4

    static func resolveIPv4(_ host: String) -> String {
        var hints = addrinfo()
        hints.ai_family = AF_INET
        hints.ai_socktype = SOCK_STREAM
        var info: UnsafeMutablePointer<addrinfo>?
        let rc = getaddrinfo(host, "443", &hints, &info)
        guard rc == 0, let first = info else { return "" }
        defer { freeaddrinfo(first) }
        var cursor: UnsafeMutablePointer<addrinfo>? = first
        while let current = cursor {
            if let addr = current.pointee.ai_addr {
                var buffer = [CChar](repeating: 0, count: Int(INET_ADDRSTRLEN))
                var sin = addr.withMemoryRebound(to: sockaddr_in.self, capacity: 1) { $0.pointee.sin_addr }
                if inet_ntop(AF_INET, &sin, &buffer, socklen_t(INET_ADDRSTRLEN)) != nil {
                    return String(cString: buffer)
                }
            }
            cursor = current.pointee.ai_next
        }
        return ""
    }

    private static func resolveAll(_ domains: [String]) -> [(String, String)] {
        domains.map { ($0, resolveIPv4($0)) }
    }

    // MARK: - 7 项

    static func proxyCore(_ tm: TunnelManager) -> CheckResult {
        let st = tm.extensionStatus
        if tm.status == .connected, let st, st.state == "running" {
            let version = st.version.isEmpty ? "" : " \(st.version)"
            return CheckResult(id: .proxyCore, verdict: .ok, detail: "sing-box\(version) 内核运行中")
        }
        if let st, st.state == "failed" {
            return CheckResult(id: .proxyCore, verdict: .fail,
                               detail: "内核启动失败：\(st.error.isEmpty ? "未知错误" : st.error)")
        }
        return CheckResult(id: .proxyCore, verdict: .fail,
                           detail: "内核未运行（隧道\(tm.statusText)）· 先在首页开启隧道")
    }

    static func tun(_ tm: TunnelManager) -> CheckResult {
        let st = tm.extensionStatus
        if tm.status == .connected, let st, st.state == "running" {
            if st.tunUp {
                return CheckResult(id: .tun, verdict: .ok, detail: "系统隧道已建立（全路由 includeAllNetworks）")
            }
            return CheckResult(id: .tun, verdict: .fail, detail: "内核在运行但 TUN 未建立（openTun 未拿到 fd）")
        }
        return CheckResult(id: .tun, verdict: .fail,
                           detail: "TUN 不在线（隧道\(tm.statusText)）· 先在首页开启隧道")
    }

    static func dns(_ tm: TunnelManager) -> CheckResult {
        guard tm.status == .connected else {
            return CheckResult(id: .dns, verdict: .fail, detail: "隧道未开启，DNS 未接管 · 先在首页开启隧道")
        }
        let resolved = resolveAll(ConfigBuilder.claudeProbeDomains)
        let bad = resolved.filter { !$0.1.hasPrefix(ConfigBuilder.fakeIPPrefix) }
        if bad.isEmpty {
            let detail = resolved.map { "\($0.0)=\($0.1)" }.joined(separator: " ")
            return CheckResult(id: .dns, verdict: .ok, detail: "走隧道(fake-ip)：\(detail)")
        }
        let detail = bad.map { "\($0.0)=\($0.1.isEmpty ? "空" : $0.1)" }.joined(separator: " ")
        return CheckResult(id: .dns, verdict: .fail,
                           detail: "未走隧道：\(detail) · 期望 fake-ip \(ConfigBuilder.fakeIPPrefix)x")
    }

    static func bodyguard(_ tm: TunnelManager) -> CheckResult {
        let st = tm.extensionStatus
        if tm.status == .connected, tm.onDemandEnabled, let st, st.state == "running" {
            return CheckResult(id: .bodyguard, verdict: .ok,
                               detail: "onDemand 守护开启 · 隧道运行中（断线自动重连；iOS 沙盒不支持关闭其它 App）")
        }
        let onDemand = tm.onDemandEnabled ? "开" : "关"
        return CheckResult(id: .bodyguard, verdict: .fail,
                           detail: "守护未生效（隧道\(tm.statusText) · 常驻=\(onDemand)）· 在首页开启隧道")
    }

    static func rules(_ tm: TunnelManager, audit: ConfigBuilder.AuditResult) -> CheckResult {
        guard tm.status == .connected else {
            return CheckResult(id: .rules, verdict: .fail, detail: "隧道未开启，规则未生效 · 先在首页开启隧道")
        }
        guard audit.hasConfig else {
            return CheckResult(id: .rules, verdict: .fail, detail: "未配置节点出站 · 到设置填写出站 JSON 并开启隧道")
        }
        guard audit.rulesOK else {
            return CheckResult(id: .rules, verdict: .fail, detail: audit.rulesDetail)
        }
        let resolved = resolveAll(ConfigBuilder.claudeProbeDomains)
        let bad = resolved.filter { !$0.1.hasPrefix(ConfigBuilder.fakeIPPrefix) }
        if bad.isEmpty {
            return CheckResult(id: .rules, verdict: .ok, detail: "\(audit.rulesDetail) · 行为探测命中 fake-ip")
        }
        let detail = bad.map { "\($0.0)=\($0.1.isEmpty ? "空" : $0.1)" }.joined(separator: " ")
        return CheckResult(id: .rules, verdict: .fail,
                           detail: "\(audit.rulesDetail)；行为未命中 fake-ip：\(detail)")
    }

    static func dnsLeak(_ tm: TunnelManager, audit: ConfigBuilder.AuditResult) -> CheckResult {
        guard tm.status == .connected else {
            return CheckResult(id: .dnsLeak, verdict: .fail, detail: "隧道未开启，无法审计 DNS 上游 · 先在首页开启隧道")
        }
        guard audit.hasConfig else {
            return CheckResult(id: .dnsLeak, verdict: .fail, detail: "未配置节点出站 · 到设置填写出站 JSON 并开启隧道")
        }
        guard audit.dnsOK else {
            return CheckResult(id: .dnsLeak, verdict: .fail, detail: "\(audit.dnsDetail) · 修正配置后重启隧道")
        }
        let ip = resolveIPv4("www.cloudflare.com")
        if ip.hasPrefix(ConfigBuilder.fakeIPPrefix) {
            return CheckResult(id: .dnsLeak, verdict: .ok,
                               detail: "上游仅加密 DoH(经代理) · 隧道内解析生效(fake-ip)")
        }
        return CheckResult(id: .dnsLeak, verdict: .warn,
                           detail: "上游架构审计通过，但解析未走隧道(fake-ip)：www.cloudflare.com=\(ip.isEmpty ? "空" : ip)")
    }

    static func webrtc(_ tm: TunnelManager, egressIP: String) async -> CheckResult {
        guard tm.status == .connected else {
            return CheckResult(id: .webrtc, verdict: .fail, detail: "隧道未开启，无法验证 WebRTC 出口 · 先在首页开启隧道")
        }
        let probe = WebRTCProbe()
        let stunIP = await probe.run()
        if stunIP.isEmpty {
            return CheckResult(id: .webrtc, verdict: .fail, detail: "STUN 探测失败：未取到 srflx 候选，未确认 UDP 出口")
        }
        if egressIP.isEmpty {
            return CheckResult(id: .webrtc, verdict: .warn, detail: "STUN 出口 \(stunIP)，但出口 IP 未取到，无法比对")
        }
        if IPTools.ipKey(stunIP) == IPTools.ipKey(egressIP) {
            return CheckResult(id: .webrtc, verdict: .ok, detail: "STUN 出口与出口IP一致(\(stunIP))")
        }
        return CheckResult(id: .webrtc, verdict: .fail, detail: "WebRTC 泄露：STUN 出口 \(stunIP) ≠ 出口IP \(egressIP)")
    }
}
