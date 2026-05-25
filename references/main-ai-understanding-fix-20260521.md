# 主 AI 理解执行结果修复记录

**日期**: 2026-05-21

## 问题

agent-pool 返回 JSON，主 AI 不知道：
- 为什么要执行这个任务
- 执行结果应该是什么格式
- 如何处理 Handoff

## 根因

Handoff/Feedback 信息只注入到**子 agent context**，主 AI 看不到。

## 解决方案

在 orchestrator.py 返回格式中新增：
- `reasoning`: 为什么选这个 Agent、要做什么、如何理解结果
- `result_template`: 返回结果格式模板
- `handoff_hint`: Handoff 检测提示（给主 AI）
- `tracking`: 任务状态追踪信息

## 修改文件

1. `orchestrator.py` 第 198-239 行 - 返回格式
2. `orchestrator.py` 第 422-440 行 - _get_strategy_reason 方法
3. `agent_pool_client.py` 第 258-270 行 - 透传字段
4. `executor.py` 第 1157-1167 行 - 展示信息

## 验证

```bash
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool execute "测试" --json | jq '.reasoning, .result_template, .handoff_hint'
```
