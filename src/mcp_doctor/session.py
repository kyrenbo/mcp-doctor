"""mcp-doctor 会话驱动器：spawn 目标 server，走真实 MCP 协议全链路。

设计原则：
- 与目标 server 之间的 stdio 是**数据面**（JSON-RPC 帧），tap 观测走独立结构
- 会话流程固定：spawn → initialize → tools/list → 首工具 unicode 回环 → EOF 关闭
- 每步的观测写入 SessionLog，规则引擎（rules.py）据此判定
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
from dataclasses import dataclass, field

# 帧读取超时（秒）——超过即视为 startup-timeout / hang
DEFAULT_TIMEOUT = 10.0
# EOF 级联死锁判定窗口（秒）
EOF_GRACE = 3.0


@dataclass
class CheckResult:
    """单条规则的检测结果"""

    rule: str
    status: str          # PASS / WARN / FAIL / SKIP
    detail: str = ''
    evidence: str = ''   # 触发证据（如 server 的原始输出行）


@dataclass
class SessionLog:
    """一次会话的完整观测记录"""

    stdout_lines: list[str] = field(default_factory=list)
    stderr_lines: list[str] = field(default_factory=list)
    non_json_stdout: list[str] = field(default_factory=list)
    initialized: bool = False
    tools: list[str] = field(default_factory=list)
    crash_output: str = ''            # spawn 失败/进程崩溃的输出
    unicode_echo_text: str = ''       # 发出的回环保真测试文本
    unicode_echo_response: str = ''   # server 返回的原始响应（截断）
    clean_exit: bool = False
    exit_code: int | None = None


class SessionDriver:
    """驱动目标 server 走一遍标准 MCP 会话，记录全部观测"""

    def __init__(self, server_cmd: list[str], timeout: float = DEFAULT_TIMEOUT):
        self.server_cmd = server_cmd
        self.timeout = timeout
        self.log = SessionLog()
        self._resp_index: dict[str, dict] = {}   # id -> 已见响应消息

    def _try_index_line(self, line: str) -> bool:
        """尝试把一行解析为 JSON-RPC 响应并按 id 索引；非 JSON 返回 False"""
        try:
            msg = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            return False
        if isinstance(msg, dict) and msg.get('id') is not None:
            self._resp_index[str(msg['id'])] = msg
        return True

    async def run(self) -> SessionLog:
        """执行标准会话"""
        env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
        try:
            proc = await asyncio.create_subprocess_exec(
                *self.server_cmd,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
        except (OSError, ValueError) as e:
            self.log.crash_output = f'spawn 失败: {e}'
            return self.log

        async def pump(stream: asyncio.StreamReader, sink: list[str]):
            """后台持续读取流到 sink（server 退出/管道关闭后自然结束）"""
            while True:
                line = await stream.readline()
                if not line:
                    break
                text = line.decode('utf-8', errors='replace').rstrip('\r\n')
                sink.append(text)
                self._try_index_line(text)

        stdout_task = asyncio.create_task(pump(proc.stdout, self.log.stdout_lines))
        stderr_task = asyncio.create_task(pump(proc.stderr, self.log.stderr_lines))

        loop = asyncio.get_event_loop()

        async def send(obj: dict) -> None:
            frame = json.dumps(obj, ensure_ascii=False) + '\n'
            proc.stdin.write(frame.encode('utf-8'))
            await proc.stdin.drain()

        async def wait_response(match_id: str, timeout: float) -> dict | None:
            """轮询响应索引直到出现对应 id 或超时"""
            deadline = loop.time() + timeout
            while loop.time() < deadline:
                resp = self._resp_index.get(match_id)
                if resp is not None:
                    return resp
                await asyncio.sleep(0.05)
            return None

        # ---- 协议握手 ----
        try:
            await send({'jsonrpc': '2.0', 'id': '1', 'method': 'initialize',
                        'params': {'protocolVersion': '2024-11-05',
                                   'capabilities': {},
                                   'clientInfo': {'name': 'mcp-doctor', 'version': '0.1.0'}}})
            resp = await wait_response('1', self.timeout)
            if resp is not None:
                self.log.initialized = True

            await send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})

            # ---- tools/list ----
            await send({'jsonrpc': '2.0', 'id': '2', 'method': 'tools/list'})
            resp = await wait_response('2', self.timeout)
            if resp is not None:
                tools = resp.get('result', {}).get('tools', [])
                self.log.tools = [t.get('name', '') for t in tools if isinstance(t, dict)]

            # ---- 首工具 unicode 回环（供 encoding/unicode 规则判定）----
            if self.log.tools:
                target = self.log.tools[0]
                self.log.unicode_echo_text = '中文🇨🇳测试'
                await send({'jsonrpc': '2.0', 'id': '3', 'method': 'tools/call',
                            'params': {'name': target,
                                       'arguments': {'text': self.log.unicode_echo_text}}})
                resp = await wait_response('3', self.timeout)
                if resp is not None:
                    self.log.unicode_echo_response = json.dumps(
                        resp, ensure_ascii=False)[:500]
        except (BrokenPipeError, ConnectionResetError):
            pass   # server 提前退出——由 EOF/退出检测规则捕获

        # ---- EOF 级联：客户端关 stdin，观察 server 是否在宽限期内退出 ----
        if proc.stdin is not None and not proc.stdin.is_closing():
            proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), timeout=EOF_GRACE)
            self.log.clean_exit = True
            self.log.exit_code = proc.returncode
        except asyncio.TimeoutError:   # 3.10 上与内建 TimeoutError 是两个类，必须捕 asyncio 的
            self.log.clean_exit = False
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            # kill 后必须回收子进程，否则 stdout 管道不关闭、pump 永远挂起
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(proc.wait(), timeout=5)

        for task in (stdout_task, stderr_task):
            task.cancel()
        # 等 pump 任务真正退出（cancel 后给一个短窗口），避免事件循环残留任务
        await asyncio.gather(stdout_task, stderr_task, return_exceptions=True)

        # 非 JSON 的 stdout 行（stderr 污染数据通道的对照证据）
        for line in self.log.stdout_lines:
            stripped = line.strip()
            if stripped and not stripped.startswith('{'):
                self.log.non_json_stdout.append(stripped)
        return self.log
