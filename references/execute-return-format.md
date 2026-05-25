# Agent-Pool Execute 命令返回格式说明

## 问题现象

执行 `agent-pool execute` 命令时，返回结果不包含 delegate_task 参数：

```bash
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool execute "解压文件" --capabilities cli

# 返回：
# [Orchestrator] 开始执行任务: 解压文件
# [Orchestrator] 模式: plan
# [Matcher] 阶段1: 分析任务特征...
# [Matcher] 阶段2: 查找专家 Agent...
# [Orchestrator] 匹配策略: reuse_specialist
# 
# 执行结果:
#   成功: True
#   Agent: xxx
#   策略: reuse_specialist
```

**期望结果**：返回 `delegate_task` 的参数结构

## 解决方案（已修复）

使用 `--json` 参数获取完整 JSON 格式输出：

```bash
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool execute "解压文件" --capabilities cli --json
```

返回格式：

```json
{
  "success": true,
  "type": "execution_plan",
  "agent_id": "cli-executor-xxx",
  "task_id": "task-xxx",
  "strategy": "reuse",
  "execution": {
    "type": "tool_call_request",
    "tool": "delegate_task",
    "params": {
      "goal": "## 任务\n解压文件\n...",
      "context": "Agent ID: xxx\n角色: xxx\n能力: ...",
      "toolsets": ["terminal", "file"],
      "max_iterations": 50
    },
    "agent_info": {
      "id": "cli-executor-xxx",
      "name": "CLI Executor",
      "role": "executor",
      "capabilities": ["cli_execution"]
    }
  },
  "pending_instructions": [
    {
      "step": 1,
      "action": "delegate_task",
      "description": "执行子 Agent 任务",
      "params": {
        "goal": "## 任务\n解压文件\n...",
        "context": "...",
        "toolsets": ["terminal", "file"],
        "max_iterations": 50
      },
      "output_key": "subagent_result"
    }
  ]
}
```

## 字段说明

| 字段 | 说明 |
|------|------|
| `success` | 匹配是否成功 |
| `type` | 返回类型（`execution_plan` 或 `execution_plan_with_features`） |
| `agent_id` | 匹配到的 Agent ID |
| `task_id` | 任务 ID |
| `strategy` | 匹配策略（reuse/borrow/generate） |
| `execution` | delegate_task 工具调用参数 |
| `pending_instructions` | 执行指令列表 |

## 原因

`execute` 命令有两个模式：

1. **plan 模式**（默认）：返回执行计划，不包含完整的 delegate_task 参数
2. **execute 模式**：需要注入 delegate_task 函数，返回实际执行结果

## 解决方案

### 方法一：直接使用 delegate_task

根据 WORKFLOW.md 定义，直接构造 delegate_task 参数：

```python
delegate_task(
    goal="## 任务\n解压WIH扫描结果压缩包\n\n## 执行内容\n...",
    context="工作流：JS敏感信息分析\n步骤：1/5\n...",
    toolsets=["terminal", "file"]
)
```

### 方法二：读取 execute 返回的 Agent 信息

从 execute 返回结果中提取 Agent ID，然后查询 Agent 详细信息：

```bash
# 1. execute 返回 Agent ID
AGENT_ID="xxx-generated-xxx"

# 2. 查询 Agent 详细信息
python bin/agent-pool list --filter $AGENT_ID

# 3. 根据 Agent 角色和能力构造 delegate_task 参数
```

## execute 命令的正确用途

`execute` 命令主要用于：

1. **任务匹配**：验证是否有合适的 Agent 可以执行任务
2. **调试**：检查匹配策略是否正确
3. **统计分析**：了解任务特征和 Agent 选择

**不适用于**：直接获取 delegate_task 参数

## 最佳实践

在 workflow-manager 中使用 agent-pool：

```python
# 步骤 1：读取工作流定义
read_file path="~/.hermes/workflows/<名称>/WORKFLOW.md"

# 步骤 2：理解步骤需求
# 从 WORKFLOW.md 中提取步骤的任务描述、能力需求

# 步骤 3：直接调用 delegate_task
delegate_task(
    goal="## 任务\n...",
    context="工作流：...\n步骤：...",
    toolsets=["terminal", "file"]
)
```

## 相关文件

- [references/sqlite-row-bug.md](./sqlite-row-bug.md) - match 命令崩溃问题
- [references/api.md](./api.md) - Agent Pool API 参考
