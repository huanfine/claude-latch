"""出口探测双通道的回归测试。

这一项存在的理由:12-14 一天 5 次熔断,其中 3 次是「出口探测连续 3 次失败」。
`~/.claude-switcher/watch.log` 同一时刻的出口审计是 `ip=66.17.65.38 loc=US`,
节点巡检也报 303ms —— 出口根本没断。断的是探测走的那条腿:
curl 经系统代理 127.0.0.1:7897,Verge 刷 /system-proxy 的那条 PUT 有 2s 上限,
超时期间探测拿不到 ip,而 TUN 与节点都活着。

所以断言两件事:
1. 系统代理那条腿失败后必须再问内核一次(内核自己连节点,不经系统代理);
2. 判据参数不许再写死在循环里 —— 窗口要对齐代理组自己的自愈窗口。
"""
import os
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "core" / "claude-switch.sh"
TEXT = SCRIPT.read_text(encoding="utf-8")


def extract(name, text=None):
    text = text if text is not None else TEXT
    match = re.search(r"(?ms)^%s\(\) \{\n.*?^\}" % re.escape(name), text)
    if match is None:
        raise AssertionError("找不到函数 %s" % name)
    return match.group(0)


def function_body(name):
    src = extract(name)
    return src[src.index("{\n") + 1:src.rindex("}")]


def code_lines(text):
    """去掉注释行:注释里提到旧写法不算实现。"""
    return "\n".join(line for line in text.splitlines()
                     if not line.lstrip().startswith("#"))


class WatchProbeContractTests(unittest.TestCase):
    def test_probe_timeout_is_a_param_not_a_literal(self):
        body = code_lines(function_body("watch_cycle"))
        self.assertIn("WATCH_PROBE_TIMEOUT", body)
        self.assertNotRegex(body, r"--max-time\s+6\b")

    def test_miss_limit_is_a_param_not_a_literal(self):
        body = code_lines(function_body("watch"))
        self.assertIn("WATCH_MISS_LIMIT", body)
        self.assertNotRegex(body, r'"\$miss"\s+-ge\s+3\b')

    def test_watch_cycle_asks_kernel_before_counting_a_miss(self):
        body = code_lines(function_body("watch_cycle"))
        # 采不到 ip 的分支里必须先有内核确认,再 return 2。
        gap = body.split("watch_exit_alive", 1)
        self.assertEqual(len(gap), 2, "watch_cycle 没有问内核通道")
        self.assertIn("return 2", gap[1], "内核确认之后没有保留「两条腿都断」的失败返回")
        # 不计失败的那条返回必须在问内核之后。
        self.assertIn("return 0", gap[1].split("return 2", 1)[0])

    def test_kernel_leg_goes_through_the_kernel_api(self):
        body = code_lines(function_body("watch_exit_alive"))
        # 内核通道的意义就是「不经系统代理」:它必须打 /proxies/<出口>/delay,
        # 而不是自己再 curl 一次 trace(那样两条腿就退化成同一条)。
        self.assertIn("/delay", body)
        self.assertNotIn("cdn-cgi/trace", body)

    def test_kernel_leg_follows_now_instead_of_hardcoding_the_exit(self):
        body = code_lines(function_body("watch_exit_alive"))
        self.assertIn('"now"', body)
        self.assertNotRegex(body, r"固定IP")
        # 组名与测速地址都来自环境层/配置,不写进函数体。
        self.assertNotIn("generate_204", body)

    def test_kernel_leg_is_read_only(self):
        body = code_lines(function_body("watch_exit_alive"))
        for verb in ("PUT", "-X POST", "node_select", "node_select("):
            self.assertNotIn(verb, body)


class WatchCycleBehaviourTests(unittest.TestCase):
    """真跑 watch_cycle,把 curl 与内核通道换成桩。"""

    def run_cycle(self, ip, kernel, watch_k4="v4:old"):
        script = (
            'BASE="/tmp/claude-switcher-test"; CLASH_DIR="/nonexistent"\n'
            'PROXY_MODE=clash-verge\n'
            'DEFAULT_PROBE_URL="https://www.gstatic.com/generate_204"\n'
            'WATCH_PROBE_TIMEOUT=10\n'
            'WATCH_EXIT_TIMEOUT_MS=6000\n'
            'WATCH_K4="' + watch_k4 + '"; WATCH_K6=""; WATCH_STOP=""; WATCH_IP=""\n'
            'watch_log() { echo "LOG:$*" >&2; }\n'
            'ip_key() { echo "v4:$1"; }\n'
            'ip_show() { echo "${1#v4:}"; }\n'
            'curl() { if [ -n "' + ip + '" ]; then echo "ip=' + ip + '"; fi; return 0; }\n'
            'watch_exit_alive() {\n'
            '    [ -n "' + kernel + '" ] || return 1\n'
            '    echo "' + kernel + '"\n'
            '    return 0\n'
            '}\n'
            + extract("watch_cycle") + "\n"
            + "watch_cycle; echo RC=$?\n"
        )
        out = subprocess.run(["/bin/bash", "-c", script],
                             capture_output=True, text=True)
        rc = re.search(r"RC=(\d+)", out.stdout)
        self.assertIsNotNone(rc, out.stdout + out.stderr)
        return int(rc.group(1)), out.stderr

    def test_live_kernel_means_no_miss(self):
        # 场景 2 实测:系统代理指向死端口、内核通道 257ms → 本轮 rc=0。
        rc, err = self.run_cycle(ip="", kernel="257")
        self.assertEqual(rc, 0)
        self.assertIn("内核通道可达", err)

    def test_both_legs_down_still_counts_a_miss(self):
        rc, _ = self.run_cycle(ip="", kernel="")
        self.assertEqual(rc, 2)

    def test_live_kernel_does_not_hide_a_real_ip_change(self):
        rc, _ = self.run_cycle(ip="1.2.3.4", kernel="240")
        self.assertEqual(rc, 1)

    def test_unchanged_ip_stays_ok(self):
        rc, _ = self.run_cycle(ip="old", kernel="240")
        self.assertEqual(rc, 0)


class KernelLegDisabledTests(unittest.TestCase):
    def test_disabled_outside_clash_verge(self):
        # 别的客户端没有 mihomo 的控制接口:不许去试,直接判「这条腿不可用」。
        script = (
            'PROXY_MODE=surge; PROXY_GROUP=x; DEFAULT_PROBE_URL="y"\n'
            'WATCH_EXIT_TIMEOUT_MS=6000\n'
            'CLAUDE_SWITCHER_PYTHON=/usr/bin/python3\n'
            'curl() { echo "CALLED" >&2; return 0; }\n'
            'clash_sock() { echo "SHOULD-NOT-BE-CALLED" >&2; return 0; }\n'
            + extract("watch_exit_alive") + "\n"
            + "watch_exit_alive; echo RC=$?\n"
        )
        out = subprocess.run(["/bin/bash", "-c", script],
                             capture_output=True, text=True)
        self.assertIn("RC=1", out.stdout)
        self.assertNotIn("CALLED", out.stderr)
        self.assertNotIn("SHOULD-NOT-BE-CALLED", out.stderr)


if __name__ == "__main__":
    unittest.main()
