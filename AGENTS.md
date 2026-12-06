# AGENTS.md

供 AI 编码助手了解本仓库约定。

- **测试**：`pytest tests/ -q --timeout 60`（端到端真实 spawn echo server）
- **检查**：`ruff check .`
- **架构**：session.py（驱动器）→ rules.py（规则引擎）→ cli.py（入口）；分层铁律同 mcp-chinese-holiday
- 会话驱动的 EOF/管道收尾必须回收子进程（kill 后 await proc.wait()），否则三层管道死锁——这是本仓库的核心踩坑
