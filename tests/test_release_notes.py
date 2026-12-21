"""发布说明自动生成、文档同步门禁与文档链接回归。"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "release-notes.py"
RELEASE = ROOT / ".github" / "workflows" / "release.yml"
GATE = ROOT / "scripts" / "release-check.sh"


def run_notes(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


class ReleaseNotesTests(unittest.TestCase):
    def test_current_version_notes_include_section_and_install_footer(self):
        proc = run_notes("1.8.35-dev")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("IP 纯净度增加「网站对照」", proc.stdout)
        self.assertIn("ClaudeSwitcher-1.8.35-dev-macos-universal-full.dmg", proc.stdout)
        self.assertIn("SHA256SUMS-release.txt", proc.stdout)
        self.assertIn("docs/troubleshooting.md", proc.stdout)
        self.assertIn("Claude Latch 账号环境守卫", proc.stdout)
        self.assertIn("Claude Latch.app", proc.stdout)
        self.assertNotIn("## v1.8.34-dev", proc.stdout)

    def test_next_version_docs_entry_is_releasable(self):
        proc = run_notes("1.8.36-dev")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("文档体系系统优化", proc.stdout)
        self.assertIn("Release 说明自动取 CHANGELOG", proc.stdout)

    def test_v_prefix_and_section_boundary(self):
        changelog = (
            "# 变更记录\n\n"
            "## v2.0.0（2026-01-02）\n\n**新版本**\n- 一条更新\n\n"
            "## v1.9.0（2025-12-01）\n- 旧内容\n"
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "CHANGELOG.md"
            path.write_text(changelog, encoding="utf-8")
            proc = run_notes("v2.0.0", "--changelog", str(path))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("**新版本**", proc.stdout)
        self.assertIn("ClaudeSwitcher-2.0.0-macos-universal-full.dmg", proc.stdout)
        self.assertNotIn("旧内容", proc.stdout)

    def test_missing_version_section_fails(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "CHANGELOG.md"
            path.write_text("# 变更记录\n\n## v1.0.0\n- old\n", encoding="utf-8")
            proc = run_notes("9.9.9", "--changelog", str(path))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("缺少版本段落", proc.stderr)

    def test_empty_version_section_fails(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "CHANGELOG.md"
            path.write_text("# 变更记录\n\n## v1.0.0\n\n## v0.9.0\n- old\n", encoding="utf-8")
            proc = run_notes("1.0.0", "--changelog", str(path))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("段落为空", proc.stderr)

    def test_invalid_version_is_rejected(self):
        proc = run_notes("1.0.0; rm -rf /")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("非法版本号", proc.stderr)


class ReleaseWorkflowDocsTests(unittest.TestCase):
    def test_release_uses_changelog_notes_not_generated_only(self):
        workflow = RELEASE.read_text(encoding="utf-8")
        self.assertIn('python3 scripts/release-notes.py "$VERSION"', workflow)
        self.assertIn("--notes-file", workflow)
        self.assertIn('gh release edit "$TAG"', workflow)
        self.assertNotIn("--generate-notes", workflow)
        self.assertLess(
            workflow.index("Build release notes from CHANGELOG"),
            workflow.index("Publish release"),
        )

    def test_release_gate_checks_changelog_and_core_docs(self):
        gate = GATE.read_text(encoding="utf-8")
        self.assertIn('python3 scripts/release-notes.py "$VERSION"', gate)
        for doc in ("docs/README.md", "docs/ip-purity.md", "docs/troubleshooting.md", "docs/releasing.md"):
            self.assertIn(doc, gate)


class DocumentationSetTests(unittest.TestCase):
    KEY_DOCS = (
        "README.md",
        "README.en.md",
        "docs/README.md",
        "docs/ip-purity.md",
        "docs/releasing.md",
        "docs/troubleshooting.md",
    )

    def test_key_docs_exist_and_are_linked_from_readmes(self):
        for rel in self.KEY_DOCS:
            with self.subTest(file=rel):
                self.assertTrue((ROOT / rel).is_file(), f"缺少 {rel}")
        for name in ("README.md", "README.en.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            for target in ("docs/README.md", "docs/ip-purity.md", "docs/troubleshooting.md", "docs/releasing.md"):
                with self.subTest(file=name, target=target):
                    self.assertIn(target, text)

    def test_purity_docs_cover_cross_check_contract(self):
        text = (ROOT / "docs/ip-purity.md").read_text(encoding="utf-8")
        for needle in (
            "purity_sites",
            "open-purity-site",
            "purity-sites",
            "不抓取、不解析、不写回判定",
            "不继承系统浏览器 Cookies",
            "{ip}",
        ):
            self.assertIn(needle, text)

    def test_troubleshooting_has_cross_check_section(self):
        text = (ROOT / "docs/troubleshooting.md").read_text(encoding="utf-8")
        self.assertIn("## 10. 「网站对照」打不开或没有入口", text)
        self.assertIn("open-safe", text)

    def test_releasing_doc_states_docs_sync_and_release_notes_flow(self):
        text = (ROOT / "docs/releasing.md").read_text(encoding="utf-8")
        for needle in (
            "CHANGELOG.md",
            "README.md",
            "README.en.md",
            "scripts/release-notes.py",
            "scripts/release-check.sh",
            "打 tag、发布 Release",
        ):
            self.assertIn(needle, text)

    def test_readme_relative_markdown_links_resolve(self):
        link_re = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
        for rel in self.KEY_DOCS:
            path = ROOT / rel
            in_fence = False
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if line.strip().startswith("```"):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                for target in link_re.findall(line):
                    if target.startswith(("http://", "https://", "mailto:", "#")):
                        continue
                    local = target.split("#", 1)[0]
                    if not local:
                        continue
                    resolved = (path.parent / local).resolve()
                    with self.subTest(doc=rel, line=lineno, target=target):
                        self.assertTrue(
                            resolved.exists(),
                            f"{rel}:{lineno} 的相对链接不存在: {target}",
                        )


if __name__ == "__main__":
    unittest.main()