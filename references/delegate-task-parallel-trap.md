# delegate_task 并行陷阱

## 问题描述

直接使用 delegate_task 并行执行多个任务时，可能导致主 AI 被中断，所有子 agent 被中断。

## 错误模式（2026-05-12 案例）

```python
# ❌ 直接并行调用 delegate_task
delegate_task(tasks=[
    {"goal": "分析batch_1.json", ...},
    {"goal": "分析batch_2.json", ...},
    {"goal": "分析batch_3.json", ...}
])
# 结果：主AI被中断 → 所有子agent被中断
```

## 原因分析

- delegate_task 虽然使用 ThreadPoolExecutor 真并行
- 但主AI的 stale timeout 默认 300 秒
- 等待超过 5 分钟 → 主AI被中断 → 所有子agent被中断

## 正确做法

### 方案A：通过 agent-pool 获取执行计划（推荐）

```python
result = terminal("python agent-pool/bin/agent-pool execute '任务' --json")
plan = json.loads(result['output'])
# 按 pending_instructions 执行
```

### 方案B：串行执行

```python
for batch in batches:
    delegate_task(goal=f"分析{batch}", context=...)
    # 等待完成后再执行下一个
```

## 参考

- workflow-manager 技能的 `references/delegate-task-parallel-trap.md`
- agent-pool 技能的 `references/bypass-scenarios.md`
