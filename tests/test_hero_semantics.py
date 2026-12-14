"""首页主视觉的语义：圆环只回答「过没过」，不回答「多少分」。

2026-11-06 用户原话：「不要用分数让别人误会，IP 非常不干净按道理还是能启动，
但是分数也不懂」。

背景：首页圆环曾经显示四维加权总分，并按分数染色（≥85 绿 / 60–84 琥珀 / <60 红）。
于是出现过一屏两句话互相打架 —— 徽章写「可以启动」，环套琥珀色、里面写「80 分」，
因为 IP 纯净度低把总分拖到了 84 以下。用户读到的只有颜色和数字。

现在圆环里是「通过项数 / 总项数」，而且**分子分母排成一行**（「16/16」是一个整体）。
分数仍然在 `HealthSummary.score` 里算着（诊断与排序要用），但它不许回到主视觉。

这几条都是「有人顺手改回去就会立刻红」的静态断言，因为它们约束的是
**界面语义**，不是某个函数的返回值 —— 单测跑不出「颜色让人误会」。
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app/main.swift"


def block(text, start_marker, stop_marker):
    """从 start_marker 起取到下一个 stop_marker，用于只看某个属性的实现。"""
    start = text.index(start_marker)
    end = text.index(stop_marker, start + len(start_marker))
    return text[start:end]


def code_only(text):
    """去掉整行注释。

    注释里写「这里曾经有个 scoreColor」是**说明**，不是实现 ——
    断言得看代码。只剥整行注释（`//` 与 `///` 开头），不动行内 `//`，
    否则 URL 里的 `https://` 会被误伤。
    """
    return "\n".join(
        line for line in text.splitlines()
        if not line.lstrip().startswith("//")
    )


class HeroSemanticsTests(unittest.TestCase):
    def setUp(self):
        self.text = APP.read_text(encoding="utf-8")
        self.code = code_only(self.text)

    def test_no_score_based_color_helper(self):
        """`scoreColor`（按分数分档配色）不许回来。"""
        self.assertNotIn(
            "scoreColor", self.code,
            "按分数分档的配色已经删掉：分数低不代表不能启动，"
            "颜色必须只跟 HealthSummary.Level 走。")

    def test_verdict_color_switches_on_level_only(self):
        """结论文案与圆环的颜色，唯一来源是 level。"""
        color = block(self.code, "var color: Color {", "enum Weight {")
        self.assertIn("switch level", color,
                      "HealthSummary.color 必须按 level 分档")
        for token in ("score >=", "score <", "score >"):
            self.assertNotIn(token, color,
                             f"结论色不许看分数（出现了 {token}）")

    def test_ring_shows_passed_count_not_score(self):
        """圆环里的文字是通过项数，且不带「分」字。"""
        ring = block(self.code, "private var healthRing: some View {",
                     "private var heroBadge: some View {")
        self.assertIn("passedCount", ring, "圆环要显示通过项数")
        self.assertIn('Text("/\\(vm.rows.count)")', ring,
                      "分母应是「/总项数」")
        self.assertIn('"项通过"', ring, "要有单位字「项通过」")
        self.assertNotIn('"分"', ring, "圆环里不许再出现「分」这个字")

    def test_ring_fraction_is_one_token(self):
        """「16/16」必须是一个整体：分子分母拼在同一个 Text 里，且不再拼成「/16 项」。

        旧排布是「16」+「/16 项」两行：两个 16 挨着、斜杠贴着分母往下沉，
        读的人得先解析一次才知道哪个是通过数（用户原话：「排布太丑」）。
        现在是 `Text(分子) + Text(分母)` —— 同一段文字流，基线与字距由排版引擎算。
        """
        ring = block(self.code, "private var healthRing: some View {",
                     "private var heroBadge: some View {")
        self.assertIn('+ Text("/\\(vm.rows.count)")', ring,
                      "分母要用 Text 拼接接在分子后面，不能另起一个视图")
        self.assertNotIn('项")', ring,
                         "分母后面不许再跟「项」字 —— 那会变回「/16 项」")

    def test_ring_is_continuous_not_segmented(self):
        """连续弧，不是 16 段。

        2026-11-06 试过「一段一项」的分段环：段长只比缝宽一点，整圈读起来是
        「加载中的虚线 spinner」，比原来更廉价，当场否决。这条防止有人再改回去。
        """
        ring = block(self.code, "private var healthRing: some View {",
                     "private var heroBadge: some View {")
        self.assertIn(".trim(from: 0, to: ringProgress)", ring,
                      "环应是一条连续弧")
        self.assertNotIn("ForEach", ring, "环里不许按行分段着色")
        self.assertNotIn("ringGap", self.code, "分段用的段缝常量应已删除")

    def test_ring_colour_comes_from_level(self):
        """环色只跟结论走，不按分数分档。"""
        ring = block(self.code, "private var healthRing: some View {",
                     "private var heroBadge: some View {")
        self.assertIn("healthSummary.color", ring,
                      "环色应直接取 healthSummary.color（Level 决定）")

    def test_purity_magnitude_is_labelled_as_percent(self):
        """结论里带纯净度量级时必须写成 0-100 的参照分，不能裸写「49 分」。"""
        self.assertIn('/100"', self.code,
                      "结论里的纯净度量级要写成「49/100」")
        self.assertNotIn('"\\(score) 分"', self.code,
                         "不许渲染成「49 分」——那会被读成整机得分")

    def test_notices_are_named_before_the_all_clear_line(self):
        """16 项之外有发现时，「全部通过」那一句必须走不到。

        2026-12-14 用户原话：「我们检测到什么有问题直接显示在列表里面，不是显示
        16 通过，用户都不知道哪里出了问题」。当天的真实状态是 16 项全绿、备用出口
        连续超时、出口探测四次熔断 —— 屏幕上只有「16/16 项通过」。

        「16 项都过了」和「别的还有问题」可以同时成立，所以结论必须能同时说这两件事；
        顺序就是保证：发现项那一支要在最后那条「全部通过」之前返回。
        """
        self.assertIn("found: [CheckNotice] = []", self.code,
                      "evaluate 必须能接收 16 项以外的发现")
        notice_branch = self.code.index("if let first = found.first {")
        all_clear = self.code.index('headline: "全部通过 · Claude 可以正常启动"')
        self.assertLess(notice_branch, all_clear,
                        "发现项分支必须在「全部通过」之前，否则有发现也会读到全部通过")

    def test_notices_reach_the_hero_card_not_a_sheet(self):
        """发现清单要渲染在主视觉那张卡里，不许只在 sheet / 历史面板里出现。

        「点开才看得见」等于没显示：读到「16/16 项通过」的人不会再去点。
        """
        hero = block(self.code, "private var heroCard: some View {",
                     "private var healthSummary: HealthSummary {")
        self.assertIn("noticeList", hero, "hero 卡里要有发现清单")
        self.assertIn("vm.notices", hero, "清单的数据来源必须是 vm.notices")

    def test_notice_rows_name_the_thing_and_the_time(self):
        """每一行必须同时有「哪一条」「坏成什么样」「什么时候」。

        少任何一件，用户就得自己去翻 node-health.txt / incidents.log ——
        那一步正是 2026-12-14 他被卡住的地方。
        """
        body = block(self.code, "private var noticeList: some View {",
                     "private var problemCount: Int {")
        for token in ("notice.title", "notice.detail", "notice.stamp"):
            self.assertIn(token, body, f"发现清单每行要带 {token}")


    def test_ring_shows_a_stop_mark_not_a_percentage_when_intercepted(self):
        """熔断之后，环里不许再出现「16/16」。

        那 16 项是熔断**之前**的结果。2026-12-14 截图里，环是一整圈红的 16/16，
        徽章写着「已拦截」—— 一个说「全过了」，一个说「停了」，用户只能来问
        「怎么还是这样的」。现在拦截态整圈不填，环里是一个停止符。
        """
        ring = block(self.code, "private var healthRing: some View {",
                     "private static let ringSize")
        self.assertIn("vm.intercepted", ring, "环必须知道拦截态")
        self.assertIn("stop.fill", ring, "拦截态要画停止符，不是百分比")
        # 弧（通过率）与数字都只许在非拦截态画：两处都要有这道闸。
        arc = block(ring, "if !heroBusy", "if vm.intercepted {")
        self.assertIn("!vm.intercepted", arc, "通过率弧在拦截态必须不画")
        self.assertLess(ring.index("if vm.intercepted {"), ring.index('Text("项通过")'),
                        "拦截态那一支要在「项通过」之前返回，否则两个都会画")

    def test_stop_reason_is_written_once(self):
        """熔断原因只出现一次，而且出现在能读两行的那一行。

        原来同一句话在屏上出现四遍：标题、结论行（前缀 + 原因）、元信息行、
        守护带标题。原因现在由 core 写成人话（「出口连不上 · TLS 握手失败，
        但 Clash 内核可达 664ms」），只放在结论行。
        """
        detail = block(self.code, "private var heroDetail: String {",
                       "private func pendingSummary")
        detail_intercepted = detail.split("if vm.intercepted {", 1)[1].split("switch vm.phase", 1)[0]
        self.assertNotIn("interceptedReason", detail_intercepted,
                         "元信息行不许再抄一遍原因，它该说「接下来做什么」")
        self.assertIn("重新检查", detail_intercepted, "元信息行要给下一步动作")

        verdict = block(self.code, "private var heroVerdict: Verdict {",
                        "private var passedCount")
        self.assertIn("text: interceptedReason", verdict,
                      "结论行是原因的唯一落点")
        self.assertNotIn("interceptionShortTitle", verdict,
                         "「已拦截并关闭 Claude」已经由标题说过了")

        band = block(self.code, "private struct GuardBand: View {",
                     "struct ContentView: View {")
        self.assertIn('if vm.intercepted { return "守护已停止" }', band,
                      "守护带只说「守护停了」，不再复述 Claude 关掉没有")

    def test_heartbeat_timeout_covers_a_slow_round(self):
        """失联阈值必须盖得住**一轮最坏耗时**，否则正常巡检会自己报红。

        一轮 = 三探 26s + 内核两腿 9s ≈ 35s。原来的 26s 比它小，巡检好好跑着
        屏幕上却写「超过 26 秒没收到心跳」。
        """
        import re
        m = re.search(r"let beatTimeout: TimeInterval = (\d+)", self.code)
        self.assertIsNotNone(m, "beatTimeout 必须是一个可读的常量")
        self.assertGreaterEqual(int(m.group(1)), 60,
                                "阈值低于一轮最坏耗时（35s+）就会误报失联；"
                                "顺手改回 26 会让巡检正常工作时也报红")


if __name__ == "__main__":
    unittest.main()
