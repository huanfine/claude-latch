#!/bin/bash
# 跑测试的唯一入口。用法: bash scripts/run-tests.sh [模块名...]
#
# 为什么要有这层:2026-12-14 我在用户跑 Claude 的时候直接 `python3 -m unittest
# discover -s tests`,858 项、每遍 16 分钟,里面大量用例走真实网络(cloudflare trace、
# claude.ai、ipinfo),打的是用户正在用的同一条固定 IP 出口。结果那条会话被挤断
# (`socket closed: 1006`),而巡检判的是 ok —— 出口 IP 没变,看不到「被挤」。
#
# 所以测试前先问一句「Claude 在不在跑」,在跑就拒绝。CI 上没有 Claude,自然放行。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

claude_busy() {
    pgrep -f "Claude.app/Contents/MacOS/Claude" >/dev/null 2>&1 && return 0
    pgrep -f "claude-code/cli.js" >/dev/null 2>&1 && return 0
    pgrep -f "@anthropic-ai/claude-code" >/dev/null 2>&1 && return 0
    pgrep -x claude >/dev/null 2>&1 && return 0
    return 1
}

if claude_busy && [ "${CLAUDE_SWITCHER_ALLOW_LIVE:-}" != "1" ]; then
    echo "✗ Claude 正在运行,拒绝跑测试。" >&2
    echo "  测试会走真实网络、占用同一条出口,足以挤断你正在用的会话。" >&2
    echo "  退出 Claude 后再跑;确实要在运行时跑,显式 CLAUDE_SWITCHER_ALLOW_LIVE=1。" >&2
    exit 3
fi

if [ "$#" -gt 0 ]; then
    # 指定模块时按模块跑:改一行代码不该把 16 分钟的全量套件拖一遍 ——
    # 长时间占用真机网络本身就是这次事故的成因。
    python3 -B -m unittest "$@"
else
    python3 -B -m unittest discover -s tests
fi
