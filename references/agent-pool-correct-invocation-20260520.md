# Agent-Pool 正确调用方式

**创建日期**: 2026-05-20
**问题发现**: l4.md 使用 Python 代码示例，AI 无法直接调用

---

## 核心问题

**l4.md 中的问题**：
```python
# ❌ 错误：AI 无法直接调用 Python 代码
from agent_pool.orchestrator import Orchestrator
result = orchestrator.batch_execute([...], parallel=True)
```

**AI 只能调用工具**：
- delegate_task
- terminal
- skill_view
- write_file
- patch

---

## 正确的调用方式

### 方式 1：直接 delegate_task（简单任务）

适用于：已知任务内容，不需要智能匹配

```
delegate_task(tasks=[
    {"goal": "子任务1", "context": "...", "toolsets": ["terminal"]},
    {"goal": "子任务2", "context": "...", "toolsets": ["terminal"]},
    {"goal": "子任务3", "context": "...", "toolsets": ["terminal"]}
])
```

**优点**：
- 简单直接
- 手动控制参数

**缺点**：
- 手动指定 toolsets
- 无智能匹配
- 无 Agent 复用

### 方式 2：通过 agent-pool CLI（智能匹配）

适用于：需要智能匹配 Agent，自动推断 toolsets

**Step 1：调用 agent-pool CLI**
```bash
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool \
  execute "任务描述" --capabilities cli_execution --json
```

**Step 2：解析返回的 JSON**
```json
{
  "type": "tool_call_request",
  "tool": "delegate_task",
  "params": {
    "tasks": [...]
  },
  "parallel": true
}
```

**Step 3：调用 delegate_task**
```
delegate_task(tasks=result['params']['tasks'])
```

**优点**：
- 智能匹配 Agent（REUSE/BORROW/GENERATE）
- 自动推断 toolsets
- Agent 复用

**缺点**：
- 需要两步执行
- 需要解析 JSON

---

## 性能对比

| 方式 | 耗时 | Agent 匹配 | toolsets 推断 |
|------|------|-----------|--------------|
| 直接 delegate_task | 25.21秒 | ❌ 无 | ❌ 手动 |
| agent-pool CLI | 1.44秒 + 执行 | ✅ 有 | ✅ 自动 |

---

## l4.md 需要修改的内容

**当前问题**（第 26-73 行）：
- 全是 Python 代码示例
- AI 无法直接调用
- 导致 AI 跳过 agent-pool

**修复方向**：
- 改为工具调用指令
- 明确两种调用方式
- 提供具体的工具调用示例

**示例修复**：
```markdown
### Phase 2-4: 并行执行

**方式 A（推荐）：直接并行执行**

delegate_task(tasks=[
    {"goal": "从 task_plan.md 提取的子任务1", "toolsets": ["terminal"]},
    {"goal": "从 task_plan.md 提取的子任务2", "toolsets": ["terminal"]},
    {"goal": "从 task_plan.md 提取的子任务3", "toolsets": ["terminal"]}
])

**方式 B（智能匹配）：通过 agent-pool**

Step 1: 调用 agent-pool CLI
  terminal: python ~/.hermes/skills/.../agent-pool execute "任务" --json

Step 2: 解析返回的 JSON
  提取 result['params']['tasks']

Step 3: 调用 delegate_task
  delegate_task(tasks=result['params']['tasks'])
```

---

## 关键教训

**规则文件设计原则**：
1. ❌ 不要使用 Python 代码示例
2. ✅ 使用工具调用指令
3. ✅ 明确具体的工具名称和参数
4. ✅ 提供 AI 可以直接执行的指令

**AI 的能力边界**：
- ✅ 可以调用工具
- ✅ 可以执行 terminal 命令
- ❌ 不能直接执行 Python 代码（除非通过 execute_code）
- ❌ 不能直接调用 Python 函数

---

## 相关文件

| 文件 | 位置 | 说明 |
|------|------|------|
| l4.md | ~/.hermes/plugins/soul-context-injector/rules/l4.md | 需要修改 |
| agent-pool CLI | ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool | 正确调用方式 |
| context_builder.py | ~/.hermes/plugins/soul-context-injector/context_builder.py | L3 flow_locked 修复 |
