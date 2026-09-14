#!/usr/bin/env python3
"""数据库性能优化测试：WAL + PRAGMA + 连接复用 + tasks 表索引"""

import os
import sys
import threading
import sqlite3

import pytest

# 确保能 import 项目模块
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


def _fresh_db(tmp_path):
    """用临时 DB 避免污染真实数据"""
    os.environ["AGENT_POOL_DB"] = str(tmp_path / "test_pool.db")
    os.environ["AGENT_POOL_DIR"] = str(tmp_path / "pool")
    # 强制重新加载模块（清除连接缓存）
    for mod in list(sys.modules):
        if mod in ("database", "config"):
            del sys.modules[mod]
    from database import get_db_connection, init_db
    init_db()
    return get_db_connection()


class TestWALMode:
    def test_wal_mode_enabled(self, tmp_path):
        """新连接默认启用 WAL journal_mode"""
        conn = _fresh_db(tmp_path)
        row = conn.execute("PRAGMA journal_mode").fetchone()
        conn.close()
        # row_factory=Row 时返回 Row 对象，普通连接返回 tuple
        mode = row[0] if row is not None else None
        assert mode == "wal", f"期望 WAL，实际: {mode}"


class TestConnectionReuse:
    def test_connections_are_reused(self, tmp_path):
        """同一线程连续调用 get_db_connection 返回同一对象"""
        from database import get_db_connection
        os.environ["AGENT_POOL_DB"] = str(tmp_path / "test_pool.db")
        os.environ["AGENT_POOL_DIR"] = str(tmp_path / "pool")
        for mod in list(sys.modules):
            if mod in ("database", "config"):
                del sys.modules[mod]
        from database import init_db
        init_db()

        c1 = get_db_connection()
        c2 = get_db_connection()
        assert c1 is c2, "同线程应复用同一连接"

    def test_threads_get_separate_connections(self, tmp_path):
        """不同线程获取独立连接"""
        from database import get_db_connection
        os.environ["AGENT_POOL_DB"] = str(tmp_path / "test_pool.db")
        os.environ["AGENT_POOL_DIR"] = str(tmp_path / "pool")
        for mod in list(sys.modules):
            if mod in ("database", "config"):
                del sys.modules[mod]
        from database import init_db
        init_db()

        conn_main = get_db_connection()
        result = {}

        def worker():
            result["conn"] = get_db_connection()

        t = threading.Thread(target=worker)
        t.start()
        t.join()

        assert "conn" in result, "子线程未能获取连接"
        assert result["conn"] is not conn_main, "不同线程应使用不同连接"


class TestTasksIndexes:
    def test_tasks_indexes_exist(self, tmp_path):
        """tasks 表至少有 4 个索引（不含主键）"""
        conn = _fresh_db(tmp_path)
        rows = conn.execute(
            "SELECT name, sql FROM sqlite_master "
            "WHERE type='index' AND tbl_name='tasks' AND sql IS NOT NULL"
        ).fetchall()
        conn.close()
        assert len(rows) >= 4, f"tasks 表索引不足 4 个，实际: {len(rows)} — {rows}"
