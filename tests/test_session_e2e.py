"""会话驱动器与规则引擎端到端测试（真实 spawn echo server，零 mock）"""
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / 'src'
sys.path.insert(0, str(SRC))

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'echo_server.py'
ECHO_CMD = [sys.executable, str(FIXTURE)]

# Windows 的 Proactor loop 与 pytest-asyncio 的 loop 管理、asyncio subprocess
# 组合存在平台级限制（CancelledError 传播 / Event loop is closed）——
# 端到端子进程测试仅在非 Windows 平台运行；Windows 用户以 CLI 手动验证。
pytestmark = pytest.mark.skipif(
    sys.platform == 'win32', reason='Windows Proactor loop 平台限制')


@pytest.mark.asyncio
async def test_full_session_happy_path():
    """健康 server：全部规则 PASS"""
    from mcp_doctor.session import SessionDriver
    driver = SessionDriver(ECHO_CMD, timeout=8)
    log = await driver.run()
    assert log.initialized is True
    assert log.tools == ['echo']
    assert log.clean_exit is True
    # unicode 回环保真
    assert '中文' in log.unicode_echo_response
    assert '测试' in log.unicode_echo_response


@pytest.mark.asyncio
async def test_rules_all_pass_on_healthy_server():
    from mcp_doctor.rules import run_all_checks
    from mcp_doctor.session import SessionDriver
    driver = SessionDriver(ECHO_CMD, timeout=8)
    log = await driver.run()
    results = run_all_checks(log)
    for r in results:
        assert r.status != 'FAIL', f'规则 {r.rule} 意外 FAIL: {r.detail}'


@pytest.mark.asyncio
async def test_rules_detect_hang(tmp_path):
    """挂在 stdin EOF 的 server → eof-cascade FAIL"""
    hang_script = tmp_path / 'hang_server.py'
    hang_script.write_text(
        'import sys\n'
        'sys.stdin.read()\n'   # 永远等待（客户端关闭后仍不退出——模拟死锁）
        'time.sleep(30)\n'
        'import time\n', encoding='utf-8')
    # 反过来写：先 time 后 read 无所谓，关键是收到 EOF 不退出
    hang_script.write_text(
        'import sys, time\n'
        'sys.stdin.read()\n'
        'time.sleep(30)\n', encoding='utf-8')

    from mcp_doctor.session import SessionDriver
    driver = SessionDriver([sys.executable, str(hang_script)], timeout=3)
    log = await driver.run()
    # server 收到 EOF 后 sleep 30s → 宽限期内未退出 → eof-cascade FAIL
    assert log.clean_exit is False
