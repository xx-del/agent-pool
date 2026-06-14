# AI 决策接口文档

## 职责边界

### 代码层负责
- 数据存储与检索（SQLite）
- 向量相似度计算（嵌入）
- 任务执行（delegate_task）
- 性能数据统计

### AI 层负责
- 任务成功/失败判定（需要理解语义）
- 并行执行决策（需要理解依赖关系）
- 优化建议生成（需要理解业务上下文）
- 匹配结果调整（需要理解专业能力）

## 接口调用方式

### 1. 任务成功判定

```python
# Hermes AI 在 delegate_task 完成后
result = delegate_task(...)

# AI 判断任务是否成功
decision = AIDecisionInterface.evaluate_task_success(result)

# 记录结果
if decision.result:
    agent_pool.record_task_completion(task_id, "success")
else:
    agent_pool.record_task_completion(task_id, "failed", error=decision.reasoning)
```

**判断标准**：
- ✅ 所有预期输出文件存在
- ✅ 输出内容符合要求
- ✅ 无未处理的错误

### 2. 并行决策

```python
# Hermes AI 在执行多个任务前
tasks = [task1, task2, task3]

# AI 判断是否应该并行
decision = AIDecisionInterface.should_parallelize(tasks)

if decision.result:
    # 并行执行
    delegate_task(tasks=tasks)
else:
    # 串行执行
    for task in tasks:
        delegate_task(goal=task)
```

**判断标准**：
- 任务之间是否有依赖关系？
- 任务是否相互独立？
- 任务数量是否适合并行？

### 3. 优化建议生成

```python
# Hermes AI 定期检查 Agent 性能
agent_stats = agent_pool.get_agent_stats(agent_id)

# AI 生成优化建议
decision = AIDecisionInterface.generate_optimization_suggestion(agent_stats)

if decision.confidence > 0.8:
    # 应用优化
    agent_pool.apply_optimization(agent_id, decision.metadata["changes"])
```

**判断标准**：
- 成功率是否低于阈值？
- 是否有常见错误模式？
- 是否需要调整配置？

## 设计原则

**代码负责执行，AI 负责判断**

这种设计的优势：
1. **代码层高效**：数据检索、向量计算等由代码完成，速度快
2. **AI 层智能**：语义理解、业务判断由 AI 完成，准确度高
3. **职责清晰**：边界明确，便于维护和优化

## 实现说明

这些接口定义了 **需要 AI 判断的决策点**，但实际实现由 Hermes AI 完成。

代码层：
- 定义接口（本文件）
- 调用接口并记录结果
- 不做语义判断

AI 层：
- 根据业务上下文做判断
- 返回决策结果 + 置信度 + 理由
- 可解释性强
