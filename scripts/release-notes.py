#!/usr/bin/env python3
"""从 CHANGELOG.md 提取指定版本的发布说明，并附加安装/校验入口。

用法: python3 scripts/release-notes.py <版本号> [--changelog PATH]

版本号可带或不带前导 v。找不到对应 `## v<版本号>` 段落或段落为空时退出非零，
供 GitHub Release 工作流与发布门禁共用——每个版本必须先在 CHANGELOG 写更新说明。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/huanfine/claude-switcher"


def normalize_version(raw: str) -> str:
    version = raw.strip()
    if version.startswith("v"):
        version = version[1:]
    if not version or not re.fullmatch(r"[0-9A-Za-z._-]+", version):
        raise ValueError(f"非法版本号: {raw!r}")
    return version


def extract_section(changelog: str, version: str) -> str:
    lines = changelog.splitlines()
    heading = re.compile(rf"^## v{re.escape(version)}(?:\s|（|\(|$)")
    start = None
    for index, line in enumerate(lines):
        if heading.match(line):
            start = index + 1
            break
    if start is None:
        raise LookupError(f"CHANGELOG.md 缺少版本段落: ## v{version}")
    body: list[str] = []
    for line in lines[start:]:
        if line.startswith("## "):
            break
        body.append(line)
    text = "\n".join(body).strip()
    if not text:
        raise LookupError(f"CHANGELOG.md 的 v{version} 段落为空")
    return text


def render_notes(version: str, section: str) -> str:
    return f"""{section}

---

## 安装与升级

- 推荐下载 `ClaudeSwitcher-{version}-macos-universal-full.dmg`（或同版本 `.zip`）：把 **Claude Latch.app** 拖入「应用程序」，首次打开按提示授权。
- 已安装用户可在 App 内点「检查更新」→「立即更新」，或下载新版覆盖安装；旧版 `Claude 环境检查器.app` 会在更新成功后自动迁移为 `Claude Latch.app`。
- 本版本产品名为 **Claude Latch**，全称 **Claude Latch 账号环境守卫**。
- 发布资产完整性见 `SHA256SUMS-release.txt`（随本 Release 提供）。

**文档**：[README]({REPO}/blob/main/README.md) · [文档地图]({REPO}/blob/main/docs/README.md) · [排障手册]({REPO}/blob/main/docs/troubleshooting.md) · [完整变更记录]({REPO}/blob/main/CHANGELOG.md)
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从 CHANGELOG.md 生成发布说明")
    parser.add_argument("version", help="版本号，例如 1.8.36-dev 或 v1.8.36-dev")
    parser.add_argument("--changelog", type=Path, default=ROOT / "CHANGELOG.md")
    args = parser.parse_args(argv)

    try:
        version = normalize_version(args.version)
        changelog = args.changelog.read_text(encoding="utf-8")
        section = extract_section(changelog, version)
    except (OSError, ValueError, LookupError) as exc:
        print(f"release-notes: {exc}", file=sys.stderr)
        return 1

    sys.stdout.write(render_notes(version, section))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())