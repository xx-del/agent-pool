---
name: agent-pool
description: |
  智能 Agent 池 - 自动匹配、并行执行任务。
  
  **触发词**：
  - 匹配agent、生成agent、agent池、批量执行、并行执行

user-invocable: true
---

# Agent Pool 使用指南

## 串行执行（单任务）

```
delegate_task(
    goal="任务描述",
    toolsets=["terminal"]  # 可选，agent-pool 会自动推断
)
```

## 并行执行（多任务，最多 3 个）

```
delegate_task(tasks=[
    {"goal": "子任务1", "toolsets": ["terminal"]},
    {"goal": "子任务2", "toolsets": ["terminal"]},
    {"goal": "子任务3", "toolsets": ["terminal"]}
])
```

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

### 2026-05-25 代码库清理

- ✅ 添加 .gitignore 文件
- ✅ 删除 19 个备份文件
- ✅ 清理 __pycache__ 和 .pytest_cache
- ✅ 修复 SQLite 参数绑定警告
- ✅ 添加 logging 模块
- ✅ 数据库路径迁移到 ~/.local/share/agent-pool/
- ✅ 更新测试以适配现有模块结构
