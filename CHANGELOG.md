# 变更记录

本文件按时间倒序记录核心脚本（`core/claude-switch.sh`）与界面（`app/main.swift`）的行为变化。
每条都注明**触发条件 / 影响组件 / 根因**，方便日后判断「这条改动到底动了什么」。
更细的工程依据（代码位置、实测命令、负例对照）在 [AGENTS.md](AGENTS.md)。

## v1.8.37-dev（2026-12-22）

**产品统一更名为 Claude Latch（全称 Claude Latch 账号环境守卫）**。起因：同一产品在桌面 App、窗口标题、CLI、文档、Web 页与 Windows/Linux 版本中混用 `Claude 环境检查器`、`ClaudeSwitcher`、`Claude 环境检测`、`Claude 切换器` 等名称，用户拍板统一为 Claude Latch。

### 变更

- **桌面 App**：打包产物改为 `Claude Latch.app`，`CFBundleName` / `CFBundleDisplayName` 为 `Claude Latch`，窗口标题与菜单栏展示全称「Claude Latch 账号环境守卫」；工具栏采用主标题 + 副标题两行排布。
- **文档与 Web**：README / README.en 改为单一标题（中文 `Claude Latch 账号环境守卫`、英文 `Claude Latch — Account Environment Guard`）；docs 文档地图 / 排障手册 / Web 版检测页 / 历史 Release 标题同步改为 Claude Latch；CLI 与平台脚本中的安装、卸载、诊断提示同步更新。
- **商业许可**：项目已与上游主线分离，`LICENSE` 改为 **Claude Latch Commercial License**：允许免费安装试用未修改的软件，任何商业用途须获得 huanfine 书面授权，禁止修改代码、创建衍生作品与未经授权再分发；上游 MIT 部分的版权与许可声明保留在新增的 `THIRD_PARTY_NOTICES.md` 并随各平台包分发。README / README.en 许可徽章、来源与许可段、AGENTS 与 Web 页脚同步更新。
- **GitHub 仓库**：仓库更名为 `huanfine/claude-latch`，Pages 地址改为 `https://huanfine.github.io/claude-latch/`，代码/脚本/文档中的仓库链接与自更新地址同步切换；旧仓库地址由 GitHub 自动重定向。
- **Windows / Linux**：桌面快捷方式改为 `Claude Latch.lnk`，界面与安装器标题同步；Windows 安装器会清理旧快捷方式。
- **升级兼容**：`claude-switch.sh`、`~/.claude-switcher/`、bundle id `local.claude-switcher`、可执行文件名 `ClaudeSwitcher`、launchd 标签与发布资产名保持原样；`app_find_bundle` 优先新名并兼容旧 `Claude 环境检查器.app` / `ClaudeSwitcher.app`；旧版经 `update-app` 成功后自动迁移为 `Claude Latch.app` 并清理旧 bundle，自检失败则回滚到原路径。
- **快照导出稳定性**：`hdiutil create` 返回成功但 `verify` 失败时，清理坏镜像并改用加密认证归档导出，修复 CI 等环境首次导出偶发失败；新增回归测试。
- **核心自更新兼容仓库改名**：`self_update` 原来写死解压后的顶层目录 `$tmpd/claude-switcher-main`；仓库改名为 `huanfine/claude-latch` 后 codeload zip 顶层变成 `claude-latch-main/`，1.8.35 已安装核心（以及改名后的 main）点「立即更新」都会报 `FAIL:远程包结构异常,已中止`。现改为按内容定位含 `core/claude-switch.sh` 的顶层目录（兼容改名前后的 zip），`tests/test_self_update.py` 新增 `claude-latch-main/` 顶层目录回归用例。
- **门禁**：发布门禁新增 App 展示名校验；新增品牌一致性与旧 bundle 迁移/回滚回归测试。

## v1.8.36-dev（2026-12-21）

**文档体系系统优化，并把「发版必须同步说明文档」变成自动门禁**。起因：用户反馈每次更新版本都要更新说明文档，且现有 README 把快速上手、算法细节与发布流程混在一起，部分描述已落后于当前实现（如 IP 纯净度失败处理、平台能力矩阵）。本版本不改核心判定与界面行为。

### 新增

- **文档中心与专题文档**
  影响组件：`docs/README.md`（按任务 / 角色导航的文档地图）、`docs/ip-purity.md`（IP 纯净度分数 / 判定 / 降级 / 网站对照完整说明）、`docs/releasing.md`（版本号、文档同步清单、验证打包、tag 发布与发布后核对）、`docs/troubleshooting.md`（新增 §10 网站对照打不开或没有入口）。
  行为：README 只保留「是什么、快速开始、检查与判定、安装升级、使用、平台边界、文档导航」，长算法与维护细节拆到 `docs/` 并由文档地图统一挂入口；AGENTS 增加发版时按 `docs/releasing.md` 同步文档的纪律。

- **README 中英文重排与纠错**
  影响组件：`README.md`、`README.en.md`。
  行为：首屏增加「快速开始」三步；修正 IP 纯净度失败说明（代理/VPN/Tor 与机房转租段会拦启动，而非一律不拦）、平台能力矩阵口径；保留升级命令唯一来源与全部安装/升级测试契约；中英文结构与章节对齐。

- **Release 说明自动取 CHANGELOG**
  影响组件：`scripts/release-notes.py`、`.github/workflows/release.yml`。
  触发条件：推送 `v*` tag 触发发布。
  行为：`release-notes.py <版本>` 从 `CHANGELOG.md` 提取 `## v<版本>` 段落，附加安装/升级指引、校验文件与文档链接；缺失或空段落直接失败。Release 工作流改为 `gh release create/edit --notes-file`，不再只发布 GitHub 自动生成的 compare 链接。
  负例：缺版本段落、空段落、非法版本号均返回非零；`tests/test_release_notes.py` 覆盖提取、渲染、工作流接线。

- **发布门禁检查文档与版本说明同步**
  影响组件：`scripts/release-check.sh`。
  行为：新增「[8] 文档与发布说明」：必须能从 `CHANGELOG.md` 生成当前版本发布说明，核心文档文件齐全，README 中英文包含文档入口链接；失败时阻止打 tag 发布。
  负例：`tests/test_release_notes.py` 覆盖门禁接线与关键文档链接可达。

## v1.8.35-dev（2026-12-21）

**IP 纯净度增加「网站对照」：自动判定为主，外部网站只做人工复核**。起因：纯净度依赖的免费源会限流（实测当前出口 ipinfo `/json` 与 `widget` 同时 429，类型证据靠 24h 缓存撑着），自造分数与 ping0.cc / scamalytics / ip.net.coffee 的口径也对不上；用户希望在纯净度里自己插入网站对照。

### 新增

- **核心：`checks.json` 新增 `purity_sites`**
  影响组件：`core/claude-switch.sh`（`validate_purity_sites`：最多 12 个、只收 http/https、只认 `{ip}` 占位符、拒绝带凭据/重复/空白；`config-set` 对旧 App 省略该键的 payload 保留原值而不是重置；`DEFAULTS` 预置 ip.net.coffee / ping0.cc / scamalytics / ipinfo 四个站点；新增 `purity-sites` 与 `open-purity-site <站点名|网址>`，后者把 `{ip}` 换成当前出口 IP 后走既有 `open-safe` 隔离浏览器）。
  触发条件：用户在纯净度详情里想用外部网站复核当前出口 IP。
  行为：站点列表默认开箱即用，可增删/恢复默认；对外部站点只负责「带 IP 打开页面」，不抓取、不解析、不入判定。`config_fingerprint` 不包含该键。
  负例：`tests/test_purity_sites.py`（默认列表/自定义往返/旧 payload 保留/15 类非法输入拒绝/按名与按网址打开、`{ip}` 替换、缺 IP 拒绝）、`tests/test_optional_logging.py` 同步期望。

- **App：纯净度「对照」面板 + 应用内临时会话浏览器**
  影响组件：`app/main.swift`（`PuritySite` / `PurityLink` 规范化与 `{ip}` 替换；VM `loadPuritySites` / `savePuritySites` / `restoreDefaultPuritySites` / `openSafeURL`；`IP 纯净度` 行新增「对照」入口 → `PuritySheet`：本机判定全文、当前出口 IP、站点列表与移除/恢复默认、自定义网址表单；点击站点在 `WKWebView`（`nonPersistent` 数据存储）内打开，可后退/前进/刷新，亦可改用隔离浏览器；旧核心无 `purity_sites` 时提示升级而不伪造列表）。
  触发条件：用户点纯净度行的「对照」。
  行为：临时会话不继承系统浏览器 Cookies，关闭窗口即销毁；自定义网址保存到 `checks.json` 的 `purity_sites`，保存时保留其它设置键。
  负例：`tests/MenuBarModelTests.swift` 新增 4 个场景（`purity_link_normalization`、`purity_sites_round_trip`、`purity_sites_old_core_message`、`purity_open_safe_invocation`）。

- **构建：界面链接 WebKit，Info.plist 允许 WebView 加载 http**
  影响组件：`scripts/package-macos.sh`、`installer/安装.command`、`.github/workflows/checks.yml`、`tests/test_menu_bar_model.py`、`AGENTS.md`（编译命令追加 `-framework WebKit`；App 模板 Info.plist 增加 `NSAppTransportSecurity.NSAllowsArbitraryLoadsInWebContent=true`，自定义 http 站点也可在临时 WebView 中打开）。

## v1.8.34-dev（2026-12-16）

**更新装完自动重启，不再让用户在旧界面里点第二次**。第三方机器实测：旧版本 App（≤1.8.26）里点「立即更新」成功后，按面板提示点「重新启动 App」毫无反应；只能手动从菜单退出再打开。根因：旧 App 内存里跑的是旧 `relaunchApp()`（没有 `relaunching` 放行 / 兜底 `exit(0)` / 日志），`NSApp.terminate` 被退出守卫取消后 helper 空等超时静默退出；更新核心只改磁盘文件，改不到正在运行的界面代码。修复只落在「换装成功后怎么重启」这一条链路，不改变换装校验、熔断与失败回滚。

### 修复

- **旧 App：换装成功后由新核心接手重启**
  影响组件：`core/claude-switch.sh`（新增 `app_parent_gui_pid` 沿 `ps -p <pid> -o comm=` 最多向上 3 层识别父进程 basename 为 `ClaudeSwitcher` 的界面 App，终端 / LaunchAgent 调用返回非 0；新增 `app_schedule_relaunch` 派 detached helper：等 1s → `SIGTERM` 旧 App pid → 3s 不退升级 `SIGKILL` → 用 `open`（无 `-n`）重试 5 次打开新 bundle，每条结局写 `update.log` 的 `# 时间 自动重启:…` 行；`app_self_update` 换装自检通过、清完备份后，仅当调用方是旧 App（Info.plist 无 `ClaudeSwitcherAutoRelaunch` 标记）才调度）。更新顺序仍是 `update` → `update-app`，`update-app` 跑的是刚更新完的新核心，所以从任意旧版直接升级都带这段接管逻辑。
  触发条件：旧版 App 点「立即更新」成功，旧进程不会自己退出。
  行为：成功输出改为 `OK:App 已更新到 <ver>;正在自动重启 App 到新版`（仍保留 `OK:App 已更新` 前缀，旧 App 的完成判定照旧）；约 1 秒后旧进程被结束、新 App 启动并走正常启动检查。终端手动 `update-app` / LaunchAgent `--auto` 不重启任何 App（没有父 App 或父进程不是 `ClaudeSwitcher`）。
  负例：`tests/test_app_update.py`（`test_full_swap_from_old_gui_schedules_relaunch` 断言调度父 pid / 新 bundle / `update.log`；`test_terminal_update_app_does_not_autorestart` 断言终端调用不调度；`test_parent_gui_detection_scans_ancestors` 覆盖直连、隔一层包装、非 App 三种；`test_schedule_relaunch_kills_old_pid_and_opens_new_bundle` 真起孤儿进程验证 helper 杀旧 pid、调用 open、写日志）。

- **新版 App：更新成功后自己发起重启，不再停在「重新启动 App」按钮**
  影响组件：`app/main.swift`（`performUpdate()` 成功后 `requestRelaunchAfterUpdate()` 自动调 `relaunchApp()`，文案改为「更新完成，正在重新启动 App…」/「核心已更新，正在重新启动 App…」；`UpdateSheet` 标题在 `relaunching` 时显示「正在重新启动 App…」，`updateNeedsRestart` 时显示「更新已安装，正在重新启动 App…」；保留 `updateNeedsRestart` 主按钮作为 `canQuit` 不允许或自动重启失败时的兜底；`#if CLAUDE_SWITCHER_TESTS` 增加 `relaunchHook` 防单测真退出）。
  触发条件：新版 App 更新核心或 App 成功后仍要用户再点一次「重新启动 App」，且从旧版更新时旧界面根本点不动。
  行为：核心或 App 任一确实安装成功 → 自动重启；两路都「已是最新」仍不重启、`updateNeedsRestart=false` 并提示「无需重新启动」。
  负例：`tests/MenuBarModelTests.swift`（`manual_update_runs_core_then_app`、`manual_update_core_only_is_honest_about_app` 断言自动请求重启；`manual_update_with_nothing_changed_needs_no_restart` 断言不请求；`test_app_update.py::test_relaunch_*` 保持原有不 `open -n` / 重试 / 日志 / 超时兜底约束）。

- **新版 App 标记 + 双重调度防护**
  影响组件：`scripts/package-macos.sh`、`installer/安装.command`（Info.plist 写入 `<key>ClaudeSwitcherAutoRelaunch</key><true/>`）、`core/claude-switch.sh`（换装前读旧 bundle 标记：带标记则新版 App 自己会调用 `relaunchApp()`，核心不重复派 helper；不带标记才由核心接管）、`scripts/release-check.sh`（随包 App 的 Info.plist 必须带该标记为 true，缺了就 fail）。
  触发条件：新版 App 更新时若核心和 App 各自派一个重启 helper，会同时 `open` 争抢；漏标记则新版 App 被当旧版、核心又派一个。
  负例：`tests/test_app_update.py::test_full_swap_from_new_gui_does_not_double_relaunch`、`test_app_bundle_templates_carry_auto_relaunch_marker`。

## v1.8.33-dev（2026-12-16）

**熔断判据不再建在被本机负载饿死的用户态探针上**。12-16 03:24–03:44 与 04:21–04:31 两次误熔断：Claude Code 跑 AIBook 的 Xcode 测试把 load 推到 130–380、swap 用满，`watch` 的用户态 curl 三探全超时（`rc=28`），同一瞬间内核侧实测固定节点 269/627ms 可达、出口一直 `66.17.65.38`；04:27 又是 `claude.ai` 单条生态探测 `000`（同时 `api.anthropic.com` 回 `401` = 可达）把正在跑的会话熔断了。用户原话：「不是说好的稳定吗，怎么依稀又 ip 出口不行了」。

### 修复

- **保护层实测成为唯一熔断判据，curl 采样降级为证据**
  影响组件：`core/claude-switch.sh`（新增 `watch_guard_layer`：TUN 在线 + 系统代理指向 Clash 端口（`watch_sysproxy_ok`，端口由 `clash_mixed_port` 从 `clash-verge.yaml` 的 `mixed-port:` 读，不写死 7897）+ `now` 链叶子仍是固定节点且 `server` 等于基线（`watch_exit_leaf` / `watch_chain_fixed` / `node_server`）+ 固定节点经内核 `/proxies/<leaf>/delay` 两轮实测可达（`watch_exit_alive`，隔 `WATCH_GUARD_GAP` 秒，因为内核 API 实测 3 次里 1 次 5 秒 504）+ 置顶规则仍生效（`watch_rules_ok`，失败隔 `WATCH_RULES_RETRY_GAP` 秒重试一次）。本地确定性状态（TUN / 系统代理 / `now` 链）单次即判，依赖内核 API 的两项（节点延迟实测、规则校验）重试/两轮确认。`watch_cycle` 三探全空后改调保护层：完好 → 记「保护层完好(内核可达 Nms) —— 记证据,不计失败」并 `return 0`；失效 → `WATCH_MISS_REASON="${plain}，${WATCH_GUARD_REASON}"`、`return 2`。采到 IP 仍与基线比对，变了当场 `return 1`）。删除 `watch_probe_claude`、`WATCH_CLAUDE_PROBE`、`WATCH_CLAUDE_TIMEOUT`、`WATCH_CLAUDE_URLS`、`WATCH_EXIT_RETRY_MS`（旧的「问 Claude 自己的地址」同样是会被负载饿死的用户态 HTTPS）。新增参数 `WATCH_GUARD_GAP`、`WATCH_RULES_RETRY_GAP`；`watch()` 初始化 `WATCH_EXIT_SERVER` / `WATCH_GUARD_REASON` / `WATCH_GUARD_MS`。
  触发条件：用户态探针被本机过载饿死时，保护层（内核实测 + 本地状态）仍然完好，出口 IP 一直是 `66.17.65.38`。
  行为：保护层确认失效才熔断（`WATCH_MISS_LIMIT` 仍为 1，不攒轮数）；熔断文案 `出口连不上 · <采样原因>，<保护层原因>`，如 `出口连不上 · 超时，TUN 网卡不在线`。
  负例：`tests/test_watch_probe.py`（`WatchGuardLayerTests` 各失效分支 + 内核两轮确认 + 规则重试；`WatchCycleBehaviourTests::test_probe_failure_with_healthy_guard_layer_is_evidence_only` 断言 rc=0、reason 为空、stderr 含「保护层完好」「记证据」且不含「判定断」；`test_guard_failure_is_a_confirmed_outage` 断言 reason == `超时，TUN 网卡不在线`；`WatchFuseContractTests::test_claude_channel_probe_is_gone` 钉住旧函数/变量已删）、`tests/test_watch.py`（`test_probe_failure_with_a_healthy_guard_layer_keeps_going` 三 IP 序列 rc `[0,0,0]`）。

- **整轮检查只剩探测项失败时不再熔断**
  影响组件：`core/claude-switch.sh`（新增 `probe_failure` / `optional_failure` 分类写入 `CLAUDE_SWITCHER_PROBE_FAILS` 指向文件；`check` 开头清零 `probefails`，末尾写文件（无探测项失败时写空文件）；新增 `watch_check_probe_only` 逐条 `grep -Fxq` 比对 `FAIL:` 串；`watch()` 调 `check` 时传 `$BASE/.watch-probe-fails`（每次前 `rm -f`），纯探测项 → 只记日志不杀；非纯探测项 → `sleep 5` 复检，复检仍非纯探测项才 `stop_claude_now`；读不到分类文件按硬失败处理）。
  触发条件：整轮审计把 WebRTC / DNS / 生态可达性等可选探测项的失败和 TUN / 内核 / 规则等硬失败同等对待，用户态探针被负载饿死就触发整轮熔断。
  行为：只有硬失败（或分类文件缺失）才参与整轮熔断。
  负例：`tests/test_egress_probe.py`（`test_check_reports_probe_failures_to_the_watch_side_file` 断言文件只含 `Anthropic生态不可达(000/000)`、不含 TUN/内核；`test_check_writes_an_empty_side_file_for_hard_failures`）、`tests/test_watch_probe.py`（`WatchGateProbeOnlyTests`：纯探测项软、混合失败硬、缺文件硬、空失败不软）。

- **生态可达性：两条都 000 才算不可达，单条 000 重试一次**
  影响组件：`core/claude-switch.sh`（`ecology_probe_one` 遇 `000` 隔 `ECOLOGY_RETRY_GAP`(1s) 用 `ECOLOGY_RETRY_TIMEOUT`(5s) 重试一次；`ecology_probe_start` 两条探测各写 `.1/.2` 后按固定顺序拼成两行；`check` 与 `checkdetail` 第 15 项判据由「任一 000」改为 `r1 == 000 && r2 == 000`；生态探测失败同时经 `probe_failure` 分类）。
  触发条件：04:27 `claude.ai` 单次 `000`、`api.anthropic.com` 回 `401`（401 = 可达，未带 key 的正常响应）被「任一 000」判成不可达。
  负例：`tests/test_egress_probe.py`（`test_single_endpoint_timeout_with_api_reachable_is_not_unreachable`、`test_api_timeout_with_claude_ai_reachable_is_not_unreachable`、`test_strict_baseline_still_needs_both_endpoints_down`、`EcologyProbeRetryTests` 4 例）。

- **保护层读取 YAML 的边界容错**
  影响组件：`core/claude-switch.sh`（`clash_mixed_port` 去掉引号、行内注释、空白与 CRLF 后再校验纯数字，读不干净仍返回失败；`node_server` 解析带引号或行内注释的 `server`）。
  触发条件：配置写成 `mixed-port: "7897" # comment` 或 CRLF 时，旧解析读成非数字，`watch_sysproxy_ok` 会误报「系统代理没指向 Clash 端口」；`server: 203.0.113.10 # primary` 会被当成 `server` 全文与基线比较而误判链路漂移。
  负例：`tests/test_watch_probe.py`（`test_mixed_port_tolerates_yaml_noise`、`test_node_server_tolerates_quotes_comments_and_crlf`、`test_probe_match_is_exact_and_literal`，后者钉住探测项分类必须整行、按字面匹配）。

## v1.8.32-dev（2026-12-14）

用户在 v1.8.31 的截图上问了三个问题，都是**界面在说黑话、或者自己打自己**：
「怎么还是这样的」「备用出口是怎么回事」「（出口）探测这个是什么鬼」。

### 修复

- **熔断原因改成一句人话，curl 退出码只留在 `watch.log`**
  影响组件：`core/claude-switch.sh`（新增 `watch_curl_plain`：只翻「为什么连不上」，
  不带 `curl:35/35/35`；`WATCH_MISS_REASON` 三句全部重写；熔断文案
  `出口探测确认失败 N 轮:…` → `出口连不上 · …`），`app/main.swift`（`probeNotices`
  标题按 kind 给「出口连不上 / 出口 IP 变了」，不再叫「出口探测」）。
  触发条件：用户原话「触头探测这个是什么鬼」—— v1.8.30 刚把退出码带进原因，
  于是屏幕上写的是 `出口探测确认失败 1 轮:系统代理腿三次失败 · curl:35/35/35(TLS 握手失败),
  内核通道也不可达`。对排查有用的三个 35，对读它的人一个字都不成立；「腿」是内部叫法。
  行为：横幅/通知/异常清单读作
  `出口连不上 · TLS 握手失败，但 Clash 内核可达 664ms（本机代理设置异常）`；
  `watch.log` 仍写 `curl:35/35/35(TLS 握手失败)`。
  负例：`test_curl_plain_drops_the_exit_codes`（35/35/35 只输出一次「TLS 握手失败」、
  不含 `curl:`）、`test_fuse_reason_is_plain_language`（三句原因都不许带 `${note}`、
  `curl`、`腿`，但日志那一半必须带）、`test_fuse_message_reads_as_a_sentence`。

- **「已拦截」与环里的 16/16 不再同时出现**
  影响组件：`app/main.swift`（`healthRing` 拦截态整圈不填弧，环里画停止符 +「已停止」；
  无障碍标签改念「已拦截，Claude 已停止」，不再念通过数），`tests/test_hero_semantics.py`（+1）。
  触发条件：截图里环是一整圈红色的 16/16，徽章写「已拦截」。那 16 项是**熔断之前**
  的结果，环却把它当成现在的结论 —— 一个说「全过了」，一个说「停了」。
  行为：拦截态环里没有任何百分比。

- **熔断原因全屏只说一次**
  影响组件：`app/main.swift`（`heroVerdict` 拦截态结论行 = 原因本身，不再拼
  「已拦截并关闭 Claude ·」；`heroDetail` 改为下一步动作；`heroTitle` 按
  「Claude 关掉没有」分三种写法；`GuardBand` 标题改「守护已停止」；
  `probeNotices` 在已拦截时不再重复列一条），`tests/MenuBarModelTests.swift`（+1 场景）、
  `tests/test_hero_semantics.py`（+1）。
  触发条件：同一句话在标题、结论行、元信息行、守护带、清单里出现四遍。
  行为：标题「Claude 已停止」/「Claude 没能关掉」/「拦截时它没在运行」，
  结论行 = 原因，元信息行 = 「处理好网络后点「重新检查」，通过就恢复守护」，
  守护带 = 「守护已停止 / 下一次重新检查通过后才会继续守护」。
  负例：`fuse_notice_absent_while_intercepted`（已拦截时清单里没有 `probe:fuse`）。

- **「备用出口」改成「备选出口超时」，并在同一行说清「当前没走它」**
  影响组件：`app/main.swift`（`parseNodeHealthNotices` 按 (当前)/(备选)/其它给
  「当前出口超时 / 备选出口超时 / 出口超时」，行文 `${节点} 超时 · 当前没走它 · 不影响启动`；
  `CheckNotice` 新增 `summary`，结论行用整句而不是把清单行拼进去；
  旧报告的 `结论=warn 当前出口可用…` 去掉机器标签 `warn`），
  `tests/MenuBarModelTests.swift`（改 2 场景）。
  触发条件：用户原话「备用出口是怎么回事」。标题说「坏」，结论说「不影响启动」，
  中间没有任何一句解释为什么 —— 因为它是**没在走的**那一跳。
  行为：结论行 `备选出口超时，不影响启动`；清单行点名
  `🏠 固定IP·美国-阿什本 超时 · 当前没走它 · 不影响启动`。

- **出口只有一个：界面不再读「备选」，配置里也删掉了第二条**
  影响组件：`app/main.swift`（`parseNodeHealthNotices` 跳过 `(备选)` 行；只有备选坏掉时
  一行都不摆、结论仍是「全部通过」；标题统一为「出口超时」），
  `tests/MenuBarModelTests.swift`（+1 场景、改 2 场景），
  Clash Verge `profiles/ZRmmvEW2wBLW.yaml` 与生成的 `clash-verge.yaml`
  （删除 `🏠 固定IP·美国-阿什本` 节点及其在 `🧠 AI·干净IP` / `🏠 固定IP·容灾` /
  `🚀 节点选择` / `☑️ 手动切换` / `🇺🇲 美国节点` 里的引用，共 12 行；内核已重载）。
  触发条件：用户原话「**我们他妈的只能有一个出口，你在哪里备选你妈呢**」。
  事实是容灾组里确实挂着第二条：同一个 `66.17.65.38:443`、只是换了上游（`dialer-proxy`），
  而它已经连续超时。一个死掉的备用线路不只是噪音 —— Fallback 组在 `max-failed-times: 3`
  之后会切过去，那就是一次「什么都没做却断了」。
  行为：`🏠 固定IP·容灾` 与 `🧠 AI·干净IP` 都只剩 `🏠 固定IP·经良心云`；出口 IP 复核仍是
  `66.17.65.38`；界面上不会再有「备选出口」这四个字。
  负例：`spare_exit_is_not_a_finding`（备选超时 → notices 为空、结论仍是「全部通过」）。

- **历史的断连用过去时：「出口断过」**
  影响组件：`app/main.swift`（`probeNotices` 标题 `出口连不上` → `出口断过`、
  `出口 IP 变了` → `出口 IP 变过`；summary 改「出口断过一次，现在已恢复」）。
  触发条件：用户 11:27 原话「现在界面为什么还有**出口连接不上**的」。那条记录是 11:05
  的、早恢复了，但标题是现在时，读起来就是「正在断」。
  行为：能出现在清单里就说明现在没有在拦截（已拦截时这条根本不列），所以一律过去时。

- **旧日志里的熔断原因也翻译成人话**
  影响组件：`app/main.swift`（新增 `VM.plainStopReason`，`probeNotices` 用它渲染 detail），
  `tests/MenuBarModelTests.swift`（+1 场景）。
  触发条件：换装新核心后，`incidents.log` 里 40 分钟内的老记录仍写着
  `出口探测确认失败 1 轮:系统代理腿三次失败 · curl:35/35/35(TLS 握手失败),内核通道也不可达`
  —— 截图里那个人人看不懂的行，升级并不会自动消失。
  行为：显示为 `出口三次没连上 · TLS 握手失败,Clash 内核也连不上`；新格式原因
  （`出口连不上 · TLS 握手失败，…`）不匹配任何规则，翻译是空操作。
  负例：`legacy_stop_reason_is_translated`（老文案去掉 `curl:`/「腿」/轮次前缀但保留原因；
  新文案 `==` 原文）。

- **判「断」之前先问 Claude 自己的两条通道，不再拿测速目标当唯一判据**
  影响组件：`core/claude-switch.sh`（新增判据 `WATCH_CLAUDE_PROBE` / `WATCH_CLAUDE_TIMEOUT` /
  `WATCH_CLAUDE_URLS`、函数 `watch_probe_claude`；`watch_cycle` 在第三探全空之后、
  内核腿之前插入这一问，通了就 `return 0` 并记日志），`tests/test_watch_probe.py`（+5）。
  触发条件：12-14 的 12 分钟对照 —— 两次失败都是**单目标**抖动：一次
  `cloudflare.cdn-cgi/trace` 的 TLS 握手成段失败（`rc=35`，同时刻 apple 与明文 HTTP 都通），
  一次 `api.anthropic.com` 6s 超时（`rc=28`，同时刻 trace 与 bridge 都通）。
  行为：三次 trace 全空 → 问 `bridge.claudeusercontent.com` / `api.anthropic.com`
  （只握手，4xx 也算通，任一条通即出口通）→ 通了不计失败、不熔断；
  两条都不通才继续问内核腿并熔断。**这不是内核豁免**：同一系统代理腿、同样 HTTPS，
  只是目标换成 Claude 真在连的地址；`WATCH_MISS_LIMIT` 仍是 1。
  负例：`test_claude_channels_are_asked_before_calling_it_an_outage`（三空 + Claude 通 →
  rc=0、kernels=0）、`test_claude_channels_down_too_is_still_an_outage`（三空 + 两条都断 →
  rc=2）、`test_a_blip_round_never_asks_the_claude_channels`（抖动轮 claude=0）、
  `test_claude_crosscheck_is_the_same_leg_not_the_kernel`、
  `test_claude_crosscheck_runs_between_the_probes_and_the_kernel`。

- **「巡检失联」误报（阈值比一轮巡检还短）**
  影响组件：`app/main.swift`（`beatTimeout` 26 → 90）、
  `core/claude-switch.sh`（`watch()` 在**循环开头**和整轮 `check` **之前**也吐
  `BEAT:`），`tests/test_watch_probe.py`（+1）、`tests/test_hero_semantics.py`（+1）。
  触发条件：加了第三探之后一轮最坏是 三探 26s + 内核两腿 9s = 35s，而心跳只在
  「跑完一轮」之后吐 —— 巡检正常工作也必然超过 26s，界面于是报「巡检失联」。
  行为：心跳改为每个长步骤的开始/结束各一次（最坏间隔 = 单个步骤），阈值 90s
  （单步上界 35s 的 2.5 倍，且盖得住整轮 check 的 8~25s）。
  负例：`test_heartbeat_survives_a_slow_round`（三处心跳、第一拍在探测之前、
  检查前那一拍必须在 400 字符内）、`test_heartbeat_timeout_covers_a_slow_round`
  （阈值 < 60 直接红）。

- **热更新「点了重新启动没反应」：退出守卫放行 + 兜底退出 + 每条结局留日志**
  影响组件：`app/main.swift`（`relaunching` 状态；`canQuit` 在重启期间放行；
  `relaunchApp` 先查 `canQuit`、先 `stopWatch()`、helper 等旧 pid 上限 10s、
  open 5 次重试、结局写 `update.log`，`NSApp.terminate` 后 1.5s 强制 `exit(0)` 兜底），
  `tests/test_app_update.py`（+1）。
  触发条件：用户点「重新启动 App」后长时间没反应。根因：`NSApp.terminate` 会问
  `applicationShouldTerminate`，一旦退出守卫为假就被取消；而 helper 还在等旧 pid
  消失（旧写法 30 秒），等到上限后静默退出，界面停在「更新完成，重新启动 App 后生效」。
  行为：守卫拦着时当场说明原因不派 helper；放行后 terminate 一定过，若 AppKit 延后
  1.5s 自行退出；成功/超时/open 全败都写一行进 `update.log`。
  负例：`test_relaunch_termination_cannot_stall`（`relaunching ||`、兜底退出、日志行）。

- **热更新循环：App 启动拿包内旧核心回灌刚更新的核心**
  影响组件：`core/claude-switch.sh`（`write_core_updated_state` 写
  `~/.claude-switcher/core-updated`；`self_update` 成功与「已是最新」两路都记指纹）、
  `app/main.swift`（`coreNeedsSync` 在已装核心指纹对上时不再回灌）、
  `installer/安装.command`（`--core-only` 同步后清旧指纹）、`tests/MenuBarModelTests.swift`
  （+1 场景）、`tests/test_self_update.py`（+2）。
  触发条件：点更新 → 面板「可重启」→ 重启 → 又提示需要更新。根因：`update` 把核心
  换成 main 最新后，`update-app` 因 App 已是最新（或 release 落后 main）没换 bundle；
  下次启动 `coreNeedsSync` 发现「已装核心 ≠ 包内自带」就用 `--core-only` 把旧核心
  盖回去，`update-check` 又报 `CORE_UPDATE=available`，永远更新不完。
  行为：指纹对得上即视为更新通道装上的新版，不再回灌。
  负例：`updated_core_survives_bundled_resync`（有指纹→不调用安装器、核心保持新版；
  无指纹时原有 `existing_old_core_syncs_from_bundled_payload` 仍要求同步）。

- **更新完成状态如实：App 没换不说「更新完成」，什么都没更新不要求重启**
  影响组件：`app/main.swift`（`performUpdate` 区分 `OK:更新完成`/`OK:已是最新版本`
  与 `OK:App 已更新`/`OK:App 已是最新`；`updateNeedsRestart` 只在真装了东西时置真；
  面板标题改「更新已安装，重新启动 App 后生效」）、`tests/MenuBarModelTests.swift`（+2 场景）。
  触发条件：只有核心变了、界 App 已是最新，旧文案仍写「更新完成，重新启动 App 后生效」，
  用户以为界面也会变；而两路都回已是最新时仍亮「重新启动 App」，白重启一次还以为没生效。
  行为：仅核心变 →「核心已更新，重新启动 App 后生效（界面 App 已是最新）」；
  两路都未变 →「当前已是最新，无需重新启动」且不亮重启按钮。

- **update-check 分方向：本机领先远端（本地开发版）不再催更新**
  影响组件：`core/claude-switch.sh`（`github_main_updated_epoch` 读 main 的 Atom feed
  `<updated>`；`self_update_check_remote` 在内容不一致时：指纹=更新通道装的就报新版，
  否则比 mtime 与远端提交时间；`update_check` 新增 `CORE_NOTE=ahead`；两者不同时
  输出 `OK:已是最新版本(本机核心较远端新)`）、`app/main.swift`（`updateCoreNote`，
  面板显示「本机较远端新（本地开发版）」）、`installer/安装.command`（`cp -p` 保留
  包内核心打包时间，避免把旧核心误判成本机更新）、`tests/test_update_direction.py`（新，8 例）。
  触发条件：本机 core 改动未推送时，旧 `update-check` 只做内容 diff，把「本机较新」
  也报成「发现新版本」—— 每次启动弹更新面板，点更新反而把本地版盖回旧版。
  行为：本机 mtime 晚于远端 main 最新提交时间 → 算 current（带 note），`UPDATE_AVAILABLE=0`；
  取不到 Atom feed 时退回旧行为（宁可多问一次也不静默漏更）。
  负例：`test_local_ahead_core_is_not_an_update`、`test_remote_newer_core_is_offered`、
  `test_core_installed_from_update_channel_treats_any_remote_change_as_new`、
  `test_atom_unreachable_falls_back_to_offering_the_update`。

## v1.8.31-dev（2026-12-14）

### 修复

- **出口探测加第三探（隔 3 秒），挡掉 1–2 秒的 TLS 自愈微窗口**
  影响组件：`core/claude-switch.sh`（`watch_cycle` 增加第三次 `watch_probe_ip`；
  新增判据 `WATCH_CONFIRM_GAP2` 默认 3；`watch_curl_note` 改成三码 `curl:a/b/c(原因)`；
  判定文案「两次」→「三次」），`tests/test_watch_probe.py`（+2 例、改 4 例）、
  `tests/test_watch.py`（沙盒补一个变量）。
  触发条件：v1.8.30 的退出码把真因写清之后 —— `curl:35/35(TLS 握手失败)`，
  而内核腿（HTTP generate_204）291/706ms 通。两探只隔 1 秒，会同时落进同一个
  1–2 秒的 TLS 微窗口；紧接着我按 2 秒间隔连测 12 次全通。也就是说这种「自愈抖动」
  被当成了断，直接熔断还撤掉了守护。
  行为：一轮固定为 **系统代理(10s) → 隔 1s 复检(6s) → 隔 3s 第三探(6s) → 断**；
  第三探通了就是抖动（不碰内核、不熔断）。`WATCH_MISS_LIMIT` 仍默认 **1** ——
  一旦三次都空，第一轮确认就熔断。这不是把判据放宽到上游 90 秒节奏，只多 3 秒。
  负例：`test_third_probe_clears_a_self_healing_blip`（前两探空、第三探通 → rc=0、
  kernels=0）、`test_three_empty_probes_are_a_confirmed_outage`（三空 → rc=2、内核 2 刀）、
  `test_curl_note_names_the_failure` 改成三码（`7/28/28` 不许把「超时」说两遍）。

## v1.8.30-dev（2026-12-14）

### 新增

- **出口探测失败时保留 curl 的退出码（28=超时 / 7=连不上本地端口 / 35=TLS …）**
  影响组件：`core/claude-switch.sh`（`watch_probe_ip` 改为先接住 curl 输出再解析并
  `return $rc`；新增 `watch_curl_why` / `watch_curl_note`；`watch_cycle` 把两次探测的
  退出码带进 `WATCH_MISS_REASON` 与 `watch.log`），`tests/test_watch_probe.py`（+2）。
  触发条件：用户问「**刚刚我们的网络持续的出现断连的情况，你看看怎么回事**」，而我
  只能回答到「系统代理腿两次失败」—— 因为原来写的是 `curl … | sed … | head …`，
  管道状态是 `head` 的，curl 到底是超时、连不上、还是 TLS 失败全被丢掉。
  行为：熔断文案与 `watch.log` 变成
  `系统代理腿两次失败 · curl:28/28(超时),内核通道也不可达`；
  `incidents.log` 的原文也随之带上，于是首屏「发现的问题」里那一行直接写清原因。
  负例：`test_probe_leg_hands_back_curl_exit`（解析前不许直接用管道接 curl、
  必须 `return "$rc"`、熔断原因必须引用 `watch_curl_note`）、
  `test_curl_note_names_the_failure`（28→「超时」、7→「连不上本地代理端口」、
  两次都成功时不占字数）。

### 修复

- **16 项以外的问题现在会直接列在主视觉里，不再只剩一句「16/16 项通过」**
  影响组件：`app/main.swift`（新增 `CheckNotice`、`VM.loadNotices` / `parseNodeHealthNotices` /
  `probeNotices`、`HealthSummary.evaluate(_:found:)`、首屏 `noticeList`），
  `tests/MenuBarModelTests.swift`（4 个场景）、`tests/test_hero_semantics.py`（3 条静态断言）。
  触发条件：用户原话「**我们检测到什么有问题直接显示在列表里面，不是显示 16 通过，用户都不知道
  哪里出了问题**」。他当时是自己在界面点「重新检查」才发现的 —— 而屏上写着「全部通过」。
  根因（三条，全部是「信息在，但没上屏」）：
  1. **巡检结论不进 App**。`checkdetail --json` 只把 `名=状态:明细` 这些行转发给界面
     （`case "$line" in *=*)`，且名字带空格的不转），`INFO:节点巡检 …` 那行根本不转发；
     报告 JSON 里也没有它的位置（16 项契约）。于是「🏠 固定IP·美国-阿什本=超时(备选)」
     只存在于 `~/.claude-switcher/node-health.txt`，用户永远看不到。
  2. **熔断记录只有一行**。`incidents.log` 里 09:22 / 09:28 / 09:32 / 09:43 四条 `代理断开`，
     界面上只挂「最近拦截」一条小字，还是灰的。
  3. **结论只看那 16 行**。`HealthSummary.evaluate` 的输入只有 `rows`，全绿就返回
     「全部通过 · Claude 可以正常启动」——**16 项以外发生什么都影响不了这句话**。
  行为：
  - 新增 `CheckNotice`（title / detail / level / stamp），由两个**只读**来源合成：
    `node-health.txt`（逐条 `出口 …=超时(备选)`，点名是哪一跳）与 `incidents.log`
    （保鲜期内的 `代理断开`，合并成一条并带 `×N` 次数，一眼看出是「持续在断」而不是「刚好一次」）。
    **不新增任何网络探测** —— 这段存在的场合就是网络在抖。
  - 保鲜期 `noticeWindow = 45 分钟`（巡检 15 分钟一轮，连丢三轮即过期）。两小时前的
    「备用出口超时」不许摆成「现在」。
  - 首屏 `heroCard` 里、结论行正下方渲染清单（最多 3 条，每行：哪一条 / 坏成什么样 / 几点）。
    有发现时 `HealthSummary` 返回 `.notice`，结论改成
    「备用出口：🏠 固定IP·美国-阿什本 超时，不影响启动」，**不再出现「全部通过」**；
    环里仍是 `16/16`（那 16 项确实过了）—— 环只数 16 项，颜色跟着结论走。
  - 刷新时机：检查落定、看门狗心跳（按文件 mtime 去重，没变只有两次 stat）、以及收到
    `STOP:` 熔断时立刻重读。
  负例：`node_health_ok_has_no_notice`（全绿报告不许凭空造发现）、
  `stale_node_health_notice_ignored`（2 小时前的报告不显示）、
  `node_health_warn_is_listed`（结论不许含「全部通过」、必须点名节点）、
  `probe_fuse_is_listed`（两条熔断合成一条且带 `×2`）；
  `test_notices_are_named_before_the_all_clear_line` 断言发现项分支在
  「全部通过」之前返回，`test_notices_reach_the_hero_card_not_a_sheet` 断言它渲染在
  hero 卡里而不是 sheet 里。

## v1.8.29-dev（2026-12-14）

### 修复

- **推翻 v1.8.28-dev 的两条判据：「窗口对齐自愈窗口」和「内核可达即豁免」**
  影响组件：`core/claude-switch.sh`（`watch_probe_ip` / `watch_cycle` / `watch_exit_alive` /
  熔断文案）、`WATCH_MISS_LIMIT` 默认值。
  触发条件：用户连敲两次。第一次「**我们对 Claude 的检测还是要严格标准，不能因为 clash 是
  30 秒检查一次我们就 30 秒检查一次，你要知道 Claude 说封号是瞬时的**」；第二次是我在真机上
  跑测试把他会话挤断后，他当场发现「**还没检测出来，还是我自己扫描的**」。
  根因有两条，都是我自己走偏：
  1. v1.8.28 把熔断窗口按 `interval 30s × max-failed-times 3 = 90s` 对齐 —— 等于用**上游的
     自愈节奏替用户承担封号风险**。那 90 秒是代理「愿意把请求押在坏路上多久」，不是我们的
     安全线。误杀要靠把探测做准压掉，不能靠多等几轮；等待期间 Claude 仍在拿坏路发请求。
  2. 同版加的「系统代理那条腿失败 + 内核通道可达 → 本轮不计失败」是**错的**。Claude 桌面版
     自己就走系统代理（本机日志 `dialling wss://bridge.claudeusercontent.com through the
     system's https proxy`），把那条腿设成不算失败，等于把真正的故障免掉。实测 08:41:36
     就有一条这样的「不计失败」记录。
  行为：
  - 一轮里依次是 **系统代理(10s) → 隔 1s 复检(6s) → 断**。内核通道仍然要问，但它只负责
    **把原因写清楚**（「代理配置挂了」vs「节点/内核也死了」），**不再豁免失败**。
  - `WATCH_MISS_LIMIT` 默认 **1**：第一轮确认就熔断。熔断文案带上 `watch_probe_ip` 判出的
    原因，而不是一句「代理可能已断」。
  实测依据：系统代理那条腿 8/8 成功（单次 1.4~2.7s）；内核那条腿的超时是**建链开销**不是
  节点抖动（2.5s 时 8 次里 7 次失败、4s 时 6 次里 1 次、6s 时 6 次全通，节点延迟始终
  240~285ms），所以问内核给 6s、补刀 3s。
  负例：`tests/test_watch_probe.py`（16 项）—— `test_kernel_is_diagnosis_not_exemption`
  断言问完内核的分支里**不许出现 `return 0`**；`test_live_kernel_does_not_exempt_a_failure`
  断言内核 257ms 也照样 rc=2；`test_one_curl_blip_is_retried_before_the_kernel` 断言复检通过
  时不许碰内核（kernels=0）；`test_fuse_message_carries_the_reason` 断言熔断文案带原因。

### 新增

- **`live_guard`：Claude 在跑时拒绝会碰网络/守护的命令**
  影响组件：`core/claude-switch.sh`（`live_guard` + 6 个入口：`drill` / `fix` / `node-apply` /
  `restart-clash` / `update` / `update-app`）、`node_health` 的自动轮、
  新增 `scripts/run-tests.sh`。
  触发条件：我把一整天的时间线摊开才发现，出事那一小时我在真机上做了四件会动网络的事 ——
  刷 root 守护（含 `dscacheutil -flushcache` + `HUP mDNSResponder`）、`pkill` App 换版本、
  对同一出口连做 24 次 delay 测量、以及**把 858 项全量测试连跑三遍（每遍 16 分钟）**。
  同一时刻 Claude 的日志是 `socket closed: 1006` / `TypeError: Failed to fetch`，而我们的
  检查 16 项全 ok —— **出口 IP 没变，「出口一致」这条永远看得见通过，看不见被挤**。
  行为：`live_guard <动作说明>` 在 `claude_running` 为真时打印
  `SKIP:<动作> 会碰网络或守护,而 Claude 正在运行,已拒绝执行。` 并以非零退出；
  确认要在运行时动手，显式 `CLAUDE_SWITCHER_ALLOW_LIVE=1`。
  `node_health` 的**自动轮**（`--quiet`，watch 每 15 分钟叫一次）在 Claude 运行期间直接退让
  并记一行 `SKIP`，避免整组测速和正在用的出口抢连接；手动跑不受影响。
  `scripts/run-tests.sh` 是跑测试的唯一入口：Claude 在跑就拒绝（CI 上没 Claude，自然放行），
  并支持只跑指定模块 —— 改一行代码不该把 16 分钟的全量套件在真机上拖一遍。

## v1.8.28-dev（2026-12-14）

### 修复

- **出口探测改成双通道：系统代理那条腿挂了不再算「断网」**
  影响组件：`core/claude-switch.sh`（新增 `watch_exit_alive`、`watch_cycle` 的失败分支、
  `watch` 循环的熔断阈值）。
  触发条件：12-14 一天 5 次熔断，其中 3 次写的是「出口探测连续 3 次失败」，而同一时刻
  `watch.log` 的出口审计是 `ip=66.17.65.38 loc=US`、节点巡检报 303ms —— 出口没断。
  根因：探测只有一条腿，走系统代理 `127.0.0.1:7897`。Verge 刷新 `/system-proxy` 时那条
  PUT 有 2s 上限（历史日志里 40 次超时），超时期间探测拿不到 ip，而 TUN 与节点都活着。
  行为：curl 拿不到 ip 时先问内核一次（`/proxies/<当前出口>/delay`，内核自己连节点、不经
  系统代理），可达则**本轮不计失败**并写一行 `watch.log`；两条腿都断才累计。
  实测：系统代理指向死端口、内核通道 257ms → rc=0；两条腿都断 → rc=2；出口真变 → rc=1（不变）。
  负例：`tests/test_watch_probe.py`（11 项）—— 含「内核通道必须打 `/delay` 且不得再 curl
  trace」「内核通道不许出现 `固定IP` 字样（出口名沿 `now` 走，不写死）」「只读无写请求」。

- **熔断窗口参数化**（v1.8.29-dev 已改口径，见上）
  影响组件：`WATCH_PROBE_TIMEOUT`（默认 10s，原写死 6s）、`WATCH_MISS_LIMIT`、`WATCH_EXIT_TIMEOUT_MS`。
  根因：判据散落在循环体里，缺省时还被 `set -u` 沙盒打崩过（一个未定义的数字让整条守护链退出）。
  行为：全部提到脚本头部的判据区并带 `:-` 兜底。**本版把 `WATCH_MISS_LIMIT` 设成 6（对齐
  代理组自愈窗口）是错的，v1.8.29-dev 已改回确认即停**；留下这条是为了记录那次走偏的路径与理由。

## v1.8.27-dev（2026-12-14）

### 新增

- **`node-health`：点名各跳池里的死节点**
  影响组件：`core/claude-switch.sh`（新增 `node_health` / `node_probe_url` / `node_health_due`）、
  `watch` 循环、`checkdetail` 末尾的 `INFO:` 行。
  触发条件：用户反映「好几次连接断联」。查下来的事实不是网络断，而是 `🥢 鱼源·HY`（现名
  `🐠 鱼源·HY`）三个犹他州节点在超时与 805ms 之间反复横跳、`🏠 固定IP·美国-阿什本` 同样
  在 752ms 与超时之间跳，而 Clash 的 fallback/url-test **只会跳过**超时节点，不会把它从
  候选里踢掉，也不告诉任何人谁死了 —— 上游只看到「出口探测连续 3 次失败」。
  行为：每 15 分钟（`NODE_HEALTH_INTERVAL`）后台巡检一次，沿 `dialer-proxy` 展开整条链，
  对每一跳的池做一次整组测速，把「连续 2 轮（`NODE_HEALTH_DEAD_AFTER`）超时」的节点点名
  写进 `node-health.txt` 并在结论为 warn/fail 时记一条 `incidents.log`。只读：不切节点、
  不改配置、不重启客户端。

### 修复

- **巡检自己会把内核压到假超时（实现过程中实测踩到）**
  影响组件：`_node_health_run` 的取数方式。
  根因：第一版对 43 个节点并发打 `/proxies/{n}/delay`，实测 41 个候选里 20 个报超时；
  同一批节点改走 `/group/{name}/delay` 后 26 个全通、74~190ms。**逐节点并发探测会建立
  N 条连接，巡检本身成了故障源。** 现在每个池只发一次整组测速请求，并发由内核自己控。
  负例：`tests/test_node_health.py::test_never_probes_each_node_one_by_one` 断言源码里
  不得再出现 `ThreadPoolExecutor`，且必须走 `/group/%s/delay`。

- **「备选出口挂了」曾被判成「当前出口挂了」**
  影响组件：报告判定。
  根因：旧逻辑对任一出口候选超时都置 `exitfail`，实测「经良心云 360ms 通、美国-阿什本
  超时」被判 fail，用户会以为网断了跑去换线路，反而打断一次正常会话。
  行为：只有根组 `now` 那个节点超时才 fail，备选超时只是 warn。

- **单次探测不足以判出口，出口改为复测一次**
  影响组件：出口补测。
  根因：同一个固定 IP 节点连测三次实测为 256ms / 272ms / Timeout —— 单次超时只是抖动。
  与 `watch` 里「整轮失败先复检一次」同口径：宁可多花一次请求，不可误报断网。

### 治理

- **测速目标不再硬编码在功能层**
  影响组件：`node_probe_url()`。
  根因：`https://www.gstatic.com/generate_204` 是**订阅/机器设置**，写死在脚本里会让换一套
  线路后「整池节点被判死」。而组名在配置里常写成 YAML 转义形（`\U0001F3E0 固定IP·容灾`），
  所以 `node_probe_url` 按组名还原转义后从 `clash-verge.yaml` 的该组 `url:` 字段读真值，
  代码里只留 `DEFAULT_PROBE_URL` 作兜底。同一条纪律：出口 IP 也不写死，由内核
  `/proxies` 的 `dialer-proxy` 关系动态展开。

## v1.8.26-dev（2026-12-13）

### 修复

- **v1.8.25-dev 的 CI 红在「测试没跟上文案」，版本没发出去**
  影响组件：`tests/MenuBarModelTests.swift` 的 `manual_update_runs_core_then_app` 场景。
  根因：v1.8.25 把更新成功文案从「重启后生效」改成「重新启动 App 后生效」（「重启」同时指代
  Claude 和应用，实测用户分不清），但场景断言还是 `.contains("重启后生效")`；CI 的 Swift
  场景测试因此失败，`Build and publish` 被跳过 —— GitHub Release 没生成。
  行为：断言跟随新文案。**记一条纪律**：`tests/MenuBarModelTests.swift` 里的场景断言是 UI 文案的
  第二处副本，改文案必须同时改它；这组用例由 `test_menu_bar_model.py` 编译 Swift 测试二进制后
  才执行，只跑 Python 那半边抓不到。

## v1.8.25-dev（2026-12-13）

### 修复

- **「重新启动 App」不再开出第二个实例**
  触发条件：点「检查更新」装上新版后按提示点「重新启动 App」，菜单栏多出一个图标。
  2026-12-13 实测本机 `pgrep -fl ClaudeSwitcher` 返回两条（pid 37842 与 75090），
  二进制是同一个文件。
  影响组件：`app/main.swift` 的 `relaunchApp()`。
  根因：`open -n` 的语义就是「即使已在运行也再开一个」（`man open` 原文
  "Open a new instance of the application(s) even if one is already running"），
  而原实现是 `sleep 1; open -n <path>` 的**先拉后杀**：旧实例只要没在同一瞬间退干净
  就会叠成两个。两个实例各起一份看门狗，会互相抢 `watch.pid`。
  行为：改成**先等旧 pid 真正消失再 `open`**（不带 `-n`，`kill -0` 只探活不发信号），
  上限 30 秒；超时宁可不重启，也绝不再开第二个。更新文案同步改成「重新启动 App 后生效」，
  不再用含糊的「重启」——这个词同时指 Claude 和应用本身。
  护栏：`test_app_update.py::test_relaunch_never_opens_a_second_instance` 钉住三件事
  （不许出现 `open -n`、必须有 `kill -0`、探活必须在 open 之前）。

- **Duet 状态改成「装了就有格」，不再只在运行时出现**
  触发条件：装着 Claude Duet 但手动关掉，账号区标题行整格消失，用户找不到这个能力在哪儿
  （2026-12-13 实测反馈）。
  影响组件：`app/main.swift` 的 VM（新增 `duetInstalled` 与 `isDuetInstalled()`）与账号区标题行。
  根因：上一版把显示条件写成 `vm.duetRunning`，等于用「跑没跑」决定「有没有」。
  行为：判据改成 `duetInstalled`（`NSWorkspace.urlForApplication` 查 bundle 是否存在），
  装了就给一格 —— 运行中写「Duet 运行中」（`muted`），没运行写「Duet 未启动」（`faint`），
  两态 tooltip 分开写。没装则整格不显示，不拿不存在的客户端占位。

## v1.8.24-dev（2026-12-13）

### 新增

- **Claude Duet 纳入受管客户端，但不占账号槽位**
  触发条件：装上 Claude Duet（bundle `com.anthropic.aibo.macOS`，可执行名 `Aibo`）后发现全套判据只认
  `Claude.app`，「代理掉线自动关客户端」这条保护对它完全不起作用——而它恰恰是常驻后台的主动 agent，
  没有窗口可收尾，代理断了会安静地按分钟重试。
  影响组件：`core/claude-switch.sh`（`duet_running` / `quit_duet` / `switch_to` / `recover_switch_txn` /
  `stop_claude_now` / `status`）、`daemons/claude-bodyguard.sh`、`app/main.swift`（VM / 账号区 / 熔断文案）、
  新增 `tests/test_duet_client.py`。
  为什么不做成 A–H 槽位（实测结论，别再试）：Duet 的 profile 在
  `~/Library/Group Containers/Q6L2SF6YDW.com.anthropic.aibo.macOS.v2`，用户态读写都是
  `Operation not permitted`；Cookies 的 Safe Storage 密钥在独立 keychain access group，
  `security` 查不到任何一项。槽位那套整目录 `ditto` 对它无效；两个 App 又共用同一个 claude.ai 账号
  （entitlements 里写着 `webcredentials:claude.ai`），多一张卡也不会产生第二个账号。
  （顺带纠正一处误判：`~/Library/Application Support/Claude-3p` **不是** Duet 的目录，它是 8 月的旧
  profile——mtime 停在 2026-08-25，Duet 二进制里 0 次命中。）
  行为：新增 `duet_running()`（App 目录 + `pgrep -x Aibo` 两条腿）与独立 `quit_duet()`
  （3 秒温和 → TERM → KILL，退不掉返回非零）。切槽位时**先退 Duet 再退 Claude**：Duet 失败即中止，
  此时 Claude 还开着，用户损失最小；回滚路径只警告不阻断；熔断与保镖一并停它。`status` 行尾加
  `duet=0|1`，账号区标题行显示「Duet 运行中」，熔断文案据 `DUETSTATE` 追加「与 Claude Duet」。
  **刻意不做**：不把 `duet_running` 并进 `claude_running`。Duet 是常驻后台客户端，并进去会让
  `node_gate` 永久判「Claude 正在运行」，节点门禁与 `node-apply` 一起永久失效
  （同 v1.8.22 桌面内嵌 CLI 混进 CLI 判据的翻车型）。
  兼容：`KILLSTATE` **保持两段**，Duet 走独立的 `DUETSTATE:1|0` 行——老界面按 `parts.count == 2`
  判断，加第三段会让它连 `was/still` 一起丢掉、退化成「已自动停止 Claude」这句不带事实的话。

### 文档

- README「重点能力」加一条「Claude Duet 受管、但不占槽位」；AGENTS.md 新增「客户端覆盖范围」小节，
  写清三条判据不许合并、为什么归档不成槽位、`KILLSTATE` 的兼容约束；`help` 里 `switch` / `status`
  各补一句。
- 测试：`tests/test_duet_client.py` 14 条（静态契约 + `pgrep` stub 行为 + 退出升级信号），含一条机械
  守卫——凡跑 `switch_to` 的用例文件必须 stub `quit_duet`，漏了就整组红（否则会拿用户本机的 Duet 去 pkill）。

## v1.8.23-dev（2026-12-12）

### 修复

- **「检查更新」不再因为一次网络抖动就亮红灯说核心脚本检查失败**
  触发条件：点「检查更新」时 `self_update --check` 在下载阶段被打断（连接被掐、GitHub 回 429/5xx）。
  2026-12-12 实测：连续 8 轮 `update-check` 里有 1 轮 `rc=1 CORE_UPDATE=error`，只花 2 秒就失败
  （正常 5~7 秒），界面显示「核心脚本 · 检查失败 · 无法获取远端版本」；随后 25 轮、12 轮全绿。
  历史同类记录：2026-12-07T15:09:29 `command=update-check exit=1 duration_ms=7000`。
  影响组件：`core/claude-switch.sh` 的 `self_update`（检查分支）、`update_check`、`latest_release_version`；
  `app/main.swift` 的 `UpdateSheet` 与 `UpdateChannelRow`。
  根因三条：(1) 检查为了比对 **1 个文件** 每次都下载 3,273,907 字节的整包并解压，任何一次抖动整体失败；
  (2) `curl -sL` 没有 `-f` —— 负例实测 404 时 curl 退出码仍是 0、错误页写进 `main.zip`、`unzip` 报
  `End-of-central-directory`，于是「远端返回错误」和「真断网」被合并成同一句「下载或解压失败(网络问题)」，
  且没有重试；(3) 界面只有 `error` 一个失败态，「暂时连不上」和「远端工件不一致」都是红灯。
  行为：新增 `self_update_check_remote()` —— 检查模式只取核心脚本本体 + SHA256SUMS 两个请求
  （约 444 KB，不再下整包、不解压、不写任何安装工件），信任根仍是仓库清单（先验「远端核心 == 清单条目」，
  再与本地 `diff`）；`curl` 全线加 `-f --retry 2 --retry-delay 1 --retry-all-errors`；
  新增第三态 `unreachable`（返回码 2 → `CORE_UPDATE=unreachable`），界面显示灰色「暂时连不上」，
  只有真正的不一致 / 清单无效 / 语法错才留在红色 `error`。`update-check` 仍返回非零 ——
  「没验过」不能算通过。面板打开时先显示「检查中」，不再把上一轮的红标闪 5~7 秒。

### 文档

- AGENTS.md 补「检查更新只取两小请求」与三态语义，排障手册加一行「检查更新报核心脚本检查失败」。

## v1.8.22-dev（2026-12-12）

### 修复

- **桌面版内嵌的 Claude Code 不再被当成终端 CLI**
  触发条件：Claude 桌面版开着任一 Claude Code 会话（每个会话一个进程，进程名正好是 `claude`），
  此时点「启动 / 切换账号」报「Claude Code 正在运行，请先在终端退出」，0 秒失败。
  2026-12-12 实测：`pgrep -x claude` 命中 4 个，命令行全部指向
  `~/Library/Application Support/Claude/claude-code-fixed/a/claude.app/Contents/MacOS/claude`，
  父进程是 `Claude.app/Contents/Helpers/disclaimer`；机器上并没有终端 CLI。
  影响组件：`core/claude-switch.sh` 的 `claude_cli_running()`、`app/main.swift` 的 `claudeCLIRunning()`。
  根因：判据只认进程名。连带三处：槽位卡恒显示「当前 · 运行中」、`switch_to` 前置门禁秒退
  （客户端日志 `command=switch exit=1 duration_ms=0`）、`node_gate` 一直不放行「应用最优节点」。
  行为：新增 `CLAUDE_DESKTOP_CLI_MARK` 与 `claude_cli_pids()` —— 先按三装法取 pid，再减掉命令行带
  这个标记的进程；`claude_cli_running()` 只回答「终端里有没有独立 CLI」。桌面版仍归
  `claude_app_running` 与 `quit_claude` 管。App 侧探针改成同一口径，两处必须一起改。
  保留：`stop_claude_now` 的 `pkill -x claude` 不动 —— 熔断时本就要断掉所有 Claude 进程，
  `tests/test_watch.py` 钉住这条契约。

- **纯净度不再因为「我们取数只剩一家」就把固定出口判成 warn**
  触发条件：同一出口上一次已验证为 ok，本次 `src_n<2`（风险源只剩一家可达）。
  2026-12-12 实测：出口 66.17.65.38 一字未变；`api.ipquery.io` 与 `scamalytics.com` 在 Clash 规则里
  没有任何覆盖，命中兜底组后 TCP 超时，ipinfo widget 回 429 —— src_n=1 → 分数封顶 85 → 判定 warn。
  影响组件：`core/claude-switch.sh` 的 `_purity_verified_row()`。
  根因：`purity-cache.v13` 是新口径文件，升级时没有继承 v12，同一出口 12-06 的
  `ok|100|residential` 落在 v12 里读不到 → 「沿用已验证结论」永不触发 → 24 小时 TTL 内一直是 warn，
  界面读起来像「固定 IP 出问题了」。
  行为：`_purity_verified_row()` 先查 v13、没有再回退读 v12（只读不写回，不改变缓存口径；
  两个文件行格式相同）。实测改前返回空、改后返回 `residential|100|…`，
  `checkdetail` 输出 `IP纯净度=ok:评分 100/100 … · 本次取证不全(仅一家风险源可达)`。

### 文档

- AGENTS.md 补「桌面版内嵌 CLI 不算终端 CLI」的判据与连带影响；排障手册加一行
  「点启动没反应 / 退出后仍显示运行中」；IP 评分证据边界补「已验证结论跨缓存文件沿用」。

## v1.8.21-dev（2026-12-07）

### 修复

- **四源全挂时不再把已验证的 100 变成「未评级」**
  触发条件：ipinfo / ipapi / ip-api / ipquery 全挂、ipinfo 连 org 都没有、PTR 也解不出
  （`known` 为空），而同一出口上一次是 100 分。
  2026-12-07 09:04→09:06 实测：09:04 还是 `100 · 本次取证不全(仅一家风险源可达)`，
  连着重问两轮后四家全 429/超时，09:06 变成 `未取到该出口的信誉数据,本次未评级`。
  影响组件：`core/claude-switch.sh` 的 `ip_purity()`。
  根因：`if [ -z "$known" ]` 有一条**早退**，位置在沿用逻辑之前就 return 了 ——
  上一版（v1.8.20-dev）只覆盖了「类型判得出、风险证据不足」那一支，漏了这一支。
  行为：早退前先查同 IP 的已验证结论，命中就沿用分数/类型并标
  `· 本次取证不全(风险源全部不可达)`；从未验证过的出口仍然报「未评级」。
  沿用逻辑抽成 `_purity_verified_row()`,两条降级路径共用一份条件,避免再次漂移。

- **连续重查不再自己打爆免费源的额度**
  触发条件：上一轮 `src_n<2`（取证不全）,60 秒内再次 `checkdetail`。
  根因：出口固定只有一个 IP,ipinfo/ipapi/ip-api 的免费额度都按 IP 计。09:04 还有
  一家可达,连着重问两轮就把四家全打成 429/超时 —— 拿自己的额度打了自己,再把结果
  当成对出口的结论。
  行为：`PURITY_PROBE_BACKOFF=60`。退避期内直接返回上轮结论并标
  `(N 秒内重复检查,未重复问源)`;上一轮成功（`src_n≥2`）不拦,照常重问。
  每轮探测的 `src_n` 记进 `~/.claude-switcher/purity-probe.state`,判据只看上一轮,
  不看连续失败次数。
  细节：`read` 必须显式带 `IFS=' '` —— 文件里别处有 `IFS='|'` 的循环,只要有一条
  路径漏了恢复,整行就会被塞进第一个变量,退避静默失效（这条是测试抓出来的:
  实现看着对、真实环境也生效,但夹具环境下 IFS 是别的值）。

- **`App` 更新按钮不再显示按不动的「立即更新」**
  触发条件：已是最新时按钮 `disabled(!updateAvailable …)`,但文案仍是「立即更新」,
  用户点下去毫无反应,只能判定成「热更新坏了」。
  影响组件：`app/main.swift` 的更新面板。
  行为：没有可用更新时文案变成「已是最新」+ 勾选图标。

  回归护栏：`tests/test_ip_purity.py` 新增 3 例 —— 全挂沿用已验证 100 且缓存行不变 /
  无历史证据仍报未评级 / 退避期内不跑四源探测（用调用日志断言）。全套 65 例通过。

## v1.8.20-dev（2026-12-07）

### 变更

- **README 按「介绍 → 安装 → 使用 → 参考 → 排障」重排，排障细节独立成册**
  触发条件：README 从 377 行涨到 19,020 字，17 个二级标题里 7 个是症状式排障、
  占 34%，夹在「安装」与「日常使用」之间打断主线；同一句话重复 4 次；
  8 处版本号记录与「已修 / 早期版本」叙述属于本文件的职责，不该出现在首页。
  影响组件：`README.md`、`README.en.md`、新增 `docs/troubleshooting.md`。
  行为：两段式重构 —— 先做减法（删版本考古、重复句、内部标识符、维护者说明），
  再按「可操作细节」补厚度。最终 8 节 / 437 行 / 24 个 H3 / 约 16.8k 字：
  16 项检查表补出「判据」与「失败时怎么办」两列、新增五种结论对照表、
  降级防护逐项列出、IP 纯净度补回计分规则（类型起始分 / 每 5 分扣 1 / 滥用扣分 /
  正面证据 / 封顶 85）、安装补出「安装器写了哪些路径及权限」表、命令速查按
  检查与报告 / 修复与切换 / 节点与出口 / 维护四组展开并逐条说明、
  新增配置文件键位表与「典型场景」五条操作流程。
  排障：9 条全文移入 `docs/troubleshooting.md`，标题规范化为可预测锚点
  （`#1-装完却是旧核心` 等 9 个深链已验证），README 只留一张症状索引表。
- **英文版按同一副骨架重写**：`README.en.md` 由 539 行 / 约 30k 字改为
  433 行 / 24 个 H3，与中文逐节对应（8 节同序、同表同列），补齐此前缺失的
  命令速查、报告与租约、配置文件与典型场景。排障手册暂为中文，英文版如实注明。
- **两版文档的事实漂移**：中文缺「多代理客户端清单 / APFS copy-on-write /
  时区与代理设置漂移巡检」，英文缺整章命令表；现按代码实际能力双向补齐，
  链接与锚点做了机器校验（14 个文件链接全部可达，9 个排障锚点全部命中，
  两版均无版本号残留）。

### 修复

- **取证不全不再覆盖已通过的纯净度结论（固定出口分数不再 100 ↔ 85 来回跳）**
  触发条件：`checkdetail` 强制重问时，ipinfo `/json` 与 `widget/demo` 同时 429、
  ipquery 超时，只剩 ip-api 一家风险源（`src_n=1`），而同一出口上一次是 100 分。
  2026-12-07 07:44 实测：66.17.65.38（固定 17 天、住宅、无滥用记录）从
  `100/100 · 判定:ok` 掉到 `85/100(风险未验证·封顶) · 判定:仅提示`，07:47 源恢复
  又跳回 100 —— 用户什么都没改，只看到数字在动。
  影响组件：`core/claude-switch.sh` 的 `ip_purity()`。
  行为：同一出口若已有**完整验证过**的结论（上一条 `ok`、不带封顶/预估/未评级标记、
  且类型与本次一致），本次取证不全时分数、类型、运营商、判定全部沿用上次实测，
  只在文案末尾补 `· 本次取证不全(仅一家风险源可达 / 风险源全部不可达 / 风险未验证)`；
  **封顶 85 保留给从来没验证过的出口**。沿用时**不写缓存**——已验证结论保住自己
  的时间戳，过期后自然重判；类型若真的变了（例如从住宅变机房）则不沿用，
  照常给新结论，避免这句话把真实变化盖住。
  为什么不换缓存文件名：新文案「(上次实测·本次取证不全)」只出现在返回值里，
  沿用时根本不落缓存，缓存里不会出现新措辞；换名会让升级后第一次检查读不到
  已验证的 100，当场掉到 85——正是这次要修的现象。缓存列结构与内容都没变，故 v13 不变。
  回归护栏：`tests/test_ip_purity.py` 新增 2 例 —— 降级时沿用 100 且缓存行逐字节不变 /
  从未验证过的新出口仍封顶 85；全套 62 例通过。

## v1.8.19-dev（2026-12-06）

### 变更

- **在线更新面板改成双通道结构化视图**
  触发条件：用户反馈更新面板像在看日志 —— 原始 `update-check` 输出里混着
  `CORE_UPDATE=available` 这类机器字段，看不出本地与远端差多少，更新完也没有下一步。
  影响组件：`app/main.swift`（UpdateSheet / VM 更新状态）、`core/claude-switch.sh`
  的 `update-check` 输出、`AGENTS.md` 字段契约。
  行为：面板分「核心脚本」「界面 App」两行，各自显示状态徽章与版本/远端日期；
  成功后主按钮从「立即更新」换成「重新启动 App」，点击后先拉起新实例再退出旧进程；
  原始输出收进「技术细节」折叠区。`update-check` 新增只读字段
  `CORE_REMOTE_DATE` / `APP_LOCAL` / `APP_REMOTE`，旧界面忽略新字段不受影响。
  回归护栏：`tests/test_app_update.py` 覆盖核心远端日期与 App 本地/远端版本；
  `tests/MenuBarModelTests.swift` 的启动检查场景断言结构化字段落进 VM。

### 修复

- **IP 纯净度：运营商整体先验分不再冒充本机评分，限流不再劝人换节点**
  触发条件：2026-12-06 用户反馈「什么都没改，固定出口 66.17.65.38 的欺诈分从 0 变 17，
  看着像程序坏了」。实测 Scamalytics 页面原话是「We have no visibility into the web
  traffic directly from 66.17.65.38, and therefore apply a risk score of 17/100 based on
  the overall risk from GTT's IP addresses」；同 /24 的 `.39` / `.1` 同为 17 分 —— 这是
  运营商地址池的整体先验，不是本 IP 的实测。
  影响组件：`ip_purity` 展示文案、`purity-cache.v12 → v13`。
  根因两条：① 欺诈分只输出数字、没有口径，固定出口的分数随上游漂移时只能被读成
  「我的 IP 变脏了」；② widget 的 429 是纯文本 `Too Many Requests`，在识别之前已被
  `tr -d '\n \t'` 压平成 `TooManyRequests`，v11 写死的 `grep -qi 'too many requests'`
  永远不命中 —— 于是「我们被限流」被写成「类型证据缺失 · 建议换住宅或原生 IP」。
  旧用例同时让 /json 429，正好盖住了 widget 单点限流这条路径。
  修复：页面声明「对本 IP 无可见流量」时展示 `·欺诈分17(运营商整体·低风险)`（逐 IP
  有采样时不加标注）；429 识别改成空白可选正则，兼容压缩前后两种形态。分数与判定不变。
  回归护栏：`tests/test_ip_purity.py` 新增 3 例（widget 单点 429 如实说限流 / ASN 口径
  标注 / 无该声明时不乱标），全套 60 例通过。

## v1.8.17-dev（2026-11-29）

### 变更

- **App 启动主动提示更新，并支持一键依次更新核心与界面**
  触发条件：用户完成启动准备与环境检查后，已有更高版本的核心脚本或 App。
  影响组件：`app/main.swift`、`core/claude-switch.sh` 的 `update-check`、版本更新面板。
  行为：自动聚合核心与 App 两个更新通道；发现任一新版主动弹窗，点「立即更新」
  依次执行核心更新、App 更新，不再要求用户复制终端命令。核心失败时停止后续 App
  更新；App 失败时明确标注「核心已更新」，不把部分成功显示成整体成功。
  更新期间 `updating + isBusy` 禁止并发检查、修复、切换与退出，所有成功/失败路径
  都释放锁。App 换装不杀当前进程，退出重开后生效。
  提交：`182d664`。

- **双通道检查结果不再互相掩盖，失败提示保留具体阶段**
  触发条件：核心检查失败但 App 检查成功，或任一更新阶段失败。
  影响组件：`update_check`、`UpdateSheet`。
  `update-check` 固定输出 `CORE_UPDATE=current|available|error`、
  `APP_UPDATE=current|available|skipped|error`、`UPDATE_AVAILABLE=0|1`；两个通道
  都会执行，任一失败整体返回非零。界面过滤泛化的「脚本执行失败」，保留脚本给出
  的原始原因和当前阶段。
  回归护栏：`tests/test_app_update.py` 与 `tests/test_menu_bar_model.py` 的 6 个
  更新场景（启动弹窗、顺序更新、两阶段失败、并发锁、检查失败可操作）。

### 边界澄清

- 「后台自动更新 App」只控制每 12 小时的后台安装通道；关闭后启动提示和手动更新
  仍可用。`update-hold` 同样只暂停后台更新。App 更新连续两轮换装失败会触发后台
  熔断，手动 `update-app` 成功可解除。磁盘余量低于 500MB 或 busy guard 命中时
  跳过本轮后台更新。
- 更新完成只代表工件已换新，不代表环境审计通过；App 重开后仍执行正常检查。
  发布：`v1.8.17-dev`；本条为发布后的文档补充，未部署维护者本机。

## 未发布（自 v1.8.17-dev）

### 变更

- **第 16 项「更优节点」换成「DNS泄露」检测**
  触发条件：用户判定节点比较功能价值不足，而 DNS 上游泄露是真实威胁
  （2026-11-23 实测泄露而全项绿）。
  影响组件：`checkdetail` 第 16 项、`set-check-config` 白名单（`OPTIONAL`/
  `ALL_CHECKS`）、报告契约（`better_node` → `dns_leak`，旧 ID 未知项保留不丢）、
  App 检查行/设置开关/健康分身份维度（权重 4 不变）、`nodeBoundNames`（DNS
  泄露是配置层问题，不是换节点能解决的，移出该集合）。
  新检查项两层合一：(a) 上游架构审计（复用 `dns_audit`：fallback 并发 / 明文
  上游 / 无海外加密上游）；(b) 内核解析活性（`/dns/query` 必须真应答，证明海外
  加密 DoH 可达）。结论：ok「上游架构审计通过 · 内核加密解析可达」/ fail 带
  具体问题并指向一键修复 / warn「架构干净但解析未应答」/ 非 clash-verge skip。
  原 DNS 项回归纯「走隧道」检查，职责不再重叠。
  节点扫描子系统（`node-scan`/`node-apply` 命令、报告面板、换槽位静默链路）
  全部保留，只撤下检查行与行级点击入口；App `applyNodeScan` 无落行目标时
  安全空转。菜单栏测试夹具同步（ID 表、软硬项表、收据落行改面板承载）。
  提交：见 git log。

### 修复

- **DNS 上游体检：泄露架构不再「全绿放行」，一键修复直接治好**
  触发条件：订阅原生 DNS 架构（`nameserver` 为国内 DoH + `fallback` 并发查询，或
  含明文 UDP 上游）。2026-11-23 实测：海外域名的解析被并发送进国内递归，
  权威侧看到国内解析器（泄露测试页标红），而旧 DNS 项只验「走隧道」照样 ok。
  影响组件：`dns_audit`（新增）、`write_dns_merge`（新增）、检查器 DNS 项、`fix`。
  根因：fake-ip 走隧道检查只能证明查询被 TUN 劫持，证明不了上游解析器是谁 ——
  加密防嗅探不防「国内递归看到了查询」。审计三条硬规则（全部机械可判）：
  fallback 非空 → fail；nameserver 含明文 UDP → fail；nameserver 无海外加密
  上游 → fail。fix 命中后把托管修复块写进 Merge.yaml（全局 merge，订阅更新
  覆盖后仍生效；块外内容保留、块外顶层 `dns:` 键移除防重复键拒载、写前备份、
  幂等），随规则流程一并重启内核，重启后再审一次确认真正生效。
  回归护栏：`tests/test_dns_audit.py`（11 例：老架构双报 / 明文上游 / 修复架构
  通过 / 非 clash-verge 跳过 / 缺配置不编造 / Merge 块外科目保留与 dns 去重 /
  幂等 / 旧托管块替换 / check-fix 挂接 / 内联数组老架构点名 / 内联干净不误报）。
  交付后复审（六形态端到端 + 修复闭环，见
  `docs/superpowers/plans/2026-11-23-dns-leak-detection-audit.md`）发现内联
  数组写法（`fallback: [8.8.4.4]`）被误判「nameserver 为空」—— 不漏放行但
  原因错、干净内联配置误报；已修（`dns_list_entries` 块+内联通吃）。
  提交：见 git log。

- **代理组消失后「一键修复」不再死循环（组名自愈）**
  触发条件：订阅更新整份覆盖客户端配置，env.json 里记的老组名在内核里已不存在
  （实机案例：老订阅组 `🤖 OpenAi` 被上游改写，新配置只剩 `🧠 固定IP` 等组）。
  影响组件：`fix`（一键修复）、`rule_fix_hint`（检查项失败文案）、`ensure_proxy_group`（新增）。
  根因：规则脚本把置顶规则钉死在 env.json 的组名上，组不存在时内核拒绝加载整份规则，
  校验必失败；而 fix 重新生成规则用的还是 env.json 里的旧组名 —— 修完仍是坏状态，
  用户点多少次修复都停在原地。
  现在 fix 在写规则前先核对内核 `/proxies`：组名仍存在则无条件保留（订阅正常时不乱换）；
  组名消失则按「固定IP > AI/干净 > 稳定型组（select/fallback）」打分自动换到现存最优组
  并写回 env.json，用户无感恢复。组内全是 DIRECT/REJECT 的假组、内核接口不可用时
  不编造组名，照实报错。检查项失败文案同步改为「点『一键修复』会自动切换到可用组」。
  回归护栏：`tests/test_group_reselect.py`（7 例，含现组保留/固定IP优先/直连组排除/
  空响应不编造/fix 调用顺序/文案钉住）。
  提交：见 git log。

- **节点扫描在自动选路链上不再报失败**
  触发条件：控制链是 `Selector → Fallback`（或 `URLTest`），组内成员由内核自己挑。
  影响组件：`node-scan`、界面第 16 项「更优节点」。
  根因：这类结构没有「可手动选择的目标」，旧实现一律 `FAIL`，界面显示
  「扫描失败（退出码 1）」并催用户去点一个必然失败的按钮。
  现在 `node-scan` 输出结构型报告（`NOCHOICE=1`、组名、类型、成员、链路），退出码 0；
  第 16 项给 **ok**：「由内核自动选路，没有可手动比较的候选 · 保持现状」。
  超过 24 小时仍会提示复核（用户可能换了订阅）。组不存在、链路断在非自动组、
  `/proxies` 格式异常仍然 `FAIL`。
  提交：`4efc729`。

- **一次网络超时不再被写成「仅一家风险源可达」**
  触发条件：ip-api（明文 HTTP）经隧道偶发挂满 4 秒；ipinfo 两个端点在共享出口上长期 429。
  影响组件：IP 纯净度评分与文案。
  根因：`src_n`（能答话的风险源计数）的上限本来就是 2，一次超时直接掉到 1，
  触发封顶 85 分 + 「仅一家风险源可达」—— 把我们的取数抖动写成了对用户线路的怀疑。
  实测证据：插桩抓到 `curl: (28) Operation timed out after 4004 milliseconds`，
  同一时刻单发只要 0.12 秒。
  现在等待放宽到 6 秒，ipquery / ip-api 在并行批次结束后各重试一次（仅空响应触发）；
  仍然空才按单源处理。
  提交：`f3253c9`。

- **`type-cache` 里空字段读不回来**
  触发条件：ipinfo widget 只给了 `asn.type`、没有 `company.type`。
  影响组件：类型证据缓存（`~/.claude-switcher/type-cache`）。
  根因：空字段按 `ip<TAB>isp<TAB><TAB>ts` 落盘，tab 属于 IFS 空白，`read` 把连续空白
  当成一个分隔符 —— 读回来时间戳落进 company 位、`tts` 为空，整行按无效记录跳过。
  也就是说 `asn.type=isp` 这条最硬的正面证据**写了等于没写**，而它恰好是 ipinfo
  限流时唯一的兜底。
  现在空字段落成 `-`，读回时把 `-` 当空。
  提交：`f3253c9`。

- **单一源被限流不再拖垮整轮结论**
  触发条件：ipinfo `/json` 与 `widget/demo` 共用免注册额度，共享出口上常年限流（429）。
  影响组件：ASN 属性、IP 纯净度、整轮通过数（曾从 16 掉到 13）。
  根因：运营商名与类型证据原先只依赖 ipinfo 一家。现在运营商名依次问
  ipinfo → ipquery → ip-api（`ip_org` 内部自己走同一条链），三个源全挂时用过期缓存兜底；
  `asn.type` / `company.type` 按 IP 缓存 24 小时；被限流时文案写「未评级(ipinfo 限流)」
  并标「·类型源限流」，**不再**劝人换节点。
  提交：`271e95d`、`c2d17a7`。

### 新增

- **「住宅拨号线路」单独成一档**
  触发条件：类型库说 `asn.type=isp`，而 ipquery / ip-api 的机房布尔说机房。
  影响组件：类型判定、评分、动作建议。
  行为：判「住宅拨号线路」75 分、只提示不拦，并标「机房标志(与类型库冲突)」。
  反证仍然有效：PTR 自曝 `cloud/vps`、ipinfo 隐私库说 hosting、运营商名命中机房词 ——
  任一成立仍判机房（逐 IP 的实测比通用布尔硬）。
  提交：`1caba70`。

### 升级与核对

```bash
# 安装/升级核心（下载 → 校验 SHA256 → 备份 → 迁移 → 自检 → 失败回滚）
bash scripts/upgrade-core.sh

# 核对安装件与仓库是否一致（两行哈希应相同）
shasum -a 256 core/claude-switch.sh ~/.local/bin/claude-switch.sh

# 看当前结论
~/.local/bin/claude-switch.sh checkdetail
```

测试基线：`634` 项全绿
（`env -i HOME="$HOME" PATH=/usr/bin:/bin:/opt/homebrew/bin TMPDIR=/tmp PYTHONUTF8=1 /usr/bin/python3 -m unittest discover -s tests`）。
