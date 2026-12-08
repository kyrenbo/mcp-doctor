"""诊断报告的结构化输出——JSON 机器可读格式。

供 CI/agent 解析：规则/状态/证据逐条列出，附统计摘要。
与人读报告同源（同一 results 列表），保证两种视图永远一致。
"""
from __future__ import annotations

import json

from .rules import run_all_checks
from .session import SessionLog


def build_report(log: SessionLog, server_cmd: list,
                 results_override: list | None = None) -> dict:
    """SessionLog → 结构化诊断报告（dict，JSON 可序列化）。

    results_override：测试注入用（默认走 run_all_checks 真实规则）。
    """
    results = results_override if results_override is not None else run_all_checks(log)
    items = [
        {
            'rule': r.rule,
            'status': r.status,
            'detail': r.detail,
            'evidence': r.evidence[:200] if r.evidence else '',
        }
        for r in results
    ]
    failures = sum(1 for i in items if i['status'] == 'FAIL')
    warns = sum(1 for i in items if i['status'] == 'WARN')
    return {
        'target': ' '.join(server_cmd),
        'tools': list(log.tools),
        'passed': len(items) - failures,
        'total': len(items),
        'failures': failures,
        'warnings': warns,
        'ok': failures == 0,
        'results': items,
    }


def report_json(log: SessionLog, server_cmd: list,
                results_override: list | None = None,
                indent: int | None = 2) -> str:
    """结构化报告 → JSON 字符串"""
    return json.dumps(build_report(log, server_cmd, results_override=results_override),
                      ensure_ascii=False, indent=indent)
