"""节点健康巡检的回归测试。

这一项存在的理由:Clash 的 fallback/url-test 只「跳过」超时节点,不把它从候选里
踢掉,也不告诉任何人谁死了。真实现象是 12-14 06:17~06:38 连续四次熔断,而
`🥢 鱼源·HY` 三个犹他州节点早已在超时与 805ms 之间反复横跳 —— 没有这份巡检,
用户只能看到「出口探测连续失败」,查不到是哪一层、哪一个节点坏了。

测试只断言两件事:实现方式不许退回会压垮内核的写法,判定口径不许把
「备选出口挂了」和「当前出口挂了」混成一件事。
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


def function_body(name):
    """只要函数体(去掉首尾),做「不得出现什么」的断言时用。"""
    src = extract(name)
    return src[src.index("{\n") + 1:src.rindex("}")]


class NodeHealthContractTests(unittest.TestCase):
    def test_command_is_registered(self):
        self.assertRegex(TEXT, r"(?m)^\s*node-health\)\s*node_health")

    def test_watch_runs_it_in_background(self):
        body = function_body("watch")
        self.assertIn("node_health_due", body)
        # 必须真的丢到后台:巡检要十几秒,占着前台等于这段时间不探测出口。
        line = next(l for l in body.splitlines() if "node_health_due" in l)
        self.assertIn("&", line)
        self.assertIn("</dev/null", line)

    def test_checkdetail_reports_last_result(self):
        body = function_body("checkdetail")
        # 只作 INFO 附加行,不占第 17 项 —— 界面按 16 项渲染进度,
        # JSON schema 与测试断言也都按 16 计数,加项会改契约。
        self.assertIn('INFO:节点巡检', body)
        self.assertIn("node_health_summary", body)

    def test_summary_distinguishes_never_ran_from_ok(self):
        body = function_body("node_health_summary")
        self.assertIn("未巡检", body)

    def test_never_probes_each_node_one_by_one(self):
        """逐节点并发打 /proxies/{n}/delay 会把内核压到假超时。

        2026-12-14 实测:43 路并发让 41 个候选里 20 个报超时,而同一批节点在
        /group/{name}/delay 下 26 个全通、74~190ms。巡检自己成了故障源。
        """
        body = function_body("_node_health_run")
        self.assertNotIn("ThreadPoolExecutor", body)
        self.assertIn("/group/%s/delay", body)
        # 出口节点少,单独补测是允许的:必须带 /proxies/ 且只对 root_alts 循环。
        self.assertIn("for n in root_alts:", body)

    def test_current_exit_and_spare_exit_are_different_verdicts(self):
        """当前出口挂了才是 fail;备选挂了只能是 warn。

        12-14 实测:经良心云 360ms 通、美国-阿什本超时,旧逻辑判了 fail,
        会让用户以为网断了跑去换线路,反而打断一次正常的会话。
        """
        body = function_body("_node_health_run")
        self.assertIn("n == rootnow", body)
        self.assertIn("altdown", body)
        self.assertIn('"fail"', body)
        self.assertIn('"warn"', body)

    def test_unmeasured_is_not_timeout(self):
        """"内核没返回"和"返回了但超时"必须分开。

        整组测速的返回字典不是每个候选一条;按 0 补齐会让报告凭空冒出死节点。
        """
        body = function_body("_node_health_run")
        self.assertIn("if n in delay:", body)
        self.assertIn("未测", body)

    def test_state_reader_survives_empty_file(self):
        """连续计数用 FILENAME==ARGV[1] 判第一个文件。

        state 第一次是空文件;空文件下 NR 不增长,`FNR==NR` 会把第二个文件的首行
        当成第一个文件吃掉,表现正是「报告能生成,但一个节点都没算进去」。
        """
        body = function_body("_node_health_run")
        self.assertIn("FILENAME==ARGV[1]", body)
        # 只查代码行:注释里解释「为什么不用 FNR==NR」是必要的,不该被当成违规。
        code = "\n".join(l for l in body.splitlines() if not l.strip().startswith("#"))
        self.assertNotIn("FNR==NR", code)

    def test_readonly_boundary(self):
        """只读:不切节点、不改配置、不重启客户端。"""
        body = function_body("_node_health_run")
        for forbidden in ("node_apply", "PUT /proxies", "restart", "kill"):
            self.assertNotIn(forbidden, body)

    def test_disabled_outside_clash_verge(self):
        body = function_body("node_health")
        self.assertIn('"clash-verge"', body)
        self.assertIn("clash-verge.yaml", body)


class NodeHealthSummaryTests(unittest.TestCase):
    """node_health_summary 单独跑:它只是读文件,不碰网络。"""

    def run_summary(self, content):
        fn = extract("node_health_summary")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            if content is not None:
                (base / "node-health.txt").write_text(content, encoding="utf-8")
            script = (
                'BASE="%s"\nNODE_HEALTH_FILE="$BASE/node-health.txt"\n' % base
                + fn + "\nnode_health_summary\n"
            )
            out = subprocess.run(["/bin/bash", "-c", script],
                                 capture_output=True, text=True)
            return out.stdout.strip()

    def test_never_ran_says_so(self):
        got = self.run_summary(None)
        self.assertIn("未巡检", got)
        self.assertIn("node-health", got)

    def test_reads_verdict_line(self):
        got = self.run_summary(
            "节点巡检 12-14 07:05:24 组=X 测=24 耗时=19s\n"
            "结论=warn 当前出口可用,但备用出口不可用\n")
        self.assertIn("warn", got)
        self.assertIn("备用出口不可用", got)

    def test_ignores_detail_lines(self):
        got = self.run_summary(
            "出口  🏠 固定IP·经良心云=360ms(当前)\n"
            "结论=ok 出口与各跳候选均可达\n")
        self.assertEqual(got, "ok 出口与各跳候选均可达")


class NodeHealthDueTests(unittest.TestCase):
    def run_due(self, ts_content, now):
        fn = extract("node_health_due")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            if ts_content is not None:
                (base / "node-health.ts").write_text(ts_content, encoding="utf-8")
            script = (
                'BASE="%s"\nNODE_HEALTH_TS="$BASE/node-health.ts"\n'
                'NODE_HEALTH_INTERVAL=900\nNODE_HEALTH_TS_OVERRIDE=%d\n'
                % (base, now)
                + fn + "\n"
                + 'date() { echo "$NODE_HEALTH_TS_OVERRIDE"; }\n'
                + "node_health_due && echo DUE || echo NOTDUE\n"
            )
            out = subprocess.run(["/bin/bash", "-c", script],
                                 capture_output=True, text=True)
            return out.stdout.strip()

    def test_first_run_is_due(self):
        self.assertEqual(self.run_due(None, 1000), "DUE")

    def test_recent_run_is_not_due(self):
        self.assertEqual(self.run_due("1000", 1000 + 899), "NOTDUE")

    def test_old_run_is_due(self):
        self.assertEqual(self.run_due("1000", 1000 + 901), "DUE")

    def test_garbage_timestamp_is_due(self):
        # 损坏的记录不能把巡检永久关掉。
        self.assertEqual(self.run_due("not-a-number", 5000), "DUE")


if __name__ == "__main__":
    unittest.main()
