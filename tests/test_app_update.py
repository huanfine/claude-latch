"""App 自更新(release 通道)的回归护栏。

钉住方案(2026-11-25 §4/§6)的核心契约:
  1. 版本比较按数值比("1.8.2" < "1.8.10"),-dev 后缀忽略;
  2. app_auto_update 开关:默认开,显式 false 才关,坏配置按开(方向安全);
  3. bundle 探测三位置(/Applications ~/Applications ~/Desktop),新名优先并兼容旧名,
     旧 bundle 更新成功后自动迁移为 Claude Latch.app;
  4. 换装端到端:下载 → sha256 校验(对照 SHA256SUMS-release.txt) → 解压去
     quarantine → 同卷 rename × 2 原子换装 → 自检(可执行/签名/版本号) →
     version.txt 落盘;
  5. 负例:校验两次不过 → 放弃且旧 bundle 完好;自检失败 → 回滚且 fail 计数,
     连续 2 次 → 熔断哨兵;熔断后 --auto SKIP、手动可执行且成功即解除;
  6. version.txt 自愈:--check 也会把已装 App 版本落盘(手装形态 core_version
     不再 unknown)。
全部负例在 harness 里做(假 curl + 真 zip/签名),不碰真实网络。
"""
import json
import os
import plistlib
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "core/claude-switch.sh"


def extract(name):
    text = CORE.read_text(encoding="utf-8")
    import re
    match = re.search(r"(?ms)^%s\(\) \{\n.*?^\}" % re.escape(name), text)
    if match is None:
        raise AssertionError("找不到函数 %s" % name)
    return match.group(0)


def extract_constants():
    import re
    text = CORE.read_text(encoding="utf-8")
    lines = re.findall(r"(?m)^(?:APP_BUNDLE_NAME|APP_UPDATE_\w+)=.*$", text)
    assert len(lines) >= 5, "APP_UPDATE_* 常量定义不全"
    return "\n".join(lines)


def make_fake_app(dst: Path, version: str, auto_relaunch: bool = False) -> None:
    """造一个最小但可过 codesign/plutil 自检的 bundle。

    auto_relaunch=True 模拟带 ClaudeSwitcherAutoRelaunch 标记的新版 App
    （performUpdate 成功后自己调 relaunchApp）；默认 False 模拟旧版 App。
    """
    bin_dir = dst / "Contents/MacOS"
    bin_dir.mkdir(parents=True)
    (dst / "Contents/Resources").mkdir()
    info = {
        "CFBundleIdentifier": "local.claude-switcher",
        "CFBundleExecutable": "ClaudeSwitcher",
        "CFBundleName": "Claude Latch",
        "CFBundleShortVersionString": version,
        "CFBundleVersion": version,
        "LSUIElement": True,
    }
    if auto_relaunch:
        info["ClaudeSwitcherAutoRelaunch"] = True
    with open(dst / "Contents/Info.plist", "wb") as f:
        plistlib.dump(info, f)
    exe = bin_dir / "ClaudeSwitcher"
    exe.write_bytes(Path("/bin/echo").read_bytes())
    exe.chmod(0o755)
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(dst)],
                   check=True, capture_output=True)


def make_zip(src: Path, out: Path) -> None:
    import zipfile
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(src.rglob("*")):
            zf.write(p, p.relative_to(src).as_posix())


class AppUpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cs-appupd-")
        self.home = Path(self.tmp) / "home"
        self.base = self.home / ".claude-switcher"
        self.base.mkdir(parents=True)
        self.apps_dir = self.home / "Applications"
        self.apps_dir.mkdir()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- harness ----

    def run_harness(self, body, *, remote_version="9.9.9", zip_path=None,
                    sums=None, curl_fail=0, disk_free_mb=None,
                    mode="manual", extra_flag="", busy_stub=True):
        """隔离 HOME + 假 curl + (可选)假 df 跑 update-app。

        zip_path/sums: 提供 → 假 curl 按 URL 供应真文件;
        curl_fail: zip 下载失败次数(按调用顺序消耗)。
        """
        fake_dir = Path(self.tmp) / "fake"
        fake_dir.mkdir(exist_ok=True)
        (fake_dir / "app.zip").write_bytes(zip_path.read_bytes() if zip_path else b"")
        (fake_dir / "sums.txt").write_text(sums or "", encoding="utf-8")

        fake_curl = f'''
CALLS="$FAKE_DIR/curl-calls"
FAIL_LEFT={curl_fail}
# 真 curl 的 -o 必须模拟:内容写文件而不是 stdout,否则二进制 zip 灌进日志
curl() {{
    echo "curl $*" >> "$CALLS"
    local out="" url="" a
    while [ $# -gt 0 ]; do
        case "$1" in
            -o) out="$2"; shift 2 ;;
            http://*|https://*) url="$1"; shift ;;
            *) shift ;;
        esac
    done
    local body=""
    case "$url" in
        */releases/latest*)
            # 真调用是 -o /dev/null -w '%{{url_effective}}':URL 走 stdout 而非 -o
            [ -n "{remote_version}" ] || {{ echo "curl: (7)" >&2; return 7; }}
            printf '%s' "https://github.com/o/r/releases/tag/v{remote_version}"
            return 0 ;;
        *SHA256SUMS-release.txt*) body="$(cat "$FAKE_DIR/sums.txt")" ;;
        *app-only.zip*)
            if [ "$FAIL_LEFT" -gt 0 ]; then FAIL_LEFT=$((FAIL_LEFT-1)); echo "curl: (7)" >&2; return 7; fi
            # zip 是二进制,$( ) 会剥 NUL 损坏内容,必须 cp
            if [ -n "$out" ]; then cp "$FAKE_DIR/app.zip" "$out"; else cat "$FAKE_DIR/app.zip"; fi
            return 0 ;;
        *) echo "curl: unexpected $url" >&2; return 7 ;;
    esac
    if [ -n "$out" ]; then printf '%s' "$body" > "$out"; else printf '%s' "$body"; fi
}}
'''
        fake_df = ""
        if disk_free_mb is not None:
            # df -g 的输出:Available 是第 4 列
            fake_df = ('df() { echo "Filesystem 1024-blocks Used Available Capacity Mounted on"; '
                       f'echo "fake 999 1 {disk_free_mb} 1% /"; }}\n')

        harness = "\n".join([
            'set -u',
            'BASE="%s"' % self.base,
            extract_constants(),
            'FAKE_DIR="%s"' % fake_dir,
            fake_curl,
            fake_df,
            extract("app_find_bundle"),
            extract("app_installed_version"),
            extract("app_version_cmp"),
            extract("latest_release_version"),
            extract("app_auto_update_enabled"),
            extract("app_update_busy"),
            extract("app_sync_version_txt"),
            extract("app_parent_gui_pid"),
            extract("app_schedule_relaunch"),
            extract("app_self_update"),
            # busy guard 读真实进程表(隔离 HOME 隔离不了它),默认在函数定义
            # 之后桩成「不忙」;busy 用例传 busy_stub=False 走真 pgrep + 假进程。
            'app_update_busy() { return 1; }' if busy_stub else "",
            body,
        ])
        # 隔离真机:探测顺序里的 /Applications 指向真机已装 App,
        # 替换成不存在的 /Applications-fake,让探测只看隔离 HOME。
        harness = harness.replace('"/Applications"', '"/Applications-fake"')
        env = dict(os.environ, HOME=str(self.home), PATH="/usr/bin:/bin:/usr/sbin:/sbin")
        env.pop("PYTHONPATH", None)
        return subprocess.run(["/bin/bash", "-c", harness, "cs-test", mode, extra_flag],
                              env=env, text=True, capture_output=True, timeout=60,
                              errors="replace")

    # ---- 纯逻辑 ----

    def test_version_cmp_numeric(self):
        run = self.run_harness(
            'echo "a=$(app_version_cmp 1.8.2 1.8.10) b=$(app_version_cmp 1.8.10 1.8.2) '
            'c=$(app_version_cmp 1.8.13-dev 1.8.13) d=$(app_version_cmp 2.0 1.9.9)"')
        self.assertIn("a=-1 b=1 c=0 d=1", run.stdout, "必须数值比较且 -dev 后缀忽略")

    def test_switch_default_and_explicit(self):
        run = self.run_harness(
            'echo "default=$(app_auto_update_enabled)"; '
            f'printf \'{{"app_auto_update": false}}\' > "{self.base}/checks.json"; '
            'echo "off=$(app_auto_update_enabled)"; '
            f'printf \'not json\' > "{self.base}/checks.json"; '
            'echo "broken=$(app_auto_update_enabled)"')
        self.assertIn("default=1", run.stdout)
        self.assertIn("off=0", run.stdout)
        self.assertIn("broken=1", run.stdout,
                      "默认开/显式 false 关/坏配置按开(方向安全)")

    def test_find_bundle_locations(self):
        # 无 bundle:明确失败,不猜路径
        run = self.run_harness('app_find_bundle && echo FOUND || echo "find-fail"')
        self.assertIn("find-fail", run.stdout)
        # 放入 ~/Applications:命中
        run = self.run_harness(
            f'mkdir -p "{self.apps_dir}/Claude Latch.app"; '
            'app_find_bundle && echo FOUND')
        self.assertIn("FOUND", run.stdout)

    def test_find_bundle_prefers_new_name_over_legacy(self):
        # 新名优先于旧名，即使旧名在更靠前的探测目录也不该抢走
        run = self.run_harness(
            f'mkdir -p "{self.home}/Desktop/Claude 环境检查器.app" '
            f'"{self.apps_dir}/Claude Latch.app"; '
            'app_find_bundle')
        self.assertEqual(run.stdout.strip(), str(self.apps_dir / "Claude Latch.app"))
        # 只有旧名时仍能命中，保证老用户可升级
        import shutil
        shutil.rmtree(self.apps_dir / "Claude Latch.app")
        run = self.run_harness(
            f'mkdir -p "{self.apps_dir}/Claude 环境检查器.app"; app_find_bundle')
        self.assertEqual(run.stdout.strip(), str(self.apps_dir / "Claude 环境检查器.app"))

    # ---- version.txt 自愈(--check 也要落盘) ----

    def test_check_syncs_version_txt(self):
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.2.3")
        run = self.run_harness('app_self_update "manual" "--check"; echo "rc=$?"',
                               remote_version="9.9.9")
        self.assertIn("App 有更新 1.2.3 → 9.9.9", run.stdout)
        self.assertIn("rc=0", run.stdout)
        vt = (self.base / "version.txt")
        self.assertTrue(vt.exists(), "--check 也要补写 version.txt(方案 §5 自愈)")
        self.assertEqual(vt.read_text(encoding="utf-8").strip(), "1.2.3")
        self.assertEqual(vt.stat().st_mode & 0o777, 0o600)

    def test_check_up_to_date(self):
        make_fake_app(self.apps_dir / "Claude Latch.app", "9.9.9")
        run = self.run_harness('app_self_update "manual" "--check"', remote_version="9.9.9")
        self.assertIn("已是最新(9.9.9)", run.stdout)
        self.assertFalse((self.base / "app-update-fails").exists())

    # ---- 端到端换装 ----

    def _prepare_release_zip(self, bundle_version, release_version=None):
        """造发版包:zip 里 bundle 版本 = bundle_version,sums 行名用 release_version
        (默认与 bundle_version 相同)。两者分开才能造「校验过但版本错」的自检失败包。"""
        release_version = release_version or bundle_version
        stage = Path(self.tmp) / "stage"
        if stage.exists():
            import shutil
            shutil.rmtree(stage)
        bundle = stage / "Claude Latch.app"
        make_fake_app(bundle, bundle_version)
        zip_path = stage / "app.zip"
        make_zip(stage, zip_path)
        import hashlib
        sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
        sums = f"{sha}  ClaudeSwitcher-{release_version}-macos-universal-app-only.zip\n"
        return zip_path, sums

    def test_full_swap_success(self):
        zip_path, sums = self._prepare_release_zip("9.9.9")
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        run = self.run_harness(
            'app_self_update "manual"; echo "rc=$?"; '
            'v=$(plutil -extract CFBundleShortVersionString raw '
            f'"{self.apps_dir}/Claude Latch.app/Contents/Info.plist"); echo "now=$v"',
            zip_path=zip_path, sums=sums, remote_version="9.9.9")
        self.assertIn("rc=0", run.stdout, run.stderr[-500:])
        self.assertIn("已更新到 9.9.9", run.stdout)
        self.assertIn("now=9.9.9", run.stdout, "换装后 bundle 版本必须是目标版本")
        self.assertEqual((self.base / "version.txt").read_text(encoding="utf-8").strip(), "9.9.9")
        self.assertFalse((self.base / "app-update-disabled").exists(), "成功不得触发熔断")
        # 备份清理:成功后不得残留 .old-*
        leftovers = list(self.apps_dir.glob("Claude Latch.app.old-*"))
        self.assertEqual(leftovers, [], "成功换装后旧 bundle 备份应被清理")

    def test_legacy_bundle_migrates_to_claude_latch(self):
        """从旧名 Claude 环境检查器.app 升级：成功后落到新名并清理旧 bundle。"""
        zip_path, sums = self._prepare_release_zip("9.9.9")
        legacy = self.apps_dir / "Claude 环境检查器.app"
        make_fake_app(legacy, "1.0.0")
        run = self.run_harness(
            'app_self_update "manual"; echo "rc=$?"; '
            'app_find_bundle',
            zip_path=zip_path, sums=sums, remote_version="9.9.9")
        self.assertIn("rc=0", run.stdout, run.stderr[-500:])
        new_bundle = self.apps_dir / "Claude Latch.app"
        self.assertTrue((new_bundle / "Contents/Info.plist").is_file())
        self.assertFalse(legacy.exists(), "迁移成功后应清理旧名 bundle")
        with open(new_bundle / "Contents/Info.plist", "rb") as f:
            self.assertEqual(plistlib.load(f)["CFBundleShortVersionString"], "9.9.9")
        self.assertIn(str(new_bundle), run.stdout)
        self.assertEqual(list(self.apps_dir.glob("*.old-*")), [])

    def test_legacy_bundle_rolls_back_on_selfcheck_failure(self):
        """旧名迁移期间自检失败：必须把旧 bundle 放回原路径，不能丢。"""
        zip_path, sums = self._prepare_release_zip("8.8.8", release_version="9.9.9")
        legacy = self.apps_dir / "Claude 环境检查器.app"
        make_fake_app(legacy, "1.0.0")
        run = self.run_harness('app_self_update "manual"; echo "rc=$?"',
                               zip_path=zip_path, sums=sums, remote_version="9.9.9")
        self.assertIn("rc=1", run.stdout)
        self.assertTrue((legacy / "Contents/Info.plist").is_file(), "失败后旧名 bundle 必须恢复")
        self.assertFalse((self.apps_dir / "Claude Latch.app").exists())
        with open(legacy / "Contents/Info.plist", "rb") as f:
            self.assertEqual(plistlib.load(f)["CFBundleShortVersionString"], "1.0.0")
        self.assertEqual(list(self.apps_dir.glob("*.old-*")), [])

    def test_full_swap_from_old_gui_schedules_relaunch(self):
        """旧版 App 的 relaunchApp() 改不到：换装成功后由新核心接手重启。"""
        zip_path, sums = self._prepare_release_zip("9.9.9")
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        run = self.run_harness(
            'ps() { case "$*" in '
            '"-p $PPID -o comm=") echo "/Volumes/Fake/Claude Latch.app/Contents/MacOS/ClaudeSwitcher" ;; '
            '*) echo "" ;; esac; }; '
            'app_schedule_relaunch() { echo "SCHEDULED pid=$1 bundle=$2 log=$3"; }; '
            'app_self_update "manual"; echo "rc=$?"',
            zip_path=zip_path, sums=sums, remote_version="9.9.9")
        self.assertIn("rc=0", run.stdout, run.stderr[-500:])
        self.assertIn("正在自动重启 App 到新版", run.stdout)
        self.assertIn("SCHEDULED pid=", run.stdout, "旧 App 必须交给核心 helper 重启")
        self.assertIn("bundle=" + str(self.apps_dir / "Claude Latch.app"), run.stdout)
        self.assertIn("log=" + str(self.base / "update.log"), run.stdout)
        with open(self.apps_dir / "Claude Latch.app/Contents/Info.plist", "rb") as f:
            self.assertEqual(plistlib.load(f)["CFBundleShortVersionString"], "9.9.9")

    def test_full_swap_from_new_gui_does_not_double_relaunch(self):
        """新版 App 自己会调 relaunchApp()：核心不得再派第二个 helper 抢着 open。"""
        zip_path, sums = self._prepare_release_zip("9.9.9")
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0",
                      auto_relaunch=True)
        run = self.run_harness(
            'ps() { case "$*" in '
            '"-p $PPID -o comm=") echo "/Volumes/Fake/Claude Latch.app/Contents/MacOS/ClaudeSwitcher" ;; '
            '*) echo "" ;; esac; }; '
            'app_schedule_relaunch() { echo "SHOULD_NOT_SCHEDULE"; }; '
            'app_self_update "manual"; echo "rc=$?"',
            zip_path=zip_path, sums=sums, remote_version="9.9.9")
        self.assertIn("rc=0", run.stdout, run.stderr[-500:])
        self.assertIn("正在自动重启 App 到新版", run.stdout)
        self.assertNotIn("SHOULD_NOT_SCHEDULE", run.stdout,
                         "带标记的新版 App 会自己重启，核心重复调度会多开一个 helper")

    def test_terminal_update_app_does_not_autorestart(self):
        """终端/LaunchAgent 跑 update-app：没有父 App 可重启，也不该猜。"""
        zip_path, sums = self._prepare_release_zip("9.9.9")
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        run = self.run_harness(
            'ps() { case "$*" in "-p $PPID -o comm=") echo "/bin/zsh" ;; '
            '"-p $PPID -o ppid=") echo "1" ;; *) echo "" ;; esac; }; '
            'app_schedule_relaunch() { echo "SHOULD_NOT_SCHEDULE"; }; '
            'app_self_update "manual"; echo "rc=$?"',
            zip_path=zip_path, sums=sums, remote_version="9.9.9")
        self.assertIn("rc=0", run.stdout, run.stderr[-500:])
        self.assertNotIn("SHOULD_NOT_SCHEDULE", run.stdout)
        self.assertIn("重新启动 App 后生效", run.stdout)

    def test_parent_gui_detection_scans_ancestors(self):
        """App 直接起 bash 时父进程就是 ClaudeSwitcher；隔一层包装也认得出。"""
        run = self.run_harness(
            'ps() { case "$*" in '
            '"-p $PPID -o comm=") echo "/Volumes/Fake/Claude Latch.app/Contents/MacOS/ClaudeSwitcher" ;; '
            '*) echo "" ;; esac; }; '
            'got=$(app_parent_gui_pid) && echo "found=$got" || echo "miss"')
        self.assertRegex(run.stdout, r"found=\d+")
        self.assertNotIn("miss", run.stdout)
        run = self.run_harness(
            'ps() { case "$*" in '
            '"-p $PPID -o comm=") echo "/bin/zsh" ;; '
            '"-p $PPID -o ppid=") echo "777" ;; '
            '"-p 777 -o comm=") echo "/Volumes/Fake/Claude Latch.app/Contents/MacOS/ClaudeSwitcher" ;; '
            '*) echo "" ;; esac; }; '
            'got=$(app_parent_gui_pid) && echo "found=$got" || echo "miss"')
        self.assertIn("found=777", run.stdout)
        run = self.run_harness(
            'ps() { case "$*" in '
            '"-p $PPID -o comm=") echo "/bin/zsh" ;; '
            '"-p $PPID -o ppid=") echo "1" ;; *) echo "" ;; esac; }; '
            'app_parent_gui_pid >/dev/null && echo "found" || echo "miss"')
        self.assertIn("miss", run.stdout)

    def test_schedule_relaunch_kills_old_pid_and_opens_new_bundle(self):
        """helper 端到端：等脚本返回 → SIGTERM 旧进程 → open 新包 → 写 update.log。"""
        import time
        bundle = self.apps_dir / "Claude Latch.app"
        bundle.mkdir()
        open_log = Path(self.tmp) / "open-args"
        fake_open = Path(self.tmp) / "fake-open"
        fake_open.write_text('#!/bin/bash\nprintf "%s" "$1" > "%s"\nexit 0\n'
                             % ("%s", open_log), encoding="utf-8")
        fake_open.chmod(0o755)
        # 让 sleep 由中间 shell 拉起后脱离，父进程退出后由 launchd 收尸，
        # 否则它是 Python 的子进程，kill -0 看到的会是僵尸而不是 ESRCH。
        old_pid = int(subprocess.check_output(
            ["/bin/sh", "-c", "/bin/sleep 30 >/dev/null 2>&1 & echo $!"],
            text=True).strip())
        log = self.base / "update.log"
        script = "\n".join([
            "set -u",
            extract("app_schedule_relaunch"),
            'app_schedule_relaunch "$1" "$2" "$3"',
        ])
        env = dict(os.environ, CLAUDE_SWITCHER_OPEN_BIN=str(fake_open))
        env.pop("PYTHONPATH", None)
        try:
            subprocess.run(["/bin/bash", "-c", script, "cs-test",
                            str(old_pid), str(bundle), str(log)],
                           env=env, text=True, capture_output=True, timeout=10,
                           check=True)
            deadline = time.time() + 8
            while time.time() < deadline:
                if log.exists() and "已重新打开 App" in log.read_text(encoding="utf-8"):
                    break
                time.sleep(0.1)
            text = log.read_text(encoding="utf-8") if log.exists() else ""
            self.assertIn("旧 App 已退出，正在打开新版", text)
            self.assertIn("已重新打开 App", text)
            self.assertNotIn("失败", text)
            self.assertEqual(open_log.read_text(encoding="utf-8"), str(bundle))
            with self.assertRaises(ProcessLookupError):
                os.kill(old_pid, 0)
        finally:
            try:
                os.kill(old_pid, 9)
            except ProcessLookupError:
                pass

    def test_app_bundle_templates_carry_auto_relaunch_marker(self):
        """打包脚本与安装器现场编译的 App 都必须带标记，否则新 App 会被当旧 App。"""
        for rel in ("scripts/package-macos.sh", "installer/安装.command"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("<key>ClaudeSwitcherAutoRelaunch</key><true/>", text, rel)

    def test_bad_zip_two_fails_keeps_old_bundle(self):
        zip_path, sums = self._prepare_release_zip("9.9.9")
        # sums 与 zip 不匹配(校验必败)
        wrong_sums = "0" * 64 + "  ClaudeSwitcher-9.9.9-macos-universal-app-only.zip\n"
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        old_plist = self.apps_dir / "Claude Latch.app/Contents/Info.plist"
        with open(old_plist, "rb") as f:
            old_version = plistlib.load(f)["CFBundleShortVersionString"]
        run = self.run_harness('app_self_update "manual"; echo "rc=$?"',
                               zip_path=zip_path, sums=wrong_sums, remote_version="9.9.9")
        self.assertIn("两次未过", run.stdout, "校验两次失败必须放弃")
        self.assertIn("rc=1", run.stdout)
        # 旧 bundle 完好可用
        with open(old_plist, "rb") as f:
            self.assertEqual(plistlib.load(f)["CFBundleShortVersionString"], old_version)

    def test_selfcheck_failure_rolls_back_then_circuit_breaks(self):
        # 包内版本 ≠ 目标版本 → 校验通过但自检失败 → 回滚;第二次 → 熔断哨兵
        zip_path, sums = self._prepare_release_zip("8.8.8", release_version="9.9.9")
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        run = self.run_harness(
            'app_self_update "manual"; echo "rc1=$?"; '
            'app_self_update "manual"; echo "rc2=$?"; '
            f'[ -f "{self.base}/app-update-disabled" ] && echo "BREAKER=on"',
            zip_path=zip_path, sums=sums, remote_version="9.9.9")
        self.assertIn("rc1=1", run.stdout)
        self.assertIn("rc2=1", run.stdout)
        self.assertIn("BREAKER=on", run.stdout, "连续 2 轮失败必须熔断")
        with open(self.apps_dir / "Claude Latch.app/Contents/Info.plist", "rb") as f:
            self.assertEqual(plistlib.load(f)["CFBundleShortVersionString"], "1.0.0",
                             "回滚后必须是旧版本")

    def test_circuit_breaker_auto_skips_manual_heals(self):
        # 熔断后 --auto SKIP;手动执行成功(换正常包)后哨兵解除
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        zip_path, sums = self._prepare_release_zip("9.9.9")
        run = self.run_harness(
            f'touch "{self.base}/app-update-disabled"; '
            'app_self_update "--auto"; echo "auto_rc=$?"; '
            'app_self_update "manual"; echo "manual_rc=$?"; '
            f'[ -f "{self.base}/app-update-disabled" ] && echo "STILL=on" || echo "STILL=off"',
            zip_path=zip_path, sums=sums, remote_version="9.9.9")
        self.assertIn("已熔断停用", run.stdout)
        self.assertIn("auto_rc=0", run.stdout, "--auto 熔断时安全跳过,不算失败")
        self.assertIn("manual_rc=0", run.stdout)
        self.assertIn("STILL=off", run.stdout, "手动成功后熔断哨兵应解除")

    def test_auto_respects_switch(self):
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        zip_path, sums = self._prepare_release_zip("9.9.9")
        run = self.run_harness(
            f'printf \'{{"app_auto_update": false}}\' > "{self.base}/checks.json"; '
            'app_self_update "--auto"; echo "rc=$?"',
            zip_path=zip_path, sums=sums, remote_version="9.9.9")
        self.assertIn("app_auto_update 已关闭", run.stdout)
        self.assertIn("rc=0", run.stdout)
        # 开关只约束 --auto:手动照常走完
        run = self.run_harness(
            f'printf \'{{"app_auto_update": false}}\' > "{self.base}/checks.json"; '
            'app_self_update "manual" >/dev/null; echo "rc=$?"; '
            'v=$(plutil -extract CFBundleShortVersionString raw '
            f'"{self.apps_dir}/Claude Latch.app/Contents/Info.plist"); echo "now=$v"',
            zip_path=zip_path, sums=sums, remote_version="9.9.9")
        self.assertIn("rc=0", run.stdout)
        self.assertIn("now=9.9.9", run.stdout, "开关不得限制手动显式更新")

    def test_busy_guard_skips(self):
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        zip_path, sums = self._prepare_release_zip("9.9.9")
        # 在 harness 里起一个匹配 busy 模式的假进程
        fake_core = Path(self.tmp) / "claude-switch.sh"
        fake_core.write_text("#!/bin/bash\nsleep 5\n")
        fake_core.chmod(0o755)
        proc = subprocess.Popen(["/bin/bash", str(fake_core), "check"],
                                stdout=subprocess.DEVNULL)
        try:
            run = self.run_harness(
                'app_self_update "manual"; echo "rc=$?"; '
                'v=$(plutil -extract CFBundleShortVersionString raw '
                f'"{self.apps_dir}/Claude Latch.app/Contents/Info.plist"); echo "now=$v"',
                zip_path=zip_path, sums=sums, remote_version="9.9.9",
                busy_stub=False)
            self.assertIn("本轮跳过 App 更新", run.stdout)
            self.assertIn("rc=0", run.stdout)
            self.assertIn("now=1.0.0", run.stdout, "忙时不换装")
        finally:
            proc.kill()
            proc.wait()

    def test_low_disk_aborts(self):
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        zip_path, sums = self._prepare_release_zip("9.9.9")
        run = self.run_harness('app_self_update "manual"; echo "rc=$?"',
                               zip_path=zip_path, sums=sums,
                               remote_version="9.9.9", disk_free_mb=100)
        self.assertIn("磁盘余量不足", run.stdout)
        self.assertIn("rc=1", run.stdout)
        with open(self.apps_dir / "Claude Latch.app/Contents/Info.plist", "rb") as f:
            self.assertEqual(plistlib.load(f)["CFBundleShortVersionString"], "1.0.0")

    def test_network_fail_no_bundle_touch(self):
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        zip_path, sums = self._prepare_release_zip("9.9.9")
        # curl 全部失败:latest 拿不到 → 直接失败;旧 bundle 不动
        run = self.run_harness('app_self_update "manual"; echo "rc=$?"',
                               zip_path=zip_path, sums=sums,
                               remote_version="", curl_fail=99)
        self.assertIn("获取远端最新版本失败", run.stdout)
        self.assertIn("rc=1", run.stdout)

    def test_download_retry_then_giveup(self):
        make_fake_app(self.apps_dir / "Claude Latch.app", "1.0.0")
        zip_path, sums = self._prepare_release_zip("9.9.9")
        # 前 2 次 zip 下载失败(第 1 次 latest 成功,2/3 是 zip 失败,第 4 次起恢复)
        # → 两次尝试都碰上失败 → 放弃
        run = self.run_harness('app_self_update "manual"; echo "rc=$?"',
                               zip_path=zip_path, sums=sums,
                               remote_version="9.9.9", curl_fail=3)
        self.assertIn("两次未过", run.stdout)
        with open(self.apps_dir / "Claude Latch.app/Contents/Info.plist", "rb") as f:
            self.assertEqual(plistlib.load(f)["CFBundleShortVersionString"], "1.0.0")

    # ---- 接线 ----

    def test_update_check_aggregates_both_channels_without_masking_failure(self):
        harness = "\n".join([
            'set -u',
            'self_update() { echo "$CORE_OUT"; return "$CORE_RC"; }',
            'app_self_update() { echo "$APP_OUT"; return "$APP_RC"; }',
            extract("update_check"),
            'CORE_OUT="FAIL:下载或解压失败"; CORE_RC=1',
            'APP_OUT="INFO:App 有更新 1.0.0 → 2.0.0"; APP_RC=0',
            'update_check; echo "rc=$?"',
        ])
        run = subprocess.run(["/bin/bash", "-c", harness], text=True,
                             capture_output=True, timeout=10)
        self.assertIn("CORE_UPDATE=error", run.stdout)
        self.assertIn("APP_UPDATE=available", run.stdout,
                      "核心检查失败不得掩盖 App 检查结果")
        self.assertIn("APP_LOCAL=1.0.0", run.stdout,
                      "面板要显示本地版本，不能只给一句「有更新」")
        self.assertIn("APP_REMOTE=2.0.0", run.stdout)
        self.assertIn("UPDATE_AVAILABLE=1", run.stdout)
        self.assertIn("rc=1", run.stdout, "任一检查失败都必须返回非零")

    def test_update_check_reports_core_remote_date(self):
        """核心没有语义版本号，远端日期就是界面能显示的唯一时间证据。"""
        harness = "\n".join([
            'self_update() { echo "INFO:发现新版本 2026-12-06"; }',
            'app_self_update() { echo "OK:App 已是最新(2.0.0)"; }',
            extract("update_check"),
            'update_check; echo "rc=$?"',
        ])
        run = subprocess.run(["/bin/bash", "-c", harness], text=True,
                             capture_output=True, timeout=10)
        self.assertIn("CORE_UPDATE=available", run.stdout)
        self.assertIn("CORE_REMOTE_DATE=2026-12-06", run.stdout)
        self.assertIn("UPDATE_AVAILABLE=1", run.stdout)

    def test_update_check_reports_local_ahead_core_as_current(self):
        """本机核心比远端新（本地开发构建没推送）：算 current + CORE_NOTE=ahead，不催更新。"""
        harness = "\n".join([
            'self_update() { echo "OK:已是最新版本(本机核心较远端新)"; }',
            'app_self_update() { echo "OK:App 已是最新(2.0.0)"; }',
            extract("update_check"),
            'update_check; echo "rc=$?"',
        ])
        run = subprocess.run(["/bin/bash", "-c", harness], text=True,
                             capture_output=True, timeout=10)
        self.assertIn("CORE_UPDATE=current", run.stdout)
        self.assertIn("CORE_NOTE=ahead", run.stdout)
        self.assertIn("UPDATE_AVAILABLE=0", run.stdout)
        self.assertIn("rc=0", run.stdout)

    def test_update_check_reports_current_channels(self):
        harness = "\n".join([
            'self_update() { echo "OK:已是最新版本"; }',
            'app_self_update() { echo "OK:App 已是最新(2.0.0)"; }',
            extract("update_check"),
            'update_check; echo "rc=$?"',
        ])
        run = subprocess.run(["/bin/bash", "-c", harness], text=True,
                             capture_output=True, timeout=10)
        self.assertIn("CORE_UPDATE=current", run.stdout)
        self.assertIn("APP_UPDATE=current", run.stdout)
        self.assertIn("APP_LOCAL=2.0.0", run.stdout)
        self.assertIn("APP_REMOTE=2.0.0", run.stdout)
        self.assertIn("UPDATE_AVAILABLE=0", run.stdout)
        self.assertIn("rc=0", run.stdout)

    def test_dispatch_and_auto_wiring(self):
        sh = CORE.read_text(encoding="utf-8")
        self.assertIn("update-check) update_check", sh, "update-check 必须聚合两个通道")
        # 2026-12-14 起这个入口先过 live_guard(Claude 在跑就 SKIP),所以断言要
        # 允许中间那段闸门 —— 原来写死 "update-app) app_self_update" 会误报。
        self.assertRegex(sh, r"(?m)^\s*update-app\)[^\n]*app_self_update",
                         "update-app 手动入口必须存在,且仍落到 app_self_update")
        self.assertIn("app_self_update --auto", sh, "--auto 必须接在 update 链路后")
        # busy guard / 熔断哨兵 / 开关读取的函数都在
        for fn in ("app_update_busy", "app_auto_update_enabled", "app_find_bundle"):
            self.assertIn(f"{fn}()", sh)

    def test_relaunch_never_opens_a_second_instance(self):
        """「重新启动 App」不许用 open -n。

        `man open`：-n 是「even if one is already running」。旧写法
        `sleep 1; open -n <path>` 是**先拉后杀**，旧实例只要没在同一瞬间退干净
        就留下两个二进制相同的实例，两个 App 各起一份看门狗互相抢 watch.pid。
        2026-12-13 实测：pid 37842 与 75090 并存。

        正确顺序是**先等旧 pid 消失再 open**（不带 -n），单实例交给
        LaunchServices 保证。这条用例只钉两个事实，免得有人图省事改回去。
        """
        app = (ROOT / "app/main.swift").read_text(encoding="utf-8")
        start = app.index("func relaunchApp()")
        body = app[start:app.index("\n    }\n", start)]
        self.assertNotIn("open -n", body, "open -n 必然多开，改回去等于把症状一起改回来")
        self.assertIn("kill -0", body, "必须先等旧 pid 消失再 open")
        self.assertLess(body.index("kill -0"), body.index("/usr/bin/open"),
                        "顺序反了就回到「先拉后杀」")

    def test_relaunch_retries_open_and_records_a_failure(self):
        """「点了重新启动，什么也没发生」必须留下证据(2026-12-14 11:26)。

        那次是换装窗口：/Applications 下旧的 bundle 已被删、新的还没到位，
        `open` 当场失败，而脚本不看返回值 —— 用户看到的就是纯静默。
        现在 open 最多试 5 次、间隔 1 秒，全失败就写 update.log。
        """
        app = (ROOT / "app/main.swift").read_text(encoding="utf-8")
        start = app.index("func relaunchApp()")
        body = app[start:app.index("\n    }\n", start)]
        self.assertIn("while [ $n -lt 5 ]", body, "open 必须重试，换装窗口里一次不成很常见")
        self.assertIn('>> \\"$HOME/.claude-switcher/update.log\\"', body,
                      "五次都失败要写日志，否则下一次只能靠猜")
        # 仍然不许退回到「先拉后杀」
        self.assertNotIn("open -n", body)

    def test_relaunch_termination_cannot_stall(self):
        """「点重新启动没反应」要两层兜底：终止放行 + 自己兜底退出 + 每条结局留日志。

        旧写法只派 helper 再 NSApp.terminate(nil)：terminate 一旦被退出守卫取消，
        helper 空等 30 秒后静默退出，界面永远停在「更新完成，重新启动 App 后生效」。
        """
        app = (ROOT / "app/main.swift").read_text(encoding="utf-8")
        start = app.index("func relaunchApp()")
        body = app[start:app.index("\n    }\n", start)]
        self.assertIn("guard !relaunching", body, "连点两次不能派两个 helper")
        self.assertIn("relaunching = true", body, "重启期间必须放行退出守卫")
        self.assertIn("guard canQuit else", body, "守卫拦着时要当场说明，不能派 helper 空等")
        self.assertIn("stopWatch()", body, "兜底 exit(0) 不走 delegate，必须先收巡守")
        self.assertIn("DispatchQueue.main.asyncAfter", body,
                      "terminate 被延后时要有兜底退出，不能无限悬着")
        self.assertIn("exit(0)", body)
        self.assertIn("旧进程 10 秒内没有退出", body, "等旧进程超时要写日志")
        self.assertIn("已重新打开 App", body, "成功重启也写一行，事后能验证链路")
        canquit = app[app.index("var canQuit: Bool"):]
        self.assertIn("relaunching ||", canquit[:200],
                      "canQuit 必须为 relaunching 开绿灯，否则 terminate 被取消")


if __name__ == "__main__":
    unittest.main()
