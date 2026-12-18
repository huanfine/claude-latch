# 手机端 16 项检查口径（与桌面 CHECK_SPECS 对齐）

稳定 ID 来源：`core/claude-switch.sh` 内嵌 Python 的 `CHECK_SPECS`。
显示名可改，ID 不可改；两端（iOS / Android）与桌面共用同一套 ID。

当前状态：**iOS = 全栈形态 v0.2.0（16 项全部实测判定，无固定 skip）**；**Android = 只读形态 v0.1.0（7 项固定 skip，待迁全栈）**。

| 顺序 | ID | 显示名 | 关键项 | iOS 全栈判定 | Android 只读 |
|---|---|---|---|---|---|
| 1 | proxy_core | 代理内核 | 是 | 扩展状态 `state=running` + `LibboxVersion()`；未开隧道 fail | skip |
| 2 | tun | TUN网卡 | 是 | `NEVPNStatus=connected` + 扩展上报 `tunUp=true`；`includeAllNetworks=true` | skip |
| 3 | egress_ip | 出口IP | 是 | 实测（trace 串行 3 次） | 实测 |
| 4 | ip_stability | IP一致 | 否 | 实测（本地基线 + 7 天历史） | 实测 |
| 5 | timezone | 时区 | 是 | 严格比对；不符 fail + 系统设置引导 | 只读比对 |
| 6 | locale | 地区 | 是 | 严格比对（首选语言拼 `lang_REGION`）；不符 fail + 引导 | 只读比对 |
| 7 | ipv6 | IPv6 | 是 | 行为检测（v6 是否直通） | 行为检测 |
| 8 | dns | DNS | 否 | 解析 Claude 三域名必须落 fake-ip `198.18.*`；隧道未开 fail | skip |
| 9 | webrtc | WebRTC | 否 | 内置 WKWebView STUN `srflx` 与出口 IP 比对；不一致 fail | skip |
| 10 | bodyguard | 保镖 | 是 | 已连接 + `isOnDemandEnabled` + running；沙盒不杀其它 App | skip |
| 11 | rules | 规则置顶 | 是 | 配置静态求值（域名首条规则→`proxy`）+ 行为 fake-ip 命中 | skip |
| 12 | client_language | 客户端语言 | 否 | 只读比对（系统首选语言） | 只读比对 |
| 13 | asn | ASN属性 | 否 | 实测 | 实测 |
| 14 | ip_purity | IP纯净度 | 否 | 实测（证据简化判定，无 0-100 分） | 实测 |
| 15 | ecosystem | 生态可达性 | 否 | 实测 | 实测 |
| 16 | dns_leak | DNS泄露 | 否 | 配置静态审计（仅加密 DoH 经代理 / 无 fallback / fake-ip）+ 隧道内解析生效 | skip |

关键项（critical）与桌面一致：任一关键项 fail 判「环境未通过」。

## iOS 全栈形态的判定前提

- App 自己就是系统 VPN：主 App 通过 `NETunnelProviderManager` 启动 `PacketTunnel` 扩展，扩展内跑 sing-box v1.13.21 `libbox` 内核。
- 配置由 `ConfigBuilder` 统一生成（用户只提供单个出站 JSON）：
  - DNS：`doh-cloudflare`(1.1.1.1, detour=proxy) / `doh-google`(8.8.8.8, detour=proxy) / `dns-cn`(223.5.5.5，不设 detour = 默认直连，仅解析节点域名) / `fakeip`(198.18.0.0/15, fc00::/18)；A/AAAA 查询指向 fakeip；`final=doh-cloudflare`。
  - 路由：`domain_suffix=[claude.ai, anthropic.com, claudeusercontent.com] → proxy` 置顶；`ip_is_private → direct`；`final=proxy`；`default_domain_resolver=dns-cn`。
  - 入站：`tun`，`address=172.19.0.1/30 + fdfe:dcba:9876::1/126`，`auto_route=true`。
- **隧道未开启时 7 项隧道相关检查一律 fail，不降级 skip**（不再有「跳过」状态；仅未取到出口 IP 时 ASN/纯净度记 skip）。
- 时区/地区/系统语言：iOS 不允许普通 App 修改（检查严格、修复只能跳系统设置）；Android 同理（`SET_TIME_ZONE` 为 signature|privileged）。
- 保镖：iOS 沙盒不能终止其它 App，手机端口径 = onDemand 自动重连 + 隧道异常熔断/提示。

## 与桌面口径的差异（iOS）

- DNS 上游审计对象是自生成的 sing-box 配置（同构规则：无明文/本地上游、无 fallback 并发、海外 DoH 经代理），不是 Clash Verge YAML。
- 规则置顶用「静态规则求值 + fake-ip 行为探测」两层，不依赖 Clash API `/rules`。
- 纯净度为三源（iOS：ipquery / proxycheck / ipinfo widget，全 HTTPS；Android：ipquery / ip-api / ipinfo widget）证据简化判定，不出 0–100 分。
- 客户端语言读不到 Claude App 的单独语言设置，只看系统首选语言，非英文记 warn 并提示到 Claude App 内确认。

探测端点（与桌面同源）：
- 出口：`https://www.cloudflare.com/cdn-cgi/trace`
- 生态：`https://claude.ai/`、`https://api.anthropic.com/v1/models`（无凭据返回 401 也算可达）
- IPv6：`https://api6.ipify.org`
- ASN：`https://ipinfo.io/<ip>/json` → `https://api.ipquery.io/<ip>` → `https://ipwho.is/<ip>`（iOS，全 HTTPS；Android 仍 `http://ip-api.com/json/<ip>?fields=status,as,org,isp`）
- 纯净度：`https://api.ipquery.io/<ip>`、`https://proxycheck.io/v2/<ip>?vpn=1&asn=1`（iOS）、`http://ip-api.com/json/<ip>?fields=status,proxy,hosting,mobile`（Android）、`https://ipinfo.io/widget/demo/<ip>`
- WebRTC STUN：`stun:stun.l.google.com:19302`（WKWebView RTCPeerConnection，无需摄像头/麦克风）

国家 → 时区 / 地区映射与核心 `default_tz_for` / `locale_for` 一致（US/JP/TW/HK/SG/GB/DE/FR/KR/AU/CA）。
