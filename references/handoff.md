# Handoff 接力传递机制

## 概述

子 agent 发现需要并行处理多个任务时，可以返回 handoff 标记，agent-pool 会自动：
1. 并行执行子任务
2. 创建接力 agent 完成最终目标

## 使用方式

子 agent 在返回结果时输出：

```json
{
    "status": "handoff",
    "summary": "发现需要并行分析3个数据集",
    "completed": ["步骤1: 已提取数据", "步骤2: 已清洗数据"],
    "pending_tasks": [
        {"description": "分析数据集A", "capabilities": ["data_analysis"]},
        {"description": "分析数据集B", "capabilities": ["data_analysis"]},
        {"description": "分析数据集C", "capabilities": ["data_analysis"]}
    ],
    "final_goal": "汇总所有分析结果，生成最终报告"
}
```

或使用文本标记：

```
HANDOFF: {"summary": "需要并行处理", "pending_tasks": [...], "final_goal": "..."}
```

## API

```python
from agent_pool import orchestrator

# 使用 handoff 支持
result = orchestrator.execute_with_handoff(
    "复杂任务，可能需要并行处理",
    required_capabilities=["data_analysis"]
)

# 如果子 agent 返回 handoff，会自动处理
```

## 执行流程

```
主 agent → agent-pool.execute_with_handoff()
    │
    ↓ 子 agent A 执行
    │ 发现需要并行任务
    │ 返回 handoff
    │
    ↓ agent-pool 检测 handoff
    │
    ├─→ batch_execute([任务A, 任务B, 任务C])
    │     ├── 子 agent B (并行)
    │     ├── 子 agent C (并行)
    │     └── 子 agent D (并行)
    │
    └─→ execute(接力任务)
          │
          └─→ 接力子 agent E
                │
                ↓ 最终结果
```

## 限制

- 最大接力深度：3 层
- 接力 agent 不能再返回 handoff（超过深度限制时忽略）

## Handoff 检测（⚠️ 主AI必须主动执行）

**关键发现（2026-05-22）**：Handoff 处理逻辑通过文本注入到 context 中，主AI必须主动检测。

```python
# 在主 Agent 中
import subprocess
import json

# 1. 获取执行计划
plan = orchestrator.execute("检测凭证")

# 2. 执行（使用 delegate_task）
result = delegate_task(plan['execution']['params'])

# 3. ⚠️ 主AI必须主动检测 handoff（context中的文本不会自动执行）
if result.get("status") == "handoff":
    pending_tasks = result.get("pending_tasks", [])
    final_goal = result.get("final_goal", "")
    
    # 并行执行孙Agent
    delegate_task(tasks=pending_tasks)
    
    # 如果有接力任务
    if final_goal:
        delegate_task(goal=final_goal)

# 4. 回传反馈
feedback_result = subprocess.run(
    ["python", "bin/agent-pool", "feedback", 
     "--agent-id", plan['agent_id'],
     "--result", json.dumps({"success": True, "duration": 120})],
    capture_output=True, text=True
)
```

**常见错误**：
- ❌ 主AI执行delegate_task后未检查返回值的handoff标记
- ❌ 子Agent直接完成任务未返回handoff（应该返回并让主AI启动并行）

**正确模式**：
- ✅ 子Agent发现超过30条URL → 返回handoff标记
- ✅ 主AI检测到handoff → 调用delegate_task(tasks=[...])并行
