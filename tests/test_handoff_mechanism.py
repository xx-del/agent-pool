#!/usr/bin/env python3
"""测试新的 handoff 机制"""

import sys
sys.path.insert(0, 'src')

from hermes_client import HermesClient
from handoff import HandoffDetector, HandoffRequest


def test_grandchild_returns_handoff():
    """测试 grandchild agent 返回 handoff 而非错误"""
    client = HermesClient(mode="plan")

    # 模拟 grandchild agent 尝试创建子agent
    task = {
        "description": "测试任务",
        "context": '{"agent_level": "grandchild", "agent_id": "test-agent"}',
        "max_iterations": 50
    }

    agent_config = {
        "name": "测试Agent",
        "role": "assistant",
        "capabilities": ["testing"]
    }

    result = client.spawn_subagent("test-id", task, agent_config)

    # 验证返回 handoff 标记而非错误
    assert result.get("status") == "handoff", f"期望 status=handoff，实际: {result.get('status')}"
    assert "error" not in result, f"不应返回错误: {result}"
    assert "pending_tasks" in result, "应包含 pending_tasks"
    print("✓ grandchild agent 返回 handoff 标记")

    # 验证 handoff 能被检测器识别
    detector = HandoffDetector()
    handoff = detector.detect(result)
    assert handoff is not None, "HandoffDetector 应能识别 handoff"
    print("✓ HandoffDetector 成功识别 handoff")

    # 验证包含原始调用者信息
    assert handoff.caller_agent_id == "test-agent", "应包含 caller_agent_id"
    print("✓ handoff 包含原始调用者信息")

    print("\n[✓] test_grandchild_returns_handoff 通过")


def test_handoff_result_propagation():
    """测试 handoff 结果回传"""
    # 创建包含调用者信息的 handoff
    handoff = HandoffRequest(
        summary="测试接力",
        pending_tasks=[{"description": "任务1"}],
        final_goal="完成",
        caller_agent_id="original-agent",
        caller_task_id="task-123"
    )

    # 转换为字典再解析
    handoff_dict = handoff.to_dict()
    parsed = HandoffRequest.from_dict(handoff_dict)

    # 验证调用者信息保留
    assert parsed.caller_agent_id == "original-agent"
    assert parsed.caller_task_id == "task-123"
    print("✓ 调用者信息在序列化/反序列化中保留")

    print("\n[✓] test_handoff_result_propagation 通过")


if __name__ == "__main__":
    print("=" * 70)
    print("Handoff 机制测试")
    print("=" * 70)

    test_grandchild_returns_handoff()
    test_handoff_result_propagation()

    print("\n" + "=" * 70)
    print("[✓] 所有测试通过")
    print("=" * 70)