# Agent-Pool 返回格式优化（2026-05-21）

## 问题

主 AI 不理解 agent-pool 返回的执行计划，不知道为什么要执行、结果如何理解。

**现象**：
- Handoff/Feedback 信息已注入到子 agent context
- 但主 AI 拿到的只是 delegate_task 指令
- 主 AI 是"瞎子"

## 解决方案

**核心修改**：让 agent-pool 返回的信息对主 AI 可理解

### 修改文件

1. **orchestrator.py**（第 198-248 行）
   - 新增 `reasoning` 字段（为什么选这个 Agent）
   - 新增 `result_template` 字段（结果格式模板）
   - 新增 `handoff_hint` 字段（Handoff 检测提示）
   - 新增 `tracking` 字段（状态追踪信息）

2. **agent_pool_client.py**（第 258-270 行）
   - 透传 reasoning/result_template/handoff_hint/tracking 字段

3. **executor.py**（第 1157-1167 行）
   - 提取并展示 reasoning/result_template/handoff_hint

### 返回格式示例

```json
{
  "success": true,
  "reasoning": {
    "why": "找到高相似度 Agent (0.85)，复用现有配置",
    "what": "执行任务描述",
    "how_to_interpret": "返回结果包含 success、summary、outputs 字段"
  },
  "result_template": {
    "success": "布尔值：任务是否成功",
    "summary": "字符串：执行结果摘要",
    "outputs": "数组：输出文件或结果",
    "duration": "数值：执行耗时（秒）"
  },
  "handoff_hint": {
    "enabled": true,
    "check": "如果 result.get('status') == 'handoff'",
    "action": "调用 delegate_task(tasks=result['pending_tasks'])"
  }
}
```

## 验证结果

**测试时间**：2026-05-21

**测试场景**：
1. 子 agent 执行任务 ✅
2. 孙 agent 并行执行 ✅
3. Handoff 检测正确 ✅

**结论**：主 AI 现在能理解执行意图，不再需要猜测。

## 遗留问题

**execute 模式缺少 reasoning 字段**（优先级 P2）

execute 模式返回格式（第 283-291 行）缺少 reasoning/result_template/handoff_hint 字段。

**影响范围**：execute 模式较少使用（plan 模式是默认），优先级较低。

**修复建议**：如果需要，在 execute 模式返回中也添加这些字段。
