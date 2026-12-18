package com.huanfine.claudechecker;

import org.json.JSONObject;

import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

/**
 * 手机端（只读形态）的 16 项判定。
 * 口径来源：core/claude-switch.sh checkdetail / probe_egress / ip_purity / ip_class。
 * 不可验证的项一律 SKIP 并写明原因，不伪造 ok。
 */
public class Checks {

    public static class EgressOutcome {
        public final CheckResult result;
        public final String ip;
        public final String loc;

        EgressOutcome(CheckResult result, String ip, String loc) {
            this.result = result;
            this.ip = ip;
            this.loc = loc;
        }
    }

    /** 只读形态在 Android 上无法验证的项。 */
    public static Map<CheckId, String> mobileSkips() {
        Map<CheckId, String> skips = new LinkedHashMap<>();
        skips.put(CheckId.PROXY_CORE, "手机端无公开 API 枚举其它 VPN 客户端；以「出口IP」「生态可达性」作为行为证据");
        skips.put(CheckId.TUN, "只读形态不读系统网络表；Android 仅能知道有 VPN 活跃，无法确认是哪个客户端或是否 TUN");
        skips.put(CheckId.DNS, "只读形态读不到系统解析器配置；由代理客户端隧道内 DNS 保证");
        skips.put(CheckId.WEBRTC, "移动首版未实现（需 WebView 收集 candidate 再比对出口）");
        skips.put(CheckId.BODYGUARD, "Android 无桌面式守护进程；可由系统 always-on VPN + lockdown 承担（需在系统设置开启）");
        skips.put(CheckId.RULES, "读不到第三方客户端路由表；行为层由出口 IP 与生态可达性覆盖");
        skips.put(CheckId.DNS_LEAK, "只读形态需第三方泄露页；移动首版未接入");
        return skips;
    }

    // ---------------- 出口 IP ----------------

    static String traceField(String body, String name) {
        if (body == null) return "";
        for (String line : body.split("\n")) {
            if (line.startsWith(name + "=")) return line.substring(name.length() + 1).trim();
        }
        return "";
    }

    public static EgressOutcome egress(String country) {
        final String url = "https://www.cloudflare.com/cdn-cgi/trace";
        final long budget = 10_000L;
        long start = System.currentTimeMillis();
        String firstIp = "", firstLoc = "", key4 = "", key6 = "", seen4 = "", seen6 = "";
        int attempts = 0;
        while (attempts < 3) {
            long elapsed = System.currentTimeMillis() - start;
            if (elapsed >= budget) break;
            int per = (int) Math.max(1, Math.min(6, Math.ceil((budget - elapsed) / 1000.0)));
            attempts++;
            Prober.Outcome out = Prober.get(url, per);
            if (out.status != 200) continue;
            String ip = traceField(out.body, "ip");
            if (ip.isEmpty()) continue;
            String loc = traceField(out.body, "loc");
            if (firstIp.isEmpty()) {
                firstIp = ip;
                firstLoc = loc;
            }
            String key = IPTools.ipKey(ip);
            if (key.startsWith("v6:")) {
                if (!key6.isEmpty() && !key.equals(key6)) {
                    return new EgressOutcome(
                            new CheckResult(CheckId.EGRESS_IP, Verdict.FAIL,
                                    "出口在多次采样间漂移(" + seen6 + "／" + ip + ") · 换到 " + country + " 固定节点"),
                            ip, loc);
                }
                key6 = key;
                seen6 = ip;
            } else {
                if (!key4.isEmpty() && !key.equals(key4)) {
                    return new EgressOutcome(
                            new CheckResult(CheckId.EGRESS_IP, Verdict.FAIL,
                                    "出口在多次采样间漂移(" + seen4 + "／" + ip + ") · 换到 " + country + " 固定节点"),
                            ip, loc);
                }
                key4 = key;
                seen4 = ip;
            }
        }
        if (firstIp.isEmpty()) {
            return new EgressOutcome(
                    new CheckResult(CheckId.EGRESS_IP, Verdict.FAIL, "未获取到出口IP · 检查网络后重新检查"), "", "");
        }
        if (firstLoc.equals(country)) {
            return new EgressOutcome(
                    new CheckResult(CheckId.EGRESS_IP, Verdict.OK, firstIp + "/" + firstLoc), firstIp, firstLoc);
        }
        String shownLoc = firstLoc.isEmpty() ? "未知" : firstLoc;
        return new EgressOutcome(
                new CheckResult(CheckId.EGRESS_IP, Verdict.FAIL,
                        "当前 " + firstIp + "/" + shownLoc + "，期望 " + country + " · 换到 " + country + " 节点"),
                firstIp, firstLoc);
    }

    // ---------------- IP 一致 ----------------

    static String ageText(long seconds) {
        long value = Math.max(0, seconds);
        if (value >= 86400) return (value / 86400) + " 天";
        if (value >= 3600) return (value / 3600) + " 小时";
        return Math.max(1, value / 60) + " 分钟";
    }

    public static CheckResult ipStability(String ip, Store store) {
        if (ip == null || ip.isEmpty()) {
            return new CheckResult(CheckId.IP_STABILITY, Verdict.FAIL, "未获取到出口IP · 检查网络后重新检查");
        }
        String key = IPTools.ipKey(ip);
        long now = System.currentTimeMillis() / 1000L;
        String baseline = store.baselineKey();
        if (!baseline.isEmpty()) {
            if (baseline.equals(key)) {
                store.recordEgress(key, now);
                long age = now - store.baselineSince();
                return new CheckResult(CheckId.IP_STABILITY, Verdict.OK, "与固定出口一致(已固定 " + ageText(age) + ")");
            }
            int count = store.recordEgress(key, now);
            String shownBaseline = store.baselineIP().isEmpty() ? IPTools.ipShow(baseline) : store.baselineIP();
            StringBuilder detail = new StringBuilder()
                    .append("当前 ").append(IPTools.ipShow(key))
                    .append("，固定出口 ").append(shownBaseline)
                    .append(" · 若确认换了出口，到「设置」重置基线");
            if (count >= 2) detail.append("(7 天内见过 ").append(count).append(" 个出口)");
            return new CheckResult(CheckId.IP_STABILITY, Verdict.WARN, detail.toString());
        }
        store.setBaseline(key, ip, now);
        store.recordEgress(key, now);
        return new CheckResult(CheckId.IP_STABILITY, Verdict.OK, "已把 " + ip + " 记为固定出口（之后按此比对）");
    }

    // ---------------- 时区 / 地区 / 语言 ----------------

    public static CheckResult timezone(String targetTz) {
        String current = TimeZone.getDefault().getID();
        if (current.equals(targetTz)) {
            return new CheckResult(CheckId.TIMEZONE, Verdict.OK, current);
        }
        return new CheckResult(CheckId.TIMEZONE, Verdict.FAIL,
                "当前 " + current + "，期望 " + targetTz + " · 到 设置 › 系统 › 日期和时间 手动对齐");
    }

    /** Android 上 Locale.getDefault() 即系统首选 Locale（与 LocaleList.getDefault().get(0) 一致）。 */
    static Locale primaryLocale() {
        return Locale.getDefault();
    }

    /** 系统首选语言拼成的 lang_REGION（对齐桌面 AppleLocale 口径，如 en_US）。 */
    public static String preferredLocaleString() {
        Locale l = primaryLocale();
        String lang = l.getLanguage();
        String region = l.getCountry();
        return region.isEmpty() ? lang : lang + "_" + region;
    }

    public static CheckResult locale(String targetLocale) {
        String current = preferredLocaleString();
        if (current.equals(targetLocale)) {
            return new CheckResult(CheckId.LOCALE, Verdict.OK, current);
        }
        return new CheckResult(CheckId.LOCALE, Verdict.FAIL,
                "当前 " + (current.isEmpty() ? "未知" : current) + "，期望 " + targetLocale
                        + " · 到 设置 › 系统 › 语言和输入法 手动对齐");
    }

    public static CheckResult clientLanguage() {
        Locale l = primaryLocale();
        String lang = l.getLanguage();
        String shown = l.getCountry().isEmpty() ? lang : lang + "_" + l.getCountry();
        if ("en".equals(lang)) {
            return new CheckResult(CheckId.CLIENT_LANGUAGE, Verdict.OK, "系统首选 " + shown);
        }
        return new CheckResult(CheckId.CLIENT_LANGUAGE, Verdict.WARN,
                "系统首选 " + shown + " · 到 设置 › 系统 › 语言和输入法 把英文置前；或确认 Claude App 内语言为 English（其它 App 的单独语言设置读不到）");
    }

    // ---------------- IPv6 行为检测 ----------------

    public static CheckResult ipv6() {
        Prober.Outcome out = Prober.get("https://api6.ipify.org", 5);
        if (out.status == 200) {
            String ip = out.body.trim();
            if (ip.contains(":")) {
                return new CheckResult(CheckId.IPV6, Verdict.WARN,
                        "IPv6 可直通(" + ip + ") · 未经隧道，建议在代理客户端关闭 IPv6");
            }
        }
        return new CheckResult(CheckId.IPV6, Verdict.OK, "未检测到 IPv6 直通出口");
    }

    // ---------------- ASN / 纯净度 ----------------

    /** 与核心 ip_org 同序：ipinfo → ipquery → ip-api。 */
    public static String ipOrg(String ip) {
        Prober.Outcome ipinfo = Prober.get("https://ipinfo.io/" + ip + "/json", 6);
        if (ipinfo.status == 200) {
            JSONObject obj = IPTools.parse(ipinfo.body);
            if (obj != null) {
                String org = IPTools.stringField(obj, "org");
                if (!org.isEmpty()) return org;
            }
        }
        Prober.Outcome ipquery = Prober.get("https://api.ipquery.io/" + ip, 6, Prober.UA_IOS_STYLE);
        if (ipquery.status == 200) {
            JSONObject obj = IPTools.parse(ipquery.body);
            if (obj != null) {
                for (String key : new String[]{"org", "isp"}) {
                    String value = IPTools.stringField(obj, key);
                    if (!value.isEmpty()) return value;
                }
            }
        }
        Prober.Outcome ipapi = Prober.get("http://ip-api.com/json/" + ip + "?fields=status,as,org,isp", 6);
        if (ipapi.status == 200) {
            JSONObject obj = IPTools.parse(ipapi.body);
            if (obj != null) {
                for (String key : new String[]{"as", "org", "isp"}) {
                    String value = IPTools.stringField(obj, key);
                    if (!value.isEmpty()) return value;
                }
            }
        }
        return "";
    }

    public static CheckResult asn(String org) {
        if (org == null || org.isEmpty()) {
            return new CheckResult(CheckId.ASN, Verdict.WARN, "未获取");
        }
        switch (IPTools.classify(org)) {
            case RESIDENTIAL:
                return new CheckResult(CheckId.ASN, Verdict.OK, org);
            case HOSTING:
                return new CheckResult(CheckId.ASN, Verdict.WARN, "疑似机房(" + org + ") · 建议换住宅节点");
            default:
                return new CheckResult(CheckId.ASN, Verdict.OK, org + " · 运营商未归类（未命中机房名单）");
        }
    }

    /**
     * 简化版纯净度：基于 ipquery + ip-api 的代理/机房/ Tor 标志做证据判定。
     * 不产出 0-100 分（桌面版评分口径未完整移植），结论只用 ok/warn/fail + 证据。
     */
    public static CheckResult purity(String ip, String org) {
        ExecutorService ex = Executors.newFixedThreadPool(3);
        try {
            Future<Prober.Outcome> f1 = ex.submit(() -> Prober.get("https://api.ipquery.io/" + ip, 6, Prober.UA_IOS_STYLE));
            Future<Prober.Outcome> f2 = ex.submit(() -> Prober.get(
                    "http://ip-api.com/json/" + ip + "?fields=status,proxy,hosting,mobile", 6));
            Future<Prober.Outcome> f3 = ex.submit(() -> Prober.get(
                    "https://ipinfo.io/widget/demo/" + ip, 6, Prober.UA_IOS_STYLE));
            Prober.Outcome r1 = f1.get();
            Prober.Outcome r2 = f2.get();
            Prober.Outcome r3 = f3.get();
            JSONObject o1 = r1.status == 200 ? IPTools.parse(r1.body) : null;
            JSONObject o2 = r2.status == 200 ? IPTools.parse(r2.body) : null;
            JSONObject o3 = r3.status == 200 ? IPTools.parse(r3.body) : null;
            if (o1 == null && o2 == null && o3 == null) {
                return new CheckResult(CheckId.IP_PURITY, Verdict.WARN, "未评级（信誉源不可达，稍后重查）");
            }
            boolean tor = false;
            int proxySources = 0;
            boolean widgetProxy = false;
            boolean datacenter = false;
            String widgetAsnType = "";
            String riskText = "";
            if (o1 != null) {
                if (IPTools.boolField(o1, "is_tor")) tor = true;
                if (IPTools.boolField(o1, "is_vpn") || IPTools.boolField(o1, "is_proxy")) proxySources += 1;
                if (IPTools.boolField(o1, "is_datacenter")) datacenter = true;
                Integer risk = IPTools.intField(o1, "risk_score");
                if (risk != null) riskText = " · 风险分 " + risk;
            }
            if (o2 != null) {
                if (IPTools.boolField(o2, "proxy")) proxySources += 1;
                if (IPTools.boolField(o2, "hosting")) datacenter = true;
            }
            if (o3 != null) {
                if (IPTools.boolField(o3, "vpn") || IPTools.boolField(o3, "proxy") || IPTools.boolField(o3, "tor")) {
                    widgetProxy = true;
                }
                if (IPTools.boolField(o3, "tor")) tor = true;
                if (IPTools.boolField(o3, "hosting")) datacenter = true;
                Object asn = o3.opt("asn");
                if (asn instanceof JSONObject) {
                    String type = ((JSONObject) asn).optString("type", "");
                    if (!type.isEmpty()) widgetAsnType = type;
                }
            }
            IPTools.Kind kind = IPTools.classify(org);
            if (kind == IPTools.Kind.HOSTING) datacenter = true;
            String shownOrg = (org == null || org.isEmpty()) ? "未取到运营商" : org;
            if (tor) {
                return new CheckResult(CheckId.IP_PURITY, Verdict.FAIL, "Tor 出口" + riskText + " · 换住宅节点");
            }
            if (widgetProxy || proxySources >= 2) {
                return new CheckResult(CheckId.IP_PURITY, Verdict.FAIL, "代理/VPN 特征" + riskText + " · 换住宅节点");
            }
            if (proxySources == 1) {
                return new CheckResult(CheckId.IP_PURITY, Verdict.WARN, "1 个源标注代理特征" + riskText + " · 证据不足，未评级");
            }
            if (datacenter) {
                return new CheckResult(CheckId.IP_PURITY, Verdict.WARN, "疑似机房(" + shownOrg + ")" + riskText + " · 建议换住宅节点");
            }
            boolean ipqueryCleanDC = o1 != null && IPTools.field(o1, "is_datacenter") != null
                    && !IPTools.boolField(o1, "is_datacenter");
            boolean positive = kind == IPTools.Kind.RESIDENTIAL || "isp".equals(widgetAsnType) || ipqueryCleanDC;
            if (positive) {
                return new CheckResult(CheckId.IP_PURITY, Verdict.OK,
                        "住宅/ISP 线路(" + shownOrg + ")" + riskText + " · 机房/代理标志均为否（简化判定）");
            }
            return new CheckResult(CheckId.IP_PURITY, Verdict.WARN, "未评级（类型证据不足）" + riskText);
        } catch (Exception e) {
            return new CheckResult(CheckId.IP_PURITY, Verdict.WARN, "未评级（信誉源不可达，稍后重查）");
        } finally {
            ex.shutdownNow();
        }
    }

    // ---------------- 生态可达性 ----------------

    static int[] probeOne(String url) {
        Prober.Outcome out = Prober.get(url, 8);
        if (out.status == 0) {
            try {
                Thread.sleep(1000);
            } catch (InterruptedException ignored) {
            }
            out = Prober.get(url, 5);
        }
        return new int[]{out.status, out.status == 0 ? 0 : out.elapsedMs};
    }

    public static CheckResult ecosystem() {
        ExecutorService ex = Executors.newFixedThreadPool(2);
        try {
            Future<int[]> f1 = ex.submit(() -> probeOne("https://claude.ai/"));
            Future<int[]> f2 = ex.submit(() -> probeOne("https://api.anthropic.com/v1/models"));
            int[] r1 = f1.get();
            int[] r2 = f2.get();
            StringBuilder detail = new StringBuilder("claude.ai:").append(r1[0]).append(" api:").append(r2[0]);
            if (r2[1] > 0) detail.append(" · api 耗时 ").append(r2[1]).append("ms");
            if (r1[0] != 0 || r2[0] != 0) {
                return new CheckResult(CheckId.ECOSYSTEM, Verdict.OK, detail.toString());
            }
            return new CheckResult(CheckId.ECOSYSTEM, Verdict.FAIL, detail + " · 换条线路后重新检查");
        } catch (Exception e) {
            return new CheckResult(CheckId.ECOSYSTEM, Verdict.FAIL, "claude.ai:000 api:000 · 换条线路后重新检查");
        } finally {
            ex.shutdownNow();
        }
    }
}
