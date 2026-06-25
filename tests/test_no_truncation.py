#!/usr/bin/env python3
"""测试 - 移除截断"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest


class TestNoTruncation:
    """Task 1: hermes_client 不截断"""

    def test_long_description_not_truncated(self):
        """超过 500 字的 description 不被截断"""
        from hermes_client import HermesClient
        client = HermesClient(mode="plan")
        agent_config = {"id": "t", "name": "t", "role": "executor"}

        # 用唯一标记验证完整内容
        long_desc = "ABCDEFGHIJ " * 200  # 2000+ 字
        task = {"description": long_desc}

        result = client.spawn_subagent(agent_config, task, agent_config)
        goal = result.get("params", {}).get("goal", "")

        assert len(long_desc) > 1000, "输入应超过 1000 字"
        # 检查尾部内容是否保留（如果截断到 500，尾部内容会丢失）
        assert "ABCDEFGHIJ ABCDEFGHIJ ABCDEFGHIJ" in goal, "尾部内容应保留"
        # 检查长度——goal 应接近输入长度
        assert len(goal) > 1500, f"goal 不应被截断到 500 以内, 当前 {len(goal)}"
