"""产品展示名 Claude Latch / Claude Latch 账号环境守卫 的一致性护栏。

技术标识（仓库、CLI、数据目录、bundle id、构建产物名）保持 claude-switcher / ClaudeSwitcher
不变；这里只钉住用户看得到的展示层，以及旧 App 名称的升级兼容边界。
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHORT = "Claude Latch"
FULL = "Claude Latch 账号环境守卫"


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


class BrandNamingTests(unittest.TestCase):
    def test_desktop_packaging_and_release_use_new_brand(self):
        packager = read("scripts/package-macos.sh")
        self.assertIn('APP_NAME="Claude Latch"', packager)
        self.assertIn("<key>CFBundleName</key><string>Claude Latch</string>", packager)
        self.assertIn("<key>CFBundleDisplayName</key><string>Claude Latch</string>", packager)
        self.assertIn('ditto "$APP" "$FULL_ROOT/Claude Latch.app"', packager)
        installer = read("installer/安装.command")
        self.assertIn("<string>Claude Latch</string>", installer)
        self.assertIn('APP="$H/Desktop/Claude Latch.app"', installer)
        gateway = read("scripts/release-check.sh")
        self.assertIn('APP_BUNDLE="build/Claude Latch.app"', gateway)
        self.assertIn("App 展示名 = Claude Latch", gateway)
        workflow = read(".github/workflows/release.yml")
        self.assertIn('PLIST="build/Claude Latch.app/Contents/Info.plist"', workflow)
        self.assertIn("--title \"Claude Latch 账号环境守卫 ${VERSION}\"", workflow)

    def test_swift_ui_uses_short_and_full_names(self):
        swift = read("app/main.swift")
        self.assertIn("window.title = \"Claude Latch 账号环境守卫\"", swift)
        self.assertIn('Text("Claude Latch")', swift)
        self.assertIn('Text("账号环境守卫")', swift)
        self.assertIn('Button("退出 Claude Latch")', swift)
        self.assertIn("Claude Latch 账号环境守卫", swift)
        for stale in ("Claude 环境检查器", "Claude 切换器"):
            self.assertNotIn(stale, swift)

    def test_docs_and_web_lead_with_new_brand(self):
        zh = read("README.md")
        en = read("README.en.md")
        self.assertIn("# Claude Latch 账号环境守卫\n", zh)
        self.assertIn("# Claude Latch — Account Environment Guard\n", en)
        self.assertNotIn("**账号环境守卫", zh)
        self.assertNotIn("**Account Environment Guard", en)
        for rel in ("README.md", "README.en.md"):
            text = read(rel)
            self.assertIn("Claude Latch.app", text)
            self.assertIn("huanfine", text)
            self.assertIn("github.com/huanfine/claude-latch", text)
            self.assertNotIn("github.com/huanfine/claude-switcher", text)
        self.assertIn(FULL, zh)
        self.assertIn(FULL, read("docs/README.md"))
        html = read("docs/index.html")
        self.assertIn("<title>Claude Latch · 账号环境守卫</title>", html)
        self.assertIn('<h1 class="brand-title">Claude Latch</h1>', html)
        self.assertIn(FULL, html)
        self.assertNotIn("Claude 环境检测", html)
        js = read("docs/app.js")
        self.assertIn("Claude Latch · 2026", js)

    def test_cross_platform_user_facing_names(self):
        self.assertIn("# Claude Latch 账号环境守卫 · Windows 版", read("windows/README.md"))
        self.assertIn("# Claude Latch 账号环境守卫 · Linux 版", read("linux/README.md"))
        win_installer = read("windows/install.ps1")
        self.assertIn("Claude Latch", win_installer)
        self.assertIn(r"Desktop\Claude Latch.lnk", win_installer)
        win_ui = read("windows/SwitcherUI.ps1")
        self.assertIn('Title="Claude Latch 账号环境守卫"', win_ui)
        self.assertIn('Text="Claude Latch"', win_ui)
        self.assertIn("Claude Latch 账号环境守卫", read("linux/claude-switch.sh"))

    def test_license_is_commercial(self):
        license_text = read("LICENSE")
        self.assertIn("Claude Latch Commercial License", license_text)
        self.assertIn("All rights reserved", license_text)
        self.assertIn("Free Evaluation License", license_text)
        self.assertIn("Commercial Use Requires Written Authorization", license_text)
        self.assertIn("No Modification or Derivative Works", license_text)
        self.assertNotIn("GNU AFFERO GENERAL PUBLIC LICENSE", license_text)
        for rel in ("README.md", "README.en.md"):
            text = read(rel)
            self.assertIn("License: Commercial", text)
            self.assertIn("Claude Latch Commercial License", text)
            self.assertIn("THIRD_PARTY_NOTICES.md", text)
        self.assertIn("MIT License", read("THIRD_PARTY_NOTICES.md"))
        self.assertIn("Claude Switcher Contributors", read("THIRD_PARTY_NOTICES.md"))
        self.assertIn("Claude Latch Commercial License", read("docs/index.html"))

    def test_technical_identifiers_stay_compatible(self):
        core = read("core/claude-switch.sh")
        self.assertIn('APP_BUNDLE_NAME="Claude Latch.app"', core)
        self.assertIn('"Claude 环境检查器.app"', core)
        self.assertIn('"ClaudeSwitcher.app"', core)
        self.assertIn('bundle id', read("README.md").lower())
        self.assertIn("local.claude-switcher", read("installer/安装.command"))
        self.assertIn("huanfine/claude-latch", core)
        self.assertIn("ClaudeSwitcher", read("app/main.swift"))


if __name__ == "__main__":
    unittest.main()
