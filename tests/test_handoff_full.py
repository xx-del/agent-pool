#!/usr/bin/env python3
"""
Handoff 功能实际测试

测试场景：
1. 创建一个需要并行处理多数据集的任务
2. 子 agent 发现需要并行处理，返回 handoff
3. agent-pool 自动并行执行并创建接力 agent

注意：这是模拟测试，不会真正调用 delegate_task
"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from orchestrator import Orchestrator
from handoff import create_handoff_response

print("=" * 70)
print("Handoff 功能实际测试")
print("=" * 70)

# ============================================================
# 测试场景：数据分析任务
# ============================================================
print("\n[场景] 数据分析任务")
print("-" * 70)
print("""
任务：分析用户行为数据

预期流程：
1. 子 agent A 执行数据分析
2. 发现 3 个数据集需要并行处理
3. 返回 handoff 请求
4. agent-pool 并行执行 3 个子任务
5. 接力 agent 汇总结果
""")

# 创建 orchestrator (plan 模式)
orch = Orchestrator(mode="plan")

# ============================================================
# 模拟测试 1: 正常任务执行（无 handoff）
# ============================================================
print("\n[测试 1] 正常任务执行（无 handoff）")
print("-" * 70)

plan = orch.execute(
    task_description="检测代码中的敏感凭证泄露",
    required_capabilities=["security", "cli_execution"],
    timeout=300
)

print(f"执行计划类型: {plan['type']}")
print(f"Agent ID: {plan['agent_id']}")
print(f"策略: {plan['strategy']}")
print(f"任务描述长度: {len(plan['execution']['params']['goal'])} 字符")

# 检查是否包含 handoff 能力说明
goal = plan['execution']['params']['goal']
assert "接力能力" in goal, "任务描述应包含 handoff 能力说明"
print("✓ 任务描述包含 handoff 能力说明")

# ============================================================
# 模拟测试 2: Handoff 检测和处理
# ============================================================
print("\n[测试 2] Handoff 检测和处理")
print("-" * 70)

# 模拟子 agent 返回 handoff
mock_handoff_result = {
    "status": "handoff",
    "summary": "发现需要并行分析 3 个数据集",
    "completed": [
        "步骤1: 已连接数据库",
        "步骤2: 已提取用户行为数据"
    ],
    "pending_tasks": [
        {
            "description": "分析数据集A：用户点击行为",
            "capabilities": ["data_analysis"]
        },
        {
            "description": "分析数据集B：用户购买行为",
            "capabilities": ["data_analysis"]
        },
        {
            "description": "分析数据集C：用户停留时长",
            "capabilities": ["data_analysis"]
        }
    ],
    "final_goal": "汇总所有分析结果，生成用户行为报告"
}

# 检测 handoff
handoff = orch.handoff_detector.detect(mock_handoff_result)

assert handoff is not None, "应检测到 handoff"
print(f"✓ 检测到 handoff")
print(f"  Summary: {handoff.summary}")
print(f"  Pending tasks: {len(handoff.pending_tasks)}")
print(f"  Final goal: {handoff.final_goal}")

# ============================================================
# 模拟测试 3: 模拟 handoff 处理流程
# ============================================================
print("\n[测试 3] 模拟 handoff 处理流程")
print("-" * 70)

# 由于是 plan 模式，我们模拟处理过程
print("模拟 agent-pool 处理 handoff...")

print("\n步骤 1: 并行执行 pending_tasks")
for i, task in enumerate(handoff.pending_tasks):
    print(f"  [{i+1}] {task['description']}")

print("\n步骤 2: 创建接力 agent")
print(f"  Goal: {handoff.final_goal}")

# 构建接力上下文
relay_context = {
    "handoff_summary": handoff.summary,
    "completed_steps": handoff.completed,
    "parallel_results": ["数据集A分析完成", "数据集B分析完成", "数据集C分析完成"],
    "original_context": handoff.context
}
print(f"  Context: {json.dumps(relay_context, ensure_ascii=False, indent=4)[:200]}...")

print("\n✓ Handoff 处理流程模拟成功")

# ============================================================
# 模拟测试 4: 深度限制
# ============================================================
print("\n[测试 4] 深度限制测试")
print("-" * 70)

# 创建深度为 3 的 handoff（应被拒绝）
handoff_deep = orch.handoff_detector.detect(mock_handoff_result, current_depth=3)

assert handoff_deep is None, "深度 3 应被拒绝"
print("✓ 深度 3 被正确拒绝")

# 创建深度为 2 的 handoff（应被接受）
handoff_valid = orch.handoff_detector.detect(mock_handoff_result, current_depth=2)

assert handoff_valid is not None, "深度 2 应被接受"
assert handoff_valid.depth == 3, "新深度应为 3"
print("✓ 深度 2 被正确接受，新深度为 3")

# ============================================================
# 总结
# ============================================================
print("\n" + "=" * 70)
print("[✓] 所有测试通过")
print("=" * 70)

print("""
测试总结：
─────────────────────────────────────────
| 测试项 | 状态 | 说明 |
|--------|------|------|
| 正常任务执行 | ✓ | 任务描述包含 handoff 能力说明 |
| Handoff 检测 | ✓ | JSON 格式正确检测 |
| 处理流程 | ✓ | 并行执行 + 接力 agent 创建 |
| 深度限制 | ✓ | 超过限制被拒绝 |

实际使用：
─────────────────────────────────────────
# 主 agent 调用
result = orchestrator.execute_with_handoff(
    "复杂任务",
    required_capabilities=["data_analysis"]
)

# 子 agent 返回 handoff
return {
    "status": "handoff",
    "summary": "需要并行处理",
    "pending_tasks": [...],
    "final_goal": "..."
}

# agent-pool 自动：
# 1. 并行执行 pending_tasks
# 2. 创建接力 agent 完成 final_goal
# 3. 返回最终结果
""")