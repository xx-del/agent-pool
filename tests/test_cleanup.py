#!/usr/bin/env python3
"""测试 - Agent池清理"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest


def _unique_id(prefix: str = "test") -> str:
    return f"{prefix}-{int(time.time() * 1000000)}"


class TestRegistryFilter:
    """Task 1: 确认匹配流程过滤 status='active'"""

    def test_query_filters_active_by_default(self):
        """query() 默认只返回 status='active'"""
        from registry import registry
        from database import db_transaction

        test_id = _unique_id("tq")
        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("""
                INSERT INTO agents (id, name, role, status, created_at)
                VALUES (?, '测试Agent', 'executor', 'active', datetime('now'))
            """, (test_id,))

        results = registry.query()
        ids = [r["id"] for r in results]
        assert test_id in ids, "新建 Agent 应能被 query() 查到"

        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("UPDATE agents SET status='stale' WHERE id=?", (test_id,))

        results = registry.query()
        ids = [r["id"] for r in results]
        assert test_id not in ids, "query() 默认应过滤 stale"

        results = registry.query(status="stale")
        ids = [r["id"] for r in results]
        assert test_id in ids

        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("DELETE FROM agents WHERE id=?", (test_id,))

    def test_get_agent_returns_any_status(self):
        """get_agent 返回所有状态的 Agent"""
        from registry import registry
        from database import db_transaction

        test_id = _unique_id("tg")
        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("""
                INSERT INTO agents (id, name, role, status, created_at)
                VALUES (?, '测试Agent', 'executor', 'stale', datetime('now'))
            """, (test_id,))

        result = registry.get_agent(test_id)
        assert result is not None
        assert result["status"] == "stale"

        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("DELETE FROM agents WHERE id=?", (test_id,))

    def test_specialist_check_filters_active(self):
        """匹配中的 specialist 检查过滤 status='active'"""
        from matcher import SmartMatcher
        from database import db_transaction

        test_id = _unique_id("ts")
        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("""
                INSERT INTO agents (id, name, role, status, is_specialist,
                    specialization_domain, total_tasks, success_rate, created_at)
                VALUES (?, '测试专家', 'executor', 'stale', 1,
                    'testing', 5, 0.9, datetime('now'))
            """, (test_id,))

        matcher = SmartMatcher()
        result = matcher.match("testing task")
        assert result.agent_id != test_id, "匹配不应选中 stale 专家"

        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("DELETE FROM agents WHERE id=?", (test_id,))


class TestCleanup:
    """Task 2: cleanup CLI 命令"""

    def test_cleanup_report_returns_counts(self):
        """cleanup(mode='report') 返回统计"""
        from orchestrator import Orchestrator
        orch = Orchestrator(mode="plan")
        result = orch.cleanup(mode="report")
        assert "markable" in result
        assert "stale_count" in result
        assert "used" in result
        assert result["markable"] > 0

    def test_cleanup_marks_dead_agents(self):
        """cleanup(mode='mark') 标记死 Agent 为 stale"""
        from orchestrator import Orchestrator
        from database import db_transaction

        test_id = _unique_id("td")
        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("""
                INSERT INTO agents (id, name, role, status, total_tasks, is_specialist, created_at)
                VALUES (?, '死Agent', 'executor', 'active', 0, 0, datetime('now'))
            """, (test_id,))

        orch = Orchestrator(mode="plan")
        result = orch.cleanup(mode="mark")

        assert result["marked_stale"] >= 1

        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("SELECT status FROM agents WHERE id=?", (test_id,))
            row = c.fetchone()
        assert row[0] == "stale"

        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("DELETE FROM agents WHERE id=?", (test_id,))

    def test_cleanup_preserves_specialists(self):
        """cleanup 不标记专家 Agent"""
        from orchestrator import Orchestrator
        from database import db_transaction

        test_id = _unique_id("tp")
        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("""
                INSERT INTO agents (id, name, role, status, total_tasks, is_specialist, created_at)
                VALUES (?, '专家', 'executor', 'active', 0, 1, datetime('now'))
            """, (test_id,))

        orch = Orchestrator(mode="plan")
        result = orch.cleanup(mode="mark")

        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("SELECT status FROM agents WHERE id=?", (test_id,))
            row = c.fetchone()
        assert row[0] == "active", "专家不应被标记"

        with db_transaction() as conn:
            c = conn.cursor()
            c.execute("DELETE FROM agents WHERE id=?", (test_id,))
