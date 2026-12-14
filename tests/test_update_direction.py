"""update-check 的方向判别：远端真的更新了，还是本机领先远端（本地开发构建）。

背景（2026-12-14 实测循环）：
  开发机上 core 改动还没推送时 `update-check` 只做内容 diff，把「本机较新」也报成
  「发现新版本」。用户点更新 → 本地版被远端旧版盖回 / App 重启又把旧核心回灌 →
  下次检查还是「可更新」，永远收敛不了。

现在 `self_update_check_remote` 在内容不一致时判方向：
  - 本机核心 sha == update 通道记录（core-updated）→ 这份核心从远端装的，远端又变了 = 真有新版；
  - 否则比时间：本机核心 mtime 晚于 main 最近提交时间 → 本机领先，算 current；
  - Atom feed 取不到 → 退回旧行为（报可更新），宁可多问一次也不静默漏更。
这里用假 curl + 假 HOME 逐条钉住，不碰真实网络。
"""
import hashlib
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "core/claude-switch.sh"


def extract(name):
    text = CORE.read_text(encoding="utf-8")
    match = re.search(r"(?ms)^%s\(\) \{\n.*?^\}" % re.escape(name), text)
    if match is None:
        raise AssertionError("找不到函数 %s" % name)
    return match.group(0)


FAKE_CURL = r"""#!/bin/bash
out=""; url=""
while [ $# -gt 0 ]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    https://*) url="$1"; shift ;;
    -*) shift ;;
    *) shift ;;
  esac
done
[ -n "${CS_CALLS:-}" ] && printf '%s\n' "$url" >> "$CS_CALLS"
case "$url" in
  *core/claude-switch.sh)
    [ -f "${CS_REMOTE_CORE:-}" ] || exit 22
    cp "$CS_REMOTE_CORE" "$out" ;;
  *SHA256SUMS)
    [ -f "${CS_REMOTE_SUMS:-}" ] || exit 22
    cp "$CS_REMOTE_SUMS" "$out" ;;
  *commits/main.atom)
    [ -f "${CS_REMOTE_ATOM:-}" ] || exit 22
    cp "$CS_REMOTE_ATOM" "$out" ;;
  *) exit 22 ;;
esac
"""

ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="en-US">
  <id>tag:github.com,2008:/huanfine/claude-switcher/commits/main</id>
  <title>Recent Commits to claude-switcher:main</title>
  <updated>%s</updated>
  <entry>
    <id>tag:github.com,2008:Grit::Commit/deadbeef</id>
    <updated>%s</updated>
    <title>fixture</title>
  </entry>
</feed>
"""


class UpdateDirectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cs-upd-dir-")
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.bin = self.home / ".local/bin"
        self.base = self.home / ".claude-switcher"
        self.bin.mkdir(parents=True)
        self.base.mkdir(parents=True)
        self.fakebin = self.root / "fakebin"
        self.fakebin.mkdir()
        curl = self.fakebin / "curl"
        curl.write_text(FAKE_CURL, encoding="utf-8")
        curl.chmod(0o755)
        self.calls = self.root / "curl-calls"
        self.remote_core = self.root / "remote-core.sh"
        self.remote_sums = self.root / "SHA256SUMS"
        self.remote_atom = self.root / "main.atom"

    def tearDown(self):
        self.tmp.cleanup()

    def write_remote(self, content, atom_utc="2020-01-01T00:00:00Z"):
        data = content.encode("utf-8")
        self.remote_core.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        self.remote_sums.write_text(
            f"{digest}  core/claude-switch.sh\n", encoding="utf-8")
        self.remote_atom.write_text(ATOM % (atom_utc, atom_utc), encoding="utf-8")

    def install_local(self, content, mtime=None):
        path = self.bin / "claude-switch.sh"
        path.write_text(content, encoding="utf-8")
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def run_harness(self, extra=""):
        harness = "\n".join([
            "set -u",
            'export PATH="%s:/usr/bin:/bin:/usr/sbin:/sbin"' % self.fakebin,
            'BIN="%s"' % self.bin,
            'BASE="%s"' % self.base,
            'UPD_REPO="huanfine/claude-switcher"',
            'UPD_RAW="https://raw.githubusercontent.com/huanfine/claude-switcher/main/core/claude-switch.sh"',
            'UPD_SUMS="https://raw.githubusercontent.com/huanfine/claude-switcher/main/SHA256SUMS"',
            extract("write_core_updated_state"),
            extract("github_main_updated_epoch"),
            extract("self_update_check_remote"),
            extract("update_check"),
            'self_update() { self_update_check_remote; }',
            'app_self_update() { echo "OK:App 已是最新(1.0.0)"; }',
            extra,
        ])
        env = {
            "HOME": str(self.home),
            "CS_CALLS": str(self.calls),
            "CS_REMOTE_CORE": str(self.remote_core),
            "CS_REMOTE_SUMS": str(self.remote_sums),
            "CS_REMOTE_ATOM": str(self.remote_atom),
            "LC_ALL": "C",
        }
        return subprocess.run(["/bin/bash", "-c", harness], text=True,
                              capture_output=True, env=env, timeout=20)

    # ---- 方向判别 ----

    def test_equal_content_is_current_without_asking_for_commit_time(self):
        core = "#!/bin/bash\necho ok\n"
        self.write_remote(core)
        self.install_local(core)
        run = self.run_harness('self_update_check_remote; echo "rc=$?"')
        self.assertIn("OK:已是最新版本", run.stdout)
        self.assertIn("rc=0", run.stdout)
        urls = self.calls.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(urls), 2, "内容一致时不该多打 Atom 请求: %r" % urls)
        self.assertFalse(any("main.atom" in u for u in urls))

    def test_local_ahead_core_is_not_an_update(self):
        remote = "#!/bin/bash\necho remote\n"
        self.write_remote(remote, atom_utc="2020-01-01T00:00:00Z")
        self.install_local(remote + "\n# local dev (unpushed)\n",
                           mtime=2_000_000_000)  # 2033，晚于 2020 的远端提交
        run = self.run_harness(
            'self_update_check_remote; echo "rc=$?"; update_check; echo "update_rc=$?"')
        self.assertIn("OK:已是最新版本(本机核心较远端新)", run.stdout)
        self.assertIn("rc=0", run.stdout)
        self.assertIn("CORE_UPDATE=current", run.stdout)
        self.assertIn("CORE_NOTE=ahead", run.stdout)
        self.assertIn("UPDATE_AVAILABLE=0", run.stdout)
        self.assertIn("update_rc=0", run.stdout)

    def test_remote_newer_core_is_offered(self):
        remote = "#!/bin/bash\necho remote v2\n"
        self.write_remote(remote, atom_utc="2035-01-01T00:00:00Z")
        self.install_local("#!/bin/bash\necho old\n", mtime=1_700_000_000)
        run = self.run_harness(
            'self_update_check_remote; echo "rc=$?"; update_check; echo "update_rc=$?"')
        self.assertIn("INFO:发现新版本", run.stdout)
        self.assertIn("CORE_UPDATE=available", run.stdout)
        self.assertIn("CORE_NOTE=\n", run.stdout)
        self.assertIn("UPDATE_AVAILABLE=1", run.stdout)

    def test_core_installed_from_update_channel_treats_any_remote_change_as_new(self):
        """本机核心是 update 通道从远端装的（指纹对得上）：远端变了就是真有新版。

        这时即使本机 mtime 看上去更新（刚装完），也不能按「本地开发版领先」压掉更新。
        """
        remote = "#!/bin/bash\necho newer remote\n"
        self.write_remote(remote, atom_utc="2020-01-01T00:00:00Z")
        installed = "#!/bin/bash\necho last update\n"
        path = self.install_local(installed, mtime=2_000_000_000)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (self.base / "core-updated").write_text(
            "sha256=%s\nat=2026-12-14 12:00:00\n" % digest, encoding="utf-8")
        run = self.run_harness('self_update_check_remote; echo "rc=$?"')
        self.assertIn("INFO:发现新版本", run.stdout)
        self.assertNotIn("本机核心较远端新", run.stdout)

    def test_atom_unreachable_falls_back_to_offering_the_update(self):
        remote = "#!/bin/bash\necho remote\n"
        self.write_remote(remote)
        self.install_local(remote + "\n# local\n", mtime=2_000_000_000)
        self.remote_atom.unlink()
        run = self.run_harness('self_update_check_remote; echo "rc=$?"')
        self.assertIn("INFO:发现新版本", run.stdout,
                      "判不了方向时宁可多问一次，也不能静默漏更")

    def test_mismatched_marker_does_not_suppress_a_real_update(self):
        remote = "#!/bin/bash\necho newer\n"
        self.write_remote(remote, atom_utc="2035-01-01T00:00:00Z")
        self.install_local("#!/bin/bash\necho old\n", mtime=1_700_000_000)
        (self.base / "core-updated").write_text(
            "sha256=%s\nat=2026-12-14 12:00:00\n" % ("0" * 64), encoding="utf-8")
        run = self.run_harness("self_update_check_remote")
        self.assertIn("INFO:发现新版本", run.stdout)

    # ---- 状态写入 ----

    def test_write_core_updated_state_records_digest_and_rejects_junk(self):
        sha = "a" * 64
        run = self.run_harness('write_core_updated_state "%s"' % sha)
        self.assertEqual(run.returncode, 0, run.stderr)
        state = self.base / "core-updated"
        self.assertIn("sha256=" + sha, state.read_text(encoding="utf-8"))
        self.assertEqual(state.stat().st_mode & 0o777, 0o600)

        state.unlink()
        run = self.run_harness('write_core_updated_state "not-a-sha"')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertFalse(state.exists(), "非法指纹不得落盘")


if __name__ == "__main__":
    unittest.main()
