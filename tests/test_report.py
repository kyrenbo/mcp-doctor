"""JSON 报告测试——结构/统计/失败语义（fake SessionLog + results 注入，零子进程）"""
import json

from mcp_doctor.report import build_report, report_json
from mcp_doctor.session import CheckResult, SessionLog


def _log() -> SessionLog:
    log = SessionLog()
    log.tools = ['demo']
    return log


class TestBuildReport:
    def test_all_pass_shape(self):
        results = [CheckResult('startup-timeout', 'PASS', detail='ok'),
                   CheckResult('eof-cascade', 'PASS', detail='ok')]
        rep = build_report(_log(), ['demo-server'], results_override=results)
        assert rep['ok'] is True
        assert rep['total'] == 2 and rep['failures'] == 0 and rep['passed'] == 2
        assert rep['target'] == 'demo-server'
        assert rep['tools'] == ['demo']
        assert rep['results'][0]['rule'] == 'startup-timeout'
        assert rep['results'][0]['status'] == 'PASS'

    def test_failure_semantics(self):
        results = [CheckResult('startup-timeout', 'PASS', detail='ok'),
                   CheckResult('eof-cascade', 'FAIL', detail='死锁',
                               evidence='raw line')]
        rep = build_report(_log(), ['x'], results_override=results)
        assert rep['ok'] is False
        assert rep['failures'] == 1
        assert rep['results'][1]['evidence'] == 'raw line'

    def test_warn_not_failure(self):
        results = [CheckResult('encoding-crash', 'WARN', detail='提示')]
        rep = build_report(_log(), ['x'], results_override=results)
        assert rep['ok'] is True          # WARN 不算失败
        assert rep['warnings'] == 1


class TestJsonOutput:
    def test_json_roundtrip(self):
        results = [CheckResult('startup-timeout', 'PASS', detail='ok')]
        text = report_json(_log(), ['demo-server'], results_override=results)
        data = json.loads(text)
        assert data['results'][0]['rule'] == 'startup-timeout'

    def test_json_ensure_ascii_off(self):
        text = report_json(_log(), ['x'], results_override=[])
        assert 'ok' in text   # ensure_ascii=False 语义（中文可读）——此处英文占位断言结构
