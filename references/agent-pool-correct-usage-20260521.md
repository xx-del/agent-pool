# agent-pool 正确使用方法

## CLI 路径

```
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool
```

## 错误路径（已废弃）

- ❌ `agent-pool/agent_pool_client.py`（不存在）
- ❌ `workflow-manager/src/core/agent_pool_client.py`（workflow-manager 专用）

## execute-batch 用法

### 正确格式

```json
[{"description": "任务1"}, {"description": "任务2"}]
```

### 返回值结构

```json
{
  "type": "tool_call_request",
  "tool": "delegate_task",
  "params": {
    "tasks": [
      {"goal": "...", "context": "...", "toolsets": [...]}
    ]
  },
  "parallel": true,
  "agent_count": 2
}
```

### 提取参数调用 delegate_task

```python
result = json.loads(cli_output)
delegate_task(tasks=result['params']['tasks'])
```

## 关键约束

1. 必须从 agent-pool 返回值提取 params
2. 禁止手动构造 delegate_task 参数
3. 并行任务用 execute-batch，单任务用 execute

## 测试验证（2026-05-21）

| 命令 | 结果 |
|------|------|
| agent-pool list | ✅ 279 个 Agent |
| agent-pool match | ✅ 匹配专家 Agent |
| agent-pool execute | ✅ 返回执行计划 |
| agent-pool execute-batch | ✅ 返回并行参数 |
