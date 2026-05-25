# L4 任务并行执行路径

**发现日期**: 2026-05-19
**问题**: L4 任务串行执行，无法并行
**根因**: 主 AI 使用 `execute()` 单任务模式，而非 `batch_execute()` 批量模式

---

## 核心发现

### 错误路径（串行）

```
orchestrator.execute("任务")
  ↓
返回: {tool: "delegate_task", params: {goal: "...", context: "..."}}
  ↓
主 AI 调用: delegate_task(goal=..., context=...)
  ↓
结果: 单次执行，无法并行
```

### 正确路径（并行）

```
orchestrator.batch_execute(tasks, parallel=True)
  ↓
返回: {tool: "delegate_task", params: {tasks: [...]}, parallel: true}
  ↓
主 AI 调用: delegate_task(tasks=[task1, task2, task3])
  ↓
结果: Hermes 自动并行执行（最多 3 个子 agent）
```

---

## 验证证据

### 1. orchestrator.py 支持 batch_execute

```python
# orchestrator.py 第 262-341 行
def batch_execute(self, tasks: List[Dict], parallel: bool = True) -> Dict[str, Any]:
    if parallel and len(task_params) > 1:
        return self.hermes.spawn_subagents_parallel(task_params)  # ← 并行执行
```

### 2. hermes_client.py 返回正确格式

```python
# spawn_subagents_parallel() 返回
{
    "type": "tool_call_request",
    "tool": "delegate_task",
    "params": {
        "tasks": [...]  # ← delegate_task 批量参数
    },
    "parallel": True
}
```

### 3. delegate_task 工具支持批量参数

```json
{
  "tasks": {
    "description": "Batch mode: tasks to run in parallel (up to 3)",
    "type": "array"
  }
}
```

---

## 使用示例

```python
import sys
sys.path.insert(0, '/home/kali/.hermes/skills/openclaw-imports/agent-pool/src')
from orchestrator import Orchestrator

# 初始化
orch = Orchestrator(mode='plan')

# 定义任务列表
tasks = [
    {"description": "扫描端口 80", "capabilities": ["cli_execution"]},
    {"description": "扫描端口 443", "capabilities": ["cli_execution"]},
    {"description": "扫描端口 8080", "capabilities": ["cli_execution"]}
]

# 批量执行（并行）
result = orch.batch_execute(tasks, parallel=True)

# 调用 delegate_task
# ⚠️ 关键：使用 tasks 参数（数组），不是 goal 参数（字符串）
delegate_task(tasks=result['params']['tasks'])
```

---

## 常见错误

| 错误 | 后果 | 正确方式 |
|------|------|----------|
| 使用 `execute()` | 返回单任务参数 | 使用 `batch_execute()` |
| 使用 `delegate_task(goal=...)` | 单次执行 | 使用 `delegate_task(tasks=[...])` |
| 手动循环 delegate_task | 串行执行 | 批量调用一次 |

---

## 修复方案

更新 `soul-context-injector` 的 L4 注入指令，明确引导：
1. 使用 `batch_execute()` 而非 `execute()`
2. 使用 `delegate_task(tasks=[...])` 而非 `delegate_task(goal=...)`

详见: `~/.hermes/plans/2026-05-19-l4-parallel-execution-optimization/execution_plan.md`
