# 发布流程与文档同步清单

发新版本时，**代码、说明文档、校验和、Release 说明必须来自同一个提交**。这份清单是唯一入口；`AGENTS.md` 只保留纪律摘要，发现流程变化先改这里。

> 权限提醒：日常修改通过验证后可提交并推送 `main`；**打 tag、发布 Release、在本机覆盖安装**仍需每次取得维护者明确授权。

## 版本号与发布说明

- 版本号沿用 `v<major>.<minor>.<patch>-dev`（稳定版可去掉 `-dev`），tag 与 `CFBundleShortVersionString` 一致；Release 标题使用「Claude Latch 账号环境守卫 `<版本>`」。
- **每个版本必须先在 `CHANGELOG.md` 顶部写 `## v<版本号>（日期）` 段落**，按「触发条件 / 影响组件 / 根因」讲清变化。Release 说明由 `scripts/release-notes.py` 从该段落自动提取并附加安装与校验信息，不再只给一条自动生成的 compare 链接。
- 缺少对应版本段落时，`scripts/release-notes.py` 直接失败；发布门禁与 Release 工作流都会拦住，避免「发了新版但更新说明是空的」。

本地预览 Release 说明：

```bash
python3 scripts/release-notes.py 1.8.37-dev
```

## 发布前同步文档

按改动类型逐项确认，**与代码在同一个提交里**：

| 改动类型 | 必须更新 |
|---|---|
| 任何用户可见变化 | `CHANGELOG.md` 新增版本段落；`README.md` 与 `README.en.md` 同步更新对应章节 |
| 检查项、判定、修复方式变化 | `README.md#16-项检查`、对应细节文档（如 `docs/ip-purity.md`）、`docs/troubleshooting.md` |
| 安装 / 升级 / 更新链路变化 | `README.md` 安装与升级章节、`docs/troubleshooting.md` §9 |
| 界面流程或新面板 | 相关使用说明；必要时更新 `docs/screenshot.png` / `docs/images/` |
| 架构、报告契约、维护红线 | `ARCHITECTURE.md`、`AGENTS.md` |
| Web 版检测页变化 | `docs/WEB-README.md`、`docs/index.html` 的说明文案 |
| 平台差异变化 | `README.md` 平台能力矩阵、对应平台 `README.md` |
| 产品名称 / 品牌展示变化 | `README.md`、`README.en.md`、`docs/README.md`、`docs/index.html`、平台 `README.md`、打包/安装/发布脚本与 Release 标题 |
| `core/`、`daemons/`、`installer/` 任何文件变化 | 运行 `bash scripts/gen-sums.sh` 更新 `SHA256SUMS` |

文档维护原则：README 保持「是什么、怎么装、怎么用、去哪查」；长算法与维护细节放 `docs/`，由 [文档地图](README.md) 统一挂入口。不要写死会变化的哈希或版本号。

## 本地验证与打包

```bash
# 1. 语法、清单与针对性测试（Claude 在运行时不要强跑全量穿网测试）
bash -n core/claude-switch.sh
shasum -a 256 -c SHA256SUMS
python3 -B -m unittest tests.test_release_workflow tests.test_release_notes tests.test_full_package

# 2. Swift 严格编译
swiftc -O -parse-as-library -warnings-as-errors \
  -target "$(uname -m)-apple-macos13.0" app/main.swift -o /tmp/ClaudeSwitcher \
  -framework SwiftUI -framework AppKit -framework WebKit

# 3. 打包并跑发布门禁（会检查 CHANGELOG、文档清单、包内核心 = HEAD）
VERSION=1.8.37-dev
bash scripts/package-macos.sh "$VERSION"
bash scripts/release-check.sh "$VERSION"
```

`scripts/release-check.sh` 现在同时检查：

- `SHA256SUMS` 与工作树一致，且包内核心脚本等于 HEAD；
- 完整 DMG / ZIP / installer-kit 的版本、图标、内嵌组件自校验；
- `CHANGELOG.md` 存在 `## v<版本号>` 发布说明；
- 文档地图、IP 纯净度、排障手册、发布流程等核心文档存在，README 中的本地文档链接可达。

## 提交、推送与打 tag

1. 确认工作区只包含本次要发布的改动（不要顺手提交他人未跟踪文件或移动端草稿）。
2. 按 [AGENTS.md](../AGENTS.md) 约定提交并推送 `main`，等待 GitHub Actions `checks` 全绿。CI 会跑 Python 全量测试、Swift 严格编译、Shell/JS 语法、SHA256SUMS 和 Windows PowerShell 集成。
3. 取得维护者授权后创建并推送 tag：

```bash
git tag -a "v$VERSION" -m "v$VERSION: <一句话说明>"
git push origin "v$VERSION"
```

4. `.github/workflows/release.yml` 会自动完成：全量检查 → 打包 macOS 全平台包 → 版本/发布门禁 → 打包 Windows 与 Linux → 生成 Release 校验和 → 用 `CHANGELOG.md` 对应版本段落作为 Release 说明发布 8 个资产。

## 发布后核对

```bash
gh release view "v$VERSION" --json tagName,name,isDraft,assets,url
gh api repos/huanfine/claude-switcher/releases/latest --jq .tag_name
curl -fsSL https://github.com/huanfine/claude-switcher/releases/download/v$VERSION/SHA256SUMS-release.txt
```

确认：

- Release 已是 Latest，标题、版本号与 tag 一致；
- Release 正文包含本版本更新说明（来自 `CHANGELOG.md`），而不是只有一个 compare 链接；
- 8 个资产齐全：macOS full `.dmg` / `.zip`、app-only `.dmg` / `.zip`、installer-kit、Windows `.zip`、Linux `.tar.gz`、`SHA256SUMS-release.txt`；
- 若本机曾为未推送改动创建 `~/.claude-switcher/update-hold`，推送完成后删除，让自动更新恢复；
- 本机安装与用户升级路径不受影响；需要真机覆盖安装时先征得维护者同意。

## 回滚与补救

- tag 推送后不要移动已发布 tag；发现问题发下一个 patch 版本，在 `CHANGELOG.md` 写清修复内容。
- Release 资产缺失或说明错误：修复脚本/文档后重新构建并用 `gh release upload --clobber` 覆盖资产，或 `gh release edit --notes-file` 修正说明；不得只改说明而留下不一致的包。
- 发布门禁失败时不要绕过；先修文档 / 清单 / 产物，再重新打包。