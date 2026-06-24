---
name: agent-pool
description: |
  智能 Agent 池 - 自动匹配、并行执行任务。
  
  **触发词**：
  - 匹配agent、生成agent、agent池、批量执行、并行执行

user-invocable: true
---

# Agent Pool 使用指南

## ⚠️ 2026-06-14 智能注入优化

**Phase 1 完成**（基础优化）:
- ✅ Goal注入量减少 **97%**（3,000字符 → 85字符）
- ✅ 约束位置从 15% 移至 **3%**（开头优先）
- ✅ Handoff按需注入（默认关闭）
- ✅ 移除冗余提示词（Personality/Style/Values）

**Phase 2 完成**（智能注入）:
- ✅ 任务复杂度自动识别
- ✅ 4层注入机制（核心/增强/专家/协作）
- ✅ 按需分配注入等级
- ✅ 并行任务自动检测

**效果**:
- Token成本降低80%+
- 约束遵循率预期提升至80%+
- 核心指令不再被淹没
- **智能分配注入内容，越用越精准**

## 串行执行（单任务）

```
delegate_task(
    goal="任务描述",
    toolsets=["terminal"]  # 可选，agent-pool 会自动推断
)
```

## 并行执行（多任务，最多 3 个）

**⚠️ 并行陷阱警告**：

直接使用 `delegate_task(tasks=[...])` 并行可能导致主会话超时中断。

**原因**：主 AI 的 stale timeout 默认 300 秒，并行任务过多会导致等待超时。

**正确方式**：通过 agent-pool CLI 获取执行计划

```python
# 1. 调用 agent-pool CLI（完整路径，无需依赖 PATH）
result = terminal("python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool execute-batch --tasks '[...]' --parallel --json")

# 2. 返回 tool_call_request（2026-06-23 回滚恢复）
# CLI 返回的 tool_call_request 包含 delegate_task 参数
# 子agent直接将其作为 HANDOFF: 标记返回给主AI
# 主AI会识别 HANDOFF: 标记并调用 delegate_task 创建孙agent
import json
task_plan = json.loads(result['output'])

# 3. 包装为HANDOFF格式返回给主AI
handoff_result = {
    "status": "handoff",
    "summary": f"批量执行 {task_plan.get('agent_count', 0)} 个任务",
    "pending_tasks": task_plan["params"]["tasks"],
    "final_goal": "合并所有分析结果",
    "_execution_plan": task_plan  # 保留原始执行计划
}
return handoff_result
```

**输出格式**（2026-06-23 回滚恢复）：
```json
{
  "status": "handoff",
  "summary": "批量执行 2 个任务",
  "pending_tasks": [
    {"goal": "分析数据批次1", "context": "...", "toolsets": [...], "max_iterations": 50},
    {"goal": "分析数据批次2", "context": "...", "toolsets": [...], "max_iterations": 50}
  ],
  "final_goal": "合并所有分析结果"
}


**使用方式**：
子agent调用execute-batch后，直接返回结果。agent-pool会自动检测handoff标记并创建孙agent，主AI收到的是最终结果。

**详见**：`references/delegate-task-parallel-trap.md`

---

---

## 约束传递（2026-06-14 新增）

**推荐方式**：使用 `constraints` 参数传递强制约束

```python
# 通过agent-pool执行时传递约束
orchestrator.execute(
    "AI分析数据",
    constraints=[
        "必须通过agent-pool并行执行",
        "禁止直接写代码"
    ]
)
```

**约束位置**：强制约束会前置到Goal开头（0-5%位置）

**效果对比**：

| 方式 | Goal长度 | 约束位置 | Token成本 |
|------|---------|---------|-----------|
| 优化前（嵌入description） | 3,000字符 | 15% | 高 |
| 优化后（constraints参数） | 70字符 | 4% | 低 |

---

## Handoff 说明注入（2026-06-23 更新）

**注意区分两个概念**：
1. **Handoff 说明注入** - 将 handoff 使用说明注入到子 agent 的 context 中
2. **Handoff 检测处理** - 主agent检测 HANDOFF 标记并创建孙agent

**本章节只涉及 Handoff 说明注入**。

**自动注入**：`agent_pool_client.py` 的 `_inject_handoff_context()` 方法在 `auto_handoff=True` 时自动注入 handoff 处理指令到 context。

```python
# 自动注入到 context 中的内容（无需手动调用）
## Handoff 自动处理

如果子 agent 返回结果包含 `"status": "handoff"`，表示需要并行启动孙 agent：

**处理流程**：
1. 调用 `agent-pool execute-batch --tasks '[...]' --json` 获取执行计划
2. CLI 返回 tool_call_request（含 params.tasks）
3. 包装为 handoff 格式返回
4. 主agent检测到 handoff → 调用 delegate_task(tasks=pending_tasks) 创建孙agent
```

**Handoff 返回格式**（2026-06-23 回滚后）：
```json
{
  "status": "handoff",
  "summary": "批量执行 2 个任务",
  "pending_tasks": [
    {"goal": "分析批次1", "context": "...", "toolsets": [...], "max_iterations": 50},
    {"goal": "分析批次2", "context": "...", "toolsets": [...], "max_iterations": 50}
  ],
  "final_goal": "合并所有分析结果"
}
```

**重要**：Handoff 处理指令由 `agent_pool_client.py` 自动注入，子agent不需要手动添加。

---

## 配置

agent-pool 会读取 Hermes 配置文件 `~/.hermes/config.yaml` 中的 `delegation.default_toolsets`：

```yaml
delegation:
  default_toolsets:
    - terminal
    - file
    - web
    - delegation
    - skills
    - browser
    - clarify
    - code_execution
    - cronjob
    - image_gen
    - memory
    - session_search
    - todo
    - tts
    - vision
```

**作用**：指定子 agent 可用的工具集。

**默认值**：如果配置读取失败，使用硬编码默认值：
`["terminal", "file", "web", "delegation", "skills"]`

**重要**：`delegation` 工具集是必需的，否则子 agent 无法再次委托任务（如使用 agent-pool）。

---

## CLI 命令

```bash
AGENT_POOL="python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool"

$AGENT_POOL list                                        # 列出 Agent
$AGENT_POOL match "任务描述"                              # 匹配 Agent
$AGENT_POOL execute "任务" --capabilities cli_execution --json  # 单任务
$AGENT_POOL execute-batch --tasks '[...]' --parallel --json   # 并行任务
$AGENT_POOL stats                                       # 统计
```

**⚠️ 正确调用路径**（2026-05-22 验证）：
- ✅ CLI 入口：`python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool`
- ✅ 文件类型：Python script（#!/usr/bin/env python3）
- ✅ 测试通过：`list` 命令返回 281 个 Agent

**❌ 禁止使用的路径**：
- ❌ `workflow-manager/src/core/agent_pool_client.py`（内部封装层，已删除）
- ❌ `agent-pool/agent_pool_client.py`（不存在）

**验证命令**：
```bash
# 检查文件
file ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool

# 测试执行
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool list
```

**单任务流程**：
```python
result = json.loads(cli_output)
params = result['execution']['params']
delegate_task(**params)
```

**并行任务流程**：
```python
# 任务格式
tasks = [{"description": "任务1"}, {"description": "任务2"}]

# CLI 调用
$AGENT_POOL execute-batch --tasks json.dumps(tasks) --parallel --json

# 提取参数
result = json.loads(cli_output)
delegate_task(tasks=result['params']['tasks'])
```

**⚠️ 禁止**：手动构造 delegate_task 参数，必须从 agent-pool 返回值提取

---

## 任务完成接口（2026-06-14 新增）

### 概述

任务完成后，**子agent内部自动记录状态**，无需主AI干预。

**设计原则**：
- 子agent负责执行 + 判断 + 记录（连贯性好）
- 主AI只负责调度（token节省）
- 自动更新Agent成功率（数据驱动）

### 子agent调用方式

**前提条件**：子agent从 `context` 中自动获取 `task_id` 和 `agent_id`。

**Python 模块调用**：
```python
# 在子agent执行完成后
import json
from task_completion import TaskCompletionManager

# 从 context 获取任务元数据
context = json.loads(context)  # context 是 delegate_task 的参数
task_id = context["task_id"]

# 判断任务是否成功（AI判断职责）
success = all([
    os.path.exists(output_file),
    validate_output(output_file),
    result.get("exit_code") == 0
])

# 记录状态
manager = TaskCompletionManager()
manager.record_completion(
    task_id=task_id,
    status="success" if success else "failed",
    duration=execution_time,
    error=None if success else error_message
)
```

### AI 判断职责

子agent负责判断任务是否成功，判断标准：

**成功标准**：
- ✅ 所有预期输出文件存在
- ✅ 输出内容符合要求
- ✅ 无未处理的错误

**失败标准**：
- ❌ 输出文件缺失
- ❌ 输出内容不符合要求
- ❌ 执行过程中出错

### 自动化优势

| 方案 | 连贯性 | Token消耗 | 数据质量 |
|------|--------|-----------|---------|
| 主AI调用（旧方案） | ❌ 差 | ❌ 高 | ❌ 依赖主AI |
| 子agent调用（新方案） | ✅ 好 | ✅ 低 | ✅ 自动化 |

### 注意事项

1. **子agent必须在返回前调用 `record_completion`**
2. **判断成功/失败需要AI理解业务逻辑**
3. **记录的 `duration` 和 `error` 用于后续优化**

---

## 架构说明

**双重入口**：

1. **CLI 入口**（AI Agent 使用）
   - 路径：`bin/agent-pool`
   - 调用方式：命令行执行
   - 场景：工作流步骤执行

2. **Python 模块模式**（内部代码使用）
   - 路径：`src/orchestrator.py`
   - 调用方式：Python import
   - 场景：被 workflow-manager 内部调用

**⚠️ 常见错误**：
- ❌ 使用 `workflow-manager/src/core/agent_pool_client.py`（内部封装层）
- ❌ 尝试 `agent-pool/agent_pool_client.py`（不存在）

**内部封装层说明**：
- `workflow-manager/src/core/agent_pool_client.py` 是内部桥接层
- 它通过 `from orchestrator import Orchestrator` 导入本技能的源码
- 仅被 executor.py 等内部代码使用，AI Agent 不应直接调用

---

## 能力映射

| 能力 | 工具集 |
|------|--------|
| cli_execution | terminal |
| web_research | web, browser |
| data_analysis | terminal, file |
| security | terminal, file |
| automation | terminal, file, cronjob |

匹配策略：REUSE (≥0.75) / BORROW (0.60-0.75) / GENERATE (<0.60)

---

## 环境依赖

`uv pip install ollama`（向量嵌入必需）

---

## 参考

详细文档见 `references/` 目录。

---

## 维护记录

### 2026-06-14 注入优化

- ✅ Goal注入量减少97%（3,000字符 → 70字符）
- ✅ 约束位置从15%移至4%（开头优先）
- ✅ Handoff按需注入（enable_handoff参数）
- ✅ 移除冗余提示词（Personality/Style/Values）
- ✅ Context精简（仅保留任务特定信息）
- ✅ 添加constraints参数支持

### 2026-05-25 代码库清理

- ✅ 添加 .gitignore 文件
- ✅ 删除 19 个备份文件
- ✅ 清理 __pycache__ 和 .pytest_cache
- ✅ 修复 SQLite 参数绑定警告
- ✅ 添加 logging 模块
- ✅ 数据库路径迁移到 ~/.local/share/agent-pool/
- ✅ 更新测试以适配现有模块结构

<!-- curator-evolver:auto:start -->
## Auto-curated evidence notes

Low-risk bounded auto-curation generated by `hermes-curator-evolver`.
These notes are evidence summaries for future agents; they do not replace human-authored SOPs.

- Skill: `agent-pool`
- Generated at: `2026-06-22T16:00:00+00:00`
- Evidence window: last 7 day(s)
- Tool events: 8
- Skill events: 8
- Error-like events: 1

### Recent evidence
- 2026-06-16T09:19:11+00:00: `skill_view` ok — {"success": true, "name": "agent-pool", "description": "智能 Agent 池 - 自动匹配、并行执行任务。

**触发词**：
- 匹配agent、生成agent、agent池、批量执行、并行执行
", "tags": [], "related_skills": [], "content": "---
name: agent-pool
description: |
…
- 2026-06-16T09:12:45+00:00: `skill_view` ok — {"success": true, "name": "agent-pool", "description": "智能 Agent 池 - 自动匹配、并行执行任务。

**触发词**：
- 匹配agent、生成agent、agent池、批量执行、并行执行
", "tags": [], "related_skills": [], "content": "---
name: agent-pool
description: |
…
- 2026-06-16T08:39:30+00:00: `skill_view` ok — {"success": true, "name": "agent-pool", "description": "智能 Agent 池 - 自动匹配、并行执行任务。

**触发词**：
- 匹配agent、生成agent、agent池、批量执行、并行执行
", "tags": [], "related_skills": [], "content": "---
name: agent-pool
description: |
…
- 2026-06-16T06:54:35+00:00: `skill_view` ok — {"success": true, "name": "agent-pool", "description": "智能 Agent 池 - 自动匹配、并行执行任务。

**触发词**：
- 匹配agent、生成agent、agent池、批量执行、并行执行
", "tags": [], "related_skills": [], "content": "---
name: agent-pool
description: |
…
- 2026-06-16T03:31:26+00:00: `skill_manage` error — {"success": false, "error": "Security scan blocked this skill (Requires confirmation (agent-created source + dangerous verdict, 28 findings)):
Scan: agent-pool (agent-created/agent-created)  Verdict: DANGEROUS
  CRITI…

### Agent guidance
- When this skill is relevant, check these observed signals before choosing a workflow.
- Prefer targeted verification over broad retries when similar errors recur.
- If a repeated issue is understood, replace this evidence note with a concise human-readable SOP update.
<!-- curator-evolver:auto:end -->
