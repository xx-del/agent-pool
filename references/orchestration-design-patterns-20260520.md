# Agent 编排设计模式

## 调研来源

| 项目 | Stars | 核心特点 |
|------|-------|----------|
| Citadel | 570⭐ | 四层路由 + 四种编排级别 |
| AI Maestro | 682⭐ | Agent Messaging Protocol (AMP) |

---

## Citadel 编排架构

### 四层路由机制

从便宜到昂贵：

```
Tier 1: Pattern match     → 正则匹配，零 token
Tier 2: Session state     → 检查会话状态，零 token
Tier 3: Keyword lookup    → 关键词查找，零 token
Tier 4: LLM classification → LLM 分类，~500 tokens
```

### 四种编排级别

| 级别 | 角色 | 用途 |
|------|------|------|
| Skill | 领域专家 | 单步任务 |
| Marshal | 会话指挥官 | 多步任务 |
| Archon | 自主战略家 | 多会话编排 |
| Fleet | 并行协调器 | 多 agent 并行 |

---

## Archon 设计模式

### 核心原则

1. **You do not write code.** You decompose, direct, review.
2. **You do not ask permission.** You decide and move forward.
3. **You do not stop.** Unless circuit breaker triggers.
4. **You maintain state.** Every decision written to campaign file.

### 执行流程

```
1. 检查 active campaign
2. 检查 scope claims（防止冲突）
3. 读取 campaign state，继续执行
4. 委托给 Marshal/sub-agents
5. 质量检查，更新 ledger
6. 记录 telemetry
```

---

## 关键设计模式

### 1. Campaign Persistence

- 状态存储: `.planning/campaigns/{slug}.md`
- 跨会话恢复: 从 campaign 文件重建上下文
- 决策记录: Decision Log 记录所有决策和推理

### 2. Coordination

```
instances/ - 运行中的 agent 实例
claims/    - 范围声明（防止冲突）
io.js      - 原子写入、进程存活检测
```

### 3. Delegation Pattern

每个 sub-agent 必须接收：
- 项目上下文 (CLAUDE.md)
- Agent 规则 (rules-summary.md)
- 阶段特定方向
- 质量门控

### 4. Telemetry

```bash
# Campaign 生命周期
telemetry-log --event campaign-start --agent archon --session {slug}
telemetry-log --event campaign-complete --agent archon --session {slug}

# Agent 委托
telemetry-log --event agent-start --agent {delegate} --session {slug}
telemetry-log --event agent-complete --agent {delegate} --session {slug} --status {status}
```

---

## 与 agent-pool 的对比

| 特性 | Citadel | agent-pool |
|------|---------|------------|
| 编排方式 | 四层路由 | 能力匹配 |
| 持久化 | Campaign 文件 | SQLite DB |
| 委托模式 | Archon → Marshal | plan 模式返回 JSON |
| 直接执行 | ✅ 是 | ❌ 否（plan 模式） |
| 协调机制 | claims + io | 无 |
| 遥测 | ✅ 完整 | ⚠️ 部分 |

---

## 核心启示

### 1. 编排器 ≠ 执行器

Citadel 的 Archon 也不直接执行，而是：
- 分解任务
- 委托给其他 agent
- 审查结果

**这与 agent-pool 的 plan 模式一致！**

### 2. Campaign 文件 = 持久化状态

- 每个决策、完成、阻塞都写入文件
- 跨会话恢复时从文件重建上下文
- agent-pool 可以借鉴这个模式

### 3. Coordination 机制

- `instances/` - 追踪运行中的 agent
- `claims/` - 防止范围冲突
- 原子写入 - 防止竞态条件

### 4. Telemetry 是必需的

- 记录每个 agent 的启动和完成
- 追踪成本
- 用于优化和调试

---

## agent-pool 改进建议

| 改进 | 说明 | 优先级 |
|------|------|--------|
| 添加 Coordination 机制 | instances/ + claims/ + 原子写入 | 高 |
| 添加 Telemetry | agent-start/complete 事件 | 高 |
| 添加 Campaign 持久化 | 跨会话状态恢复 | 中 |
| 保持 plan 模式 | 编排器不执行，只委托 | ✅ 已正确 |

---

## 参考

- Citadel GitHub: https://github.com/SethGammon/Citadel
- AI Maestro GitHub: https://github.com/23blocks-OS/ai-maestro
- skills.sh: https://skills.sh
