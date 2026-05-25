# 绕过方案（非工作流场景）

⚠️ **工作流场景禁止使用**：在 workflow-manager 编排的工作流执行中，禁止使用以下绕过方案。所有任务必须通过 agent-pool execute 获取执行计划。

---

## 适用场景（仅限非工作流）

### 场景 1：独立任务（非工作流编排）

- **触发条件**：用户直接请求执行单个任务，无工作流上下文
- **示例**：`分析这个 JSON 文件并分类`
- **操作**：可直接使用 delegate_task

### 场景 2：项目隔离（使用项目内 Agent）

- **触发条件**：工作流运行在独立项目目录（见 project-isolation.md）
- **操作**：读取项目 Agent 定义，直接使用 delegate_task

---

## 其他辅助方案

1. **检查匹配结果**：使用 `execute --verbose` 查看完整的 `agent_info`，确认角色和能力是否匹配
2. **调整任务描述**：更精确的任务描述可以提高匹配准确率

---

## delegate_task 并行陷阱

**错误模式**（2026-05-12 案例）：
```python
# ❌ 直接并行调用 delegate_task
delegate_task(tasks=[
    {"goal": "分析batch_1.json", ...},
    {"goal": "分析batch_2.json", ...},
    {"goal": "分析batch_3.json", ...}
])
# 结果：主AI被中断 → 所有子agent被中断
```

**原因**：
- delegate_task 虽然使用 ThreadPoolExecutor 真并行
- 但主AI的 stale timeout 默认 300 秒
- 等待超过 5 分钟 → 主AI被中断 → 所有子agent被中断

**正确做法**：
```python
# 方案A：通过 agent-pool 获取执行计划（推荐）
result = terminal("python agent-pool/bin/agent-pool execute '任务' --json")
plan = json.loads(result['output'])
# 按 pending_instructions 执行

# 方案B：串行执行
for batch in batches:
    delegate_task(goal=f"分析{batch}", context=...)
    # 等待完成后再执行下一个
```

详见：workflow-manager 技能的 `references/delegate-task-parallel-trap.md`

---

## 批量执行模式（推荐）

当需要批量执行多个相似任务时（如分析13个批次的数据），应使用 agent-pool 批量执行模式：

**执行架构**:
```
主 AI (编排)
    ↓
workflow-manager (协调)
    ↓
planning-with-files (生成计划)
    ↓
agent-pool (匹配 agent)
    ↓
delegate_task (执行批次任务)
```

**正确做法**:
```python
# ✅ 批量执行模式
for round_start in range(1, total_batches + 1, max_concurrent):
    # 1. 调用 agent-pool 获取执行计划
    result = terminal(
        f"python agent-pool/bin/agent-pool execute "
        f"'分析batch_{round_start}-{round_end}' "
        f"--capabilities data_analysis --json"
    )
    plan = json.loads(result['output'])
    
    # 2. 按 pending_instructions 执行
    delegate_task(tasks=plan['execution']['params']['tasks'])
    
    # 3. 主AI 更新状态
    update_status(f"批次 {round_start}-{round_end} 已完成")
```

详见：workflow-manager 技能的 `references/agent-pool-batch-execution-pattern.md`
