"""出口巡检熔断判据的回归测试。

判据的两次翻案:

1. 2026-12-14:一天 5 次熔断,其中 3 次是误杀 —— 用户态 curl 探针拿不到 ip,
   而 TUN 与节点都活着。当时加了「内核腿」,但只准它解释原因、不许它豁免失败。
2. 2026-12-16:03:34~03:44 本机 load 130~380、swap 用满,用户态 curl 三次全超时
   (rc=28),同一瞬间内核侧实测 269/627ms 可达、出口一直是 66.17.65.38;
   04:27 又是 claude.ai 单条生态探测 000(同时 api 回了 401 = 可达)把正在跑的
   会话熔断了。**安全判定建在会被饿死的用户态探针上,就会把活着的会话杀掉。**

现在的判据:
- 保护层实测(watch_guard_layer)是权威:内核侧固定节点可达、TUN 在线、系统代理
  指向本机端口、now 链钉在固定节点、置顶规则还在。任一失效 → 熔断。
- 出口 IP 采样(curl 三次)是证据层:采到 IP 就比基线;三次全空只交给保护层判,
  保护层完好就记证据、不熔断。
- 内核 API 自己也会偶发超时(实测 3 次里 1 次 5 秒 504),所以内核实测要隔 2 秒
  两轮确认;TUN/系统代理/链路/规则这些本地读得到的状态单次即判。
"""
import os
import re
import subprocess
import tempfile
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


def function_body(name, text=None):
    src = extract(name, text)
    return src[src.index("{\n") + 1:src.rindex("}")]


def code_lines(text):
    """去掉注释行:注释里提到旧写法不算实现。"""
    return "\n".join(line for line in text.splitlines()
                     if not line.lstrip().startswith("#"))


def shell_quote(value):
    return "'" + value.replace("'", "'\\''") + "'"


class WatchFuseContractTests(unittest.TestCase):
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
        """误杀靠「快复检」压掉,不靠「多等几轮」。"""
        body = code_lines(function_body("watch_cycle"))
        self.assertGreaterEqual(body.count("watch_probe_ip "), 3)
        self.assertIn("WATCH_CONFIRM_GAP", body)

    def test_probe_failure_is_judged_by_the_guard_layer(self):
        """三次采样全空之后,判官是保护层实测 —— 不是 curl 采样本身。

        2026-12-16 03:35/04:27 两次误杀都是采样腿被本机负载饿死,保护层完好。
        """
        body = code_lines(function_body("watch_cycle"))
        parts = body.split("watch_guard_layer", 1)
        self.assertEqual(len(parts), 2, "watch_cycle 没有查保护层")
        fail_branch = parts[1].split("key=$(ip_key", 1)[0]
        self.assertIn("WATCH_MISS_REASON", fail_branch, "原因要写下来给熔断文案用")
        self.assertIn("return 0", fail_branch, "保护层完好 = 记证据,不计失败")
        self.assertIn("return 2", fail_branch, "保护层失效 = 确认的断")
        self.assertLess(fail_branch.index("return 0"), fail_branch.index("return 2"),
                        "先判保护层完好(不计失败),再落 return 2")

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
        leaf = code_lines(function_body("watch_exit_leaf"))
        alive = code_lines(function_body("watch_exit_alive"))
        self.assertIn('"now"', leaf, "沿 now 链走,不写死节点名")
        self.assertIn("watch_exit_leaf", alive, "测速的叶子由 watch_exit_leaf 解析")
        for body in (leaf, alive):
            self.assertNotRegex(body, r"固定IP")
            self.assertNotIn("generate_204", body)

    def test_kernel_leg_is_read_only(self):
        for name in ("watch_exit_leaf", "watch_exit_alive"):
            body = code_lines(function_body(name))
            for verb in ("PUT", "-X POST", "node_select", "node_select("):
                self.assertNotIn(verb, body, "%s 不许改内核状态" % name)

    def test_kernel_leg_refuses_builtin_leaves(self):
        """DIRECT/REJECT 不是代理:它们就算「测速成功」也不算出口活着。"""
        body = code_lines(function_body("watch_exit_alive"))
        self.assertIn("DIRECT", body)
        self.assertIn("REJECT", body)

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
        """用户看得见的那半句只留人话,退出码归日志。"""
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

    def test_claude_channel_probe_is_gone(self):
        """用户态 Claude 通道探测已退出判据:它和 trace 一样会被负载饿死。"""
        for token in ("watch_probe_claude", "WATCH_CLAUDE_PROBE", "WATCH_CLAUDE_URLS"):
            self.assertNotIn(token, TEXT)

    def test_fuse_reason_is_plain_language(self):
        """`WATCH_MISS_REASON` 是给用户看的:不许带退出码,也不许写「腿」。"""
        body = code_lines(function_body("watch_cycle"))
        fail = body.split("watch_guard_layer", 1)[1].split("key=$(ip_key", 1)[0]
        reasons = [line.strip() for line in fail.splitlines()
                   if line.strip().startswith("WATCH_MISS_REASON=")]
        self.assertEqual(len(reasons), 1, "保护层失效只有一处写熔断原因")
        line = reasons[0]
        self.assertIn("${plain}", line, "要用翻译过的原因:%s" % line)
        self.assertIn("${WATCH_GUARD_REASON}", line, "要带上保护层判出的原因:%s" % line)
        self.assertNotIn("${note}", line, "curl 退出码只进日志:%s" % line)
        self.assertNotIn("curl", line, line)
        self.assertNotIn("腿", line, "「腿」是内部黑话:%s" % line)
        # 日志那一半仍然要带退出码 —— 否则排查时又只剩一句空话。
        self.assertIn('watch_log "判定断:出口采样三次失败${note}', fail)

    def test_guard_reasons_are_plain_language(self):
        body = code_lines(function_body("watch_guard_layer"))
        reasons = re.findall(r'WATCH_GUARD_REASON="([^"]*)"', body)
        self.assertGreaterEqual(len(reasons), 5, "六个失效结局各要有自己的原因")
        for reason in reasons:
            self.assertNotIn("腿", reason)
            self.assertNotIn("curl", reason)
            self.assertNotRegex(reason, r"\d{2,}")
        # 每一种失效都要能被单独点名,不能都写「内核不可达」。
        joined = " ".join(reasons)
        for token in ("TUN", "系统代理", "固定节点", "Clash 内核也连不上", "规则置顶", "Clash 接口不可用"):
            self.assertIn(token, joined)

    def test_guard_kernel_leg_is_confirmed_twice(self):
        """内核 API 自己也会偶发 504:单次失败不算数,两轮都不通才判死。"""
        body = code_lines(function_body("watch_guard_layer"))
        self.assertGreaterEqual(body.count("watch_exit_alive "), 2)
        self.assertIn("WATCH_GUARD_GAP", body)
        self.assertIn("WATCH_EXIT_TIMEOUT_MS", body)

    def test_guard_checks_local_protection_before_the_kernel(self):
        body = code_lines(function_body("watch_guard_layer"))
        self.assertLess(body.index("tun_up"), body.index("watch_exit_alive"))
        self.assertIn("watch_sysproxy_ok", body)
        self.assertIn("watch_chain_fixed", body)
        self.assertIn("watch_rules_ok", body)

    def test_fuse_message_reads_as_a_sentence(self):
        """「出口探测确认失败 1 轮:…」是黑话,换成「出口连不上 · …」。"""
        body = code_lines(function_body("watch"))
        self.assertNotIn("出口探测确认失败", body)
        self.assertIn('"出口连不上 · ${WATCH_MISS_REASON', body)

    def test_heartbeat_survives_a_slow_round(self):
        """心跳必须在长步骤**开始前**也吐一次。

        只加长阈值治标:整轮 `check` 时长没有上限。这里要求心跳落在长步骤之前,
        那边要求阈值盖得住单个步骤。
        """
        body = code_lines(function_body("watch"))
        self.assertGreaterEqual(body.count('echo "BEAT:'), 3,
                                "循环开头 / 整轮检查之前 / 落地之后")
        self.assertLess(body.index('echo "BEAT:'), body.index("watch_cycle"),
                        "第一拍要出现在探测之前")
        at_check = body.index('"$0" check')
        before = body.rindex('echo "BEAT:', 0, at_check)
        self.assertLess(at_check - before, 400, "整轮检查前那一拍离得太远,等于没有")


class WatchSysproxyTests(unittest.TestCase):
    """系统代理是否仍指向本机代理端口。"""

    def run_sysproxy(self, scutil_body):
        script = (
            'clash_mixed_port() { echo 7897; }\n'
            'scutil() {\n' + scutil_body + '\n}\n'
            + extract("watch_sysproxy_ok") + "\n"
            + 'watch_sysproxy_ok; echo "rc=$?"\n'
        )
        return subprocess.run(["/bin/bash", "-c", script],
                              capture_output=True, text=True, timeout=20)

    def scutil_text(self, he=1, hp="127.0.0.1", hpo=7897,
                    hse=1, hsp="127.0.0.1", hspo=7897):
        return (
            'cat <<EOF\n'
            '<dictionary> {\n'
            '  ExceptionsList : <array> {\n'
            '    0 : 127.0.0.1\n'
            '  }\n'
            '  HTTPEnable : %s\n'
            '  HTTPPort : %s\n'
            '  HTTPProxy : %s\n'
            '  HTTPSEnable : %s\n'
            '  HTTPSPort : %s\n'
            '  HTTPSProxy : %s\n'
            '  SOCKSEnable : 1\n'
            '  SOCKSPort : 7897\n'
            '  SOCKSProxy : 127.0.0.1\n'
            '}\n'
            'EOF' % (he, hpo, hp, hse, hspo, hsp)
        )

    def test_local_proxy_pointing_at_mixed_port_is_ok(self):
        out = self.run_sysproxy(self.scutil_text())
        self.assertIn("rc=0", out.stdout)

    def test_localhost_alias_is_ok(self):
        out = self.run_sysproxy(self.scutil_text(hp="localhost", hsp="localhost"))
        self.assertIn("rc=0", out.stdout)

    def test_wrong_port_is_not_the_clash_exit(self):
        out = self.run_sysproxy(self.scutil_text(hpo=7890))
        self.assertIn("rc=1", out.stdout, "指到别的端口走的是别人的出口")

    def test_disabled_http_proxy_is_a_failure(self):
        out = self.run_sysproxy(self.scutil_text(he=0))
        self.assertIn("rc=1", out.stdout)

    def test_missing_https_proxy_is_a_failure(self):
        out = self.run_sysproxy(self.scutil_text(hse=0))
        self.assertIn("rc=1", out.stdout)

    def test_scutil_failure_is_a_failure(self):
        out = self.run_sysproxy("return 1")
        self.assertIn("rc=1", out.stdout)

    def test_mixed_port_comes_from_runtime_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "clash-verge.yaml"
            cfg.write_text("mixed-port: 7897\nexternal-controller: 127.0.0.1:9097\n",
                           encoding="utf-8")
            script = ('CLASH_DIR=%s\n' % shell_quote(tmp) + extract("clash_mixed_port")
                      + '\np=$(clash_mixed_port); echo "p=$p rc=$?"\n')
            out = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
            self.assertIn("p=7897 rc=0", out.stdout)

            cfg.write_text("port: 7890\n", encoding="utf-8")
            out = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
            self.assertIn("p=7890 rc=0", out.stdout, "老写法 port: 也要认")

            cfg.unlink()
            out = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
            self.assertIn("rc=1", out.stdout, "配置不存在时不许退回写死端口")

    def test_mixed_port_tolerates_yaml_noise(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "clash-verge.yaml"
            script = ('CLASH_DIR=%s\n' % shell_quote(tmp) + extract("clash_mixed_port")
                      + '\np=$(clash_mixed_port); echo "p=$p rc=$?"\n')
            cfg.write_text('mixed-port: "7897"   # mixed\n', encoding="utf-8")
            out = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
            self.assertIn("p=7897 rc=0", out.stdout, "引号与行内注释不该让端口读不出来")

            cfg.write_text("port: 7890 # fallback\r\n", encoding="utf-8")
            out = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
            self.assertIn("p=7890 rc=0", out.stdout, "老写法 + CRLF 也要认")

            cfg.write_text("mixed-port: auto\n", encoding="utf-8")
            out = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
            self.assertIn("rc=1", out.stdout, "读不成数字就失败,不许猜")


class WatchChainTests(unittest.TestCase):
    """链路是否仍钉在固定节点上。"""

    def run_chain(self, leaf_body, server_body, baseline=""):
        script = (
            'WATCH_EXIT_SERVER="' + baseline + '"\n'
            'watch_exit_leaf() { ' + leaf_body + '; }\n'
            'node_server() { ' + server_body + '; }\n'
            + extract("watch_chain_fixed") + "\n"
            + 'watch_chain_fixed; echo "rc=$? baseline=$WATCH_EXIT_SERVER"\n'
        )
        out = subprocess.run(["/bin/bash", "-c", script],
                             capture_output=True, text=True, timeout=20)
        m = re.search(r"rc=(\d+) baseline=(.*)", out.stdout)
        self.assertIsNotNone(m, out.stdout + out.stderr)
        return int(m.group(1)), m.group(2).strip()

    def test_first_read_records_the_baseline(self):
        rc, baseline = self.run_chain('echo "固定节点"', 'echo "203.0.113.10"')
        self.assertEqual(rc, 0)
        self.assertEqual(baseline, "203.0.113.10")

    def test_same_server_stays_fixed(self):
        rc, baseline = self.run_chain('echo "固定节点"', 'echo "203.0.113.10"',
                                      baseline="203.0.113.10")
        self.assertEqual((rc, baseline), (0, "203.0.113.10"))

    def test_server_change_is_a_drift(self):
        rc, _ = self.run_chain('echo "固定节点"', 'echo "198.51.100.9"',
                               baseline="203.0.113.10")
        self.assertEqual(rc, 1, "出口 server 变了 = 出口 IP 不再固定")

    def test_builtin_leaf_is_a_drift(self):
        rc, _ = self.run_chain('echo DIRECT', 'echo "203.0.113.10"',
                               baseline="203.0.113.10")
        self.assertEqual(rc, 1, "now 指向 DIRECT/REJECT 等于没走代理")

    def test_unreachable_kernel_is_unknown_not_drift(self):
        rc, _ = self.run_chain("return 1", 'echo "203.0.113.10"',
                               baseline="203.0.113.10")
        self.assertEqual(rc, 2, "内核接口没答时不定罪,交给内核实测")

    def test_unparseable_node_is_unknown_not_drift(self):
        rc, _ = self.run_chain('echo "固定节点"', "return 1",
                               baseline="203.0.113.10")
        self.assertEqual(rc, 2)

    def test_node_server_reads_runtime_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "clash-verge.yaml"
            cfg.write_text(
                "proxies:\n"
                "- dialer-proxy: dial\n"
                "  name: 固定节点\n"
                "  port: 443\n"
                "  server: 203.0.113.10\n"
                "  type: http\n"
                "- name: 另一个\n"
                "  server: 198.51.100.9\n"
                "proxy-groups:\n"
                "- name: G\n"
                "  server: 192.0.2.99\n",
                encoding="utf-8")
            script = ('CLASH_DIR=%s\n' % shell_quote(tmp) + extract("node_server") + "\n"
                      'node_server "固定节点"; echo "rc=$?"\n'
                      'node_server "另一个"; echo "rc=$?"\n'
                      'node_server "DIRECT"; echo "rc=$?"\n')
            out = subprocess.run(["/bin/bash", "-c", script],
                                 capture_output=True, text=True, timeout=20,
                                 env=dict(os.environ, CLAUDE_SWITCHER_PYTHON="/usr/bin/python3"))
            lines = out.stdout.strip().splitlines()
            self.assertEqual(lines[0:2], ["203.0.113.10", "rc=0"], out.stdout + out.stderr)
            self.assertEqual(lines[2:4], ["198.51.100.9", "rc=0"], out.stdout + out.stderr)
            self.assertEqual(lines[4:5], ["rc=1"], "不存在的节点 / 组里的 server 不算")
            self.assertNotIn("192.0.2.99", out.stdout)

    def test_node_server_tolerates_quotes_comments_and_crlf(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "clash-verge.yaml"
            cfg.write_bytes((
                "proxies:\r\n"
                "- name: \"固定节点\"\r\n"
                "  server: \"203.0.113.10\"  # primary\r\n"
                "- name: fallback-node\r\n"
                "  server: 198.51.100.9 # backup\r\n"
                "proxy-groups:\r\n"
                "- name: G\r\n"
                "  server: 192.0.2.99\r\n").encode("utf-8"))
            script = ('CLASH_DIR=%s\n' % shell_quote(tmp) + extract("node_server") + "\n"
                      'node_server "固定节点"; echo "rc=$?"\n'
                      'node_server fallback-node; echo "rc=$?"\n')
            out = subprocess.run(["/bin/bash", "-c", script],
                                 capture_output=True, text=True, timeout=20,
                                 env=dict(os.environ, CLAUDE_SWITCHER_PYTHON="/usr/bin/python3"))
            lines = out.stdout.strip().splitlines()
            self.assertEqual(lines[0:2], ["203.0.113.10", "rc=0"], out.stdout + out.stderr)
            self.assertEqual(lines[2:4], ["198.51.100.9", "rc=0"], out.stdout + out.stderr)


class WatchGuardLayerTests(unittest.TestCase):
    """保护层实测的各条分支与两轮确认。"""

    def run_guard(self, mode="clash-verge", tun=0, sysproxy=0, chain=0,
                  alive_seq=("257",), rules_fail_first=0):
        script = (
            'set -u\n'
            'TD=$(mktemp -d); trap "rm -rf $TD" EXIT\n'
            'PROXY_MODE=' + shell_quote(mode) + '\n'
            'WATCH_EXIT_TIMEOUT_MS=6000; WATCH_GUARD_GAP=2; WATCH_RULES_RETRY_GAP=0\n'
            'ALIVE_SEQ="' + " ".join(alive_seq) + '"; RULES_FAIL_FIRST=' + str(rules_fail_first) + '\n'
            'WATCH_GUARD_REASON=""; WATCH_GUARD_MS=""\n'
            'nth() { echo "$1" | cut -d" " -f"$2"; }\n'
            'bump() { local n; n=$(cat "$TD/$1" 2>/dev/null || echo 0);\n'
            '         n=$((n + 1)); echo "$n" > "$TD/$1"; echo "$n"; }\n'
            'tun_up() { bump tun >/dev/null; return ' + str(tun) + '; }\n'
            'watch_sysproxy_ok() { bump sysproxy >/dev/null; return ' + str(sysproxy) + '; }\n'
            'watch_chain_fixed() { bump chain >/dev/null; return ' + str(chain) + '; }\n'
            'watch_exit_alive() { local n v; n=$(bump alive); v=$(nth "$ALIVE_SEQ" "$n");\n'
            '                    [ -n "$v" ] || return 1; echo "$v"; }\n'
            'clash_rules() { local n; n=$(bump rules); [ "$n" -le "$RULES_FAIL_FIRST" ] && return 1; return 0; }\n'
            'watch_log() { echo "LOG:$*" >&2; }\n'
            'sleep() { echo "SLEEP:$*" >&2; }\n'
            + extract("watch_rules_ok") + "\n"
            + extract("watch_guard_layer") + "\n"
            + 'watch_guard_layer; echo "RC=$? REASON=$WATCH_GUARD_REASON MS=$WATCH_GUARD_MS"\n'
            + 'for k in tun sysproxy chain alive rules; do\n'
            + '  echo "$k=$(cat "$TD/$k" 2>/dev/null || echo 0)"\n'
            + 'done\n'
        )
        run = subprocess.run(["/bin/bash", "-c", script],
                             capture_output=True, text=True, timeout=30)
        m = re.search(r"RC=(\d+) REASON=(.*) MS=(.*)", run.stdout)
        self.assertIsNotNone(m, run.stdout + run.stderr)
        counts = dict(re.findall(r"(?m)^(tun|sysproxy|chain|alive|rules)=(\d+)$", run.stdout))
        counts = {k: int(v) for k, v in counts.items()}
        sleeps = len(re.findall(r"(?m)^SLEEP:", run.stderr))
        return (int(m.group(1)), m.group(2).strip(), m.group(3).strip()), counts, sleeps, run.stderr

    def test_healthy_protection_layer_passes(self):
        (rc, reason, ms), counts, sleeps, _ = self.run_guard(alive_seq=("257",))
        self.assertEqual((rc, reason, ms), (0, "", "257"))
        self.assertEqual(counts["alive"], 1, "健康时只测一轮")
        self.assertEqual(sleeps, 0)
        self.assertEqual(counts["rules"], 1)

    def test_other_clients_fall_back_to_old_semantics(self):
        (rc, reason, _), counts, sleeps, _ = self.run_guard(mode="shadowrocket")
        self.assertEqual(rc, 2)
        self.assertIn("Clash 接口不可用", reason)
        self.assertEqual(counts["alive"], 0, "别的客户端没有内核接口,不测")
        self.assertEqual(sleeps, 0)

    def test_tun_down_is_an_outage_without_kernel_wait(self):
        (rc, reason, _), counts, sleeps, _ = self.run_guard(tun=1)
        self.assertEqual(rc, 2)
        self.assertIn("TUN", reason)
        self.assertEqual(counts["alive"], 0, "本地状态单次即判,不等内核两轮")
        self.assertEqual(sleeps, 0)

    def test_system_proxy_off_is_an_outage(self):
        (rc, reason, _), counts, sleeps, _ = self.run_guard(sysproxy=1)
        self.assertEqual(rc, 2)
        self.assertIn("系统代理", reason)
        self.assertEqual(counts["alive"], 0)
        self.assertEqual(sleeps, 0)

    def test_chain_drift_is_an_outage(self):
        (rc, reason, _), counts, sleeps, _ = self.run_guard(chain=1)
        self.assertEqual(rc, 2)
        self.assertIn("固定节点", reason)
        self.assertEqual(counts["alive"], 0)
        self.assertEqual(sleeps, 0)

    def test_unknown_chain_does_not_convict(self):
        """链路读不到(3)时不定罪,交给内核实测。"""
        (rc, _, ms), counts, _, _ = self.run_guard(chain=2, alive_seq=("257",))
        self.assertEqual((rc, ms), (0, "257"))

    def test_kernel_second_round_recovers(self):
        """内核接口偶发 504:隔一下再测一轮,通了就不计失败。"""
        (rc, _, ms), counts, sleeps, err = self.run_guard(alive_seq=("", "255"))
        self.assertEqual((rc, ms), (0, "255"))
        self.assertEqual(counts["alive"], 2)
        self.assertEqual(sleeps, 1, "两轮之间隔 WATCH_GUARD_GAP")
        self.assertIn("SLEEP:2", err)
        self.assertIn("第二轮恢复", err)

    def test_kernel_two_empty_rounds_is_an_outage(self):
        (rc, reason, _), counts, sleeps, _ = self.run_guard(alive_seq=("", ""))
        self.assertEqual(rc, 2)
        self.assertIn("Clash 内核也连不上", reason)
        self.assertEqual(counts["alive"], 2, "两轮都不通才判死")
        self.assertEqual(sleeps, 1)

    def test_rules_drift_is_an_outage(self):
        (rc, reason, _), counts, _, _ = self.run_guard(rules_fail_first=99)
        self.assertEqual(rc, 2)
        self.assertIn("规则置顶", reason)
        self.assertEqual(counts["rules"], 2, "规则校验失败后重试一次")

    def test_rules_transient_failure_recovers(self):
        (rc, _, _), counts, _, _ = self.run_guard(rules_fail_first=1)
        self.assertEqual(rc, 0)
        self.assertEqual(counts["rules"], 2)


class WatchCycleBehaviourTests(unittest.TestCase):
    """真跑 watch_cycle,把 curl 采样与保护层换成桩。

    验证顺序:先采样(最多三次)→ 三次全空才问保护层;保护层好 = 记证据不计失败,
    保护层坏 = rc=2 由调用方熔断。
    """

    def run_cycle(self, ip="", curl_seq=None, guard_rc=0,
                  guard_reason="Clash 内核也连不上", curl_rc=0,
                  watch_k4="v4:old"):
        curls = " ".join(curl_seq if curl_seq is not None else [ip])
        script = (
            'TD=$(mktemp -d); trap "rm -rf $TD" EXIT\n'
            'BASE="/tmp/claude-switcher-test"; CLASH_DIR="/nonexistent"\n'
            'PROXY_MODE=clash-verge\n'
            'WATCH_PROBE_TIMEOUT=10; WATCH_PROBE_RETRY_TIMEOUT=6\n'
            'WATCH_CONFIRM_GAP=0; WATCH_CONFIRM_GAP2=0\n'
            'CURL_SEQ="' + curls + '"; CURL_RC=' + str(curl_rc) + '\n'
            'WATCH_GUARD_RC=' + str(guard_rc) + '\n'
            'WATCH_GUARD_REASON_FIX=' + shell_quote(guard_reason) + '\n'
            'WATCH_K4="' + watch_k4 + '"; WATCH_K6=""; WATCH_STOP=""; WATCH_IP=""\n'
            'WATCH_MISS_REASON=""; WATCH_GUARD_REASON=""; WATCH_GUARD_MS=""\n'
            'watch_log() { echo "LOG:$*" >&2; }\n'
            'ip_key() { echo "v4:$1"; }\n'
            'ip_show() { echo "${1#v4:}"; }\n'
            'nth() { echo "$1" | cut -d" " -f"$2"; }\n'
            'bump() { local n; n=$(cat "$TD/$1" 2>/dev/null || echo 0);\n'
            '         n=$((n + 1)); echo "$n" > "$TD/$1"; echo "$n"; }\n'
            'curl() { local n v; n=$(bump curl); v=$(nth "$CURL_SEQ" "$n");\n'
            '         [ -n "$v" ] && echo "ip=$v"; return "$CURL_RC"; }\n'
            'watch_guard_layer() { bump guardcall >/dev/null\n'
            '    if [ "$WATCH_GUARD_RC" = "0" ]; then WATCH_GUARD_MS=257; return 0; fi\n'
            '    WATCH_GUARD_REASON="$WATCH_GUARD_REASON_FIX"; return 2; }\n'
            + extract("watch_probe_ip") + "\n"
            + extract("watch_curl_why") + "\n"
            + extract("watch_curl_note") + "\n"
            + extract("watch_curl_plain") + "\n"
            + extract("watch_cycle") + "\n"
            + 'watch_cycle; echo "RC=$? CURLS=$(cat "$TD/curl" 2>/dev/null || echo 0)'
            + ' GUARDCALLS=$(cat "$TD/guardcall" 2>/dev/null || echo 0) REASON=$WATCH_MISS_REASON"\n'
        )
        out = subprocess.run(["/bin/bash", "-c", script],
                             capture_output=True, text=True, timeout=30)
        m = re.search(r"RC=(\d+) CURLS=(\d+) GUARDCALLS=(\d+) REASON=(.*)", out.stdout)
        self.assertIsNotNone(m, out.stdout + out.stderr)
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)),
                m.group(4).strip()), out.stderr

    def test_probe_failure_with_healthy_guard_layer_is_evidence_only(self):
        """核心回归(2026-12-16 03:35):采样三次全空,但保护层实测完好 → 不熔断。

        那天本机 load 130~380,curl 三次超时(rc=28),内核侧 269/627ms 可达、
        出口 IP 一直是 66.17.65.38。旧判据在这里 rc=2 把正在跑的会话关了。
        """
        (rc, curls, guards, reason), err = self.run_cycle(
            curl_seq=["", "", ""], guard_rc=0, curl_rc=28)
        self.assertEqual(rc, 0, "保护层完好就不是断")
        self.assertEqual(curls, 3, "三次采样都失败才去问保护层")
        self.assertEqual(guards, 1)
        self.assertEqual(reason, "")
        self.assertIn("保护层完好", err)
        self.assertIn("记证据", err)
        self.assertIn("curl:28/28/28(超时)", err, "退出码仍要进日志")
        self.assertNotIn("判定断", err)

    def test_guard_failure_is_a_confirmed_outage(self):
        """保护层也失效才是确认的断,原因带人话 + 保护层结论,不带 curl 数字。"""
        (rc, curls, guards, reason), err = self.run_cycle(
            curl_seq=["", "", ""], guard_rc=2,
            guard_reason="TUN 网卡不在线", curl_rc=28)
        self.assertEqual(rc, 2)
        self.assertEqual((curls, guards), (3, 1))
        self.assertEqual(reason, "超时，TUN 网卡不在线")
        self.assertNotIn("curl", reason, "退出码只进日志")
        self.assertIn("判定断", err)
        self.assertIn("保护层失效", err)
        self.assertIn("curl:28/28/28(超时)", err)

    def test_kernel_outage_reason_is_the_kernel(self):
        (rc, _, _, reason), err = self.run_cycle(
            curl_seq=["", "", ""], guard_rc=2, guard_reason="Clash 内核也连不上")
        self.assertEqual(rc, 2)
        self.assertIn("Clash 内核也连不上", reason)
        self.assertIn("保护层失效", err)

    def test_one_curl_blip_is_retried_before_the_guard(self):
        """复检成功就是抖动:不该花钱问保护层,更不该停。"""
        (rc, curls, guards, _), err = self.run_cycle(
            curl_seq=["", "66.17.65.38"], guard_rc=0, watch_k4="v4:66.17.65.38")
        self.assertEqual(rc, 0)
        self.assertEqual(curls, 2)
        self.assertEqual(guards, 0, "复检通过就不该碰保护层")
        self.assertNotIn("保护层", err)

    def test_third_probe_clears_a_self_healing_blip(self):
        """前两探同处一个 1~2 秒 TLS 微窗口、第三探(隔 3 秒)通了 = 抖动,不熔断。"""
        (rc, curls, guards, _), _ = self.run_cycle(
            curl_seq=["", "", "1.2.3.4"], guard_rc=2, watch_k4="v4:1.2.3.4")
        self.assertEqual(rc, 0, "第三探通了就不该判断")
        self.assertEqual(curls, 3)
        self.assertEqual(guards, 0, "既然后来通了,更不该去问保护层")

    def test_a_blip_round_never_consults_the_guard_layer(self):
        (rc, _, guards, _), _ = self.run_cycle(
            curl_seq=["", "1.2.3.4"], guard_rc=0, watch_k4="v4:1.2.3.4")
        self.assertEqual(rc, 0)
        self.assertEqual(guards, 0, "抖动轮不该碰保护层")

    def test_live_kernel_does_not_hide_a_real_ip_change(self):
        (rc, _, guards, _), _ = self.run_cycle(curl_seq=["1.2.3.4"], guard_rc=0)
        self.assertEqual(rc, 1, "采到 IP 且与基线不同 = 出口变了,当场停")
        self.assertEqual(guards, 0)

    def test_unchanged_ip_stays_ok(self):
        (rc, _, _, _), _ = self.run_cycle(curl_seq=["old"], guard_rc=2)
        self.assertEqual(rc, 0, "采到一致的 IP 就不必问保护层,更不该熔断")


class WatchGateProbeOnlyTests(unittest.TestCase):
    """整轮 check 的失败原因里,怎么区分「探测项」和硬失败。"""

    def run_gate(self, out_text, probe_lines):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "probe-fails"
            f.write_text("".join(line + "\n" for line in probe_lines), encoding="utf-8")
            script = (
                'OUT=' + shell_quote(out_text) + '\n'
                + 'F=' + shell_quote(str(f)) + '\n'
                + extract("watch_check_probe_only") + '\n'
                + 'watch_check_probe_only "$OUT" "$F"; echo "rc=$?"\n'
            )
            run = subprocess.run(["/bin/bash", "-c", script],
                                 capture_output=True, text=True, timeout=20)
            m = re.search(r"rc=(\d+)", run.stdout)
            self.assertIsNotNone(m, run.stdout + run.stderr)
            return int(m.group(1))

    def test_probe_only_failure_is_soft(self):
        rc = self.run_gate("FAIL:Anthropic生态不可达(000/401)",
                           ["Anthropic生态不可达(000/401)"])
        self.assertEqual(rc, 0)

    def test_mixed_failure_is_hard(self):
        rc = self.run_gate("FAIL:Anthropic生态不可达(000/401);TUN网卡不在线(在客户端开启 TUN 模式)",
                           ["Anthropic生态不可达(000/401)"])
        self.assertEqual(rc, 1, "硬失败与探测项混在一起 = 按硬失败处理")

    def test_missing_probe_file_is_hard(self):
        script = (extract("watch_check_probe_only") + "\n"
                  + 'watch_check_probe_only "FAIL:Anthropic生态不可达(000/401)" "/nonexistent/x"; echo rc=$?\n')
        run = subprocess.run(["/bin/bash", "-c", script], capture_output=True, text=True)
        self.assertIn("rc=1", run.stdout, "没有分类文件时按硬失败处理(安全侧)")

    def test_empty_failure_is_not_soft(self):
        self.assertEqual(self.run_gate("FAIL:", []), 1)
        self.assertEqual(self.run_gate("", []), 1)

    def test_probe_match_is_exact_and_literal(self):
        self.assertEqual(self.run_gate("FAIL:XAnthropic生态不可达(000/401)",
                                       ["Anthropic生态不可达(000/401)"]), 1,
                         "整行匹配:前缀相同不算探测项")
        self.assertEqual(self.run_gate("FAIL:WebRTC:无候选(udp 3478)",
                                       ["WebRTC:无候选(udp 3478)"]), 0,
                         "按字面匹配:括号/空格不被当正则或分隔符")

    def test_check_writes_probe_failures_to_the_side_file(self):
        """check 自己把经 probe_failure 记下的条目写出去 —— 单一事实来源。"""
        body = code_lines(function_body("check"))
        self.assertIn("CLAUDE_SWITCHER_PROBE_FAILS", body)
        self.assertIn("probefails", body)
        self.assertIn('watch_check_probe_only', code_lines(function_body("watch")),
                      "watch 要用它给整轮失败分类")
        wbody = code_lines(function_body("watch"))
        self.assertIn("CLAUDE_SWITCHER_PROBE_FAILS", wbody)
        # 只有确认不是「纯探测项失败」才走到 WATCH_STOP。
        stop = wbody.index('WATCH_STOP="运行中检查未通过')
        self.assertIn("watch_check_probe_only", wbody[:stop])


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
