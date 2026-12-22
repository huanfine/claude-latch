<div align="center">

# Claude Latch 账号环境守卫

[English](README.en.md) · [文档地图](docs/README.md) · [排障手册](docs/troubleshooting.md) · [Release](https://github.com/huanfine/claude-latch/releases)

[![License: Commercial](https://img.shields.io/badge/License-Commercial-red.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-macOS%2013%2B-blue.svg)]()
[![Windows](https://img.shields.io/badge/Windows-Beta-lightgrey.svg)](windows/)
[![Linux](https://img.shields.io/badge/Linux-Beta-lightgrey.svg)](linux/)

<img src="assets/icon-256.png" width="128" alt="Claude Latch">

</div>

---

## 这是什么

启动 Claude 之前跑完 **16 项环境审计**，硬性项不过就不拉起应用；放行之后由运行期巡检守着出口，一变就停 Claude。账号切换用整目录快照（A–H 八个独立档案），而不是反复登录登出。

产品名 **Claude Latch**，全称 **Claude Latch 账号环境守卫**；桌面窗口标题即全称，命令行入口 `~/.local/bin/claude-switch.sh`。仓库地址为 `huanfine/claude-latch`；为兼容已有安装，核心脚本 `claude-switch.sh`、数据目录 `~/.claude-switcher/`、bundle id、构建产物名继续沿用 `claude-switcher` / `ClaudeSwitcher`。界面是单文件 SwiftUI，无 Xcode 工程、无第三方依赖；图标由 `assets/icon-gen.swift` 生成。

**从这里开始**：[快速开始](#快速开始) → [16 项检查](#16-项检查) → [安装](#安装) → [使用](#使用)；遇到红项直接查 [排障手册](docs/troubleshooting.md)，纯净度细节看 [IP 纯净度说明](docs/ip-purity.md)。

## 快速开始

1. 从 [最新版 Release](https://github.com/huanfine/claude-latch/releases/latest) 下载 `*-macos-universal-full.dmg`；
2. 把「Claude Latch.app」拖入「应用程序」，**首次打开**时按提示输入一次**管理员密码**；
3. 等 16 项检查跑完：红项先点「一键修复」，线路相关的项（出口 IP / ASN 属性 / IP 纯净度 / 生态可达性）按提示换节点。

打不开 DMG 时用同版本 `*-macos-universal-full.zip`，解压后同样拖入「应用程序」。完整包已内嵌核心脚本、STUN 探针、守护与安装器，不需要 Xcode 或命令行安装。

![Screenshot](docs/screenshot.png)

浅色 / 深色两态另见 [docs/images/](docs/images/)。

### 它拦什么，不拦什么

| | 说明 |
|---|---|
| **拦** | 代理没起、TUN 没接管、出口国家不对、出口漂移、时区/语言与 IP 冲突、IPv6 旁路、DNS 与 WebRTC 泄漏、保镖离线、置顶规则没加载、生态不可达，以及 IP 纯净度中的代理/VPN/Tor 硬门槛 |
| **放行后继续拦** | 每 10s 比对出口、每 60s 跑整轮审计；保护层实测异常即停 Claude |
| **不拦** | 你的线路质量、账号历史行为、Anthropic 服务端判定。检查只改本机配置，不改变服务端记录 |
| **不保证** | 「16 项全绿」只证明流量此刻走了代理，**证明不了代理挂掉时不会直连** —— 后者只有 `drill` 演练能验，结论记在报告的 `fail_closed` 字段 |

## 16 项检查

带 `*` 的 8 项允许在设置里关闭（见[降级防护](#降级防护不推荐)），其余 8 项不可关闭。默认全部开启并参与启动门禁；关闭或降级后不算通过。

| # | 检查项 | 判据 | 失败时怎么办 |
|---|---|---|---|
| 01 | 代理内核 | 代理进程在线，配置可解析 | 打开代理客户端 |
| 02 | TUN 网卡 | TUN 网卡存在，默认路由被接管 | 客户端里开启 TUN / 服务模式 |
| 03 | 出口 IP | 出口国家等于目标国家 | 换节点，或换地区后跑 `set-region` |
| 04 | IP 一致性 `*` | 当前出口 = 这条实例的基线出口 | 确属永久更换则 `ip-baseline accept` |
| 05 | 时区 | 系统时区 = 目标时区，且 root 巡检目标一致 | `fix`（系统时区与巡检目标一次对齐） |
| 06 | 地区 Locale | 系统语言 / 区域 = 目标地区 | `fix` |
| 07 | IPv6 | 所有在用网络服务的 v6 已关闭 | `fix`（逐个服务关闭，不只 Wi-Fi） |
| 08 | DNS 隧道 `*` | 客户端 Fake-IP 网段命中 + 上游解析器在目标地域 | 检查客户端 fake-ip / DNS 配置 |
| 09 | WebRTC `*` | 标准库 STUN 多节点交叉，探测不到真实地址 | `fix` 切 `reject` 策略，或换支持 UDP 的节点 |
| 10 | 保镖守护进程 | root LaunchDaemon 在线 | `fix`；仍红则重跑安装器 |
| 11 | 置顶路由规则 | 运行内核 `/rules` 里首条是本项目规则 | `fix`（必要时重启一次客户端） |
| 12 | 客户端语言 `*` | 客户端界面语言与目标地区一致 | 改客户端语言 |
| 13 | ASN 属性 `*` | 网络类型为住宅或可接受类型（运营商未归类只提示） | 换线路 |
| 14 | IP 纯净度 `*` | 六源交叉 + PTR，分数与判定分开 | 代理/VPN/Tor 与机房转租段会拦启动；其余提示。详见 [IP 纯净度说明](docs/ip-purity.md) |
| 15 | 生态可达性 `*` | claude.ai / api.anthropic.com 连通 | 修网络，或换节点 |
| 16 | DNS 泄露 `*` | 上游架构无泄露 + 内核加密解析可达 | `fix`（可自动改写 Merge.yaml 的 DNS 托管块） |

### 五种结论

| 结论 | 含义 | 拦启动 | 算不算通过 |
|---|---|---|---|
| `ok` | 实测达标 | 否 | 算 |
| `warn` | 提示，不影响启动 | 否 | **不算通过，也不算失败** |
| `skip` | 用户主动关闭该项 | 否 | **永远不算通过** |
| `fail` | 实测不达标 | **是** | 否 |
| `config` | 环境层没配好（代理组 / 目标国家 / 时区目标缺失），系统无从判定 | **是** | 否 |

`config` 与 `fail` 一样计入 blockers：「没配好」不等于「没问题」。`verdict` 复核一份报告时，全项被关闭会判 `incomplete`（未验证），不会判通过。

### 降级防护（不推荐）

设置页可关闭 8 项非关键检查：**04 IP 一致性 / 08 DNS 隧道 / 09 WebRTC / 12 客户端语言 / 13 ASN 属性 / 14 IP 纯净度 / 15 生态可达性 / 16 DNS 泄露**。

关闭后：

- 主界面常驻橙色「防护已降级」横幅，不可忽略；
- `check` 的 OK 行追加 `|防护降级:04,08,…`，一眼能看出这台机器不是全量防护；
- 被关闭的项在报告里是 `skip`，`verdict` 不会把它当通过。

### 安全基线（更严格）

把「生态可达性」升成硬门槛：打开后 claude.ai / api.anthropic.com 连不上就拦启动，**即使同时勾了「失败降为警告」**。默认关闭——网络抖动时不至于把人锁在门外，代价是极端情况下要自己判断。

### 出口基线

**IP 一致性的判据是「现在用的出口是否等于这条实例的固定出口」**，不是「窗口里出现过几个出口」。所以跳到别处被熔断、之后又切回原来那条固定 IP，是正常使用，不会留下告警。

第一次运行把当前出口记为基线，之后按出口类型分级判定（同一实例一周内不应换出口）。确属永久更换出口：

```bash
~/.local/bin/claude-switch.sh ip-baseline show     # 当前基线与已固定天数
~/.local/bin/claude-switch.sh ip-baseline accept   # 把当前出口设为新基线
```

> Kill-Switch 是**进程级急停**而非防火墙级 fail-closed，隧道断开到进程被杀存在已知时间窗口。完整安全边界见 [SECURITY.md](SECURITY.md)。

## 重点能力

- **一槽一套环境**：切 A–H 时连同 Claude Code 的 `~/.claude/` 与 `~/.claude.json` 一起换，桌面版和终端不再共用同一份登录态。快照走 APFS copy-on-write 克隆，不重复占空间；槽位卡上的 `CLI` 角标表示这个槽位也存了终端状态。终端里开着 `claude` 时切换会被拒绝。
- **Claude Duet 受管、但不占槽位**：Duet 是独立 App（bundle `com.anthropic.aibo.macOS`，可执行名 `Aibo`），登录态在 App Group 容器里且受保护，**归档不成槽位**。工具对它只做三件事：界面显示「Duet 运行中」、切换槽位前先退出它、代理掉线时由保镖一并停掉。
- **槽位可绑定出口**：给某个槽位声明「就走这条线」，切过去时先换线路再切账号；没绑定的槽位沿用本次扫描最优节点。绑定优先于扫描结果。只读扫描用 `node-scan`，应用最优节点用 `node-apply`。
- **运行期守护**：放行后每 10s 采样出口、每 60s 跑整轮审计；**是否熔断由保护层实测判**——TUN 网卡在线、系统代理指向 Clash 端口、`now` 链仍钉在固定节点、节点经内核两轮实测可达、置顶规则仍生效，任何一条失效当场停 Claude；内核 API 这类会偶发超时的信号隔 2 秒两轮确认。出口采样走系统代理（Claude 自己走的就是这条）：失败 1 秒复检、再隔 3 秒第三探，采到的 IP 与基线不同当场熔断；三次都采不到只记证据，交给保护层判。整轮审计失败先复检一次，且仅当失败项里含硬性项才停。拦截写 `incidents.log` 并走窗口横幅 / 菜单栏 / 系统通知三条提醒；另一路漂移巡检记录时区与代理设置，回滚其它软件偷偷做的改动。
- **界面读数别反推**：首页圆环里是「16/16」（通过项数 / 总项数），环色只回答「能不能启动」；四维加权合成分只用于诊断与排序，不进主视觉。分数低不等于起不来，IP 纯净度分数与判定也同理。
- **更新链路**：核心脚本对齐仓库 `main` + 根 `SHA256SUMS`；App 对齐 GitHub `latest` 的 app-only 包 + `SHA256SUMS-release.txt`。两条通道独立，任一失败不被另一条的成功掩盖；更新后自检采用回归对比（见[在 App 内检查并更新](#在-app-内检查并更新)）。

## IP 纯净度与网站对照

自动判定回答两个问题：**IP 信誉多少分**（宽口径，参考 Trust Score）和**这次能不能启动**（硬门槛）。两者分开读：

- **硬门槛**：代理 / VPN / Tor 出口，以及机房转租段（分数低于 30）会判 `fail` 并拦启动；机房默认 55 分只提示、住宅拨号线路 75 分固定提示、类型不明不给数字分数只提示。
- **取证原则**：「没查」不能冒充「查干净了」，也不能推翻「查过且干净」；免费源限流时沿用已验证结论或封顶 85，不再冤枉线路。
- **网站对照（人工复核）**：主界面「IP 纯净度」行点 **「对照」** 打开面板，内置 `ip.net.coffee` / `ping0.cc` / `scamalytics` / `ipinfo` 四个站点，支持自定义网址（用 `{ip}` 代表当前出口 IP，最多 12 个，保存在 `checks.json` 的 `purity_sites`）。页面在应用内 `WKWebView` 临时会话打开（不继承系统浏览器 Cookies，关闭即销毁），也可以改用隔离浏览器（`open-safe`）。**外部网站只供人看，不抓取、不解析、不写回判定。**
- 终端：`purity-sites` 列出站点；`open-purity-site <站点名|网址>` 用隔离浏览器打开。

完整算法、降级规则与常见疑问见 **[IP 纯净度说明](docs/ip-purity.md)**；评分显示不对或对照页打不开见[排障手册 §5 / §10](docs/troubleshooting.md)。

## 用途声明

本项目用于在合规地区管理多个 Claude 账号的本地环境与登录态，面向因出差、旅居等原因身处支持地区的用户。请遵守 Anthropic 服务条款；禁止用于账号转售、共享、代注册或规避地区限制。本地环境检查只影响本机配置，不改变服务端记录，也不构成账号不被限制的保证。

## 安装

### 系统要求

| 项目 | 要求 |
|---|---|
| 系统 | macOS 13+，Apple Silicon 或 Intel（通用二进制） |
| 代理 | Clash Verge / FlClash / Shadowrocket / sing-box / ClashX / Surge 任一，TUN 可用 |
| 运行时 | `python3`（`xcode-select --install` 可获得）、Claude 桌面版 |
| 出口 | 当前出口国家不能是 CN —— 安装器按出口 IP 自动锁定国家 / 时区 / 地区格式 |

### 方式一：拖入应用程序（推荐）

从 [最新版 Release](https://github.com/huanfine/claude-latch/releases/latest) 下载 `*-macos-universal-full.dmg`，双击打开磁盘映像，把**「Claude Latch.app」拖入「应用程序」**，然后**首次打开** App。

顺序是这样的：

1. App 校验内嵌组件（核心脚本、STUN 探针、守护、安装器）的 SHA256；
2. 以 `installer/install.command --from-app` 安装核心与守护，弹一次**管理员密码**授权；
3. 授权完成后自动继续环境检查，不需要再回终端。

打不开 DMG 时，下载同版本 `*-macos-universal-full.zip`，解压后同样拖入「应用程序」。**不需要双击命令、不需要解压隐藏目录、不需要另装 installer-kit、不需要 Xcode。**

> App 是 ad-hoc 签名、未公证。首次被 Gatekeeper 拦截时，右键点 App →「打开」→ 再确认一次。若安装时未识别到 Clash Verge `select` 代理组，或检测到多个组，App 不会猜测应使用哪一个，会明确退出；请改用 `*-installer-kit.zip` 根目录的 `INSTALL.command` 手动指定。

**不要从旧上游 `YOURSJEYO/claude-switcher` 的 Release 下载**：那里的核心脚本不认识 `node-scan` / `slot-node`，装完点节点扫描会报「脚本执行失败（退出码 2）」。

### 安装器装了什么

| 位置 | 内容 | 权限 |
|---|---|---|
| `~/.local/bin/claude-switch.sh` | 核心脚本（所有结论的来源） | 用户 |
| `~/.claude-switcher/` | STUN 探针、`env.json`、`checks.json`、缓存与日志 | 用户 |
| `/Library/Application Support/claude-switcher/` | 保镖与时区巡检脚本、时区目标文件 | **root:wheel**，用户态不可写（防提权） |
| `/Library/LaunchDaemons/local.claude-bodyguard.plist`<br>`/Library/LaunchDaemons/local.tz-watchdog.plist` | 两个 root 守护 | root |
| `~/Library/LaunchAgents/local.claude-update.plist` | 用户态自动更新（每 12 小时） | 用户 |

管理员授权只为写系统目录那部分。**只同步核心**（App 发现核心版本不同）时不需要管理员密码，也不会删除账号槽位、快照、`env.json` 或代理配置。

### 包对照表

| 文件 | 场景 |
| --- | --- |
| `*-macos-universal-full.dmg` / `.zip` | 推荐。App + 全部内嵌组件，拖入即装 |
| `*-app-only.dmg` / `.zip` | 自包含 App，供已装过旧版时更新界面；核心随包同步 |
| `*-installer-kit.zip` | 从源码自己编译（需 Xcode），或手动指定多个代理组中的 Claude 专用组 |
| `scripts/upgrade-core.sh` | 旧机器只升级核心，不碰账号数据 |
| `*-windows.zip` / `*-linux.tar.gz` | Windows / Linux Beta |

> `*-installer-kit.zip` 里仍有 `installer/安装.command` 一类中文名文件，解压后可能显示成乱码；kit 只认根目录的 `INSTALL.command`，别去点 `installer/` 下的乱码文件。

### 升级已安装的旧版

推荐直接换用自包含 App：

1. 从 [最新版 Release](https://github.com/huanfine/claude-latch/releases/latest) 下载 `*-macos-universal-full.dmg`；
2. 把 **Claude Latch.app** 拖入「应用程序」，**完全退出**菜单栏旧 App 后重新打开；如果之前装的是 `Claude 环境检查器.app`，请删除旧 App，避免桌面残留两个入口；
3. 核对版本与哈希：

```bash
plutil -extract CFBundleShortVersionString raw "/Applications/Claude Latch.app/Contents/Info.plist"
shasum -a 256 "$HOME/.local/bin/claude-switch.sh"
curl -fsSL https://raw.githubusercontent.com/huanfine/claude-latch/main/SHA256SUMS | grep 'core/claude-switch.sh'
```

**别照抄文档里写死的哈希**——核心脚本每次修复都会变。升级完成后点一次「一键修复」，让置顶规则跟新核心重新对齐。

如果是在旧版 App 里点「立即更新」，核心更新完成后会把旧路径 `Claude 环境检查器.app` 自动迁移为 `Claude Latch.app`，无需手动改名。

只改核心、不动界面的版本可用 `scripts/upgrade-core.sh`；同时改了 App 与核心的版本，直接拖入新版 App 更省事。

### 在 App 内检查并更新

App 完成启动准备与环境检查后，会主动检查两个通道，发现新版就弹出「版本更新」面板：两条通道各一行，带「可更新 / 已是最新 / 检查失败」徽章与版本号，原始输出收进「技术细节」折叠区。

点**「立即更新」**后：先更新核心 → 成功后再下载、校验并原子替换 App → **自动重新启动到新界面**。更新期间禁止退出，也会暂停检查、修复和切换账号；旧版 App 里点不动的「重新启动 App」不再需要——换装成功后由新核心结束旧进程并重新打开新版（终端手动 `update-app` 与后台自动通道不会碰正在运行的 App，下次启动生效）。

设置里的**「后台自动更新 App」**只控制每 12 小时的后台安装通道；关闭后启动提示与手动更新仍可用。`touch ~/.claude-switcher/update-hold` 也只暂停后台更新（核心改动尚未推送时可用它防止被远端旧版回滚）。

只想检查、不写入任何运行工件：

```bash
~/.local/bin/claude-switch.sh update-check
```

输出字段：

| 字段 | 取值 |
|---|---|
| `CORE_UPDATE` / `APP_UPDATE` | `current` / `available` / `unreachable`（网络不可达，稍后重试）/ `error`（App 不支持时为 `skipped`） |
| `CORE_REMOTE_DATE` | 核心远端版本日期 |
| `APP_LOCAL` / `APP_REMOTE` | 本地与远端 App 版本 |
| `UPDATE_AVAILABLE` | `1` 表示至少一个通道有新版 |

任一通道检查失败时命令整体返回非零，另一通道的结果仍保留。

### 从源码安装

```bash
git clone https://github.com/huanfine/claude-latch.git
cd claude-switcher
# 双击 installer/安装.command，自动识别代理客户端、代理组名与地区目标
```

安装器在本机编译界面 App、装入核心脚本与保镖 / 时区巡检。产物为 ad-hoc 签名、未公证，首次被 Gatekeeper 拦截时右键打开，或到「系统设置 → 隐私与安全性」放行。手动打包见 `scripts/package-macos.sh`；发版流程与文档同步清单见 [docs/releasing.md](docs/releasing.md)。

Windows / Linux Beta 见 [windows/README.md](windows/README.md) · [linux/README.md](linux/README.md)。浏览器侧检测页在 `docs/`，线上地址 [huanfine.github.io/claude-latch](https://huanfine.github.io/claude-latch/)，本地预览见 [docs/WEB-README.md](docs/WEB-README.md)。

### 多代理客户端

| 客户端 | 规则置顶 | 说明 |
|---|---|---|
| Clash Verge | 自动写入并验证，失败回滚 | 默认首选；`fix` 会重启一次客户端让规则生效 |
| FlClash | 自动写入并验证 | 同上，配置路径不同 |
| Shadowrocket | 需自己加 DOMAIN-SUFFIX 规则 | 以 VPN 配置形式存在，`scutil --nc list` 可见 |
| sing-box / ClashX / Surge | 保持各自规则 | 工具只做检查，不改它们的配置 |

换客户端：界面下拉框切换，或 `set-client <mode>`（`clash-verge|flclash|shadowrocket|sing-box|clashx|surge|auto`），切换后自动重审。

## 使用

### 首次使用

1. 打开 App，等 16 项检查跑完；
2. 红项点「一键修复」——它只修脚本能修的（时区、Locale、IPv6、DNS 架构、置顶规则、WebRTC 策略）；
3. 出口 IP、ASN 属性、IP 纯净度、生态可达性取决于线路和订阅，按钮不会让它们变绿，得换节点；
4. B/C/D 三个槽位首次各登录一次，之后 A–H 随切随用。

### 日常操作

- **切账号**：界面点槽位卡，或 `switch A|B|C|D`。桌面版和终端里的 `claude` 各算一套状态，切槽位时两份一起换。
- **换地区**：换国家节点后跑 `set-region`，重新锁定国家 / 时区 / 地区格式三件套。
- **固定出口**：先 `node-scan` 扫一次，再点槽位卡右上角的链接图标从候选里选一条，或用 `slot-node` 命令；解除绑定即回到「每次按扫描结果决定」。
- **看历史**：`~/.claude-switcher/` 下 `last-report.json`（最近一次结构化报告）、`iphistory-*.log`（出口历史）、`incidents.log`（运行期拦截）、`update.log`（自动更新）。

### 典型场景

**第一次在新机器上装好**

1. 确认代理已连上目标国家节点，`curl -s https://www.cloudflare.com/cdn-cgi/trace | grep loc=` 不是 `CN`；
2. 拖 DMG 装 App → 输入一次管理员密码 → 等 16 项检查跑完；
3. 红项点「一键修复」，剩下的红项看是不是线路问题（出口 IP / ASN / 纯净度 / 生态可达性只能换节点）；
4. 「应用程序」里再打开一次确认菜单栏有图标；
5. 进槽位面板登录 A / B，需要终端隔离的槽位再登录一次 `claude`。

**换到另一个国家**

1. 客户端里换到目标国家的节点；
2. `~/.local/bin/claude-switch.sh set-region` —— 重新锁定国家 / 时区 / 地区格式三件套，同时把 root 巡检的时区目标一起改掉；
3. 跑一次 `check` 确认出口国家、时区、Locale 三项都跟着变了；
4. 出口确实换成了新的固定 IP，且以后不再改回来，才需要 `ip-baseline accept`。

**把账号搬到另一台机器**

```bash
# 旧机器：导出（密码从 stdin 读，不进 shell 历史）
~/.local/bin/claude-switch.sh snapshot-export B ~/Desktop/B.dmg
# 新机器：导入（目标槽位必须为空，否则拒绝）
~/.local/bin/claude-switch.sh snapshot-import ~/Desktop/B.dmg B
```

搬过去的是整目录登录态，包括设备指纹与凭据；**新机器仍要各自跑一次 16 项检查**，环境不会跟着快照走。

**只升级核心、不动界面**

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/huanfine/claude-latch/main/scripts/upgrade-core.sh)
~/.local/bin/claude-switch.sh fix
shasum -a 256 ~/.local/bin/claude-switch.sh   # 与仓库 SHA256SUMS 核对
```

**怀疑线路有问题**

1. `node-scan` 只读扫描，看排名与每条的排除原因（它不切节点、不动守护）；
2. 想换：界面点「应用最优节点」，或 `node-apply <节点名>` —— 门禁不允许时不会出现该入口；
3. 只想固定到某条线：`slot-node set B <节点名>`，之后切到 B 就先换线路再切账号。

### 命令速查

路径前缀均为 `~/.local/bin/claude-switch.sh`。完整参数与结论含义运行 `help`（按「日常 / 出问题时 / 区域与客户端 / 槽位与出口 / 维护」分组）。

**检查与报告**

| 命令 | 说明 |
|---|---|
| `check` | 静默总检，只输出一行结论 |
| `checkdetail` | 16 项逐项明细 |
| `checkdetail --json` | 版本化报告 `claude-switcher-report/2`，同时写 `last-report.json` |
| `report [报告]` | 把已有文本报告转成同一格式，不重新探测 |
| `verdict [报告]` | 只读复核，输出 `established` / `violated` / `incomplete` |
| `evidence <file>` | 把检查结果落成 JSON（0600，只新建不覆盖） |
| `drill [--auto\|--manual]` | fail-closed 演练：证明代理断开时不会直连 |
| `lease` / `lease-check` | 签发 / 校验 120 秒启动租约 |

**修复与切换**

| 命令 | 说明 |
|---|---|
| `fix` | 一键修复，写规则后会重启一次代理客户端 |
| `switch A\|B\|C\|D` | 切换账号槽位（终端开着 `claude` 时拒绝） |
| `status` | 当前槽位与环境状态 |
| `set-region` | 换国家节点后重锁地区三件套 |
| `set-client <mode>` / `get-client` | 更换 / 查看代理客户端 |
| `set-webrtc-policy <proxy\|reject>` | WebRTC UDP 策略 |

**节点与出口**

| 命令 | 说明 |
|---|---|
| `node-scan` | 只读扫描候选节点并按纯净度排名 |
| `node-health` | 只读巡检每一跳的候选池，点名连续超时的死节点；`watch` 每 15 分钟自动跑一次 |
| `node-apply [节点名]` | 门禁允许时切到最优节点并固定，不达标自动回滚 |
| `slot-node list / get / set / clear` | 槽位与出口的绑定管理 |
| `ip-baseline show / accept` | 查看 / 重设本实例的固定出口 |

**维护**

| 命令 | 说明 |
|---|---|
| `watch [间隔] [整轮周期]` | 运行期巡检（默认 10s / 60s） |
| `fingerprint` | 设备指纹体检（字体地区特征 / GPU / 虚拟机） |
| `cli-info` | Claude Code CLI 只读体检（版本 / 安装方式 / 多份冲突） |
| `diagnose-proxy --proxy URL` | 独立代理传输诊断 |
| `open-safe <url>` | 一次性隔离浏览器打开链接，窗口关闭即销毁临时 profile |
| `purity-sites [--json\|--defaults]` | 列出 IP 纯净度对照站点（内置默认 + 自定义） |
| `open-purity-site <站点名\|网址>` | 用隔离浏览器打开对照站点，`{ip}` 替换为当前出口 IP |
| `snapshot-export <槽位> <file>` / `snapshot-import <file> <槽位>` | 账号快照导出 / 导入 |
| `export-diagnostics <file>` | 脱敏诊断包 |
| `get-check-config` / `set-check-config <json>` | 读取 / 修改检查项开关 |
| `announcements check` / `announcements read` | 通告检查与已读 |
| `update-check` | 只读检查双通道更新 |
| `update [--check\|--auto]` / `update-app [--check]` | 更新核心 / 更新 App |

### 配置文件

| 文件 | 作用 | 键 |
|---|---|---|
| `~/.claude-switcher/env.json` | 环境层。安装器用 `env-set` 写入，运行期只读 | `proxy_mode` / `proxy_group` / `country` / `timezone` / `locale` / `clash_dir` / `fake_ip_range` |
| `~/.claude-switcher/checks.json` | 检查项开关与对照站点 | `disabled`（关闭的项）/ `strict`（升为硬门槛的项）/ `allowOptionalFailures` / `logging` / `app_auto_update` / `purity_sites`（纯净度对照站点） |
| `/Library/Application Support/claude-switcher/tz-target` | root 巡检的时区目标 | 由 `fix` / `set-region` 原子发布（root:wheel 644） |

两条纪律：**环境值不要写进代码**（改 `env.json` 用 `env-set`，不要 `sed` 改脚本）；**`env.json` 损坏时核心会直接 fail**，因为环境值错会把规则写进错误的代理组——这时用 `env-set` 重建。

### 报告、租约与证据

`checkdetail --json` 在完成同一轮检查后输出 `claude-switcher-report/2` 并写 `~/.claude-switcher/last-report.json`；`report [报告]` 只把已有文本报告转成同一格式，不重新探测。报告含 16 个稳定 ID、关键性、逐项证据与建议、配置指纹、核心脚本哈希，有效期 30 分钟。

- **启动授权走租约**：`lease` 默认 120 秒，绑定报告 ID / 配置指纹 / 核心脚本；`switch` 在拉起 Claude 前校验、拉起后立即撤销。环境、检查开关、节点、槽位或账号变化都会撤销租约。
- **`probes` 是可选扩展**，不参与 `config_fingerprint`，旧报告没有该字段时仍按原语义解析。`probes.proxy` 记代理链路连通性（`status` / `http_code` / `latency_ms`）；`probes.direct` 在 TUN 开启时固定为 `unknown`（`reason=not_measured_while_tun_up`），不把「没测」写成 0；`probes.drill` 记最近一次演练的 `tcp` / `dns` / `webrtc` 计数，不可用时为 `null`。
- **`fail_closed` 字段恒在**，回答「代理挂了会不会直连这件事被证明过没有」：`unverified`（没跑过演练）/ `violated`（演练证明会直连）/ `established`（演练通过且证据在 7 天内）/ `stale`（证据过期或时间读不出来）。它是软信号——不拦启动、不进 blockers，但会追加到 `check` 的 OK 行并常驻主界面。旧报告缺这个字段时按 `unverified` 处理，不当成通过。

### 快照

槽位快照导出优先使用加密 DMG（AES-256），密码经 stdin 读入，不落命令行历史；系统磁盘映像服务不可用时自动改写为同样受密码保护的兼容归档，`snapshot-import` 两种格式都能识别。**目标槽位非空会拒绝导入**，避免覆盖现有登录态。

## 平台能力矩阵

三个平台共用同一套报告格式与检查 ID，但**防护深度不一样**：

| 能力 | macOS | Windows（Beta） | Linux（实验） |
|---|---|---|---|
| 逐项检查 | 16 项 | 14 项（未实现 IP 纯净度与 DNS 泄露） | 14 项（同左） |
| 报告 v2 / 离线转换 | ✓ | ✓ | ✓ |
| 一键修复 / A–H 切换 | ✓ | ✓ | ✓ |
| 保镖（代理进程没了就停 Claude） | ✓ root LaunchDaemon | ✓ 计划任务 | ✓ |
| 启动租约（120 秒一次性授权） | ✓ | ✗ | ✗ |
| 运行期出口巡检（出口漂移即停） | ✓ | ✗ | ✗ |
| 故障演练 `drill`（证明断开不直连） | ✓ | ✗ | ✗ |
| 离线复核 `verdict` / `evidence` | ✓ | ✗ | ✗ |
| 节点扫描 / 应用 / 槽位绑定 | ✓ | ✗ | ✗ |
| WebRTC 策略切换 | ✓ | ✗ | ✗ |
| 检查项开关（降级防护） | ✓ | ✓ | ✗ |
| 加密快照导出 / 导入 | ✓ | ✓（格式与 macOS 不互通） | ✗ |
| 自动更新（SHA256 校验） | ✓ | ✓ | ✗ |
| 图形界面 | SwiftUI 菜单栏 App | WPF | 终端菜单 |

缺的那几项不是「以后补」，是当前的真实边界：**没有 `drill` 就无从证明 fail-closed，没有 `watch` 就只覆盖「代理进程没了」，不覆盖「出口悄悄换了」**。Windows / Linux 上「检查全绿」的含义比 macOS 弱，别按同一套预期使用。

## 遇到问题

完整处理办法见 **[排障手册](docs/troubleshooting.md)**，下面按症状直接跳：

| 症状 | 去哪看 |
|---|---|
| 装完点节点扫描报「退出码 2」 | [§1 装完却是旧核心](docs/troubleshooting.md#1-装完却是旧核心) |
| 升级核心后「规则置顶」一直红 | [§2 升级核心后规则置顶一直红](docs/troubleshooting.md#2-升级核心后规则置顶一直红) |
| 菜单栏没有图标 / 图标是空白 | [§3 菜单栏看不到图标](docs/troubleshooting.md#3-菜单栏看不到图标) |
| WebRTC 和「规则置顶」一起红 | [§4 节点不支持 UDP](docs/troubleshooting.md#4-节点不支持-udp) |
| 分数变了 / 欺诈分突然不是 0 | [§5 出口 IP 评分看起来不对](docs/troubleshooting.md#5-出口-ip-评分看起来不对) |
| 一键修复报 ✗，单独检查却是绿的 | [§6 一键修复报错但单独检查是绿的](docs/troubleshooting.md#6-一键修复报错但单独检查是绿的) |
| 点了「一键修复」看着什么都没修 | [§7 点了一键修复却看着什么都没修](docs/troubleshooting.md#7-点了一键修复却看着什么都没修) |
| 「规则已是最新」与「没置顶」同时出现 | [§8 规则已是最新但规则没置顶](docs/troubleshooting.md#8-规则已是最新但规则没置顶) |
| 检查更新失败 / 更新后还是旧界面 | [§9 检查更新或更新失败](docs/troubleshooting.md#9-检查更新或更新失败) |
| 没有「对照」按钮 / 对照页打不开 | [§10 网站对照打不开或没有入口](docs/troubleshooting.md#10-网站对照打不开或没有入口) |

## 文档地图

| 文档 | 内容 |
|---|---|
| [docs/README.md](docs/README.md) | 全部文档入口，按任务 / 角色找文档 |
| [docs/ip-purity.md](docs/ip-purity.md) | IP 纯净度算法、判定、降级与网站对照完整说明 |
| [docs/troubleshooting.md](docs/troubleshooting.md) | 按症状排查问题 |
| [docs/releasing.md](docs/releasing.md) | 发版流程与文档同步清单 |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更记录 |
| [SECURITY.md](SECURITY.md) | 安全边界与威胁模型 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 分层结构、契约演进与已知缺口 |
| [AGENTS.md](AGENTS.md) | 维护者与 AI Agent 交接纪律 |
| [docs/WEB-README.md](docs/WEB-README.md) | Web 版浏览器检测页说明 |
| [windows/README.md](windows/README.md) · [linux/README.md](linux/README.md) · [mobile/README.md](mobile/README.md) | 各平台说明 |

## 来源与许可

本项目最初基于 [YOURSJEYO/claude-switcher](https://github.com/YOURSJEYO/claude-switcher) 的 MIT 版本，后续界面重做、检查项扩展、节点扫描、移动端与文档维护均由 huanfine 独立开发，当前版本已与上游主线分离，采用 **Claude Latch Commercial License**（详见 [LICENSE](LICENSE)）。

- **免费试用**：个人与企业均可免费安装、试用未修改的软件，用于非商业评估与选购；
- **商业授权**：任何商业用途（销售、分发、SaaS、集成、企业内部生产使用等）须事先获得 huanfine 书面授权；
- **禁止修改与再分发**：公开源码仅供查看与评估，不得修改代码、创建衍生作品或对外分发未授权副本。

原上游 MIT 许可与版权声明保留在 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。商业授权请联系 [huanfine](https://github.com/huanfine)。

© 2026 huanfine. All rights reserved.