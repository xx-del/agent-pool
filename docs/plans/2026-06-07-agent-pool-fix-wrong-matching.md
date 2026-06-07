# Agent Pool 错误匹配修复实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 修复 agent-pool 专家匹配的错误上下文注入问题，确保跨工作流匹配需要相关性验证

**Architecture:** 三级候选池（同工作流 > 通用 > 跨工作流）+ 向量相似度相关性验证 + 防御性 ID 截断

**Tech Stack:** Python, SQLite, numpy (向量相似度), 现有 embedding 模块

---

## Task 1: 备份原始文件

**Files:**
- Create: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py.backup`
- Create: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/hermes_client.py.backup`

**Step 1: 备份 matcher.py**

Run: `cp /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py.backup`

Expected: 无输出（成功）

**Step 2: 备份 hermes_client.py**

Run: `cp /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/hermes_client.py /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/hermes_client.py.backup`

Expected: 无输出（成功）

**Step 3: 验证备份存在**

Run: `ls -la /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/*.backup`

Expected: 显示两个备份文件

---

## Task 2: 读取 matcher.py 的 _find_specialist 方法

**Files:**
- Read: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py` (lines 166-215)

**Step 1: 定位 _find_specialist 方法**

Run: `grep -n "def _find_specialist" /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py`

Expected: 显示方法起始行号

**Step 2: 读取完整方法内容**

使用 Read 工具读取 matcher.py，定位 _find_specialist 方法，确认当前实现。

---

## Task 3: 添加 _check_agent_relevance 方法到 matcher.py

**Files:**
- Modify: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py`

**Step 1: 在 _find_specialist 方法之后添加新方法**

在 `_find_specialist` 方法结束后（约第 215 行之后），添加以下代码：

```python
def _check_agent_relevance(self, agent: Dict, task_description: str) -> float:
    """检查 Agent 与任务的相关性

    使用现有的 embedding 模块计算语义相似度。

    Args:
        agent: Agent 配置
        task_description: 任务描述

    Returns:
        float: 相关性分数 (0.0 - 1.0)
    """
    from embedding import get_embedding, cosine_similarity

    # 方法1: 使用 Agent 描述与任务描述的向量相似度
    agent_desc = agent.get("description", "")
    if agent_desc:
        try:
            agent_embedding = get_embedding(agent_desc)
            task_embedding = get_embedding(task_description)
            similarity = cosine_similarity(agent_embedding, task_embedding)
            return similarity
        except Exception as e:
            logger.warning(f"[Matcher] 向量相似度计算失败: {e}")

    # 方法2: 使用关键词重叠
    agent_keywords = set(agent.get("keywords", []))
    agent_id = agent.get("id", "").lower()
    task_words = set(task_description.lower().split())

    # 检查 Agent ID 是否包含任务关键词
    task_keywords = [w for w in task_words if len(w) > 3]
    matches = sum(1 for kw in task_keywords if kw in agent_id)

    if task_keywords:
        return matches / len(task_keywords)

    return 0.0
```

**Step 2: 验证语法正确**

Run: `python -m py_compile /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py`

Expected: 无输出（语法正确）

---

## Task 4: 重写 _find_specialist 方法

**Files:**
- Modify: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py` (lines 166-215)

**Step 1: 替换整个 _find_specialist 方法**

将原有的 `_find_specialist` 方法（约第 166-215 行）替换为：

```python
def _find_specialist(self, task_features: TaskFeatures, workflow_name: str = None) -> Optional[Dict]:
    """查找专家 Agent（增强版：工作流隔离 + 相关性校验）

    修复要点：
    1. 三级候选池（同工作流 > 通用 > 跨工作流）
    2. 跨工作流专家需要相关性验证
    3. 使用现有的 embedding 进行相关性检查
    """
    if not task_features.detected_domains:
        return None

    # 按领域查找专家
    for domain in task_features.detected_domains:
        agents = registry.query({
            "is_specialist": 1,
            "specialization_domain": domain,
            "status": "active"
        })

        if not agents:
            continue

        # ========================================
        # 修复1: 三级候选池（严格工作流隔离）
        # ========================================
        same_workflow_candidates = []
        generic_candidates = []
        cross_workflow_candidates = []

        for agent in agents:
            source_workflow = agent.get("source_workflow")

            if workflow_name and source_workflow == workflow_name:
                # 同工作流专家（最高优先级）
                same_workflow_candidates.append(agent)
            elif source_workflow is None or source_workflow == "":
                # 通用专家（中等优先级）
                generic_candidates.append(agent)
            else:
                # 跨工作流专家（最低优先级）
                cross_workflow_candidates.append(agent)

        # ========================================
        # 修复2: 按优先级选择，跨工作流需要相关性验证
        # ========================================
        def select_best(candidates: List[Dict], min_success_rate: float = 0.5,
                       require_relevance_check: bool = False,
                       task_desc: str = "") -> Optional[Dict]:
            """选择最佳候选者"""
            for candidate in candidates:
                total_tasks = candidate.get("total_tasks", 0)
                success_rate = candidate.get("success_rate", 0)

                # 新建专家 success_rate=0，允许复用
                if total_tasks == 0:
                    return candidate

                # 有任务历史的需要满足阈值
                if success_rate < min_success_rate:
                    continue

                # 相关性检查（跨工作流时）
                if require_relevance_check:
                    relevance = self._check_agent_relevance(candidate, task_desc)
                    if relevance < 0.5:
                        logger.warning(
                            f"[Matcher] 跨工作流专家相关性不足: {candidate['id'][:30]}... "
                            f"(relevance={relevance:.2f})"
                        )
                        continue

                return candidate
            return None

        task_desc = task_features.description

        # 1. 优先选择同工作流专家（无相关性检查）
        candidate = select_best(same_workflow_candidates, min_success_rate=0.5)
        if candidate:
            logger.info(f"[Matcher] 选择同工作流专家: {candidate['id'][:50]}...")
            return candidate

        # 2. 其次选择通用专家（无相关性检查）
        candidate = select_best(generic_candidates, min_success_rate=0.5)
        if candidate:
            logger.info(f"[Matcher] 选择通用专家: {candidate['id'][:50]}...")
            return candidate

        # 3. 最后选择跨工作流专家（需要更高成功率 + 相关性检查）
        candidate = select_best(
            cross_workflow_candidates,
            min_success_rate=0.8,  # 更高阈值
            require_relevance_check=True,
            task_desc=task_desc
        )
        if candidate:
            logger.warning(
                f"[Matcher] 使用跨工作流专家: {candidate['id'][:50]}... "
                f"(source_workflow={candidate.get('source_workflow')})"
            )
            return candidate

    return None
```

**Step 2: 验证语法正确**

Run: `python -m py_compile /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py`

Expected: 无输出（语法正确）

**Step 3: 提交更改**

Run:
```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool && \
git add src/matcher.py && \
git commit -m "fix(matcher): 三级候选池 + 跨工作流相关性验证

- 修复 _find_specialist 的跨工作流错误匹配
- 同工作流专家优先，跨工作流需要 success_rate >= 0.8
- 添加 _check_agent_relevance 向量相似度验证
- 防止错误上下文注入到 status.json"
```

Expected: 提交成功

---

## Task 5: 读取 hermes_client.py 的 _build_context 方法

**Files:**
- Read: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/hermes_client.py` (lines 298-310)

**Step 1: 定位 _build_context 方法**

Run: `grep -n "def _build_context" /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/hermes_client.py`

Expected: 显示方法起始行号（约第 298 行）

**Step 2: 读取完整方法内容**

使用 Read 工具读取 hermes_client.py，确认当前 `_build_context` 实现。

---

## Task 6: 重写 _build_context 方法（防御层）

**Files:**
- Modify: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/hermes_client.py` (lines 298-310)

**Step 1: 替换 _build_context 方法**

将原有的 `_build_context` 方法替换为：

```python
def _build_context(self, agent_config: Dict, task: Dict) -> str:
    """构建传递给 subagent 的上下文（增强版：异常检测 + 截断）

    修复要点：
    1. Agent ID 长度检测
    2. Agent ID 相关性警告
    3. context 总长度限制
    """
    context_parts = []

    agent_id = agent_config.get("id", "unknown")
    agent_role = agent_config.get("role", "assistant")
    agent_capabilities = agent_config.get("capabilities", [])

    # ========================================
    # 修复1: Agent ID 异常检测
    # ========================================
    MAX_ID_LENGTH = 80

    if len(agent_id) > MAX_ID_LENGTH:
        # Agent ID 过长，可能是任务描述被误用
        safe_id = agent_id[:50] + "...(truncated)"
        logger.warning(
            f"[HermesClient] Agent ID 过长 ({len(agent_id)} > {MAX_ID_LENGTH})，已截断\n"
            f"  原始 ID: {agent_id[:80]}...\n"
            f"  截断后: {safe_id}"
        )
        agent_id = safe_id

    # 检查 Agent ID 是否包含不相关关键词
    task_desc = task.get("description", "").lower()
    if task_desc:
        # 提取任务关键词（前10个词，长度>3）
        task_keywords = set(w for w in task_desc.split()[:10] if len(w) > 3)

        # 检查 Agent ID 是否包含任务关键词
        id_lower = agent_id.lower()
        has_relevance = any(kw in id_lower for kw in task_keywords)

        if not has_relevance and len(agent_id) > 40:
            logger.warning(
                f"[HermesClient] Agent ID 可能与任务不相关\n"
                f"  Agent ID: {agent_id[:50]}...\n"
                f"  任务描述: {task_desc[:50]}..."
            )

    context_parts.append(f"Agent ID: {agent_id}")

    # ========================================
    # 修复2: 角色校验
    # ========================================
    valid_roles = {"executor", "researcher", "analyst", "scanner", "specialist", "assistant"}
    if agent_role not in valid_roles:
        logger.warning(f"[HermesClient] 异常角色: {agent_role}，使用默认值 'assistant'")
        agent_role = "assistant"

    context_parts.append(f"角色: {agent_role}")
    context_parts.append(f"能力: {', '.join(agent_capabilities)}")

    if task.get("context"):
        context_parts.append(f"\n任务上下文:\n{json.dumps(task['context'], ensure_ascii=False)}")

    context_str = "\n".join(context_parts)

    # ========================================
    # 修复3: context 总长度限制
    # ========================================
    MAX_CONTEXT_LENGTH = 4000
    if len(context_str) > MAX_CONTEXT_LENGTH:
        lines = context_str.split('\n')
        if len(lines) > 30:
            truncated_context = '\n'.join(lines[:20] + ['...'] + lines[-10:])
            logger.warning(
                f"[HermesClient] context 过长 ({len(context_str)} > {MAX_CONTEXT_LENGTH})，已截断"
            )
            context_str = truncated_context

    return context_str
```

**Step 2: 验证语法正确**

Run: `python -m py_compile /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/hermes_client.py`

Expected: 无输出（语法正确）

**Step 3: 提交更改**

Run:
```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool && \
git add src/hermes_client.py && \
git commit -m "fix(hermes_client): Agent ID 异常检测 + context 长度限制

- Agent ID 超过 80 字符自动截断
- Agent ID 与任务不相关时警告
- context 总长度限制为 4000 字符
- 防御性检查防止错误上下文注入"
```

Expected: 提交成功

---

## Task 7: 验证修复效果

**Files:**
- Test: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py`

**Step 1: 运行 matcher 模块测试**

Run:
```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool/src && \
python matcher.py
```

Expected: 显示测试完成信息，无错误

**Step 2: 检查日志输出**

确认日志中显示：
- `[Matcher] 选择同工作流专家` 或
- `[Matcher] 选择通用专家` 或
- `[Matcher] 使用跨工作流专家` (带警告)

不应出现错误的专家匹配。

---

## Task 8: 创建回滚脚本

**Files:**
- Create: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/rollback_fix.sh`

**Step 1: 创建回滚脚本**

```bash
cat > /home/kali/.hermes/skills/openclaw-imports/agent-pool/rollback_fix.sh << 'EOF'
#!/bin/bash
# Agent Pool 错误匹配修复回滚脚本

echo "正在回滚 agent-pool 修复..."

# 回滚 matcher.py
if [ -f src/matcher.py.backup ]; then
    cp src/matcher.py.backup src/matcher.py
    echo "✓ 已回滚 matcher.py"
else
    echo "✗ matcher.py.backup 不存在"
fi

# 回滚 hermes_client.py
if [ -f src/hermes_client.py.backup ]; then
    cp src/hermes_client.py.backup src/hermes_client.py
    echo "✓ 已回滚 hermes_client.py"
else
    echo "✗ hermes_client.py.backup 不存在"
fi

echo "回滚完成。"
EOF

chmod +x /home/kali/.hermes/skills/openclaw-imports/agent-pool/rollback_fix.sh
```

Expected: 脚本创建成功

**Step 2: 提交回滚脚本**

Run:
```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool && \
git add rollback_fix.sh && \
git commit -m "chore: 添加修复回滚脚本"
```

Expected: 提交成功

---

## 验证标准

修复完成后，确认以下标准：

1. ✅ **同工作流优先**: 同工作流专家优先被选中
2. ✅ **跨工作流高阈值**: 跨工作流需要 success_rate >= 0.8 且 relevance >= 0.5
3. ✅ **Agent ID 正常**: Agent ID 长度 <= 80 字符
4. ✅ **context 长度合理**: context 长度 <= 4000 字符
5. ✅ **相关性匹配**: Agent 与任务有明确的语义相关性
6. ✅ **策略兼容**: 5 种策略 (REUSE, BORROW, GENERATE, REUSE_SPECIALIST, CREATE_SPECIALIST) 正常工作
7. ✅ **备份存在**: matcher.py.backup 和 hermes_client.py.backup 存在
8. ✅ **回滚脚本**: rollback_fix.sh 可执行

---

## 回滚方法

如果修复导致问题，执行：

```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool
./rollback_fix.sh
```

或手动：

```bash
cp /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py.backup \
   /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py

cp /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/hermes_client.py.backup \
   /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/hermes_client.py
```
