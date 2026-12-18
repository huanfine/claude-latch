# 手机端 16 项检查口径（与桌面 CHECK_SPECS 对齐）

稳定 ID 来源：`core/claude-switch.sh` 内嵌 Python 的 `CHECK_SPECS`。
显示名可改，ID 不可改；两端（iOS / Android）与桌面共用同一套 ID。

| 顺序 | ID | 显示名 | 关键项 | 手机只读形态 |
|---|---|---|---|---|
| 1 | proxy_core | 代理内核 | 是 | skip（无法枚举其它 VPN 客户端） |
| 2 | tun | TUN网卡 | 是 | skip（读不到系统隧道状态） |
| 3 | egress_ip | 出口IP | 是 | 实测 |
| 4 | ip_stability | IP一致 | 否 | 实测（本地基线） |
| 5 | timezone | 时区 | 是 | 只读比对 |
| 6 | locale | 地区 | 是 | 只读比对 |
| 7 | ipv6 | IPv6 | 是 | 行为检测（v6 是否直通） |
| 8 | dns | DNS | 否 | skip |
| 9 | webrtc | WebRTC | 否 | skip（未实现） |
| 10 | bodyguard | 保镖 | 是 | skip（无等价守护） |
| 11 | rules | 规则置顶 | 是 | skip |
| 12 | client_language | 客户端语言 | 否 | 只读比对（系统首选语言） |
| 13 | asn | ASN属性 | 否 | 实测 |
| 14 | ip_purity | IP纯净度 | 否 | 实测（证据简化判定，无 0-100 分） |
| 15 | ecosystem | 生态可达性 | 否 | 实测 |
| 16 | dns_leak | DNS泄露 | 否 | skip |

关键项（critical）与桌面一致：任一关键项 fail 判「环境未通过」。

探测端点（与桌面同源）：
- 出口：`https://www.cloudflare.com/cdn-cgi/trace`
- 生态：`https://claude.ai/`、`https://api.anthropic.com/v1/models`（无凭据返回 401 也算可达）
- IPv6：`https://api6.ipify.org`
- ASN：`https://ipinfo.io/<ip>/json` → `https://api.ipquery.io/<ip>` → `http://ip-api.com/json/<ip>?fields=status,as,org,isp`
- 纯净度：`https://api.ipquery.io/<ip>`、`http://ip-api.com/json/<ip>?fields=status,proxy,hosting,mobile`、`https://ipinfo.io/widget/demo/<ip>`

国家 → 时区 / 地区映射与核心 `default_tz_for` / `locale_for` 一致（US/JP/TW/HK/SG/GB/DE/FR/KR/AU/CA）。
