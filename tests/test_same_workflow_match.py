#!/usr/bin/env python3
"""测试 - 同工作流 agent 匹配修复"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import pytest


class TestSameWorkflowMatch:
    """同工作流 agent 匹配优先级"""

    def test_workflow_context_does_not_crash(self):
        """带 workflow_context 时 match 不应失败"""
        from matcher import SmartMatcher
        matcher = SmartMatcher()

        result = matcher.match(
            "列出当前目录的文件结构",
            workflow_context={"workflow_name": "agent-pool-test"},
        )

        # 应匹配到 agent（同工作流或通用）
        assert result.agent_id is not None, "应匹配到 agent"
        assert result.similarity > 0, "相似度应大于 0"
