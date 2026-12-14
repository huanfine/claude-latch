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

    def test_miss_limit_default_is_strict(self):
        """判据不许跟着上游的自愈窗口走。

        用户原话:「Claude 封号是瞬时的」。代理组 30s×3=90s 是它愿意把请求押在
        坏路上的时长,不是我们的安全线;默认必须是「确认一轮就停」。
        """
        self.assertRegex(TEXT, r'(?m)^WATCH_MISS_LIMIT="\$\{WATCH_MISS_LIMIT:-1\}"')
        self.assertIn("${WATCH_MISS_LIMIT:-1}", code_lines(function_body("watch")))

    def test_probe_is_retried_before_any_tolerance(self):
        """误杀靠「快复检 + 双通道」压掉,不靠「多等几轮」。"""
        body = code_lines(function_body("watch_cycle"))
        self.assertGreaterEqual(body.count("watch_probe_ip "), 3)
        self.assertIn("WATCH_CONFIRM_GAP", body)

    def test_kernel_is_diagnosis_not_exemption(self):
        """问内核只为把原因写清楚;**问完之后不许 return 0**。

        这是 2026-12-14 事故的教训:内核可达被当成「没断」,把 Claude 真正在用的
        那条腿的失败免掉了。
        """
        body = code_lines(function_body("watch_cycle"))
        gap = body.split("watch_exit_alive", 1)
        self.assertEqual(len(gap), 2, "watch_cycle 没有问内核通道")
        # 只看失败分支(到采到 ip 之后为止):函数末尾那个 return 0 是「出口没变」的正常返回。
        fail_branch = gap[1].split('key=$(ip_key', 1)[0]
        self.assertIn("return 2", fail_branch, "内核确认之后没有保留「断」的判定")
        self.assertNotIn("return 0", fail_branch, "内核可达不许再豁免失败")
        self.assertIn("WATCH_MISS_REASON", fail_branch, "原因要写下来给熔断文案用")

    def test_fuse_message_carries_the_reason(self):
        body = code_lines(function_body("watch"))
        self.assertIn("WATCH_MISS_REASON", body, "熔断文案必须带上 watch_cycle 判出的原因")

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

    def test_probe_leg_hands_back_curl_exit(self):
        """`watch_probe_ip` 必须把 curl 的退出码带出来。

        原来写的是 `curl | sed | head`:管道状态是 head 的,curl 是超时(28)、
        连不上本地端口(7)还是 TLS 失败(35)全丢。2026-12-14 那几次熔断在日志里
        只剩「系统代理腿两次失败」,用户问「怎么回事」时没有证据可查。
        """
        probe = code_lines(function_body("watch_probe_ip"))
        self.assertNotIn("| sed", probe.split("body=")[0],
                         "curl 必须先把输出接住再解析,否则退出码被管道吞掉")
        self.assertIn('return "$rc"', probe, "要把 curl 的退出码返回给调用方")
        cycle = code_lines(function_body("watch_cycle"))
        self.assertIn("watch_curl_note", cycle,
                      "熔断原因要带上 curl 退出码,不能只写「失败」")

    def test_curl_note_names_the_failure(self):
        """退出码要翻成人话:28=超时、7=连不上本地端口。"""
        script = (extract("watch_curl_why") + "\n" + extract("watch_curl_note") + "\n"
                  + 'watch_curl_note 28 28 28; echo\n'
                  + 'watch_curl_note 7 28 28; echo\n'
                  + 'watch_curl_note 0 0 0; echo "[end]"\n')
        out = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
        self.assertIn("curl:28/28/28(超时)", out.stdout)
        self.assertIn("curl:7/28/28(连不上本地代理端口/超时)", out.stdout)
        # 两次都成功时不占字数:这条注解只解释失败。
        self.assertIn("[end]", out.stdout)
        self.assertNotIn("(通过但无 ip)/", out.stdout)


class WatchCycleBehaviourTests(unittest.TestCase):
    """真跑 watch_cycle,把 curl 与内核通道换成桩。

    curl_seq / kernel_seq 是按调用顺序喂的返回值:空串 = 这一次失败。
    用来验证「先复检、再问内核、内核补一刀」这个顺序真的存在,而不是只写在注释里。
    """

    def run_cycle(self, ip="", kernel="", curl_seq=None, kernel_seq=None,
                  watch_k4="v4:old"):
        curls = " ".join(curl_seq if curl_seq is not None else [ip])
        kernels = " ".join(kernel_seq if kernel_seq is not None else [kernel])
        # 计数器必须写在文件里:watch_probe_ip 把 curl 放在管道里跑(子壳),
        # 变量自增传不回父壳 —— 用变量记次数会永远读到第 0 次,测了个寂寞。
        script = (
            'TD=$(mktemp -d); trap "rm -rf $TD" EXIT\n'
            'BASE="/tmp/claude-switcher-test"; CLASH_DIR="/nonexistent"\n'
            'PROXY_MODE=clash-verge\n'
            'DEFAULT_PROBE_URL="https://www.gstatic.com/generate_204"\n'
            'WATCH_PROBE_TIMEOUT=10; WATCH_PROBE_RETRY_TIMEOUT=6\n'
            'WATCH_CONFIRM_GAP=0; WATCH_CONFIRM_GAP2=0; WATCH_EXIT_TIMEOUT_MS=6000; WATCH_EXIT_RETRY_MS=3000\n'
            'CURL_SEQ="' + curls + '"; KERNEL_SEQ="' + kernels + '"\n'
            'WATCH_K4="' + watch_k4 + '"; WATCH_K6=""; WATCH_STOP=""; WATCH_IP=""\n'
            'watch_log() { echo "LOG:$*" >&2; }\n'
            'ip_key() { echo "v4:$1"; }\n'
            'ip_show() { echo "${1#v4:}"; }\n'
            'nth() { echo "$1" | cut -d" " -f"$2"; }\n'
            'bump() { local n; n=$(cat "$TD/$1" 2>/dev/null || echo 0);\n'
            '         n=$((n + 1)); echo "$n" > "$TD/$1"; echo "$n"; }\n'
            'curl() { local n v; n=$(bump curl); v=$(nth "$CURL_SEQ" "$n");\n'
            '         [ -n "$v" ] && echo "ip=$v"; return 0; }\n'
            'watch_exit_alive() { local n v; n=$(bump kernel); v=$(nth "$KERNEL_SEQ" "$n");\n'
            '                     [ -n "$v" ] || return 1; echo "$v"; }\n'
            + extract("watch_probe_ip") + "\n"
            + extract("watch_cycle") + "\n"
            + 'watch_cycle; echo "RC=$? CURLS=$(cat "$TD/curl" 2>/dev/null || echo 0)"\n'
            + 'echo "KERNELS=$(cat "$TD/kernel" 2>/dev/null || echo 0)"\n'
        )
        out = subprocess.run(["/bin/bash", "-c", script],
                             capture_output=True, text=True)
        rc = re.search(r"RC=(\d+) CURLS=(\d+)", out.stdout)
        kn = re.search(r"KERNELS=(\d+)", out.stdout)
        self.assertIsNotNone(rc, out.stdout + out.stderr)
        self.assertIsNotNone(kn, out.stdout + out.stderr)
        return (int(rc.group(1)), int(rc.group(2)), int(kn.group(1))), out.stderr

    def test_live_kernel_does_not_exempt_a_failure(self):
        """内核腿还通也不能豁免 —— Claude 自己走的就是系统代理那条腿。

        v1.8.28 在这里 return 0(「不计失败」),实测把真故障免掉了:Claude 日志
        `dialling wss://bridge... through the system's https proxy`。
        """
        (rc, curls, kernels), err = self.run_cycle(ip="", kernel="257")
        self.assertEqual(rc, 2, "系统代理腿三次都断就是断,不许豁免")
        self.assertEqual(curls, 3, "三次都失败才该去问内核")
        self.assertEqual(kernels, 1)
        self.assertIn("内核通道可达", err)

    def test_one_curl_blip_is_retried_before_the_kernel(self):
        """复检成功就是抖动:不该花钱问内核,更不该停。"""
        (rc, curls, kernels), err = self.run_cycle(curl_seq=["", "66.17.65.38"],
                                                   kernel_seq=[],
                                                   watch_k4="v4:66.17.65.38")
        self.assertEqual(rc, 0)
        self.assertEqual(curls, 2)
        self.assertEqual(kernels, 0, "复检通过就不该碰内核通道")
        self.assertNotIn("内核通道", err)

    def test_kernel_second_shot_only_refines_the_reason(self):
        """内核补刀通了也照样停,但它把原因写准(「代理配置挂了」不是「节点死了」)。"""
        (rc, _, kernels), err = self.run_cycle(curl_seq=["", "", ""],
                                               kernel_seq=["", "255"])
        self.assertEqual(rc, 2)
        self.assertEqual(kernels, 2)
        self.assertIn("255", err)

    def test_three_empty_probes_are_a_confirmed_outage(self):
        (rc, curls, kernels), _ = self.run_cycle(curl_seq=["", "", ""],
                                                 kernel_seq=["", ""])
        self.assertEqual(rc, 2)
        self.assertEqual((curls, kernels), (3, 2))

    def test_third_probe_clears_a_self_healing_blip(self):
        """前两探同处一个 1~2 秒 TLS 微窗口、第三探(隔 3 秒)通了 = 抖动,不熔断。

        2026-12-14 的真事:两探相隔 1 秒,`curl:35/35(TLS 握手失败)`,熔断并撤掉守护;
        紧接着 2 秒间隔连测 12 次全通。第三探就是为这种窗口加的。
        """
        (rc, curls, kernels), _ = self.run_cycle(curl_seq=["", "", "1.2.3.4"],
                                                 kernel_seq=[],
                                                 watch_k4="v4:1.2.3.4")
        self.assertEqual(rc, 0, "第三探通了就不该判断")
        self.assertEqual(curls, 3)
        self.assertEqual(kernels, 0, "既然后来通了,更不该去问内核")

    def test_live_kernel_does_not_hide_a_real_ip_change(self):
        (rc, _, _), _ = self.run_cycle(curl_seq=["1.2.3.4"], kernel_seq=[])
        self.assertEqual(rc, 1)

    def test_unchanged_ip_stays_ok(self):
        (rc, _, _), _ = self.run_cycle(curl_seq=["old"], kernel_seq=[])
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


class LiveGuardContractTests(unittest.TestCase):
    """Claude 在跑时不许碰它的链路(2026-12-14 事故)。

    那天我在用户跑 Claude 的时候刷 root 守护、pkill App、对同一出口连做 24 次
    delay 测量、还把 858 项全量测试连跑三遍;会话被挤断,而检查 16 项全 ok ——
    出口 IP 没变,「出口一致」看不见「被挤」。闸门是这条纪律的唯一执行点。
    """

    GUARDED = ("drill", "fix", "node-apply", "restart-clash", "update", "update-app")

    def test_every_network_touching_command_is_gated(self):
        for name in self.GUARDED:
            self.assertRegex(
                TEXT, r"(?m)^\s*%s\)\s*[^\n]*live_guard" % re.escape(name),
                "%s 没有挂 live_guard:它会碰网络/守护" % name)

    def test_guard_refuses_when_claude_runs(self):
        body = code_lines(function_body("live_guard"))
        self.assertIn("claude_running", body)
        self.assertIn("CLAUDE_SWITCHER_ALLOW_LIVE", body)
        self.assertIn("SKIP:", body)

    def test_automatic_inspection_yields_while_claude_runs(self):
        body = code_lines(function_body("node_health"))
        self.assertIn("claude_running", body, "自动巡检没有在 Claude 运行时退让")
        self.assertIn("CLAUDE_SWITCHER_ALLOW_LIVE", body, "退让必须能被显式覆盖")

    def test_guard_allows_when_claude_is_absent(self):
        # 没在跑时必须放行,否则一键修复/更新会永久卡住。
        src = extract("live_guard")
        script = (
            'claude_running() { return 1; }\n'
            'CLAUDE_SWITCHER_ALLOW_LIVE=""; '
            + src + '\nlive_guard "测试"; echo rc=$?\n'
        )
        out = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
        self.assertIn("rc=0", out.stdout)
        self.assertNotIn("SKIP", out.stdout)


if __name__ == "__main__":
    unittest.main()
