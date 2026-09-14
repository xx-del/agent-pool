#!/usr/bin/env python3
"""数据库性能优化测试：WAL + PRAGMA + 连接复用 + tasks 表索引

使用 conftest 的 tmp_db fixture（隔离临时库 + 清除线程本地连接缓存），
不用 sys.modules 重导入模式——那会产生新模块对象，使 conftest 的清理失效。
"""

import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


def test_wal_mode_enabled(tmp_db):
    """新连接默认启用 WAL journal_mode。"""
    from database import get_db_connection

    conn = get_db_connection()
    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode == "wal", f"期望 WAL，实际: {mode}"


def test_connections_are_reused(tmp_db):
    """同一线程连续调用 get_db_connection 返回同一对象。"""
    from database import get_db_connection

    c1 = get_db_connection()
    c2 = get_db_connection()
    assert c1 is c2, "同线程应复用同一连接"


def test_threads_get_separate_connections(tmp_db):
    """不同线程获取独立连接。"""
    from database import get_db_connection

    conn_main = get_db_connection()
    result = {}

    def worker():
        result["conn"] = get_db_connection()

    t = threading.Thread(target=worker)
    t.start()
    t.join()

    assert "conn" in result, "子线程未能获取连接"
    assert result["conn"] is not conn_main, "不同线程应使用不同连接"


def test_tasks_indexes_exist(tmp_db):
    """tasks 表至少有 4 个索引（不含主键）。"""
    from database import get_db_connection

    conn = get_db_connection()
    rows = conn.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type='index' AND tbl_name='tasks' AND sql IS NOT NULL"
    ).fetchall()
    assert len(rows) >= 4, f"tasks 表索引不足 4 个，实际: {len(rows)}"
