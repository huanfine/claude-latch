# 手机端「严格检查」调研：全栈形态（自带隧道 + 内嵌内核）

> 结论文档，不是实施规格。信息截止 2026-12-18，来源见文末；标注「推断/待实测」的条目在动工前必须实测确认。
> 背景：`mobile/` v0.1.0 只读形态固定 skip 了 7 项（`proxy_core` / `tun` / `dns` / `webrtc` / `bodyguard` / `rules` / `dns_leak`）。
> 用户明确：**要严格检查，不能退而求其次**。

## 0. 结论

1. **只读形态下那 7 项不是「检测手段不够」，是 OS 权限边界**：iOS 没有查询 VPN 状态或读第三方客户端配置的公开 API；Android 只能知道「有 VPN 活跃」，读不到别的客户端的 TUN 细节、DNS 与规则。
2. **严格检查的唯一路径是全栈形态**：手机 App 自己成为系统 VPN（Android `VpnService`、iOS `Network Extension` 的 `PacketTunnelProvider`），把代理内核（Go 库，gomobile 编进 App/扩展）跑在自己进程里。这样「内核 / TUN / DNS / 规则 / 泄露」全是自己的、可读可测可修。
3. **推荐内核：sing-box `libbox`**（官方提供 iOS `Libbox.xcframework` 与 Android `libbox.aar` 两代构建路径，自带 NE 内存看门狗；有官方开源的 Apple/Android 客户端代码可对照胶水层）。mihomo gomobile 是与桌面 Clash 配置同源的选择，但 iOS 需第三方 `tun_ios` 桥接、无内置内存看门狗，不建议。
4. **仍然搬不过来的是 OS 的写权限，不是检查**：时区/地区/系统语言在手机上普通 App 改不了（Android `SET_TIME_ZONE` 是 `signature|privileged`；iOS 无 API），只能「严格检查 + 跳系统设置引导」；「保镖杀 Claude」在 iOS 沙盒下不存在。这两条要在口径里写清「检查严格、修复是引导」，不能写成 skip。
5. **许可证与分发**：sing-box 与 mihomo 都是 GPL 系。自用不分发无义务；一旦随 App 分发/上架，需开源对应代码或法务评估。iOS 走 Network Extension 需要付费开发者账号，且中国大陆区 App Store 不接收 VPN 类 App → 只能自用（TestFlight/Ad Hoc/开发签名）。
6. **成本量级**：比只读形态高一个数量级 —— 要下 NDK 构建 `libbox.aar`（Android），要有真机 + 付费签名才能验证 iOS 扩展；两端各自新增 VPN 服务/扩展 + 配置生成器（把节点转成内核配置，而不是照搬桌面 Clash YAML）。

---

## 1. 只读形态 vs 全栈形态

| | 只读形态 A（现状） | 全栈形态 B（严格） |
|---|---|---|
| 角色 | 观察者，用户自己另开代理 App | **本身就是代理客户端**（系统里唯一的 VPN） |
| 能读什么 | 出口 IP/ASN/纯净度/生态/系统时区与语言 | 上述 + 自己的内核状态、TUN 路由、DNS 解析路径、规则命中、WebRTC 出口 |
| 能修什么 | 无 | 内核配置、DNS、规则、隧道开关（时区/语言等仍只能引导） |
| Android 权限 | 普通 App | `VpnService` + 前台服务 +（用户开）always-on VPN / lockdown |
| iOS 权限 | 普通 App | 付费账号 + Network Extension entitlement（`packet-tunnel-provider`）+ App Group |
| 7 项 skip | 固定 skip | **全部可测**（见 §3） |

---

## 2. 两端系统隧道承载方式

| 维度 | Android | iOS |
|---|---|---|
| 隧道 API | `VpnService`：`Builder.addAddress/addRoute/addDnsServer().establish()` 拿 `ParcelFileDescriptor`，把 fd 交给内核 | `NEPacketTunnelProvider`（Network Extension 扩展进程）：`setTunnelNetworkSettings(...)` 配 TUN，`packetFlow` 读写包 |
| 内核承载 | App 进程内（`libbox.aar`，Go + JNI）；**需 `startForeground()`**（API 26+ 后台服务限制） | **扩展进程内**（`Libbox.xcframework` 静态链入）；iOS 禁止扩展里 fork/exec 子进程，不能像桌面那样 sidecar |
| 与主 App 通信 | 同进程，直接调用 | App Group 共享容器 + unix socket（sing-box `CommandServer`/`CommandClient`），或共享 UserDefaults/文件 |
| 全路由 | `addRoute("0.0.0.0", 0)` + `addRoute("::", 0)`（**两条都要**，只加 v4 是 IPv6 泄露第一来源） | `ipv4Settings.includedRoutes = [0.0.0.0/0]`、`ipv6Settings.includedRoutes = [::/0]`；**再加 `NETunnelProviderProtocol.includeAllNetworks = true`** 才能把连接 scoped 进隧道（Apple 文档：app scoping 优先于系统路由表） |
| 防泄露关键开关 | 用户手动开 **始终开启的 VPN + 无 VPN 时阻止连接**（lockdown）；普通 App 不能程序开关（`DevicePolicyManager.setAlwaysOnVpnPackage` 仅 DPC/设备所有者） | `includeAllNetworks` 是 `NEVPNProtocol`（协议配置）的属性，**不是 `NEPacketTunnelNetworkSettings` 的字段**；`excludeLocalNetworks`（iOS 默认 true）、`excludeAPNs`（iOS 16.4+，默认 true）、`excludeCellularServices`（默认 true）。要「全量进隧道」须显式设 `excludeLocalNetworks = false`，代价是 AirPlay/AirDrop 可能不通 |
| 必被系统排除（不可改） | — | DHCP/本地网络控制面、Captive Portal、仅蜂窝服务（VoLTE）、Apple Watch 通信 |
| 进程内存 | 系统内存管理 | **PacketTunnelProvider 硬上限约 50 MiB（iOS 15+），iOS 14 及更早 15 MiB**（Apple DTS 论坛口径）；超限被 jetsam 杀。sing-box 1.13 `libbox.SetMemoryLimit(true)`，1.14+ `SetupOptions.OomKillerEnabled/OomMemoryLimit` 自带看门狗（50 MiB 配置下：Go runtime 软上限 40 MiB、触发 45 MiB、armed 40、resume 30） |
| 构建产物 | `libbox.aar`（含各 ABI `libgojni.so`），`make lib_android` 或 `gomobile bind -target android` | `Libbox.xcframework`（device arm64 + sim 切片），`make lib_apple` / `-target ios`；gomobile 需 sagernet fork `v0.1.13` |
| 目标环境 | compileSdk 35 / minSdk 26 已有 | iOS 16+（`includeAllNetworks` iOS 14+，`excludeAPNs` 16.4+；我们主 App 现为 iOS 17） |

> 注意：sing-box 与 mihomo 在 iOS 扩展内都**必须带 `with_gvisor` 构建**（否则 TUN 起不来）；iOS/tvOS 还需 `with_low_memory` 标签集。这是社区多次踩坑记录的一致结论。

---

## 3. 7 项 skip 在全栈形态下的严格做法

| 项 | 桌面口径 | 手机全栈实现 | 依赖能力 | 风险/备注 |
|---|---|---|---|---|
| `proxy_core` 代理内核 | `pgrep` 内核进程活着 | 查询内嵌 libbox 运行状态（`Service.Status()` / 启动返回值）+ 内核版本 + 最近错误；**内核未启动即 fail**，不靠出口 IP 反推 | libbox 进程内 API | 比桌面更强：启动失败原因可读 |
| `tun` TUN网卡 | `ifconfig` 里存在 `inet 198.18.*` 的 utun | Android：`VpnService` 服务存活 + `establish()` 返回非 null + `ConnectivityManager.getLinkProperties()` 含 0.0.0.0/0 与 ::/0；iOS：`NETunnelProviderManager.connection.status == .connected` + 隧道已 `setTunnelNetworkSettings`（扩展上报「已建立」心跳）+ 主 App 检查 `includeAllNetworks` 已配置 | 系统 VPN API + 自己的状态上报 | iOS 主 App 读扩展状态只能通过 `NEVPNStatus`，细粒度状态经 App Group 上报 |
| `dns` DNS | `dig claude.ai` 返回 `198.18.`（fake-ip 前缀） | 在隧道内解析 `claude.ai`/`api.anthropic.com`，结果落在内核 fake-ip 段（与桌面 `FAKE_PREFIX` 同口径；`data/claude-rules.json` 的 fake-ip 网段随配置下发）；未走隧道（拿到真实 IP）即 fail | 内核 fake-ip DNS | 若内核 DNS 不走 fake-ip，此判据要改成「查询被本地 DNS 模块应答」的证据（配置自检 + 查询日志） |
| `webrtc` WebRTC | `stun-probe.py` / 浏览器页 STUN，取反射 IP 与出口 IP 比对 | App 内置 `WKWebView`（iOS）/ `WebView`（Android）加载检测页：`RTCPeerConnection` + 公共 STUN，**无需摄像头/麦克风**也会暴露 `srflx` 候选（WebKit 201640 确认仅 host 候选被 mDNS 化，srflx 仍暴露）；取 srflx IP 与 `egress_ip` 比对：不等 → 泄露 fail；相等 → ok。辅证：扩展/TUN 侧统计 UDP 3478/5349 流量确实进 TUN | WebView WebRTC + 全路由隧道（iOS `includeAllNetworks=true`；Android 同时 v4/v6 路由） | **待实测**：不同 iOS/ Android 版本 WebKit/Chromium 候选行为有差异；iOS 历史上出现过 WKWebView 全 VPN 下仍暴露真实 IP 的 bug；必须真机实测，不能凭文档下结论。Android WebView 自身不能进 `addDisallowedApplication` |
| `bodyguard` 保镖 | root 守护进程巡检，异常熔断并关 Claude | Android：**前台服务** + 常驻通知 + `onRevoke()` 回调 + 心跳自检（VPN 掉线自动重连）；引导用户开 always-on VPN + lockdown 作为系统级保活。iOS：扩展心跳上报 + `onDemandRules` 自动重连 + 本地通知提醒。判定：守护在跑 / 隧道存活 / 最近一次异常时间 | 前台服务、NOTIFICATION 权限 / NE `onDemand` | **能力降级要写明**：iOS 沙盒不允许杀别的 App、也无法阻止其他 App 联网；Android 后台也杀不了别的 App。手机版保镖 = 「隧道自保 + 断线熔断（停止放行/提示）」，不是「关掉 Claude」。桌面那种杀 Claude 只有 root/MDM 能做 |
| `rules` 规则置顶 | Clash Verge：`clash_rules verify` 比对内核 `/rules`；其他客户端：`route_ok` 行为检测（Claude 域名解析到 fake-ip） | 配置由本 App 生成：Claude 域名（`claude.ai` / `api.anthropic.com` / `claudeusercontent.com` 等，取自 `data/claude-rules.json` 同源规则）**首条命中必须指向代理出站**。双层证据：① 生成器断言（对生成的内核配置做「域名 → 首个匹配规则」静态求值，类似桌面 `expected_rules`）；② 运行时行为探测（同 `dns` 项：fake-ip 命中 + 出口 IP 等于代理出口） | 自研配置生成器 + 静态规则求值 + 行为探测 | 不用 Clash API 的 `/rules`（sing-box 兼容面有限，需另验证）。规则源单一：直接复用 `data/claude-rules.json` |
| `dns_leak` DNS泄露 | ① `dns_audit` 审计 Clash 配置（fallback 并发清空/无明文上游/有海外加密上游）② 内核 `/dns/query` 活性 | ① 对生成的内核 DNS 配置做同构审计：nameserver 仅 `https://`/`tls://` 加密上游、无 `fallback` 并发、海外加密上游存在、`respect-rules`/节点域名解析不和代理互为死锁；② 活性：隧道内解析 `www.cloudflare.com` 能得应答（内核 DNS 模块应答日志或 API）；③ 行为：TUN 内 DNS 查询经本地 DNS 模块，检测系统级 Private DNS（Android `LinkProperties.isPrivateDnsActive()`，若是第三方主机名提示关闭——DoT 853 会绕过 TUN）；可加第三方泄露测试（bash.ws API / 自建唯一子域名日志）作补充证据 | 配置自审 + 内核 DNS 活性 + Android LinkProperties | Android 10–14 与 Android 15 的 DNS 处理路径有差异（系统解析器可能不走 TUN）；**需在目标机型实测**。iOS 上 TUN 的 DNS 由 `NEDNSSettings`/隧道内 `addDnsServer` 决定，系统级 `NEDNSSettingsManager` 是另一套（需用户去设置启用），不默认启用 |

### 其余 9 项在全栈下的变化

- `egress_ip` / `ip_stability` / `asn` / `ip_purity` / `ecosystem` / `ipv6`：判定逻辑不变，但**现在测的是自己隧道出口**，语义与桌面完全一致（桌面也是测 Clash 出口）。
- `ipv6`：全栈下可真正「关掉」——内核 IPv6 出站/路由策略由我们配置；同时本机 `addRoute("::",0)` 防 v6 旁路。检查仍走 `api6.ipify.org` 行为法。
- `timezone` / `locale` / `client_language`：检查严格，修复受限（见 §4）。

---

## 4. OS 硬限制：检查可以严格，修复只能引导

| 项 | 能否程序化修改 | 依据 | 手机端方案 |
|---|---|---|---|
| 时区 | **不能**（普通 App） | Android `AlarmManager.setTimeZone()` 需 `android.permission.SET_TIME_ZONE`，保护级别 `signature\|privileged`（仅系统/priv-app）；写 `Settings.Global.AUTO_TIME` 需 `WRITE_SECURE_SETTINGS`。iOS 无 API | 读 `TimeZone.current` / `TimeZone.getDefault()` 与目标比对，不一致 **fail**；跳系统设置（Android `Settings.ACTION_DATE_SETTINGS`；iOS `UIApplication.openSettingsURLString`）引导；高阶路径：MDM 配置描述文件、Shizuku/root |
| 地区 | **不能**（普通 App） | iOS 无 API；Android 系统 Locale 同受保护 | 读系统 Locale 比对，fail + 引导；iOS 可提供 per-app 语言但改不了系统地区 |
| 客户端语言 | 部分 | Android 13+ `LocaleManager` 可设 **本 App** 的 per-app locale；读别的 App 的 per-app locale（如 Claude）**待验证**。iOS 读不到别的 App 的 per-app 语言 | 沿用系统首选语言判，detail 写明口径差异；不伪造 ok |
| 保镖杀 Claude | **不能** | iOS 沙盒禁止终止其它 App；Android 普通 App 无法可靠杀后台进程 | 改成「隧道自保 + 熔断」；如实写在 checks.md |
| 自动修复 TUN/规则/DNS | **能** | 都是自己的内核配置 | 全栈形态下这几项可做「一键修复/重启隧道」 |

口径纪律：这 3 项（时区/地区/客户端语言）在手机上**不是 skip**——检查输出 ok/fail 真结论，只是修复按钮改成「去系统设置」，detail 写清「检查：严格；修改：系统设置手动」。与桌面「fail → 一键修复」的差异写进 `shared/checks.md`。

---

## 5. 内核选型：sing-box libbox（推荐） vs mihomo gomobile

| 维度 | sing-box libbox | mihomo（Clash.Meta）gomobile |
|---|---|---|
| 官方移动端支持 | ✅ 官方 `experimental/libbox`，`make lib_apple` / `make lib_android` 直接出货；官方开源客户端 sing-box-for-apple / for-android 可对照胶水层 | ⚠️ 内核本身无 gomobile 目标；需第三方桥接（ClashKit / MihomoKit / CMFA `core/`）；iOS TUN 要自写 `tun_ios` packetFlow 桥接 |
| iOS 内存看门狗 | ✅ 内置（1.13 `SetMemoryLimit(true)`；1.14+ `SetupOptions.OomKillerEnabled`），正好治 50 MiB jetsam | ❌ 无内置，需自己 `debug.SetMemoryLimit` + `FreeOSMemory` |
| 配置与桌面的关系 | ❌ 不是同一份：桌面 Clash Verge YAML 不能直接用；要 App 内把节点转成 sing-box JSON（outbounds + route.rules + dns） | ✅ 就是桌面那套 YAML（proxy-groups / rules / dns fake-ip / external_controller） |
| 检查逻辑复用 | 口径对照移植（route_ok 行为分支、fake-ip DNS、dns_audit 映射到 sing-box DNS 结构） | `expected_rules`/`/rules`/`/proxies`/`dns_audit` 可几乎照搬 |
| 许可证 | GPL-3.0-or-later（+ 名称限制条款） | GPL-3.0（+ 名称限制条款） |
| 构建依赖 | Go + sagernet gomobile v0.1.13 + Xcode / Android NDK | Go + gomobile + Xcode / NDK + CMake（Android） |
| 结论 | **推荐，两端统一** | Android 可选；iOS 不建议 |

**为什么仍推荐 sing-box 而不是 mihomo（尽管配置不能照搬）**：

- 手机端本来就需要**另一份内核配置**（手机的节点、fake-ip 网段、规则集要由 App 生成/下发，不能直接塞桌面那份带 `☁️ 良心云` 等桌面代理组语义的 YAML）。
- iOS 的 TUN 是硬骨头：sing-box 官方已解决（`PlatformInterface.OpenTun` 由官方 Apple 客户端给出现成实现），mihomo 要自己维护桥接；出问题没人兜底。
- 内存看门狗直接决定 iOS 扩展会不会被 jetsam 杀 —— 这是「能否严格可用」的前提，不是优化项。
- 两端同一内核 = 一份检查口径（`shared/checks.md` 单一事实来源），不会出现 Android/iOS 判定语义分叉。

**配置生成器（必须做的配套）**：从节点信息（订阅 YAML/桌面导出的 proxies 或手填）+ `data/claude-rules.json` 同源规则，生成 sing-box JSON：
- outbounds：代理节点（订阅里实际有的协议）+ selector/urltest 代理组 + direct；
- route.rules：Claude 域名前置 → 代理组（与桌面 `expected_rules` 同源同序），其余走规则兜底；
- dns：fake-ip + 海外加密 DoH（`https://1.1.1.1/dns-query`、`https://8.8.8.8/dns-query`）+ 节点域名解析不依赖代理（对应桌面 `proxy-server-nameserver` 死锁问题）；
- 生成后先过静态自审（`dns_leak` 审计、`rules` 求值）再交给 libbox。

---

## 6. 工程约束与合规红线（写进方案，不是可选项）

1. **iOS 签名**：`packet-tunnel-provider` entitlement 仅付费 Apple Developer Program 账号可用（免费 Apple ID 自签起不来 NE 扩展）；本机有 Team `A82BU248AX`（广州幻方智能科技）可用于自用开发签名。**签名/装真机需要用户在本机 Xcode 登录账号并选 Team**，会话内无法代替。
2. **iOS 上架**：中国大陆区 App Store 不接收 VPN 类（Network Extension）App → iOS 侧只做自用测试版（Ad Hoc / TestFlight 内部 / 开发安装）；不规划上架。
3. **GPL**：sing-box `libbox` 是 GPL-3.0-or-later。自用（不分发）无义务；若手机端将来随产品分发，需开源手机端或做专项法务评估（与 App Store 条款兼容性有长期争议）。先按「自用包」做，许可证文本随仓库保留。
4. **内存**：iOS 扩展目标 50 MiB 以内。扩展进程最小化：不放订阅解析/UI/大规则集；规则用本地 `rule_set`（`.srs`）或直接 inline domain 规则（Claude 域名量很小）；上线前真机 Instruments 看 idle / 1000 并发 / 5k 规则三场景。
5. **Android 后台与电池**：前台服务 + 通知渠道（API 26+）；`VpnService` 不能被系统后台清理；引导用户把 App 设为「不限制电池」。`minSdk 26` 已有。
6. **Android Private DNS**：系统设定指定 DoT 会绕过 TUN → 检查时读 `LinkProperties`，有则提示关闭（不能自动改）。
7. **双份 Go runtime 禁忌**：同一进程不要链两份 gomobile 产物；只用 libbox 一份。
8. **版本锁定**：`Libbox.xcframework` / `libbox.aar` 与胶水层代码必须同版本，升级要回归（API 随版本变动：`Setup`、`SetupOptions`、`CommandServer`）。

---

## 7. 分期实施建议（待确认后开工）

- **Phase 0（半天～1 天）**：拉 sing-box 源码固定 tag → 装 gomobile fork → 本机构建 `Libbox.xcframework`（iOS）+ 下 NDK 构建 `libbox.aar`（Android）；`mobile/.toolchain/` 放 NDK（已有 Android SDK/JDK/Gradle）。先验证产物能链进空壳工程。
- **Phase 1（Android 先行，可先跑通）**：`VpnService` 壳 + libbox + 配置生成器 + 16 项引擎改成「全栈模式」（7 项替换 skip）；无设备时用模拟器（若本机有 AVD）或先给用户 APK 装真机。
- **Phase 2（iOS 自用）**：PacketTunnel 扩展 target + App Group + `project.yml` 加 entitlement + 主 App `NETunnelProviderManager` 保存/启动配置；用官方 sing-box-for-apple 的 `PacketTunnel` 代码作对照（GPL 同源，保留版权声明）；用户本机 Xcode 设 Team 装真机实测 WebRTC/DNS/TUN 三项。
- **Phase 3**：口径文档 `shared/checks.md` 去掉「只读形态」列为正式；RNA 更新；回归（真机 Instruments、WebRTC 实测、Android Private DNS 机型矩阵）。

**需要用户配合/拍板的**：
1. 是否按本文推荐（全栈 + 两端统一 sing-box libbox）开工，先 Android 还是先 iOS。
2. iOS 真机安装需要用户在本机 Xcode 用 Team `A82BU248AX` 配置签名（会话内只能编译模拟器产物，模拟器无法跑 PacketTunnel）。
3. 手机端的节点来源：用现有订阅的节点（App 内粘贴订阅 URL 解析）还是桌面端导出后导入；是否要支持多个订阅。
4. GPL 许可接受度（自用不分发为前提）。

---

## 8. 待实测验证清单（推断 ≠ 结论）

| # | 待验证 | 当前判断（推断） | 怎么验 |
|---|---|---|---|
| 1 | iOS `includeAllNetworks=true` 下 WKWebView STUN 是否走 TUN | 据 Apple 文档语义「连接 scoped 到隧道」推断会走；需真机 | 真机：WebView 检测页 srflx 对比出口 IP；扩展 TUN 侧统计 UDP 3478/5349 |
| 2 | Android 各版本 WebView WebRTC 是否出现物理接口候选 | 全路由 + 双栈路由下应全部进 TUN | 模拟器/真机 + TUN 侧 UDP 统计；多家机型 |
| 3 | Android 15 系统 DNS 是否绕过 TUN | 资料显示 15 起 DNS 处理集中化，可能绕过 | 真机 `LinkProperties` + TUN 内 53/853 计数 |
| 4 | iOS 扩展 50 MiB 实测占用 | sing-box 看门狗默认 50 MiB 上限可活 | 真机 Instruments，三场景 |
| 5 | iOS `excludeLocalNetworks` 设 false 的副作用 | AirPlay/AirDrop 可能失效 | 真机 |
| 6 | sing-box Clash API 是否有 `/rules`、`/dns/query` 可供检查 | 不依赖它也能做（静态自审 + 行为探测）；有则更好 | 起 libbox 后探端点 |
| 7 | Android `LocaleManager.getApplicationLocales(otherPkg)` 能否读 Claude 的 per-app 语言 | 存疑 | 真机 API 33+ 试 |
| 8 | 真机 NE 扩展内 `PlatformInterface.OpenTun` 返回 fd 的具体实现 | 官方 sing-box-for-apple 现有代码可对照，不必自研 | 对照源码 + 真机跑通 |

---

## 参考来源（检索日 2026-12-18）

- Apple Developer · Routing your VPN network traffic：`includeAllNetworks` 语义（scoping、断线丢流量、必排流量）、`excludeLocalNetworks` / `excludeAPNs` / `excludeCellularServices` / `enforceRoutes`
- Apple Developer · `NEVPNProtocol.includeAllNetworks` / `excludeAPNs` / `excludeLocalNetworks` 文档
- sing-box `experimental/libbox`（`setup.go`、`service/oomkiller/timer.go`）、`cmd/internal/build_libbox`、Makefile `lib_android` / `lib_apple`；Clash API 配置文档
- Clash / CMFA / FlClash / ClashKit 等社区 gomobile 桥接记录（`with_gvisor` 必需、iOS 内存 48–50 MiB 实践、`SetMemoryLimit`）
- Android Developers · VPN（`VpnService.Builder`、`protect()`、always-on VPN、`onRevoke()`）
- Android `AlarmManager.setTimeZone` / `SET_TIME_ZONE` 权限级别（`signature|privileged`）
- WebKit bug 201640（仅 host 候选被 mDNS 化，srflx 仍暴露）
- Apple DTS 论坛：PacketTunnelProvider 内存上限 50 MiB（iOS 15/16）、15 MiB（iOS 14 及更早）
