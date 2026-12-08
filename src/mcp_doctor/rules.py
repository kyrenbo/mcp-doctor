"""mcp-doctor 检测规则引擎：每条规则一个 checker，返回 CheckResult。

规则全部来自真实踩坑实录（mcp-tap/mcp-chinese-holiday 开发中验证）：
1. startup-timeout    server N 秒内无 initialize 响应
2. eof-cascade        客户端关 stdin 后 server 未在宽限期内退出（三层管道死锁）
3. stderr-pollution   stderr 内容泄漏到 stdout 数据通道
4. encoding-crash     中文/emoji 参数导致 server 崩溃（Windows GBK 典型）
5. unicode-echo       unicode 回环保真（不丢字符不乱码）
6. tools-schema       tools/list 返回的每个工具有 name+description
7. duplicate-tool-names  tools/list 返回同名工具（MCP name 应唯一，重复导致客户端路由覆盖）
"""

from __future__ import annotations

from .session import CheckResult, SessionLog

PASS = 'PASS'
WARN = 'WARN'
FAIL = 'FAIL'
SKIP = 'SKIP'


def check_startup_timeout(log: SessionLog) -> CheckResult:
    """规则 1：server 是否在超时内完成 initialize"""
    if log.crash_output and not log.initialized:
        return CheckResult('startup-timeout', FAIL,
                           detail=f'spawn 失败: {log.crash_output[:120]}')
    if not log.initialized:
        return CheckResult('startup-timeout', FAIL,
                           detail='server 未在超时窗口内响应 initialize',
                           evidence='\n'.join(log.stdout_lines[-5:]))
    return CheckResult('startup-timeout', PASS, detail='initialize 正常响应')


def check_eof_cascade(log: SessionLog) -> CheckResult:
    """规则 2：客户端关闭 stdin 后 server 是否干净退出（级联死锁检测）"""
    if log.clean_exit:
        return CheckResult('eof-cascade', PASS, detail='stdin 关闭后 server 干净退出')
    return CheckResult(
        'eof-cascade', FAIL,
        detail='客户端关闭 stdin 后 server 未退出（三层管道死锁）——'
               'server 应在 stdin EOF 后自行退出',
        evidence=f'exit_code={log.exit_code}')


def check_stderr_pollution(log: SessionLog) -> CheckResult:
    """规则 3：stdout 数据通道里混入非 JSON 行（日志/调试输出污染）"""
    if not log.non_json_stdout:
        return CheckResult('stderr-pollution', PASS,
                           detail='stdout 全部为合法 JSON 帧')
    sample = log.non_json_stdout[0][:120]
    return CheckResult(
        'stderr-pollution', FAIL,
        detail=f'stdout 混入 {len(log.non_json_stdout)} 行非 JSON 内容'
               f'（调试输出应走 stderr）',
        evidence=sample)


def check_encoding_crash(log: SessionLog) -> CheckResult:
    """规则 4：中文/emoji 参数导致 server 崩溃（Windows GBK 典型）"""
    if log.crash_output:
        return CheckResult('encoding-crash', FAIL,
                           detail=f'server 进程崩溃: {log.crash_output[:120]}')
    return CheckResult('encoding-crash', PASS, detail='unicode 参数未导致崩溃')


def check_unicode_echo(log: SessionLog) -> CheckResult:
    """规则 5：unicode 回环保真（中文/emoji 不丢不乱码）"""
    if not log.tools:
        return CheckResult('unicode-echo', SKIP, detail='server 无可用工具')
    resp = log.unicode_echo_response
    if not resp:
        return CheckResult('unicode-echo', WARN, detail='工具调用未获得响应')
    # 保真判定：回环响应中能找到发出的 unicode 字符
    intact = '中文' in resp and '测试' in resp
    if intact:
        return CheckResult('unicode-echo', PASS, detail='unicode 回环保真')
    return CheckResult(
        'unicode-echo', FAIL,
        detail='unicode 回环丢失字符（编码转换问题，Windows GBK 典型）',
        evidence=resp[:200])


def check_tools_schema(log: SessionLog) -> CheckResult:
    """规则 6：tools/list 的每个工具有 name + description"""
    # tools 原始 schema 从响应中取（此处仅检查名字列表层面的基本完整性）
    if not log.tools:
        return CheckResult('tools-schema', WARN, detail='server 没有暴露任何工具')
    unnamed = [t for t in log.tools if not t]
    if unnamed:
        return CheckResult('tools-schema', FAIL,
                           detail=f'{len(unnamed)} 个工具缺少名称')
    return CheckResult('tools-schema', PASS,
                       detail=f'{len(log.tools)} 个工具均有名称')


def check_duplicate_tool_names(log: SessionLog) -> CheckResult:
    """规则 7：tools/list 是否返回同名工具（客户端按 name 路由，重复即互相覆盖）"""
    if not log.tools:
        return CheckResult('duplicate-tool-names', SKIP, detail='server 无可用工具，跳过')
    seen: set[str] = set()
    dups: list[str] = []
    for name in log.tools:
        if name in seen and name not in dups:
            dups.append(name)
        seen.add(name)
    if dups:
        return CheckResult(
            'duplicate-tool-names', FAIL,
            detail=f'{len(dups)} 个工具名重复: {", ".join(dups)}——'
                   'MCP 工具名应唯一，客户端按 name 路由会互相覆盖',
            evidence=', '.join(dups))
    return CheckResult('duplicate-tool-names', PASS,
                       detail=f'{len(log.tools)} 个工具名全部唯一')


ALL_CHECKS = [
    check_startup_timeout,
    check_eof_cascade,
    check_stderr_pollution,
    check_encoding_crash,
    check_unicode_echo,
    check_tools_schema,
    check_duplicate_tool_names,
]


def run_all_checks(log: SessionLog) -> list[CheckResult]:
    """跑全部检测规则，返回结果列表"""
    results = []
    for checker in ALL_CHECKS:
        try:
            results.append(checker(log))
        except Exception as e:   # 单条规则异常不阻塞其他规则
            results.append(CheckResult(checker.__name__, FAIL,
                                       detail=f'规则自身异常: {e}'))
    return results


def rule_name(checker) -> str:
    """checker 函数名 → 对外规则名：check_duplicate_tool_names → duplicate-tool-names"""
    return checker.__name__[len('check_'):].replace('_', '-')


def available_rules() -> list[str]:
    """全部已注册规则名（--rules 的合法值，按执行顺序）"""
    return [rule_name(c) for c in ALL_CHECKS]


def run_selected_checks(log: SessionLog, names: list[str]) -> list[CheckResult]:
    """只跑选中的规则（CLI --rules a,b）——结果按注册顺序，不按传入顺序"""
    selected = {n.strip() for n in names if n.strip()}
    results = []
    for checker in ALL_CHECKS:
        if rule_name(checker) not in selected:
            continue
        try:
            results.append(checker(log))
        except Exception as e:   # 与全量跑一致的容错口径
            results.append(CheckResult(checker.__name__, FAIL,
                                       detail=f'规则自身异常: {e}'))
    return results
