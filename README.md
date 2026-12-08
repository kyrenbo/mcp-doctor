# 🩺 mcp-doctor

<div align="center">

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Protocol](https://img.shields.io/badge/Protocol-MCP-orange)
![Deps](https://img.shields.io/badge/runtime%20deps-0-brightgreen)

**MCP server 工程健康诊断器 —— 一条命令找出你的 MCP server 为什么连不上/会挂/乱码**

Engineering health diagnostics for MCP servers: protocol compliance, EOF cascade deadlocks, encoding crashes, stdout pollution — the bugs every MCP developer hits, detected automatically.

[为什么需要](#-为什么需要) · [快速开始](#-快速开始) · [检测规则](#-检测规则) · [English](#english)

</div>

---

## 🤔 为什么需要

开发 MCP server 时最折磨人的不是功能，而是那些**环境级黑盒问题**：

- 客户端报 "Connection closed"，但 server 明明没崩——**三层管道 EOF 不级联的死锁**
- Windows 上好好的，Linux CI 上乱码（或反过来）——**GBK/UTF-8 编码崩溃**
- 工具调用莫名失败——**stderr 调试输出泄漏污染了 stdout 数据通道**

`mcp-doctor` 把这些问题变成**一条命令的自动化诊断**：spawn 你的 server、走真实 MCP 协议全链路、按 7 条规则逐项体检、输出彩色报告与修复建议。

## 🚀 快速开始

```bash
git clone https://github.com/kyrenbo/mcp-doctor.git
cd mcp-doctor && pip install -e .

# 诊断你的 MCP server（-- 之后是启动命令）
mcp-doctor -- python -m your_mcp_server

# 查看报告
```

报告示例（每条规则 PASS/WARN/FAIL + 修复建议）：

```
[PASS] startup-timeout    initialize 正常响应
[PASS] eof-cascade        stdin 关闭后 server 干净退出
[FAIL] stderr-pollution   stdout 混入 3 行非 JSON 内容（调试输出应走 stderr）
       ↳ 证据: [INFO] server started
[PASS] encoding-crash     unicode 参数未导致崩溃
[PASS] unicode-echo       unicode 回环保真
[PASS] tools-schema       3 个工具均有名称
```

## 📏 检测规则（全部来自真实踩坑）

| 规则 | 检测什么 | 来源 |
| --- | --- | --- |
| `startup-timeout` | server 超时无响应 / spawn 失败 | 真实踩坑 |
| `eof-cascade` | stdin EOF 后 server 不退出（三层管道死锁） | 真实踩坑：Windows 实测 |
| `stderr-pollution` | stdout 数据通道被日志/调试输出污染 | 真实踩坑 |
| `encoding-crash` | 中文/emoji 参数导致进程崩溃（GBK） | 真实踩坑：Windows GBK |
| `unicode-echo` | unicode 回环丢失/乱码 | 真实踩坑 |
| `tools-schema` | 工具缺 name/description | 协议规范 |
| `duplicate-tool-names` | tools/list 返回同名工具（客户端按 name 路由，重复即互相覆盖） | 协议规范 |

**只跑选中的规则**（CI 分场景提速 / 复现单一问题）：

```bash
mcp-doctor --rules startup-timeout,eof-cascade -- python -m your_mcp_server
```

未知名直接报错退出（rc=2），防止拼写错误静默变成"全绿"。

## 🤖 CI 集成（把 mcp-doctor 塞进你的 GitHub Actions）

诊断发现问题时退出码非 0（`--format json` 时同样成立），可直接当 CI 门禁：

```yaml
- name: mcp-doctor 体检
  run: |
    pip install mcp-doctor
    mcp-doctor --format json -- python -m your_mcp_server
```

- 退出码契约：`0` 全部通过 / `1` 存在 FAIL
- `--format json`：stdout 输出结构化报告（`{"ok": true/false, "results": [...], ...}`），
  agent 与 CI 脚本可编程解析；人读视图不受影响
- 退出码与格式解耦：`--quiet --format json` 组合适合纯机器流水线

## ⚙️ 工作原理

```
AI 客户端 stdin ──→ mcp-doctor ──→ 你的 server stdin
AI 客户端 stdout ←── mcp-doctor ←── 你的 server stdout
                        │
              解析 JSON-RPC 帧 + 7 条规则逐项体检
              报告输出 → 独立通道（绝不污染数据面）
```

透明代理架构（数据面零改动），诊断报告走独立通道。

## 🧪 开发与测试

```bash
pip install -e .[dev]
pytest tests/ -q   # 端到端（真实 spawn）+ 规则单测，全部零联网
```

## 📄 许可证

[MIT](LICENSE)

---

<a id="english"></a>
## English

**mcp-doctor** diagnoses the *engineering health* of MCP servers — protocol compliance, EOF cascade deadlocks, encoding crashes (Windows GBK), stdout pollution — bugs every MCP developer hits, detected with one command. Zero runtime dependencies; the security-oriented scanner niche is covered by [mcp-scan](https://invariantlabs.ai/blog/introducing-mcp-scan) — mcp-doctor complements it with engineering health checks.

MIT licensed.
