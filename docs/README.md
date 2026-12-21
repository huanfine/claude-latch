# 文档地图

这里是 **Claude Latch 账号环境守卫** 的文档入口。按你的身份或当前任务直接跳到对应文档，不用从头读 README。

## 按任务找文档

| 你想做什么 | 先看哪份 |
|---|---|
| 第一次安装、升级或换机器 | [README 快速开始与安装](../README.md#快速开始) · [排障手册 §1 / §9](troubleshooting.md) |
| 看懂 16 项检查、五种结论和界面数字 | [README · 检查与判定](../README.md#16-项检查) |
| 搞懂 IP 纯净度分数、为什么被拦、怎么对照外部网站 | [IP 纯净度说明](ip-purity.md) |
| 遇到红项、修复无效、更新失败 | [排障手册](troubleshooting.md) |
| 查某个版本改了什么 | [CHANGELOG](../CHANGELOG.md) |
| 发新版本、同步说明文档 | [发布流程与文档同步清单](releasing.md) |
| 了解架构、报告契约和维护红线 | [ARCHITECTURE](../ARCHITECTURE.md) · [AGENTS](../AGENTS.md) |
| 了解安全边界与威胁模型 | [SECURITY](../SECURITY.md) |
| 在手机浏览器里快速自检 | [Web 版说明](WEB-README.md) · [在线页面](https://huanfine.github.io/claude-switcher/) |
| 使用 Windows / Linux / 手机端 | [Windows](../windows/README.md) · [Linux](../linux/README.md) · [手机端](../mobile/README.md) |

## 按角色阅读

**新用户**：从 [README 快速开始](../README.md#快速开始) 开始，装好后按 [首次使用](../README.md#首次使用) 跑完一轮；遇到红项查 [排障手册](troubleshooting.md)。

**日常用户**：收藏 [命令速查](../README.md#命令速查) 和 [排障手册](troubleshooting.md)；纯净度相关的问题看 [IP 纯净度说明](ip-purity.md)。

**维护者 / 贡献者**：先读 [AGENTS.md](../AGENTS.md) 的架构与环境纪律，再读 [ARCHITECTURE.md](../ARCHITECTURE.md)；发版严格按 [发布流程](releasing.md) 执行。

## 文档维护规则

- **用户文档面向结果**：README 只讲「是什么、怎么装、怎么用、出问题去哪看」；算法细节、契约和发布步骤放在本目录或专门文档里，避免 README 越写越长。
- **版本更新必须同步文档**：每个版本在 `CHANGELOG.md` 顶部新增 `## v<版本号>` 段落；用户可见行为变化同步更新 `README.md` 与 `README.en.md`，相关细节更新对应文档。Release 说明由 `CHANGELOG.md` 自动生成，缺失版本段落会被发布门禁拦下。
- **文档里的结论以核心脚本为准**：界面、README 与排障手册都只是解释，真正判定来自 `~/.local/bin/claude-switch.sh`；两者不一致时先核对核心哈希，再改文档。
- **不写死会变的哈希与版本**：升级命令和核对方式可以写，具体哈希从仓库 `SHA256SUMS` 或 Release 的 `SHA256SUMS-release.txt` 取。

新版本发布前的逐步检查见 [发布流程与文档同步清单](releasing.md)。