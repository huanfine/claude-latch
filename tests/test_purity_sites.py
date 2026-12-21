"""IP 纯净度对照站点（checks.json 的 purity_sites）与 open-purity-site 回归测试。

只使用临时 HOME、假 curl 与假浏览器；不访问网络、不启动真实浏览器。
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "core" / "claude-switch.sh"
DEFAULT_SITES = [
    {"name": "ip.net.coffee", "url": "https://ip.net.coffee/{ip}"},
    {"name": "ping0.cc", "url": "https://ping0.cc/ip/{ip}"},
    {"name": "scamalytics", "url": "https://scamalytics.com/ip/{ip}"},
    {"name": "ipinfo", "url": "https://ipinfo.io/{ip}"},
]


class PuritySitesConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.base = self.home / ".claude-switcher"
        self.base.mkdir(mode=0o700)
        self.checks = self.base / "checks.json"

    def support(self, *args):
        return subprocess.run(
            ["/bin/bash", str(SCRIPT), "_support", *args],
            env=dict(os.environ, HOME=str(self.home)),
            text=True, capture_output=True, timeout=20)

    def set_config(self, payload):
        return self.support("config-set", json.dumps(payload))

    def stored(self):
        return json.loads(self.checks.read_text(encoding="utf-8"))

    def test_fresh_install_has_builtin_default_sites(self):
        run = self.support("config-get")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        config = json.loads(run.stdout)
        self.assertEqual(config["purity_sites"], DEFAULT_SITES)

        listed = self.support("purity-sites")
        self.assertEqual(listed.returncode, 0, listed.stdout + listed.stderr)
        self.assertEqual(
            [line.split("\t", 1) for line in listed.stdout.splitlines()],
            [[site["name"], site["url"]] for site in DEFAULT_SITES])

        as_json = self.support("purity-sites", "--json")
        self.assertEqual(json.loads(as_json.stdout), DEFAULT_SITES)
        defaults = self.support("purity-sites", "--defaults")
        self.assertEqual(json.loads(defaults.stdout), DEFAULT_SITES)

    def test_custom_sites_round_trip_and_old_payload_preserves_them(self):
        custom = [
            {"name": "my-check", "url": "https://example.com/ip/{ip}"},
            {"name": "plain", "url": "http://example.org/check?q={ip}"},
        ]
        run = self.set_config({"disabled": [], "purity_sites": custom})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.stored()["purity_sites"], custom)

        # 旧版 App 的 payload 不认识 purity_sites：省略必须表示「这次不动」，
        # 而不是把它重置回默认列表。
        run = self.set_config({"disabled": ["DNS"]})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.stored()["purity_sites"], custom)
        self.assertEqual(self.stored()["disabled"], ["DNS"])

        # 新 App 显式写回 [] 才真的清空。
        run = self.set_config({"disabled": ["DNS"], "purity_sites": []})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.stored()["purity_sites"], [])

    def test_invalid_sites_are_rejected_without_touching_file(self):
        run = self.set_config({"disabled": [], "purity_sites": DEFAULT_SITES})
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        before = self.checks.read_text(encoding="utf-8")
        bad_lists = [
            "not-a-list",
            [{"name": "x"}],
            [{"name": "x", "url": "ftp://example.com/{ip}"}],
            [{"name": "x", "url": "HTTP://example.com/{ip}"}],
            [{"name": "x", "url": "javascript:alert(1)"}],
            [{"name": "x", "url": "https://example.com/{host}"}],
            [{"name": "x", "url": "https://example.com/{ip}/{foo}"}],
            [{"name": "x", "url": "https://example.com/ip {ip}"}],
            [{"name": "x", "url": "https://user:pass@example.com/{ip}"}],
            [{"name": "x", "url": "https://example.com/{ip}"},
             {"name": "y", "url": "https://example.com/{ip}"}],
            [{"name": "", "url": "https://example.com/{ip}"}],
            [{"name": "x" * 41, "url": "https://example.com/{ip}"}],
            [{"name": "bad\nname", "url": "https://example.com/{ip}"}],
            [{"name": "x", "url": "https://example.com/" + "a" * 500}],
            [{"name": f"n{i}", "url": f"https://example.com/{i}"} for i in range(13)],
            [{"name": "x", "url": "https:///no-host"}],
        ]
        for sites in bad_lists:
            with self.subTest(sites=sites):
                bad = self.set_config({"disabled": [], "purity_sites": sites})
                self.assertNotEqual(bad.returncode, 0, f"应拒绝: {sites!r}")
                self.assertEqual(self.checks.read_text(encoding="utf-8"), before)


@unittest.skipUnless(sys.platform == "darwin", "open-purity-site targets macOS")
class OpenPuritySiteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.base = self.home / ".claude-switcher"
        self.base.mkdir(parents=True, mode=0o700)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "chrome-args.log"

        self.curl = self.bin / "curl"
        self.curl.write_text(
            '#!/bin/bash\n'
            'case "$*" in *cdn-cgi/trace*)\n'
            '  if [ -n "$FAKE_IP" ]; then printf "fl=1\\nip=%s\\nloc=US\\n" "$FAKE_IP"; fi\n'
            '  exit 0 ;;\n'
            'esac\nexit 0\n',
            encoding="utf-8")
        self.curl.chmod(0o755)

        self.chrome = self.root / "fake-chrome"
        self.chrome.write_text(
            '#!/bin/bash\nprintf \'%s\\n\' "$@" > "$FAKE_LOG"\nsleep 0.2\n',
            encoding="utf-8")
        self.chrome.chmod(0o755)

    def core(self, *args, ip="203.0.113.7", extra_env=None):
        env = dict(
            os.environ,
            HOME=str(self.home),
            PATH=f"{self.bin}:{os.environ.get('PATH', '')}",
            CLAUDE_SWITCHER_CHROME=str(self.chrome),
            CLAUDE_SWITCHER_SKIP_NET_CHECK="1",
            FAKE_LOG=str(self.log),
            FAKE_IP=ip,
        )
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            ["/bin/bash", str(SCRIPT), *args],
            env=env, text=True, capture_output=True, timeout=30)

    def wait_for_args(self):
        deadline = time.time() + 5
        while not self.log.exists() and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(self.log.exists(), "假浏览器没有被调用")
        return self.log.read_text(encoding="utf-8").splitlines()

    def write_sites(self, sites):
        (self.base / "checks.json").write_text(
            json.dumps({"disabled": [], "purity_sites": sites}), encoding="utf-8")

    def test_builtin_site_name_substitutes_current_exit_ip(self):
        result = self.core("open-purity-site", "ping0.cc")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        args = self.wait_for_args()
        self.assertIn("https://ping0.cc/ip/203.0.113.7", args)

    def test_custom_site_substitutes_every_placeholder(self):
        self.write_sites([{"name": "mine", "url": "https://example.com/check/{ip}?again={ip}"}])
        result = self.core("open-purity-site", "mine")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        args = self.wait_for_args()
        self.assertIn("https://example.com/check/203.0.113.7?again=203.0.113.7", args)

    def test_raw_url_without_placeholder_opens_as_is(self):
        result = self.core("open-purity-site", "http://example.com/plain")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        args = self.wait_for_args()
        self.assertIn("http://example.com/plain", args)

    def test_unknown_name_and_bad_templates_are_rejected(self):
        for target, needle in (
            ("no-such-site", "没有名为"),
            ("https://example.com/{host}", "只支持 {ip}"),
            ("https://example.com/a b", "非法字符"),
            ("javascript:alert(1)", "没有名为"),
        ):
            with self.subTest(target=target):
                result = self.core("open-purity-site", target)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(needle, result.stdout)
        self.assertFalse(self.log.exists(), "非法目标不应启动浏览器")

    def test_missing_exit_ip_refuses_ip_template(self):
        result = self.core("open-purity-site", "ipinfo", ip="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("取不到当前出口 IP", result.stdout)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()