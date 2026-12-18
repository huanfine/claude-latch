import Foundation
import Combine

@MainActor
final class CheckEngine: ObservableObject {
    @Published private(set) var results: [CheckID: CheckResult] = [:]
    @Published private(set) var running = false
    @Published private(set) var lastRun: Date?
    @Published var target: Target = Store.shared.target

    private var started = false

    var ordered: [CheckResult] {
        CheckID.allCases.compactMap { results[$0] }
    }

    var counts: (ok: Int, warn: Int, fail: Int, skip: Int) {
        var ok = 0, warn = 0, fail = 0, skip = 0
        for item in results.values {
            switch item.verdict {
            case .ok: ok += 1
            case .warn: warn += 1
            case .fail: fail += 1
            case .skip: skip += 1
            }
        }
        return (ok, warn, fail, skip)
    }

    var overall: Verdict {
        if results.isEmpty { return .skip }
        if ordered.contains(where: { $0.id.critical && $0.verdict == .fail }) { return .fail }
        if ordered.contains(where: { $0.verdict == .fail }) { return .fail }
        if ordered.contains(where: { $0.verdict == .warn }) { return .warn }
        return .ok
    }

    var reportText: String {
        ordered.map { $0.line }.joined(separator: "\n")
    }

    /// 第一次进入界面时自动跑一轮。
    func startIfNeeded() {
        if !started {
            started = true
            refresh()
        }
    }

    func refresh() {
        if running { return }
        running = true
        results = [:]
        lastRun = nil
        Task { [weak self] in
            await self?.perform()
            guard let self else { return }
            self.running = false
            self.lastRun = Date()
            let text = self.reportText
            if let dir = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first {
                try? text.write(to: dir.appendingPathComponent("last-report.txt"), atomically: true, encoding: .utf8)
            }
            #if DEBUG
            NSLog("检查报告:\n%@", text)
            #endif
        }
    }

    private func perform() async {
        let target = self.target

        for (id, reason) in Checks.mobileSkips {
            results[id] = CheckResult(id: id, verdict: .skip, detail: reason)
        }

        // 出口探测在主路径：串行采样跨时间，其它项很多依赖它的 IP。
        let egress = await Checks.egress(target: target)
        results[.egressIP] = egress.result

        // 固定出口基线是本地状态，单线程更新，不放进并发组。
        results[.ipStability] = Checks.ipStability(ip: egress.ip)

        // 其余探测并发发出。
        async let timezoneResult = Checks.timezone(target: target)
        async let localeResult = Checks.locale(target: target)
        async let ipv6Result = Checks.ipv6()
        async let languageResult = Checks.clientLanguage()
        async let ecosystemResult = Checks.ecosystem()

        let ip = egress.ip
        var org = ""
        if !ip.isEmpty {
            org = await Checks.ipOrg(ip)
            results[.asn] = Checks.asn(org: org)
        } else {
            results[.asn] = CheckResult(id: .asn, verdict: .skip, detail: "未获取到出口IP，无法查询 ASN")
        }

        results[.timezone] = await timezoneResult
        results[.locale] = await localeResult
        results[.ipv6] = await ipv6Result
        results[.clientLanguage] = await languageResult
        results[.ecosystem] = await ecosystemResult

        if !ip.isEmpty {
            results[.ipPurity] = await Checks.purity(ip: ip, org: org)
        } else {
            results[.ipPurity] = CheckResult(id: .ipPurity, verdict: .skip, detail: "未获取到出口IP，无法评级")
        }
    }
}
