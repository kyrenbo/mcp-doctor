"""mcp-doctor CLI 入口：诊断目标 MCP server 的工程健康。"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import sys

from .report import report_json
from .rules import available_rules, run_all_checks, run_selected_checks
from .session import SessionDriver


def _colorize(status: str) -> str:
    colors = {'PASS': '\033[32m', 'WARN': '\033[33m', 'FAIL': '\033[31m',
              'SKIP': '\033[36m'}
    return colors.get(status, '') + status + '\033[0m'


def main() -> int:
    parser = argparse.ArgumentParser(
        prog='mcp-doctor',
        description='MCP server 工程健康诊断器：协议合规/EOF 级联/编码崩溃/污染检测，'
                    '一条命令找出你的 MCP server 为什么连不上/会挂/乱码')
    parser.add_argument('--version', action='version', version='mcp-doctor 0.1.0')
    parser.add_argument('--timeout', type=float, default=10.0,
                        help='每步协议交互的超时秒数（默认 10）')
    parser.add_argument('--quiet', action='store_true',
                        help='只输出报告不输出过程')
    parser.add_argument('--format', choices=['text', 'json'], default='text',
                        help='报告格式：text（人读，默认）/ json（机器可读，CI/agent 解析）')
    parser.add_argument('--rules', default='',
                        help='只跑选中的规则，逗号分隔（如 startup-timeout,eof-cascade）；'
                             f'默认全部。可选：{",".join(available_rules())}')
    parser.add_argument('server_cmd', nargs='+',
                        help='目标 MCP server 启动命令（-- 之后的部分）')
    args = parser.parse_args()

    server_cmd = args.server_cmd
    with contextlib.suppress(Exception):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    selected = [n.strip() for n in args.rules.split(',') if n.strip()]
    unknown = [n for n in selected if n not in available_rules()]
    if unknown:
        print(f'未知规则: {", ".join(unknown)}；可选: {", ".join(available_rules())}')
        return 2

    driver = SessionDriver(server_cmd, timeout=args.timeout)
    loop = asyncio.new_event_loop()
    try:
        log = loop.run_until_complete(driver.run())
    finally:
        loop.close()

    results = run_selected_checks(log, selected) if selected else run_all_checks(log)

    if args.format == 'json':
        print(report_json(log, server_cmd))
        return 1 if any(r.status == 'FAIL' for r in results) else 0

    if not args.quiet:
        print('\n===== mcp-doctor 诊断报告 =====')
        print(f'目标: {" ".join(server_cmd)}')
        print(f"已暴露工具: {', '.join(log.tools) if log.tools else '（无）'}\n")

    failures = 0
    for r in results:
        mark = _colorize(r.status)
        line = f'[{mark}] {r.rule:<20} {r.detail}'
        if r.evidence:
            line += f'\n         ↳ 证据: {r.evidence[:120]}'
        print(line)
        if r.status == 'FAIL':
            failures += 1

    total = len(results)
    ok = total - failures
    print(f'\n结论: {ok}/{total} 项通过' + ('，存在需要修复的问题' if failures else ''))

    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
