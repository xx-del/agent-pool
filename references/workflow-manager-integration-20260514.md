# agent-pool 与 workflow-manager 集成指南

**日期**：2026-05-14
**来源**：凭证检测工作流执行验证
**重要性**：高（工作流执行核心）

---

## 集成方式

### 方式1：Python API（推荐）

```python
import sys
sys.path.insert(0, '/home/kali/.hermes/skills/openclaw-imports/agent-pool/src')
from orchestrator import Orchestrator

# 创建编排器
orchestrator = Orchestrator(mode="plan")

# 执行工作流节点
result = orchestrator.execute(
    task_description="执行凭证检测工作流节点1：环境准备",
    required_capabilities=["cli_execution"],
    timeout=300,
    context={
        "工作目录": "/x/rank/hwxinxisouji/liuliang/autofill-detector/",
        "输入文件": "/x/rank/hwxinxisouji/liuliang/start/dianli.txt"
    },
    source_workflow="凭证检测"
)

# result['execution']['tool'] == "delegate_task"
# result['execution']['params'] == {goal, context, toolsets, max_iterations}
```

### 方式2：CLI 命令

```bash
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool \
  execute "执行凭证检测环境准备" \
  --capabilities cli_execution \
  --json
```

---

## 工作流节点到 Agent 能力映射

| 工作流节点类型 | required_capabilities | 返回 toolsets |
|--------------|----------------------|---------------|
| 环境准备 | `["cli_execution"]` | `["terminal", "file"]` |
| 执行检测 | `["cli_execution", "security"]` | `["terminal", "file"]` |
| 结果处理 | `["data_analysis"]` | `["terminal", "file"]` |
| 网络请求 | `["web_research"]` | `["web", "browser"]` |
| 代码生成 | `["code_generation"]` | `["terminal", "file"]` |

---

## 返回格式解析

### 成功匹配专家 Agent

```python
{
  "success": True,
  "type": "execution_plan",
  "task_id": "task-1778745313",
  "agent_id": "工作流-凭证检测-步骤-环境准备-...",
  "strategy": "reuse_specialist",  # 复用专家
  "execution": {
    "type": "tool_call_request",
    "tool": "delegate_task",
    "params": {
      "goal": "## 任务\n执行凭证检测工作流节点1...",
      "context": "Agent ID: ...\n角色: researcher\n能力: ...",
      "toolsets": ["terminal", "file"],
      "max_iterations": 50
    }
  },
  "agent_info": {
    "id": "...",
    "name": "Specialist: credential_detection",
    "role": "researcher",
    "capabilities": ["web_search", "content_extraction", ...]
  },
  "message": "请使用 delegate_task 工具执行任务"
}
```

### 生成新 Agent

```python
{
  "success": True,
  "type": "execution_plan",
  "strategy": "generate",
  "execution": {
    "tool": "delegate_task",
    "params": {...}
  },
  "agent_info": {
    "id": "newly-generated-...",
    "name": "Generated Agent",
    "role": "researcher",
    "capabilities": [...]
  }
}
```

---

## 工作流执行模式

### plan 模式（推荐）

```python
orchestrator = Orchestrator(mode="plan")
result = orchestrator.execute(...)

# 返回执行计划
# AI 需要调用 delegate_task(result['execution']['params'])
```

**优势**：
- ✅ 返回执行计划，AI 可检查
- ✅ 支持 Handoff 检测
- ✅ 可在执行前调整参数

### execute 模式

```python
orchestrator = Orchestrator(mode="execute")
orchestrator.set_delegate_task_fn(delegate_task)  # 注入函数

result = orchestrator.execute(...)

# 直接执行，返回结果
# 如果未注入 delegate_task，自动降级到 plan 模式
```

**自动降级**：
```python
# result['mode_degraded'] == True
# result['warning'] == "No delegate_task function injected, falling back to plan mode"
```

---

## 与 delegate_task 的关系

**agent-pool 返回的执行计划需要 AI 调用 delegate_task**：

```python
# 1. 获取执行计划
result = orchestrator.execute(...)

# 2. 调用 delegate_task
if result['success'] and result['execution']['tool'] == 'delegate_task':
    params = result['execution']['params']
    
    # 方式1：直接传递参数
    delegate_task(
        goal=params['goal'],
        context=params['context'],
        role=params.get('role', 'leaf'),
        toolsets=params['toolsets']
    )
    
    # 方式2：批量并行
    delegate_task(tasks=[params])
```

---

## 常见问题

### Q1: 为什么返回 delegate_task 而不是直接执行？

**A**: agent-pool 是规划器，不是执行器。它返回执行计划，由 AI 决定如何执行：
- 可以立即执行
- 可以批量并行
- 可以检查参数后再执行

### Q2: required_capabilities 如何确定？

**A**: 根据任务类型推断：

| 任务关键词 | required_capabilities |
|-----------|---------------------|
| 执行命令、安装、检查 | `["cli_execution"]` |
| 检测、扫描、安全 | `["cli_execution", "security"]` |
| 分析、统计、提取 | `["data_analysis"]` |
| 访问网页、爬取 | `["web_research"]` |
| 生成代码、编写脚本 | `["code_generation"]` |

### Q3: 如果 agent-pool 不可用怎么办？

**A**: 使用 delegate_task 降级方案：

```python
# 标准方式（agent-pool 可用）
result = orchestrator.execute(task_description, required_capabilities)

# 降级方式（agent-pool 不可用）
delegate_task(
    goal=task_description,
    context={"工作目录": "..."},
    role="leaf",
    toolsets=["terminal"]
)
```

---

## 测试验证

**测试脚本**：

```python
import sys
sys.path.insert(0, '/home/kali/.hermes/skills/openclaw-imports/agent-pool/src')
from orchestrator import Orchestrator

# 测试 1: 匹配专家 Agent
o = Orchestrator(mode="plan")
result = o.execute(
    "执行凭证检测工作流节点1：环境准备",
    required_capabilities=["cli_execution"]
)

print(f"策略: {result['strategy']}")  # reuse_specialist
print(f"工具: {result['execution']['tool']}")  # delegate_task
print(f"Agent: {result['agent_info']['name']}")  # Specialist: credential_detection

# 测试 2: 批量执行
tasks = [
    {"description": "任务1", "required_capabilities": ["cli_execution"]},
    {"description": "任务2", "required_capabilities": ["cli_execution"]}
]

# 批量执行需要使用 batch_execute
result = o.batch_execute(tasks, parallel=True)
```

**预期结果**：
- ✅ 成功匹配专家 Agent
- ✅ 返回 delegate_task 执行计划
- ✅ 包含完整的 goal/context/toolsets 参数

---

## 相关文档

- `references/api.md`：agent-pool API 参考
- `references/handoff.md`：Handoff 机制
- workflow-manager `references/agent-pool-client-correct-usage-20260514.md`：正确调用方法
