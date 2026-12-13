"""Claude Duet 作为「受管客户端」的契约。

2026-12-13 实测背景（这决定了下限，别把它当可调项）：

- Duet 是 2026-10 上线的独立 App，bundle id `com.anthropic.aibo.macOS`，
  可执行名 **Aibo**，和桌面版共用同一个 claude.ai 账号；
- 它的 profile 在 `~/Library/Group Containers/Q6L2SF6YDW.com.anthropic.aibo.macOS.v2`，
  用户态读写是 Operation not permitted（App Group 保护），Cookies 的 Safe Storage
  密钥又在独立 keychain access group —— **归档不成 A–H 槽位**；
- 所以它只做三件事：认出来、切号时退出、代理掉了被保镖停掉。

这组用例守的是两条底线：
1. `duet_running` 不许并进 `claude_running` —— Duet 是常驻后台客户端，并进去会让
   `node_gate` 永久判「Claude 正在运行」，节点门禁与切号门禁一起失效；
2. 匹配不许退化成一整条路径 —— Anthropic 内部代号是 Aibo，可执行名和 App 目录名
   随时可能不一致，两条腿缺一条就会在某个版本上静默失联。
"""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "core/claude-switch.sh"
BODYGUARD = ROOT / "daemons/claude-bodyguard.sh"
APP = ROOT / "app/main.swift"


def core_text():
    return SOURCE.read_text(encoding="utf-8")


def helper(name):
    """取出函数定义原文。单行写法的也要认得（和 test_watch.py 同一套规则）。"""
    text = core_text()
    one = re.search(r"(?m)^" + name + r"\(\) \{[^\n]*\}$", text)
    if one:
        return one.group(0)
    multi = re.search(r"(?ms)^" + name + r"\(\) \{\n.*?^\}", text)
    if not multi:
        raise AssertionError("找不到函数 " + name)
    return multi.group(0)


class DuetProbeContractTests(unittest.TestCase):
    def test_core_defines_both_probe_legs(self):
        text = core_text()
        self.assertIn('DUET_APP_DIR="Claude Duet.app/Contents/MacOS/"', text)
        body = helper("duet_running")
        # 两条腿：App 目录 + 可执行名。
        self.assertIn('pgrep -f "$DUET_APP_DIR"', body)
        self.assertIn("pgrep -x Aibo", body)

    def test_duet_is_not_folded_into_claude_running(self):
        """并进 claude_running 会让节点门禁永久失效 —— 这是设计约束，不是风格问题。"""
        body = helper("claude_running")
        self.assertNotIn("duet", body.lower())

    def test_quit_duet_never_touches_the_desktop_app(self):
        """退 Duet 不能顺手把桌面版杀了：两者的循环与失败语义是分开的。"""
        body = helper("quit_duet")
        self.assertNotIn("Claude.app/Contents/MacOS/Claude", body)
        # 必须有升级信号：AppleScript quit 对常驻客户端不一定生效。
        self.assertIn("-TERM", body)
        self.assertIn("-KILL", body)

    def test_switch_quits_duet_before_claude(self):
        """顺序有实际后果：Duet 退不掉时提前中止，Claude 还开着，用户损失最小。"""
        body = helper("switch_to")
        # 按调用形态定位，别按裸词 —— 注释里也写着这两个名字。
        self.assertLess(body.index("quit_duet ||"), body.index("quit_claude ||"))

    def test_abort_when_duet_refuses_to_quit(self):
        body = helper("switch_to")
        line = [l for l in body.splitlines() if "quit_duet ||" in l]
        self.assertTrue(line, "quit_duet 失败必须中止切换，不能带着旧账号会话换槽位")
        self.assertIn("FAIL", line[0])

    def test_cutoff_reports_duet_on_its_own_line(self):
        """KILLSTATE 不许加第三段：老界面按段数判断，多一段会把 was/still 一起丢掉。"""
        body = helper("stop_claude_now")
        self.assertIn('echo "KILLSTATE:$was:$still"', body)
        self.assertIn('echo "DUETSTATE:$duet"', body)
        self.assertNotIn('KILLSTATE:$was:$still:$duet', body)

    def test_bodyguard_covers_duet(self):
        text = BODYGUARD.read_text(encoding="utf-8")
        self.assertIn("Claude Duet.app/Contents/MacOS/", text)
        self.assertIn("pgrep -x Aibo", text)
        self.assertNotIn("/Applications/Claude Duet.app", text)

    def test_app_tracks_duet_by_bundle_id(self):
        text = APP.read_text(encoding="utf-8")
        start = text.index("static func isDuetRunning()")
        rest = text[start:]
        end = rest.find("\n    }\n")
        body = rest[:end] if end > 0 else rest
        self.assertIn("com.anthropic.aibo.macOS", body)
        # 不许靠 CLI 轮询：Duet 是 GUI App，启停有系统通知，轮询只是多 fork 进程。
        self.assertNotIn("claudeCLIRunning", body)

    def test_app_shows_duet_when_installed_not_only_when_running(self):
        """装了就要有一格，两态都写出来。

        原来只在 `duetRunning` 为真时显示，结果「装着 Duet 但手动关掉」的用户
        整格都看不到，会以为这个能力不存在（2026-12-13 实测反馈）。判据要说
        「装没装」，不是「跑没跑」。
        """
        text = APP.read_text(encoding="utf-8")
        self.assertIn("static func isDuetInstalled()", text)
        start = text.index("if vm.duetInstalled {")
        body = text[start:start + 600]
        self.assertIn("Duet 运行中", body)
        self.assertIn("Duet 未启动", body)

    def test_every_switch_test_stubs_quit_duet(self):
        """机械守卫：跑 switch_to 的用例必须 stub quit_duet。

        switch_to 现在会先退 Duet。哪个用例忘了 stub，跑测试时就会拿着**用户
        本机**的 Duet 去 pkill —— 这是在门禁里替人关应用，比测试红更糟。
        靠人记不可靠，所以在这里钉死；新增用例漏 stub 会让整组测试直接红。
        """
        offenders = []
        for path in (ROOT / "tests").glob("test_*.py"):
            if path.name == Path(__file__).name:
                continue
            text = path.read_text(encoding="utf-8")
            if "switch_to" in text and "quit_duet" not in text:
                offenders.append(path.name)
        self.assertEqual(offenders, [], "这些用例会真的去 pkill 本机的 Claude Duet：" + str(offenders))


class DuetProbeBehaviourTests(unittest.TestCase):
    """把真实 pgrep 换成受控 stub —— 本机开着 Duet，不能让用例依赖它。"""

    TEMPLATE = r"""
DUET_APP_DIR="Claude Duet.app/Contents/MacOS/"
FAKE_DIR=%(dir)d
FAKE_NAME=%(name)d
pgrep() {
    case "$*" in
        "-f Claude Duet.app/Contents/MacOS/") [ "$FAKE_DIR" = 1 ] && return 0 || return 1 ;;
        "-x Aibo") [ "$FAKE_NAME" = 1 ] && return 0 || return 1 ;;
        *) return 1 ;;
    esac
}
%(fn)s
duet_running && echo RUNNING || echo IDLE
"""

    def probe(self, fake_dir, fake_name):
        src = self.TEMPLATE % {"dir": fake_dir, "name": fake_name,
                               "fn": helper("duet_running")}
        run = subprocess.run(["/bin/bash", "-c", src], text=True,
                             capture_output=True, timeout=20,
                             env=dict(os.environ, LC_ALL="C"))
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout.strip()

    def test_app_directory_leg_hits(self):
        self.assertEqual(self.probe(1, 0), "RUNNING")

    def test_executable_name_leg_hits_when_directory_renamed(self):
        """App 目录被改名（Aibo 才是内部代号）时，可执行名这条腿要兜住。"""
        self.assertEqual(self.probe(0, 1), "RUNNING")

    def test_negative_control_desktop_app_is_not_duet(self):
        """负例：只有 Claude.app 在跑时，绝不能说 Duet 在跑。"""
        self.assertEqual(self.probe(0, 0), "IDLE")


class QuitDuetBehaviourTests(unittest.TestCase):
    TEMPLATE = r"""
DUET_APP_DIR="Claude Duet.app/Contents/MacOS/"
N=0
ALIVE_UNTIL=%(alive_until)d
CALLS="%(tmp)s/calls"
duet_running() { N=$((N+1)); [ "$N" -le "$ALIVE_UNTIL" ]; }
osascript() { printf 'osascript %%s\n' "$*" >>"$CALLS"; return 0; }
pkill() { printf 'pkill %%s\n' "$*" >>"$CALLS"; return 0; }
sleep() { :; }
%(fn)s
quit_duet; echo "rc=$?"
"""

    def run_quit(self, alive_until):
        with tempfile.TemporaryDirectory() as tmp:
            src = self.TEMPLATE % {"alive_until": alive_until, "tmp": tmp,
                                   "fn": helper("quit_duet")}
            run = subprocess.run(["/bin/bash", "-c", src], text=True,
                                 capture_output=True, timeout=30,
                                 env=dict(os.environ, LC_ALL="C"))
            calls = Path(tmp, "calls")
            text = calls.read_text(encoding="utf-8") if calls.exists() else ""
        return run, text

    def test_polite_quit_does_not_signal(self):
        """第二次探测就发现退了 —— 不该再发任何信号。"""
        run, calls = self.run_quit(1)
        self.assertIn("rc=0", run.stdout)
        self.assertIn("osascript", calls)
        self.assertNotIn("pkill", calls)

    def test_hung_client_escalates_and_reports_failure(self):
        """一直不退 → TERM → KILL，且 rc 必须非零 —— 不能假装退干净了。"""
        run, calls = self.run_quit(99)
        self.assertIn("rc=1", run.stdout)
        self.assertIn("pkill -TERM", calls)
        self.assertIn("pkill -KILL", calls)


if __name__ == "__main__":
    unittest.main()
