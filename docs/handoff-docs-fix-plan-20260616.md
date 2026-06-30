# Handoff 文档修复计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 修复 SKILL.md 和 handoff.md 中关于 handoff 自动检测的误导性描述，确保文档与 2026-06-16 的修复实现一致。

**架构：** 更新两处文档，移除"主AI必须主动检测"的过时描述，强调 agent-pool 内部自动处理机制。

**技术栈：** Markdown 文档

---

## 问题总结

| 文件 | 行号 | 问题 |
|------|------|------|
| `SKILL.md` | 85-86 | 声称"主AI会自动检测"，实际是 agent-pool 内部自动处理 |
| `references/handoff.md` | 75-118 | 2026-05-22 的过时描述，与当前实现矛盾 |
| `SKILL.md` | 119-139 | 混淆了"说明文档注入"和"检测处理机制"两个概念 |

---

## 任务 1：更新 SKILL.md 并行执行章节

**文件：**
- 修改：`/home/kali/.hermes/skills/openclaw-imports/agent-pool/SKILL.md:85-88`

- [ ] **步骤 1：修改误导性描述**

将：
```markdown
**使用方式**：
子agent调用execute-batch后，直接返回结果给主AI，主AI会自动检测handoff标记并创建孙agent。
```

改为：
```markdown
**使用方式**：
子agent调用execute-batch后，直接返回结果。agent-pool会自动检测handoff标记并创建孙agent，主AI收到的是最终结果。
```

- [ ] **步骤 2：验证修改**

运行：`grep -A2 "使用方式" /home/kali/.hermes/skills/openclaw-imports/agent-pool/SKILL.md | head -5`
预期：显示更新后的描述，包含 "agent-pool会自动检测"

---

## 任务 2：更新 references/handoff.md 过时章节

**文件：**
- 修改：`/home/kali/.hermes/skills/openclaw-imports/agent-pool/references/handoff.md:75-118`

- [ ] **步骤 1：添加历史说明和当前实现**

将：
```markdown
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
```

改为：
```markdown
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
```

- [ ] **步骤 2：验证修改**

运行：`grep -A5 "## Handoff" /home/kali/.hermes/skills/openclaw-imports/agent-pool/references/handoff.md | head -10`
预期：显示更新后的标题和 "已完全自动化" 描述

---

## 任务 3：澄清 SKILL.md 中 enable_handoff 参数说明

**文件：**
- 修改：`/home/kali/.hermes/skills/openclaw-imports/agent-pool/SKILL.md:119-139`

- [ ] **步骤 1：添加明确说明**

将：
```markdown
## Handoff 按需启用（2026-06-14 新增）

**默认行为**：Handoff说明不再自动注入（减少785字符）

**启用方式**：

```python
orchestrator.execute(
    "批量处理任务",
    enable_handoff=True  # 显式启用Handoff
)
```

**适用场景**：
- 任务明确需要并行处理
- 子agent需要协调多个孙agent

**不适用场景**（默认关闭）：
- 简单执行任务
- 单一步骤任务
- 不需要并行的任务
```

改为：
```markdown
## Handoff 说明注入（2026-06-14 新增）

**注意区分两个概念**：
1. **Handoff 说明注入** - 将 handoff 使用说明注入到子 agent 的 context 中
2. **Handoff 检测处理** - 检测 handoff 标记并自动处理（始终启用）

**本章节只涉及 Handoff 说明注入**。

**默认行为**：Handoff 使用说明不再自动注入到 context（减少 785 字符）

**启用方式**：

```python
orchestrator.execute(
    "批量处理任务",
    enable_handoff=True  # 启用 Handoff 使用说明注入
)
```

**适用场景**（需要子 agent 知道如何返回 handoff）：
- 任务明确需要并行处理
- 子agent可能需要协调多个孙agent

**不适用场景**（默认关闭，节省 token）：
- 简单执行任务
- 单一步骤任务
- 不需要并行的任务

**重要**：无论是否启用说明注入，Handoff 检测处理始终有效。
```

- [ ] **步骤 2：验证修改**

运行：`grep -A3 "注意区分" /home/kali/.hermes/skills/openclaw-imports/agent-pool/SKILL.md`
预期：显示两个概念的区分说明

---

## 任务 4：提交文档更新

- [ ] **步骤 1：验证所有修改**

运行：`git diff --stat`
预期：显示 SKILL.md 和 handoff.md 被修改

- [ ] **步骤 2：Commit**

```bash
git add SKILL.md references/handoff.md
git commit -m "docs: 修复 handoff 机制的误导性描述

问题：
- SKILL.md 暗示主AI需要检测handoff，实际已自动化
- handoff.md 包含过时的手动检测说明（2026-05-22）
- enable_handoff 参数说明混淆了两个概念

修复：
- 明确 handoff 检测处理已完全自动化
- 将过时说明移入历史参考折叠区域
- 区分"说明注入"和"检测处理"两个概念

影响：
- 避免AI误认为需要手动检测handoff
- 消除文档与实现的矛盾"
```

---

## 验证清单

- [ ] SKILL.md 第85-88行已更新，明确 agent-pool 自动检测
- [ ] handoff.md 已更新，标注旧实现为历史参考
- [ ] SKILL.md enable_handoff 章节已澄清概念
- [ ] 所有修改已提交
