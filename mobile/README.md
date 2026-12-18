# 手机端环境体检（iOS / Android）

把桌面版「Claude 环境检查器」的 16 项检查搬到手机上。当前两端处于不同阶段：

| 端 | 形态 | 版本 | 16 项状态 |
|---|---|---|---|
| iOS | **全栈形态**：App 自带 PacketTunnel 扩展 + 内嵌 sing-box `libbox` 内核，自己就是系统 VPN | v0.2.0（自用测试版） | 16 项全部实测判定，**无固定 skip** |
| Android | 只读形态：只探测、不接管流量（用户另开代理客户端） | v0.1.0 | 9 项实测 + 7 项固定 skip（待迁全栈） |

调研依据与逐项口径见 `STRICT-CHECK-RESEARCH.md`；覆盖矩阵的权威描述见 `shared/checks.md`。

## 为什么 iOS 能做严格检查

只读形态下 `proxy_core` / `tun` / `dns` / `webrtc` / `bodyguard` / `rules` / `dns_leak` 之所以是 skip，不是检测手段不够，是 OS 边界：
iOS 没有查询 VPN 状态或读第三方客户端配置的公开 API；Android 只能知道「有 VPN 活跃」，读不到别家的 TUN、DNS 与规则。

让 App **自己成为那条隧道**（iOS Network Extension 的 `PacketTunnelProvider`，Android 的 `VpnService`），
把代理内核跑在自己进程/扩展里，这 7 项就全变成自己的、可读可测可修的状态。iOS 已按此落地。

## 目录

| 路径 | 内容 |
|---|---|
| `ios/ClaudeChecker/` | 主 App（SwiftUI）：16 项检查、隧道控制（`TunnelManager`）、配置生成与静态审计（`ConfigBuilder`）、严格检查（`StrictChecks`）、WebRTC 探测（`WebRTCProbe`） |
| `ios/PacketTunnel/` | Network Extension 扩展：`PacketTunnelProvider`（启动 libbox / 状态上报）、`PlatformInterface`（TUN 与接口桥接） |
| `ios/project.yml` | xcodegen 工程定义（主 App + PacketTunnel 两个 target、entitlements、App Group） |
| `ios/Vendor/Libbox.xcframework` | 构建产物（**已 gitignore**，由 `scripts/build-libbox-ios.sh` 生成） |
| `scripts/build-libbox-ios.sh` | 从 sing-box v1.13.21 源码构建 iOS 版 `Libbox.xcframework` |
| `android/` | 纯 Java + 平台 API，零第三方依赖的 Gradle 工程（只读形态） |
| `shared/checks.md` | 16 个稳定 ID 与覆盖口径（与桌面 `CHECK_SPECS` 对齐） |

## 16 项覆盖矩阵

| ID | 名称 | iOS 全栈（v0.2.0） | Android 只读 | 判定方法 |
|---|---|---|---|---|
| `proxy_core` | 代理内核 | ✅ 实测 | skip | iOS：扩展状态文件 `state=running` + `LibboxVersion()`；未开隧道判 fail |
| `tun` | TUN网卡 | ✅ 实测 | skip | iOS：`NEVPNStatus == connected` 且扩展上报 `tunUp=true`（`openTun` 拿到 fd）；主 App 配置 `includeAllNetworks=true` |
| `egress_ip` | 出口IP | ✅ | ✅ | `cloudflare.com/cdn-cgi/trace` 串行采样 3 次（预算 10s）；同族漂移 fail；`loc` 须等于目标国家 |
| `ip_stability` | IP一致 | ✅ | ✅ | 本地固定出口基线 + 7 天出口历史；不同则 warn |
| `timezone` | 时区 | ✅ 严格比对 | 只读 | 系统时区 vs 目标时区；不符 fail + 跳系统设置引导（iOS 不可程序改） |
| `locale` | 地区 | ✅ 严格比对 | 只读 | 系统首选语言拼 `lang_REGION` vs 目标；不符 fail + 引导 |
| `ipv6` | IPv6 | ✅ | ✅ | `api6.ipify.org`：通 = IPv6 可直通（warn）；不通 = ok |
| `dns` | DNS | ✅ 行为 | skip | iOS：隧道内解析 `claude.ai` / `api.anthropic.com` / `claudeusercontent.com` 必须落在 fake-ip `198.18.*` |
| `webrtc` | WebRTC | ✅ 实测 | skip | iOS：内置 WKWebView 发 `RTCPeerConnection` + STUN，取 `srflx` 候选 IP 与出口 IP 比对；不一致 fail |
| `bodyguard` | 保镖 | ✅ | skip | iOS：已连接 + `isOnDemandEnabled`（onDemand 自动重连）+ 内核 running。沙盒不杀其它 App，口径写明 |
| `rules` | 规则置顶 | ✅ 双层 | skip | iOS：生成配置静态求值（Claude 域名首条命中规则 → `proxy`）+ 行为 fake-ip 命中 |
| `client_language` | 客户端语言 | ✅ | ✅ | 系统首选语言 `en*` → ok，否则 warn |
| `asn` | ASN属性 | ✅ | ✅ | iOS：ipinfo → ipquery → ipwho.is（全 HTTPS）；Android：ipinfo → ipquery → ip-api。`ip_class` 名单判定住宅 / 机房 / 未归类 |
| `ip_purity` | IP纯净度 | ✅ | ✅ | iOS：ipquery + proxycheck + ipinfo widget（全 HTTPS）；Android：ipquery + ip-api + ipinfo widget。三源证据简化判定，不产 0–100 分 |
| `ecosystem` | 生态可达性 | ✅ | ✅ | `claude.ai` + `api.anthropic.com/v1/models` 并发，任一非 `000` 可达 |
| `dns_leak` | DNS泄露 | ✅ 双层 | skip | iOS：配置静态审计（仅加密 DoH 且经代理 / 无 fallback / 查询走 fake-ip）+ `www.cloudflare.com` 隧道内解析生效 |

iOS 的 7 项严格检查在**隧道未开启时一律判 fail（不降级 skip）**，所以不开隧道整体就是「环境未通过」。
Android 只读形态的 skip 项仍写明原因、不计为通过。

## 与桌面版的口径差异

- **IP纯净度**：手机端是证据简化判定，不产出 0–100 分。Tor → fail；widget 报 vpn/proxy/tor 或两源同时标代理 → fail；
  单源标代理 → warn；任一源报机房 → warn；明确无代理/机房标志且有正面证据 → ok；其余 → warn 未评级。
- **客户端语言**：桌面读 Claude App 自己的 `AppleLanguages`；手机上读不到其它 App 的单独语言设置，非英文记 warn 并提示到 Claude App 内确认。
- **时区 / 地区 / 语言**：iOS 不允许普通 App 修改系统设置（Android `SET_TIME_ZONE` 也仅系统/priv-app 可用），
  检查判 fail、detail 写系统设置路径引导；与桌面「一键修复」的差异仅限修复手段，不是检查降级。
- **保镖**：桌面是 root 守护进程巡检并可关 Claude；iOS 沙盒不允许终止其它 App，手机端改为
  `onDemand` 自动重连 + 隧道异常熔断/提示，detail 里写明。
- **DNS 上游**：桌面审计 Clash Verge 的 YAML；手机端审计自己生成的 sing-box 配置（同一套规则：无明文上游、无 fallback 并发、海外 DoH 经代理）。
  节点域名解析用直连国内 DoH `dns-cn`（不设 `detour`，走默认直连；sing-box 1.13 禁止 `detour` 指向空的 `direct` 出站）并显式豁免（对应桌面 `proxy-server-nameserver`）。
- **WebRTC**：桌面用 `stun-probe.py`/浏览器页；手机端用 App 内置 WKWebView 收集 `srflx` 后与出口 IP 比对。
- 报告文本行与桌面 `checkdetail` 同构（`名称=verdict:detail`），「复制文本报告」可直接喂给桌面 `report`。

## iOS：全栈形态自用测试版

### 前置条件

- **付费 Apple Developer Program 账号**：`packet-tunnel-provider` entitlement 只有付费账号可用，免费 Apple ID 自签起不来 Network Extension。
  `project.yml` 已预设 `DEVELOPMENT_TEAM: A82BU248AX`，首次在 Xcode 打开需登录该账号。
- **真机**：模拟器不能运行 PacketTunnel 扩展（只能验证编译与普通界面）。
- **构建 Libbox**：Xcode 命令行工具、Go，以及能访问 GitHub 与 Go 模块代理的网络。

### 1. 构建 Libbox.xcframework（一次即可）

```bash
cd mobile
bash scripts/build-libbox-ios.sh
# → ios/Vendor/Libbox.xcframework（sing-box v1.13.21：ios-arm64 + ios-arm64_x86_64-simulator）
```

细节（脚本里已处理）：gomobile 用 sagernet fork `v0.1.13`（`make lib_install` 同款）；
**必须 `GOTOOLCHAIN=go1.26.0`**——`go.mod` 写 1.24.7，但 tailscale 依赖里的 go-json-experiment 用了 Go 1.25 才有的 `reflect.TypeAssert`，用 auto 选 1.24.7 会编译失败；
版本锁定 v1.13.21 与参考客户端 sing-box-for-apple stable 一致，`PlatformInterface` 协议方法一一对应。

### 2. 生成工程 & 编译

```bash
cd mobile/ios
xcodegen generate
open ClaudeChecker.xcodeproj
```

模拟器构建（无需签名；开发时自检界面与检查逻辑，`PacketTunnel` 不会在模拟器里跑）：

```bash
cd mobile/ios
xcodegen generate
xcodebuild -project ClaudeChecker.xcodeproj -scheme ClaudeChecker \
  -destination 'platform=iOS Simulator,name=iPhone 17' -configuration Debug \
  -derivedDataPath ../.build/ios \
  OTHER_SWIFT_FLAGS='$(inherited) -Xfrontend -disable-sandbox' CODE_SIGNING_ALLOWED=NO build
```

### 3. 真机安装（需要你在 Xcode 里操作）

1. `open ClaudeChecker.xcodeproj`，选中 `ClaudeChecker` target → Signing & Capabilities → 确认 Team 为你的付费团队（`A82BU248AX`）并已登录账号。
   Xcode 自动签名会为 App 与 `com.huanfine.claudechecker.packettunnel` 扩展注册/更新 App ID（含 Network Extension capability）与 App Group
   `group.com.huanfine.claudechecker`；若提示创建，按提示确认。
2. 连真机，Scheme 选 `ClaudeChecker`，Run。首次会弹「允许 VPN 配置」，同意。
3. App 内：右上角「设置」→ 粘贴**单个 sing-box outbound JSON**（vless / vmess / trojan / shadowsocks / hysteria2 等，无需 tag）→ 返回首页点「开启隧道」。
   App 会把出站套进固定配置：TUN 入站（`auto_route`）+ fake-ip DNS（`198.18.0.0/15`）+ 海外 DoH 经代理（1.1.1.1 / 8.8.8.8）+
   Claude 域名置顶规则 → `proxy` + 其余公网流量走 `proxy` + 私有地址直连；并开启 onDemand 常驻（断线自动重连）。
4. 隧道连上后重新检查，16 项应有完整结论；隧道相关 7 项会按真实状态 ok / fail。

### 边界与未验证项（真机首跑请逐条确认）

- **GPL 许可**：`Libbox.xcframework` 来自 sing-box（GPL-3.0-or-later），`PlatformInterface.swift` 的桥接结构移植自 sing-box-for-apple（同许可）。
  自用不分发无义务；若未来随产品分发，需开源对应代码或做专项法务评估。`ios/Vendor/` 不入 git，由脚本可复现重建。
- **中国大陆区 App Store 不接收 VPN 类（Network Extension）App** → iOS 只做自用（开发签名 / Ad Hoc / TestFlight 内部）；不规划上架。
- **扩展内存上限约 50 MiB**（iOS 15+；iOS 14 及更早 15 MiB）：已开 `LibboxSetMemoryLimit(true)`（45 MiB Go 限 + GC 收紧）；真机需用 Instruments 复核。
- **待真机实测**（见调研文档 §8）：`includeAllNetworks=true` 下 WKWebView 的 STUN 是否确实走 TUN；`excludeLocalNetworks=false` 对 AirPlay/AirDrop 的影响；
  `ping` 级 WebRTC 候选行为随 iOS 版本差异；扩展内 `openTun` 取 fd 的路径（KVC 优先、`LibboxGetTunnelFileDescriptor()` 兜底，与参考客户端一致）。
- **未做的事**：订阅 YAML → sing-box outbound 的自动转换（当前手填/粘贴单个出站 JSON）；Android 端全栈化（VpnService + libbox）。

每次检查结束会把最新报告写到 App 沙盒的 `Documents/last-report.txt`（便于取证与脚本读取）。

## Android（只读形态 v0.1.0，待迁全栈）

要求：JDK 17+、Android SDK Platform 35、Build-Tools 35。

```bash
cd mobile/android
./gradlew assembleDebug                 # 或 gradle assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

- 没有 Android Studio 时：`sdkmanager "platforms;android-35" "build-tools;35.0.0" "platform-tools"`，设好 `JAVA_HOME` 与 `ANDROID_HOME` 即可
  （本仓库验证时把工具链放在 `mobile/.toolchain/`，该目录已 gitignore）。
- App 无第三方依赖，可离线在 Android Studio 里直接打开 `mobile/android`。
- 允许明文 HTTP 仅用于 `ip-api.com` 的免费查询接口（`usesCleartextTraffic=true`）。
- 文本报告通过「设置 → 复制文本报告」导出。
- 固定 skip 的 7 项（`proxy_core` / `tun` / `dns` / `webrtc` / `bodyguard` / `rules` / `dns_leak`）等 Android 全栈（`VpnService` + `libbox.aar`）时补齐；
  届时 16 项口径以 `shared/checks.md` 为准。

## 构建脚本与工具链说明

- `mobile/.toolchain/`（gitignore）：Go 模块/构建缓存、gomobile fork、sing-box 源码（`src/sing-box-1.13`）、参考客户端（`src/sing-box-for-apple`）、
  JDK 21 / Gradle 8.9 / Android SDK（Android 只读版沿用）。体积约 2GB+。
- `mobile/.build/`（gitignore）：Xcode 派生数据、宿主机单测与截图。
