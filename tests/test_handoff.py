#!/usr/bin/env python3
"""
测试 Handoff 接力传递机制

验证：
1. handoff 格式检测
2. 接力处理流程
3. 深度限制
"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from handoff import (
    HandoffDetector, 
    HandoffRequest,
    create_handoff_response,
    create_handoff_text,
    MAX_HANDOFF_DEPTH
)

print("=" * 70)
print("Handoff 接力传递机制 - 集成测试")
print("=" * 70)

# ============================================================
# 测试 1: JSON 格式 handoff 检测
# ============================================================
print("\n[测试 1] JSON 格式 handoff 检测")
print("-" * 70)

detector = HandoffDetector()

# 模拟子 agent 返回的 handoff 结果
mock_result = {
    "status": "handoff",
    "summary": "发现需要并行分析3个数据集",
    "completed": ["步骤1: 已提取数据", "步骤2: 已清洗数据"],
    "pending_tasks": [
        {"description": "分析数据集A", "capabilities": ["data_analysis"]},
        {"description": "分析数据集B", "capabilities": ["data_analysis"]},
        {"description": "分析数据集C", "capabilities": ["data_analysis"]}
    ],
    "final_goal": "汇总所有分析结果，生成最终报告"
}

handoff = detector.detect(mock_result)

assert handoff is not None, "应检测到 handoff"
assert handoff.status == "handoff"
assert len(handoff.pending_tasks) == 3
assert handoff.final_goal == "汇总所有分析结果，生成最终报告"

print(f"✓ 检测成功")
print(f"  Summary: {handoff.summary}")
print(f"  Pending tasks: {len(handoff.pending_tasks)}")
print(f"  Final goal: {handoff.final_goal}")

# ============================================================
# 测试 2: 文本标记 handoff 检测
# ============================================================
print("\n[测试 2] 文本标记 handoff 检测")
print("-" * 70)

mock_text_result = {
    "summary": """
    我已完成数据提取和清洗。
    
    HANDOFF: {"summary": "需要并行处理", "pending_tasks": [{"description": "分析A"}, {"description": "分析B"}], "final_goal": "汇总结果"}
    
    请继续处理。
    """
}

handoff = detector.detect(mock_text_result)

assert handoff is not None, "应检测到文本标记 handoff"
assert handoff.summary == "需要并行处理"
assert len(handoff.pending_tasks) == 2

print(f"✓ 文本标记检测成功")
print(f"  Summary: {handoff.summary}")

# ============================================================
# 测试 3: 深度限制
# ============================================================
print("\n[测试 3] 深度限制")
print("-" * 70)

# 模拟已达到最大深度
handoff = detector.detect(mock_result, current_depth=MAX_HANDOFF_DEPTH)

assert handoff is None, "超过深度限制应返回 None"

print(f"✓ 深度限制生效 (max={MAX_HANDOFF_DEPTH})")

# ============================================================
# 测试 4: 辅助函数
# ============================================================
print("\n[测试 4] 辅助函数")
print("-" * 70)

# 创建标准格式
response = create_handoff_response(
    summary="测试接力",
    pending_tasks=[
        {"description": "任务1", "capabilities": ["cli_execution"]},
        {"description": "任务2", "capabilities": ["cli_execution"]}
    ],
    final_goal="汇总结果",
    completed=["步骤1完成"]
)

assert response["status"] == "handoff"
assert len(response["pending_tasks"]) == 2
print(f"✓ create_handoff_response 成功")

# 创建文本格式
text = create_handoff_text(
    summary="文本接力",
    pending_tasks=["任务A", "任务B"],
    final_goal="完成"
)

assert "HANDOFF:" in text
handoff = detector.detect(text)
assert handoff is not None
print(f"✓ create_handoff_text 成功")

# ============================================================
# 测试 5: HandoffRequest 数据类
# ============================================================
print("\n[测试 5] HandoffRequest 数据类")
print("-" * 70)

req = HandoffRequest(
    summary="测试",
    pending_tasks=[{"description": "test"}],
    final_goal="完成",
    depth=1
)

req_dict = req.to_dict()
assert req_dict["status"] == "handoff"
assert req_dict["depth"] == 1

req2 = HandoffRequest.from_dict(req_dict)
assert req2.summary == req.summary
print(f"✓ HandoffRequest 序列化/反序列化成功")

# ============================================================
# 测试 6: delegate_task 包装格式检测（嵌套）
# ============================================================
print("\n[测试 6] delegate_task 包装格式检测（嵌套）")
print("-" * 70)

# 模拟 delegate_tool 包装后的返回值
wrapped_result = {
    "results": [{
        "status": "handoff",
        "summary": "需要并行处理 3 个数据集",
        "completed": ["已完成数据提取", "已完成数据清洗"],
        "pending_tasks": [
            {"description": "处理数据集A", "capabilities": ["data_processing"]},
            {"description": "处理数据集B", "capabilities": ["data_processing"]},
        ],
        "final_goal": "合并所有结果"
    }],
    "total_duration_seconds": 71.18
}

handoff = detector.detect(wrapped_result)

assert handoff is not None, "应检测到嵌套在 results[0] 中的 handoff"
assert handoff.summary == "需要并行处理 3 个数据集"
assert len(handoff.pending_tasks) == 2
assert handoff.final_goal == "合并所有结果"

print(f"✓ 嵌套检测成功")
print(f"  Summary: {handoff.summary}")
print(f"  Pending tasks: {len(handoff.pending_tasks)}")
print(f"  Final goal: {handoff.final_goal}")

# ============================================================
# 总结
# ============================================================
print("\n" + "=" * 70)
print("[✓] 所有测试通过")
print("=" * 70)

print("""
Handoff 机制已就绪：

1. 子 agent 可返回标准 JSON 格式请求接力
2. 子 agent 可在输出中使用 HANDOFF: 文本标记
3. agent-pool 会自动检测并处理接力请求
4. 深度限制防止无限递归

使用方式：
  orchestrator.execute_with_handoff(task_description)
""")