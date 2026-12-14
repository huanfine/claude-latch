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

    def test_curl_plain_drops_the_exit_codes(self):
        """用户看得见的那半句只留人话,退出码归日志。

        2026-12-14 屏上写的是「系统代理腿三次失败 · curl:35/35/35(TLS 握手失败)」,
        用户问「触头探测这个是什么鬼」。原因会进横幅、系统通知和异常清单,
        所以它必须是一句人话 —— 三个 35 对排查有用,对读它的人没有用。
        """
        script = (extract("watch_curl_why") + "\n" + extract("watch_curl_plain") + "\n"
                  + 'watch_curl_plain 35 35 35; echo "|end"\n'
                  + 'watch_curl_plain 7 28 28; echo "|end"\n'
                  + 'watch_curl_plain 0 0 0; echo "[quiet]"\n')
        out = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
        self.assertIn("TLS 握手失败|end", out.stdout)
        self.assertIn("连不上本地代理端口/超时|end", out.stdout)
        # 同一个原因说两遍同样不行(35/35/35 只该出现一次「TLS 握手失败」)。
        self.assertEqual(out.stdout.count("TLS 握手失败"), 1)
        self.assertNotIn("curl:", out.stdout, "退出码属于日志")
        self.assertIn("[quiet]", out.stdout)

    def test_claude_crosscheck_is_the_same_leg_not_the_kernel(self):
        """「Claude 通道可达」这一问必须走同一条腿、同一种传输。

        它和内核那条腿(exemption)是两件事:内核腿是 `/proxies/<出口>/delay`,
        走 unix socket、明文 HTTP、不经系统代理;这里仍是普通 HTTPS,
        目标换成 Claude 真正在连的地址。判据从「一个无关的测速目标」换成
        「Claude 的两条真实通道」—— 这不是放宽,是换对了被保护的对象。
        """
        body = code_lines(function_body("watch_probe_claude"))
        self.assertIn("curl", body)
        self.assertNotIn("--noproxy", body, "和 trace 那条腿一样,不经额外代理参数")
        self.assertNotIn("/delay", body, "内核 API 是另一条通道,不是这条判据")
        self.assertIn("WATCH_CLAUDE_URLS", body, "地址由判据区的变量给,不写死在函数里")
        # 只握手:4xx 也算通。--fail 会让 403/404 变成「断」,反而更爱误熔断。
        self.assertNotIn("--fail", body)

    def test_claude_crosscheck_runs_between_the_probes_and_the_kernel(self):
        cycle = code_lines(function_body("watch_cycle"))
        i_claude = cycle.index("watch_probe_claude")
        i_kernel = cycle.index("watch_exit_alive")
        self.assertLess(i_claude, i_kernel,
                        "先问 Claude 通道,再拿内核腿解释原因")
        self.assertIn('"${WATCH_CLAUDE_PROBE:-1}" = "1"', cycle,
                      "要有开关,测试与排障时能关掉")
        tail = cycle[i_claude:i_kernel]
        self.assertIn("return 0", tail, "Claude 通道可达 = 出口没断,这一轮不计失败")

    def test_fuse_reason_is_plain_language(self):
        """`WATCH_MISS_REASON` 是给用户看的:不许带退出码,也不许写「腿」。"""
        body = code_lines(function_body("watch_cycle"))
        fail = body.split("watch_exit_alive", 1)[1].split("key=$(ip_key", 1)[0]
        reasons = [line.strip() for line in fail.splitlines()
                   if line.strip().startswith("WATCH_MISS_REASON=")]
        self.assertEqual(len(reasons), 3, "内核可达/内核不可达/接口不可用三种结局各要一句")
        for line in reasons:
            self.assertIn("${plain}", line, "要用翻译过的原因:%s" % line)
            self.assertNotIn("${note}", line, "curl 退出码只进日志:%s" % line)
            self.assertNotIn("curl", line, line)
            self.assertNotIn("腿", line, "「腿」是内部黑话:%s" % line)
        # 日志那一半仍然要带退出码 —— 否则排查时又只剩一句空话。
        self.assertIn('watch_log "判定断:系统代理腿三次失败${note}', fail)

    def test_fuse_message_reads_as_a_sentence(self):
        """「出口探测确认失败 1 轮:…」是黑话,换成「出口连不上 · …」。"""
        body = code_lines(function_body("watch"))
        self.assertNotIn("出口探测确认失败", body)
        self.assertIn('"出口连不上 · ${WATCH_MISS_REASON', body)

    def test_heartbeat_survives_a_slow_round(self):
        """心跳必须在长步骤**开始前**也吐一次。

        加第三探之后一轮最坏 35s(三探 26s + 内核两腿 9s),而界面原来 26s 就报
        「巡检失联」—— 巡检好好跑着,屏幕上一片红(2026-12-14 用户截图)。
        只加长阈值治标:整轮 `check` 时长没有上限。所以要两头都做:
        这里要求心跳落在每个长步骤之前,那边要求阈值盖得住单个步骤。
        """
        body = code_lines(function_body("watch"))
        self.assertGreaterEqual(body.count('echo "BEAT:'), 3,
                                "循环开头 / 整轮检查之前 / 落地之后")
        self.assertLess(body.index('echo "BEAT:'), body.index("watch_cycle"),
                        "第一拍要出现在探测之前")
        at_check = body.index('"$0" check')
        before = body.rindex('echo "BEAT:', 0, at_check)
        self.assertLess(at_check - before, 400, "整轮检查前那一拍离得太远,等于没有")


class WatchCycleBehaviourTests(unittest.TestCase):
    """真跑 watch_cycle,把 curl 与内核通道换成桩。

    curl_seq / kernel_seq 是按调用顺序喂的返回值:空串 = 这一次失败。
    用来验证「先复检、再问内核、内核补一刀」这个顺序真的存在,而不是只写在注释里。
    """

    def run_cycle(self, ip="", kernel="", curl_seq=None, kernel_seq=None,
                  watch_k4="v4:old", claude_rc="0"):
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
            'WATCH_CLAUDE_PROBE=1; WATCH_CLAUDE_TIMEOUT=6\n'
            'WATCH_CLAUDE_URLS="https://bridge.claudeusercontent.com https://api.anthropic.com"\n'
            'WATCH_CLAUDE_RC="' + claude_rc + '"\n'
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
            # Claude 通道桩:计数单独一笔,用来断言「抖动轮根本不问它」。\n'
            'watch_probe_claude() { bump claudecall >/dev/null; return "$WATCH_CLAUDE_RC"; }\n'
            'watch_exit_alive() { local n v; n=$(bump kernel); v=$(nth "$KERNEL_SEQ" "$n");\n'
            '                     [ -n "$v" ] || return 1; echo "$v"; }\n'
            + extract("watch_probe_ip") + "\n"
            + extract("watch_cycle") + "\n"
            + 'watch_cycle; echo "RC=$? CURLS=$(cat "$TD/curl" 2>/dev/null || echo 0)"\n'
            + 'echo "KERNELS=$(cat "$TD/kernel" 2>/dev/null || echo 0)"\n'
            + 'echo "CLAUDECALLS=$(cat "$TD/claudecall" 2>/dev/null || echo 0)"\n'
        )
        out = subprocess.run(["/bin/bash", "-c", script],
                             capture_output=True, text=True)
        rc = re.search(r"RC=(\d+) CURLS=(\d+)", out.stdout)
        kn = re.search(r"KERNELS=(\d+)", out.stdout)
        cc = re.search(r"CLAUDECALLS=(\d+)", out.stdout)
        self.assertIsNotNone(rc, out.stdout + out.stderr)
        self.assertIsNotNone(kn, out.stdout + out.stderr)
        self.assertIsNotNone(cc, out.stdout + out.stderr)
        return (int(rc.group(1)), int(rc.group(2)), int(kn.group(1)),
                int(cc.group(1))), out.stderr

    def test_live_kernel_does_not_exempt_a_failure(self):
        """内核腿还通也不能豁免 —— Claude 自己走的就是系统代理那条腿。

        v1.8.28 在这里 return 0(「不计失败」),实测把真故障免掉了:Claude 日志
        `dialling wss://bridge... through the system's https proxy`。
        """
        (rc, curls, kernels, _), err = self.run_cycle(ip="", kernel="257", claude_rc="1")
        self.assertEqual(rc, 2, "系统代理腿三次都断就是断,不许豁免")
        self.assertEqual(curls, 3, "三次都失败才该去问内核")
        self.assertEqual(kernels, 1)
        self.assertIn("内核通道可达", err)

    def test_one_curl_blip_is_retried_before_the_kernel(self):
        """复检成功就是抖动:不该花钱问内核,更不该停。"""
        (rc, curls, kernels, _), err = self.run_cycle(curl_seq=["", "66.17.65.38"],
                                                   kernel_seq=[],
                                                   watch_k4="v4:66.17.65.38")
        self.assertEqual(rc, 0)
        self.assertEqual(curls, 2)
        self.assertEqual(kernels, 0, "复检通过就不该碰内核通道")
        self.assertNotIn("内核通道", err)

    def test_kernel_second_shot_only_refines_the_reason(self):
        """内核补刀通了也照样停,但它把原因写准(「代理配置挂了」不是「节点死了」)。"""
        (rc, _, kernels, _), err = self.run_cycle(curl_seq=["", "", ""],
                                               kernel_seq=["", "255"], claude_rc="1")
        self.assertEqual(rc, 2)
        self.assertEqual(kernels, 2)
        self.assertIn("255", err)

    def test_three_empty_probes_are_a_confirmed_outage(self):
        (rc, curls, kernels, _), _ = self.run_cycle(curl_seq=["", "", ""],
                                                 kernel_seq=["", ""], claude_rc="1")
        self.assertEqual(rc, 2)
        self.assertEqual((curls, kernels), (3, 2))

    def test_third_probe_clears_a_self_healing_blip(self):
        """前两探同处一个 1~2 秒 TLS 微窗口、第三探(隔 3 秒)通了 = 抖动,不熔断。

        2026-12-14 的真事:两探相隔 1 秒,`curl:35/35(TLS 握手失败)`,熔断并撤掉守护;
        紧接着 2 秒间隔连测 12 次全通。第三探就是为这种窗口加的。
        """
        (rc, curls, kernels, _), _ = self.run_cycle(curl_seq=["", "", "1.2.3.4"],
                                                 kernel_seq=[],
                                                 watch_k4="v4:1.2.3.4")
        self.assertEqual(rc, 0, "第三探通了就不该判断")
        self.assertEqual(curls, 3)
        self.assertEqual(kernels, 0, "既然后来通了,更不该去问内核")

    def test_claude_channels_are_asked_before_calling_it_an_outage(self):
        """三次 trace 全空,但 Claude 自己的通道连得上 = 出口没断。

        2026-12-14 实测:cloudflare trace 的 TLS 握手成段失败(rc=35)时,同一瞬间
        经同一出口的 apple/明文 HTTP 都通;另一段里 api.anthropic.com 6s 超时,
        而 trace 与 bridge 都通。每个目标各有各的抖动,拿一个跟 Claude 无关的目标
        当唯一判据,熔断掐掉的是用户正在用的会话。
        """
        (rc, curls, kernels, claude), err = self.run_cycle(curl_seq=["", "", ""],
                                                           kernel_seq=[], claude_rc="0")
        self.assertEqual(rc, 0, "Claude 通道可达就不是断")
        self.assertEqual(curls, 3)
        self.assertEqual(claude, 1, "判死之前必须问一次 Claude 通道")
        self.assertEqual(kernels, 0, "既然出口是通的,更不该去问内核")
        self.assertIn("出口没断", err)

    def test_claude_channels_down_too_is_still_an_outage(self):
        """trace 三空 + Claude 两条通道都不通 = 确认的断,内核腿照旧只解释原因。"""
        (rc, _, kernels, claude), err = self.run_cycle(curl_seq=["", "", ""],
                                                       kernel_seq=["257"],
                                                       claude_rc="1")
        self.assertEqual(rc, 2)
        self.assertEqual(claude, 1)
        self.assertEqual(kernels, 1)
        self.assertIn("内核通道可达", err)

    def test_a_blip_round_never_asks_the_claude_channels(self):
        """复检/第三探通了就结束,不该顺手多打两个请求。"""
        (rc, curls, kernels, claude), _ = self.run_cycle(curl_seq=["", "1.2.3.4"],
                                                         kernel_seq=[], watch_k4="v4:1.2.3.4")
        self.assertEqual(rc, 0)
        self.assertEqual(claude, 0, "抖动轮不该问 Claude 通道")

    def test_live_kernel_does_not_hide_a_real_ip_change(self):
        (rc, _, _, _), _ = self.run_cycle(curl_seq=["1.2.3.4"], kernel_seq=[])
        self.assertEqual(rc, 1)

    def test_unchanged_ip_stays_ok(self):
        (rc, _, _, _), _ = self.run_cycle(curl_seq=["old"], kernel_seq=[])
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
