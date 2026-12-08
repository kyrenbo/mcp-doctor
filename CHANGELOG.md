# 更新日志

## [Unreleased]

### 新增
- **`--format json`**：结构化诊断报告（规则/状态/证据逐条 + passed/total/failures/warnings 摘要）——CI 门禁与 agent 可编程解析；FAIL 退出码契约不变
- **README「CI 集成」章节**：GitHub Actions 门禁示例（退出码契约/格式解耦说明）
- build_report 支持结果注入（测试零子进程）；5 项报告测试

## [0.1.0] - 2026-12-07

首个发布版本。

### 检测规则（全部来自真实踩坑）
- startup-timeout / eof-cascade / stderr-pollution / encoding-crash / unicode-echo / tools-schema

### 诊断输出
- 彩色逐规则报告（PASS/WARN/FAIL + 修复建议与证据）
