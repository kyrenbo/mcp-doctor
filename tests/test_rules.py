"""规则引擎单元测试（用构造的 SessionLog，零子进程）"""
from mcp_doctor.rules import (
    FAIL,
    PASS,
    SKIP,
    WARN,
    check_duplicate_tool_names,
    check_encoding_crash,
    check_eof_cascade,
    check_startup_timeout,
    check_stderr_pollution,
    check_tools_schema,
    check_unicode_echo,
)
from mcp_doctor.session import SessionLog


def _healthy_log() -> SessionLog:
    log = SessionLog()
    log.initialized = True
    log.tools = ['echo']
    log.clean_exit = True
    log.exit_code = 0
    log.unicode_echo_response = '{"content": "中文🇨🇳测试"}'
    return log


class TestStartupTimeout:
    def test_fail_when_not_initialized(self):
        log = SessionLog()
        r = check_startup_timeout(log)
        assert r.status == FAIL

    def test_pass_when_initialized(self):
        r = check_startup_timeout(_healthy_log())
        assert r.status == PASS

    def test_spawn_failure(self):
        log = SessionLog()
        log.crash_output = 'spawn 失败: WinError 193'
        r = check_startup_timeout(log)
        assert r.status == FAIL and 'spawn' in r.detail


class TestEofCascade:
    def test_fail_on_hang(self):
        log = _healthy_log()
        log.clean_exit = False
        log.exit_code = None
        r = check_eof_cascade(log)
        assert r.status == FAIL and '死锁' in r.detail

    def test_pass_on_clean_exit(self):
        r = check_eof_cascade(_healthy_log())
        assert r.status == PASS


class TestStderrPollution:
    def test_fail_on_polluted_stdout(self):
        log = _healthy_log()
        log.non_json_stdout = ['[INFO] server started', 'DEBUG: x']
        r = check_stderr_pollution(log)
        assert r.status == FAIL and '非 JSON' in r.detail

    def test_pass_on_clean_stdout(self):
        r = check_stderr_pollution(_healthy_log())
        assert r.status == PASS


class TestEncodingCrash:
    def test_fail_on_crash(self):
        log = _healthy_log()
        log.crash_output = "UnicodeEncodeError: 'gbk' codec"
        r = check_encoding_crash(log)
        assert r.status == FAIL

    def test_pass_without_crash(self):
        r = check_encoding_crash(_healthy_log())
        assert r.status == PASS


class TestUnicodeEcho:
    def test_warn_when_no_response(self):
        log = _healthy_log()
        log.unicode_echo_response = ''
        r = check_unicode_echo(log)
        assert r.status == WARN

    def test_fail_when_mojibake(self):
        log = _healthy_log()
        log.unicode_echo_response = '{"content": "ä¸­æ–‡"}'   # mojibake
        r = check_unicode_echo(log)
        assert r.status == FAIL

    def test_pass_when_intact(self):
        r = check_unicode_echo(_healthy_log())
        assert r.status == PASS


class TestToolsSchema:
    def test_warn_when_no_tools(self):
        log = _healthy_log()
        log.tools = []
        r = check_tools_schema(log)
        assert r.status == WARN

    def test_pass_when_named(self):
        r = check_tools_schema(_healthy_log())
        assert r.status == PASS


class TestDuplicateTools:
    def test_skip_when_no_tools(self):
        log = _healthy_log()
        log.tools = []
        r = check_duplicate_tool_names(log)
        assert r.status == SKIP

    def test_fail_on_duplicate_names(self):
        log = _healthy_log()
        log.tools = ['echo', 'search', 'echo', 'echo', 'search']
        r = check_duplicate_tool_names(log)
        assert r.status == FAIL
        assert 'echo' in r.detail and 'search' in r.detail
        assert r.detail.count('重复') == 1   # 去重报告：同名只报一次

    def test_pass_when_unique(self):
        log = _healthy_log()
        log.tools = ['echo', 'search', 'copy']
        r = check_duplicate_tool_names(log)
        assert r.status == PASS


class TestRuleSelector:
    def test_subset_only_runs_selected(self):
        from mcp_doctor.rules import run_selected_checks

        log = _healthy_log()
        results = run_selected_checks(log, ['eof-cascade'])
        assert [r.rule for r in results] == ['eof-cascade']

    def test_results_follow_registration_order(self):
        """传入乱序名字，结果仍按 ALL_CHECKS 注册顺序"""
        from mcp_doctor.rules import run_selected_checks

        log = _healthy_log()
        results = run_selected_checks(log, ['tools-schema', 'startup-timeout'])
        assert [r.rule for r in results] == ['startup-timeout', 'tools-schema']

    def test_unknown_name_yields_nothing(self):
        from mcp_doctor.rules import run_selected_checks

        results = run_selected_checks(_healthy_log(), ['no-such-rule'])
        assert results == []

    def test_available_rules_covers_all(self):
        from mcp_doctor.rules import ALL_CHECKS, available_rules, rule_name

        names = available_rules()
        assert len(names) == len(ALL_CHECKS) == len(set(names))   # 全覆盖且无重名
        assert 'duplicate-tool-names' in names
        assert names[0] == 'startup-timeout'   # 注册顺序
        assert rule_name(ALL_CHECKS[-1]) == names[-1]


class TestRunAll:
    def test_single_rule_exception_does_not_block_others(self):
        """单条规则自身异常不阻塞其他规则（monkeypatch ALL_CHECKS 元素）"""
        from mcp_doctor import rules

        def boom(log):
            raise RuntimeError('规则内部炸了')

        original = list(rules.ALL_CHECKS)
        rules.ALL_CHECKS[0] = boom
        try:
            log = _healthy_log()
            results = rules.run_all_checks(log)
            assert any(r.rule == 'boom' and r.status == FAIL
                       for r in results)   # 异常规则被捕获为 FAIL 结果
            # 其他规则照常执行
            assert any(r.rule == 'eof-cascade' for r in results)
        finally:
            rules.ALL_CHECKS[0] = original[0]
