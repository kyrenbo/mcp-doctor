# 更新日志

## [Unreleased]

### 新增
- **规则 7 `duplicate-tool-names`**：tools/list 同名工具检测——客户端按 name 路由，重复即互相覆盖；去重报告同名只报一次
- **`--rules` 规则选择器**：只跑选中的规则（逗号分隔，如 `startup-timeout,eof-cascade`）；未知名报错退出 rc=2，防拼写错误静默全绿；结果按注册顺序不按传入顺序
- **`--format json`**：结构化诊断报告（规则/状态/证据逐条 + passed/total/failures/warnings 摘要）——CI 门禁与 agent 可编程解析；FAIL 退出码契约不变
- **README「CI 集成」章节**：GitHub Actions 门禁示例（退出码契约/格式解耦说明）
- build_report 支持结果注入（测试零子进程）；5 项报告测试

### 测试
- 18 → 27 rules 单测（规则 7 三项 + 选择器四项）；全量 27 passed / 3 skipped

## [0.1.0] - 2026-12-07

首个发布版本。

### 检测规则（全部来自真实踩坑）
- startup-timeout / eof-cascade / stderr-pollution / encoding-crash / unicode-echo / tools-schema

### 诊断输出
- 彩色逐规则报告（PASS/WARN/FAIL + 修复建议与证据）
