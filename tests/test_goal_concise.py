#!/usr/bin/env python3
"""
测试 - hermes_client goal 精简 + context 结构化
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest


class TestGoalConcise:
    """Task 2: goal 精简"""

    def test_goal_under_500_chars(self):
        """goal 不超过 500 字符"""
        from hermes_client import HermesClient
        client = HermesClient(mode="plan")
        agent_config = {"id": "t", "name": "t", "role": "executor"}
        task = {
            "description": "检查文件是否存在",
            "timeout": 300,
            "constraints": ["必须验证文件存在"],
            "injection_level": 3,
            "enable_handoff": True,
        }
        result = client.spawn_subagent(agent_config, task, agent_config)
        goal = result.get("params", {}).get("goal", "")
        assert len(goal) < 500, f"goal 应 <500 字，实际 {len(goal)}"

    def test_goal_no_parallel_instruction(self):
        """goal 不包含并行处理指令"""
        from hermes_client import HermesClient
        client = HermesClient(mode="plan")
        agent_config = {"id": "t", "name": "t", "role": "executor"}
        task = {
            "description": "测试",
            "injection_level": 3,
            "enable_handoff": True,
        }
        result = client.spawn_subagent(agent_config, task, agent_config)
        goal = result.get("params", {}).get("goal", "")
        assert "并行处理" not in goal
        assert "分解为独立子任务" not in goal

    def test_goal_contains_constraints(self):
        """goal 包含强制约束"""
        from hermes_client import HermesClient
        client = HermesClient(mode="plan")
        agent_config = {"id": "t", "name": "t", "role": "executor"}
        task = {
            "description": "测试",
            "constraints": ["必须验证文件存在"],
        }
        result = client.spawn_subagent(agent_config, task, agent_config)
        goal = result.get("params", {}).get("goal", "")
        assert "必须验证文件存在" in goal

    def test_goal_contains_task(self):
        """goal 包含任务描述"""
        from hermes_client import HermesClient
        client = HermesClient(mode="plan")
        agent_config = {"id": "t", "name": "t", "role": "executor"}
        task = {"description": "检查 dianli.txt 是否存在"}
        result = client.spawn_subagent(agent_config, task, agent_config)
        goal = result.get("params", {}).get("goal", "")
        assert "检查 dianli.txt" in goal


class TestContextStructured:
    """Task 2: context 结构化"""

    def test_context_drops_field_prompts(self):
        """context 不再注入 field_prompts / missing_fields / field_completion_instruction"""
        from hermes_client import HermesClient
        client = HermesClient(mode="plan")
        agent_config = {
            "id": "t", "name": "t", "role": "executor",
            "field_prompts": json.dumps({
                "personality": {"options": ["thorough", "concise"]}
            }),
            "personality": None, "style": None, "values": None,
        }
        task = {"description": "测试"}
        result = client.spawn_subagent(agent_config, task, agent_config)
        ctx = json.loads(result.get("params", {}).get("context") or "{}")
        assert "field_prompts" not in ctx
        assert "missing_fields" not in ctx
        assert "field_completion_instruction" not in ctx

    def test_context_contains_workflow_info(self):
        """context 透传工作流信息"""
        from hermes_client import HermesClient
        client = HermesClient(mode="plan")
        agent_config = {"id": "t", "name": "t", "role": "executor"}
        context_data = {
            "workflow_name": "凭证检测",
            "workflow_goal": "检测所有目标网站的预填充凭证",
            "step_id": "step_1",
        }
        task = {
            "description": "测试",
            "context": json.dumps(context_data),
        }
        result = client.spawn_subagent(agent_config, task, agent_config)
        ctx_str = result.get("params", {}).get("context", "{}")
        ctx = json.loads(ctx_str)
        assert ctx.get("workflow_name") == "凭证检测"
