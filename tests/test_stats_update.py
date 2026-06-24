#!/usr/bin/env python3
"""
测试 - plan 模式更新 stats
验证 execute() plan 模式执行后 Agent 的 total_tasks 增加
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest


class TestStatsUpdate:
    """Task 2: plan 模式更新 stats"""

    def test_plan_mode_updates_stats(self):
        """plan 模式执行后 Agent 的 total_tasks 增加"""
        from orchestrator import Orchestrator
        from database import db_cursor

        # 找一个存在的 Agent
        with db_cursor() as c:
            c.execute("SELECT id, total_tasks FROM agents WHERE status='active' LIMIT 1")
            row = c.fetchone()

        if not row:
            pytest.skip("无可用 Agent")

        agent_id = row["id"]
        before_tasks = row["total_tasks"]

        # plan 模式执行
        orch = Orchestrator(mode="plan")
        result = orch.execute("测试任务", agent_id=agent_id)

        # 验证 stats 已更新
        with db_cursor() as c:
            c.execute("SELECT total_tasks FROM agents WHERE id=?", (agent_id,))
            after = c.fetchone()

        assert after is not None, f"Agent {agent_id} 应存在"
        assert after["total_tasks"] == before_tasks + 1, \
            f"total_tasks 应从 {before_tasks} 增至 {before_tasks + 1}，实际 {after['total_tasks']}"
