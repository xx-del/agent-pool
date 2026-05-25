# Evolver 自我优化机制

## 概述

Evolver 模块自动分析 Agent 性能并优化配置，提升执行效率。

## 触发条件

| 条件 | 说明 |
|------|------|
| 任务数阈值 | 每 10 次任务 |
| 成功率下降 | 超过 15% |
| 连续失败 | 3 次以上 |

## 优化维度

| 维度 | 说明 |
|------|------|
| 描述优化 | 更新描述以准确反映能力范围 |
| 关键词更新 | 添加失败模式相关关键词 |
| 能力调整 | 移除未使用的能力标签 |
| 综合优化 | 标记需要人工审核 |

## 性能分数计算

```
性能分数 = 成功率 × 0.6 + 耗时分数 × 0.2 + 趋势分数 × 0.2
```

## 优化历史

优化记录保存在 `memory` 表的 `optimization_history` 字段，可追溯最近 20 次优化。

---

## Evolver 增强功能（v1.4.0）

### 自适应阈值

根据 Agent 历史性能动态调整优化触发条件，避免固定阈值的局限性。

```python
from evolver import evolver

# 获取 Agent 的自适应阈值
threshold = evolver._get_adaptive_threshold("security-scanner")

if threshold:
    # 判断当前性能是否异常
    current_score = 0.65
    if threshold.is_abnormal(current_score, z_threshold=2.0):
        print("⚠️ 性能异常，需要优化")
    else:
        print("✅ 性能正常")
```

**配置项**（config.py）：
- `EVOLVER_ADAPTIVE_THRESHOLD_ENABLED = True`  # 启用自适应阈值
- `EVOLVER_ADAPTIVE_WINDOW = 30`  # 历史窗口大小
- `EVOLVER_ADAPTIVE_Z_SCORE = 2.0`  # Z 分数阈值

---

### 优化谱系追踪

追踪每次优化的来源、效果验证、支持回滚。

```python
from evolver import evolver

# 记录优化谱系
optimization_id = evolver._record_lineage(
    agent_id="security-scanner",
    optimization=optimization,
    source="manual",  # 或 "auto", "propagation"
    related_experiences=["exp-001", "exp-002"]
)

# 验证优化效果（等待 5 个任务后）
result = evolver._verify_optimization_effect(
    agent_id="security-scanner",
    optimization_id=optimization_id,
    wait_tasks=5
)

if result["effect"] == "degraded":
    # 性能下降，回滚
    evolver._rollback_optimization("security-scanner", optimization_id)
```

**数据库表**（optimization_lineage）：
- `agent_id`: Agent ID
- `optimization_id`: 优化 ID
- `source`: 来源（auto/manual/propagation）
- `related_experiences`: 关联经验
- `effect_verified`: 效果验证（1=改进, -1=退化, 0=中性）
- `rollback_available`: 是否可回滚

---

### 批量经验传播

从成功 Agent 自动传播经验到相似但表现不佳的 Agent。

```python
from evolver import evolver

# 批量传播经验
result = evolver.propagate_experiences(
    task_type="security",  # 可选，过滤任务类型
    max_sources=3,  # 最多 3 个成功 Agent 作为源
    max_targets=5   # 每个源最多传播到 5 个目标
)

print(f"传播完成: {result['propagated']} 个 Agent")
for detail in result['details']:
    print(f"  {detail['source']} -> {detail['target']}")
```

**配置项**（config.py）：
- `EVOLVER_PROPAGATION_ENABLED = True`  # 启用批量传播
- `EVOLVER_PROPAGATION_MIN_SUCCESS_RATE = 0.8`  # 源 Agent 最小成功率
- `EVOLVER_PROPAGATION_MAX_TARGETS = 10`  # 最大目标数量

---

## 配置参考

```python
# ~/.hermes/skills/openclaw-imports/agent-pool/src/config.py

# === Evolver 增强配置 ===
# 自适应阈值
EVOLVER_ADAPTIVE_THRESHOLD_ENABLED = True
EVOLVER_ADAPTIVE_WINDOW = 30
EVOLVER_ADAPTIVE_Z_SCORE = 2.0

# 优化谱系
EVOLVER_LINEAGE_ENABLED = True
EVOLVER_LINEAGE_MAX_DEPTH = 10

# 批量传播
EVOLVER_PROPAGATION_ENABLED = True
EVOLVER_PROPAGATION_MIN_SUCCESS_RATE = 0.8
EVOLVER_PROPAGATION_MAX_TARGETS = 10
```
