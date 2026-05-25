# Agent Pool API 参考

## CLI 命令

```bash
# 列出所有 Agent
python bin/agent-pool list

# 匹配 Agent
python bin/agent-pool match "执行终端命令检测敏感凭证"

# 执行任务
python bin/agent-pool execute "执行终端命令检测敏感凭证" --capabilities cli_execution,security

# 生成 Agent
python bin/agent-pool generate "分析网页内容" --capabilities web_research

# 查看统计
python bin/agent-pool stats
```

## Python API

### 基本使用

```python
from agent_pool import orchestrator, matcher, generator, registry

# 匹配 Agent
result = matcher.match("执行终端命令检测敏感凭证")
print(f"策略: {result.strategy}, Agent: {result.agent_id}")

# 生成执行计划（plan 模式）
plan = orchestrator.execute(
    "执行终端命令检测敏感凭证",
    required_capabilities=["cli_execution", "security"],
    timeout=300
)
# 返回: {"type": "execution_plan", "execution": {"tool": "delegate_task", ...}}

# 批量并行执行
plans = orchestrator.batch_execute([
    {"description": "任务1"},
    {"description": "任务2"}
], parallel=True)
# 返回: {"type": "tool_call_request", "tool": "delegate_task", "params": {"tasks": [...]}}
```

### execute 模式

直接执行需要注入 delegate_task 函数：

```python
orchestrator = Orchestrator(mode="execute")
orchestrator.set_delegate_task_fn(delegate_task)

result = orchestrator.execute("检测凭证")
# 直接返回执行结果
```

**自动降级机制**：

如果 execute 模式无法注入 delegate_task 函数，会自动降级到 plan 模式：

```python
orchestrator = Orchestrator(mode="execute")
# 无需注入 delegate_task

result = orchestrator.execute("检测凭证")
# 返回执行计划，包含 warning 字段提示降级
# result["mode_degraded"] = True
```

### Handoff 支持

```python
from agent_pool import orchestrator

# 使用 handoff 支持
result = orchestrator.execute_with_handoff(
    "复杂任务，可能需要并行处理",
    required_capabilities=["data_analysis"]
)

# 如果子 agent 返回 handoff，会自动处理
```

### Evolver API

```python
from agent_pool import evolver

# 分析 Agent 性能
analysis = evolver.analyze_agent("security-scanner")
print(f"性能分数: {analysis.score}")
print(f"建议: {analysis.recommendations}")

# 生成优化建议
optimization = evolver.generate_optimization("security-scanner")
print(f"变更: {optimization.changes}")
print(f"原因: {optimization.reason}")

# 手动应用优化
evolver.apply_optimization("security-scanner", optimization)

# 自动优化（满足条件时）
evolver.auto_optimize("security-scanner")

# 查询相关经验
experiences = evolver.query_relevant_experience("检测凭证泄露")
```

## 能力到工具集映射

| 能力 | 工具集 |
|------|--------|
| `web_research` | web, browser |
| `data_analysis` | terminal, file |
| `code_generation` | terminal, file |
| `cli_execution` | terminal |
| `security` | terminal, file |
| `automation` | terminal, file, cronjob |
