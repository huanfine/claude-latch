# 手机端环境体检（iOS / Android）

把桌面版「Claude 环境检查器」的 16 项检查搬到手机上，**只读形态**：只探测、不改系统设置、不接管流量。
用户先自己开代理客户端（Shadowrocket / Stash / Clash Meta for Android 等），本 App 验证「这台手机此刻对外的样子」是否踩线。

## 为什么是只读形态

手机 OS 不提供「管理另一个 VPN 客户端」的权限：

- iOS 没有查询 VPN 状态的公开 API，读不到别人的隧道与分流规则；
- Android 只能通过 `NetworkCapabilities` 知道「有 VPN 活跃」，不知道是哪个客户端，也读不到 TUN 细节；
- 每个用户同时只能有一个 VPN 生效。

要让 TUN / 规则置顶 / DNS / 保镖成立，只能自己变成那条隧道（Android `VpnService`、iOS `Network Extension`），
即桌面端同级的「全栈形态」。只读形态覆盖的是账号安全真正在意的几项——固定出口 IP、出口国家、ASN、纯净度、生态可达性，
并且两端都不需要特殊权限就能出包。iOS 自用测试版走的就是这条路径。

## 目录

| 路径 | 内容 |
|---|---|
| `ios/` | SwiftUI App（xcodegen 工程，配置在 `project.yml`） |
| `android/` | 纯 Java + 平台 API，零第三方依赖的 Gradle 工程 |
| `shared/checks.md` | 16 个稳定 ID 与覆盖口径（与桌面 `CHECK_SPECS` 对齐） |

## 16 项覆盖矩阵（只读形态）

| ID | 名称 | iOS | Android | 做法 |
|---|---|---|---|---|
| `proxy_core` | 代理内核 | skip | skip | 无法枚举其它 VPN 客户端；以出口 IP / 生态可达性作为行为证据 |
| `tun` | TUN网卡 | skip | skip | 读不到系统隧道状态 |
| `egress_ip` | 出口IP | ✅ | ✅ | `cloudflare.com/cdn-cgi/trace` 串行采样 3 次（预算 10s）；同族出口漂移立即 fail；`loc` 必须等于目标国家 |
| `ip_stability` | IP一致 | ✅ | ✅ | 本地固定出口基线 + 7 天出口历史；不同则 warn 并提示重置基线 |
| `timezone` | 时区 | 只读 | 只读 | 系统时区 vs 目标时区 |
| `locale` | 地区 | 只读 | 只读 | 系统首选语言拼 `lang_REGION`（如 `en_US`） |
| `ipv6` | IPv6 | 测直通 | 测直通 | 向 `api6.ipify.org` 发请求：通 = IPv6 可直通（warn）；不通 = 无 v6 出口（ok） |
| `dns` | DNS | skip | skip | 读不到系统解析器，由代理客户端隧道内 DNS 保证 |
| `webrtc` | WebRTC | skip | skip | 移动首版未实现 |
| `bodyguard` | 保镖 | skip | skip | Android 可由系统 always-on VPN + lockdown 承担；iOS 无等价机制 |
| `rules` | 规则置顶 | skip | skip | 读不到第三方客户端路由表 |
| `client_language` | 客户端语言 | ✅ | ✅ | 系统首选语言 `en*` → ok，否则 warn（读不到 Claude App 的单独语言设置） |
| `asn` | ASN属性 | ✅ | ✅ | ipinfo → ipquery → ip-api 依次取运营商，`ip_class` 名单判定住宅 / 机房 / 未归类 |
| `ip_purity` | IP纯净度 | ✅ | ✅ | ipquery + ip-api + ipinfo widget 三源证据做代理 / Tor / 机房判定（详见下节） |
| `ecosystem` | 生态可达性 | ✅ | ✅ | `claude.ai` 与 `api.anthropic.com/v1/models` 并发探测，任一非 `000` 即可达 |
| `dns_leak` | DNS泄露 | skip | skip | 只读形态需第三方泄露页，移动首版未接入 |

skip 项一律写明原因，**不计为通过**（沿用 Linux 版「缺失项显式写进结果」的做法）。

## 与桌面版的口径差异

- **IP纯净度**：手机端是证据简化判定，不产出 0–100 分（桌面评分口径未完整移植）。规则：Tor → fail；
  ipinfo widget 报 vpn/proxy 或两个源同时标代理 → fail；单源标代理 → warn；任一源报机房（或运营商名命中机房词）→ warn；
  明确无代理/机房标志且有正面证据（ipquery `is_datacenter=false` / widget `asn.type=isp` / 住宅名单）→ ok；其余 → warn 未评级。
- **客户端语言**：桌面读 Claude App 自己的 `AppleLanguages`；手机上读不到其它 App 的单独语言设置，
  非英文只记 warn 并提示到 Claude App 内确认。
- **时区 / 地区 / 语言 / IPv6**：只读可测，不可修，detail 里写明手动修改路径。
- 报告文本行与桌面 `checkdetail` 同构（`名称=verdict:detail`），App 内「复制文本报告」可直接粘给桌面 `report` 做结构化转换。

## iOS：自用测试版

环境：Xcode（本机验证版本 27.1）、xcodegen。

```bash
cd mobile/ios
xcodegen generate                       # 重新生成 ClaudeChecker.xcodeproj
open ClaudeChecker.xcodeproj           # 真机：选 Team 后 Run
```

- 真机自用：target `ClaudeChecker` → Signing & Capabilities 选择自己的 Team（个人免费账号或公司账号均可）。
  默认 bundle id `com.huanfine.claudechecker`，与已有 App ID 冲突时改 `project.yml` 里的 `PRODUCT_BUNDLE_IDENTIFIER` 后重新 `xcodegen generate`。
  免费账号签名 7 天过期，过期后在 Xcode 重新 Run 即可。
- 该 App 不使用 Network Extension，不属于 VPN 类 App，自用安装 / Ad Hoc / TestFlight 均不涉及该类目审核。
- 模拟器构建（无需签名，供 CI / 自检）：

```bash
xcodebuild -project ClaudeChecker.xcodeproj -scheme ClaudeChecker \
  -destination 'platform=iOS Simulator,name=iPhone 17' -configuration Debug \
  -derivedDataPath ../.build/ios CODE_SIGNING_ALLOWED=NO build
```

每次检查结束会把最新报告写到 App 沙盒的 `Documents/last-report.txt`（便于取证与脚本读取）。

## Android

要求：JDK 17+、Android SDK Platform 35、Build-Tools 35。

```bash
cd mobile/android
./gradlew assembleDebug                 # 或 gradle assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

- 没有 Android Studio 时：`sdkmanager "platforms;android-35" "build-tools;35.0.0" "platform-tools"`，
  设好 `JAVA_HOME` 与 `ANDROID_HOME` 即可（本仓库验证时把工具链放在 `mobile/.toolchain/`，该目录已 gitignore）。
- App 无第三方依赖，可离线在 Android Studio 里直接打开 `mobile/android`。
- 允许明文 HTTP 仅用于 `ip-api.com` 的免费查询接口（`usesCleartextTraffic=true`）。
- 文本报告同样通过「设置 → 复制文本报告」导出。
