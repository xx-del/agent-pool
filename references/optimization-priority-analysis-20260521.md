# agent-pool 优化优先级分析

**日期**: 2026-05-21  
**来源**: 基于 Citadel 调研和实际使用数据分析

---

## 数据库诊断结果

**实际数据**（`~/.hermes/agents-pool/agent_pool.db`）：

| 指标 | 数值 | 问题 |
|------|------|------|
| Agent 总数 | 275 | 过多（测试数据？） |
| 任务总数 | 2401 | - |
| 成功任务 | 13 | 0.54% 成功率 |
| 失败任务 | 2 | - |
| **运行中任务** | **2386** | **99% 卡在 running** |

**关键发现**: 任务状态追踪完全失效。

---

## 核心痛点（按优先级）

### P0 - 致命问题

**1. 任务状态追踪失效**
- 现象：99% 任务卡在 `running` 状态
- 影响：无法知道任务是否完成，无法恢复
- 修复：检查 `tasks` 表更新逻辑

**2. 主 AI 不理解执行结果**
- 现象：agent-pool 返回 JSON，主 AI 不知道为什么执行、结果如何
- 对比：Citadel 的 HANDOFF 协议（结果 + 决策 + 未解决事项）
- 修复：改进返回格式，添加执行理由和结果摘要

### P1 - 重要问题

**3. 约束冲突**
- 现象：Hook 说"必须用 agent-pool"，SKILL.md 说"简单命令直接 terminal"
- 案例：2026-05-20 资产收集流程，48 次 terminal、0 次 agent-pool
- 修复：统一 Hook 和 SKILL.md 约束

**4. 跨会话恢复缺失**
- 现象：每次从零开始，无法继续中断的任务
- 影响：长时间工作流（资产收集/漏扫）最受伤
- 参考：Citadel 的 Campaign Persistence 机制

### P2 - 可观测性

**5. 成本追踪缺失**
- 现象：无 Telemetry
- 影响：无法计算真实成本
- 参考：Citadel 的 Telemetry 机制

---

## 不需要的功能

| 功能 | 为什么不需要 |
|------|-------------|
| Archon 自主编排 | 已有 workflow-manager |
| 四层路由 | 已有 soul-context-injector |
| Fleet 并行模式 | 已有 execute-batch |
| Claims 机制 | 没有多 Agent 并发修改同一资源场景 |

---

## 优化方向

```
短期 P0：修 Bug
  ├─ 修复任务状态追踪（为什么 99% running？）
  └─ 改进返回格式（让主 AI 理解执行结果）

中期 P1：补能力
  ├─ 跨会话恢复（Campaign 持久化）
  └─ 统一约束（Hook 与 SKILL.md 一致）

长期 P2：可观测
  └─ Telemetry（成本追踪）
```

---

## 核心原则

**先修 Bug，再补能力，最后做锦上添花**

不要因为看到 Citadel 的功能就照搬，要根据实际痛点决定。

---

## 诊断命令

```bash
# 检查任务状态分布
sqlite3 ~/.hermes/agents-pool/agent_pool.db "
SELECT status, COUNT(*) FROM tasks GROUP BY status;
"

# 检查最近任务
sqlite3 ~/.hermes/agents-pool/agent_pool.db "
SELECT 
    datetime(timestamp/1000, 'unixepoch', 'localtime') as time,
    task_id, status
FROM tasks
ORDER BY timestamp DESC LIMIT 10;
"
```

---

## 相关文档

- `references/agent-orchestration-research-20260520.md` - Citadel 调研报告
- `references/orchestration-design-patterns-20260520.md` - 编排设计模式
