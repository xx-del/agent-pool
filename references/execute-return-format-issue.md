# Execute命令返回格式问题

**发现时间**: 2026-05-11
**修复时间**: 2026-05-11
**状态**: ✅ 已修复

---

## 问题描述

agent-pool的execute命令默认为plan模式，只返回匹配结果，不返回完整的执行计划。

## 实际返回

```json
{
  "success": true,
  "agent": "cli-executor",
  "strategy": "reuse"
}
```

## 期望返回

根据workflow-manager集成需求，应返回：

```json
{
  "success": true,
  "type": "execution_plan_with_features",
  "agent_id": "cli-executor",
  "pending_instructions": [...],
  "execution": {...}
}
```

## 修复方案

在 `bin/agent-pool` 的 `cmd_execute` 函数中添加 `--json` 参数：

```bash
# 使用 --json 参数获取完整 JSON 格式
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool execute "检测凭证" --capabilities cli --json
```

返回格式包含：
- `pending_instructions`: 执行指令列表
- `execution`: delegate_task 工具调用参数

同时修改 `cmd_execute_full` 函数，将 `instructions` 字段改为 `pending_instructions`，统一返回格式。

## 匹配策略阈值问题

SKILL.md标准：

| 策略 | 相似度阈值 |
|------|-----------|
| REUSE | ≥0.75 |
| BORROW | 0.60-0.75 |
| GENERATE | <0.60 |

实际执行中，低复杂度任务的REUSE阈值被降低，导致相似度0.6294被判断为REUSE而非BORROW。

## 影响

- workflow-manager无法获取pending_instructions
- 主AI需要手动构造delegate_task参数
- 匹配策略判断与文档描述不一致

## 解决方案

1. 使用`agent_pool_client.execute_full()`（全量模式）获取完整执行计划
2. 或更新SKILL.md说明低复杂度任务的特殊阈值处理
3. 统一返回格式，确保包含pending_instructions字段

## 相关代码

- `src/orchestrator.py` - execute()方法
- `src/matcher.py` - 匹配策略判断
- workflow-manager `src/core/agent_pool_client.py` - execute_full()方法
