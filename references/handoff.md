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

## Handoff 自动处理机制（2026-06-16 更新）

### 当前实现

**重要**：Handoff 检测和处理已完全自动化，无需主AI干预。

当子 agent 返回 handoff 标记时，agent-pool 的 `Orchestrator.execute()` 方法会：
1. 自动检测 handoff 标记（支持顶层和嵌套格式）
2. 自动调用 `_process_handoff()` 处理
3. 并行执行 `pending_tasks`
4. 创建接力 agent 完成 `final_goal`
5. 返回最终结果给调用者

**代码位置**：`src/orchestrator.py:261-265`

```python
# 2026-06-16: Handoff检测移到if/else之前，确保execute模式也能处理
handoff = self.handoff_detector.detect(execution_result, current_depth=0)
if handoff:
    print("\n[Orchestrator] 检测到 handoff 标记，自动处理...")
    return self._process_handoff(handoff)
```

### 历史参考（2026-05-22 旧实现）

<details>
<summary>点击查看历史实现（已废弃）</summary>

**旧方案**：Handoff 处理逻辑通过文本注入到 context 中，主AI必须主动检测。

```python
# 已废弃 - 仅供参考
# 主AI需要手动检测 handoff 并调用 delegate_task
if result.get("status") == "handoff":
    delegate_task(tasks=result['pending_tasks'])
```

**问题**：
- 依赖主AI主动检测，容易遗漏
- execute 模式下检测代码位置错误，导致 handoff 被跳过

**2026-06-16 修复**：
- 将 handoff 检测移到 if/else 分支之前
- plan 和 execute 模式都能自动处理

</details>

### 正确理解

- ✅ 子agent发现需要并行 → 返回handoff标记
- ✅ agent-pool自动检测并处理 → 创建孙agent并行执行
- ✅ 主AI收到最终结果 → 无需干预
