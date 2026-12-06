"""极简 MCP echo server 测试夹具：用于 mcp-doctor 会话驱动器与规则的端到端测试。

零依赖 JSON-RPC（newline-delimited），实现 initialize / tools/list / tools/call echo。
echo 工具原样返回输入文本（供 unicode 回环保真测试）。
"""
import contextlib
import json
import sys

TOOLS = [
    {'name': 'echo', 'description': '原样返回输入文本（unicode 回环用）',
     'inputSchema': {'type': 'object',
                     'properties': {'text': {'type': 'string'}},
                     'required': ['text']}},
]


def emit(msg: dict):
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + '\n')
    sys.stdout.flush()


def handle(msg: dict):
    msg_id = msg.get('id')
    method = msg.get('method')
    if msg_id is not None:
        if method == 'initialize':
            emit({'jsonrpc': '2.0', 'id': msg_id, 'result': {
                'protocolVersion': '2024-11-05', 'capabilities': {'tools': {}},
                'serverInfo': {'name': 'echo-server', 'version': '0.1.0'}}})
        elif method == 'tools/list':
            emit({'jsonrpc': '2.0', 'id': msg_id, 'result': {'tools': TOOLS}})
        elif method == 'tools/call':
            args = msg.get('params', {}).get('arguments') or {}
            emit({'jsonrpc': '2.0', 'id': msg_id, 'result': {
                'content': [{'type': 'text', 'text': str(args.get('text', ''))}]}})
    # 无 id（通知）静默


for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    with contextlib.suppress(json.JSONDecodeError):
        handle(json.loads(line))
