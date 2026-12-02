import sqlite3

import database


def test_agents_table_has_task_signature(tmp_db):
    conn = sqlite3.connect(tmp_db)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agents)").fetchall()]
    assert "task_signature" in cols


def test_signature_index_exists(tmp_db):
    conn = sqlite3.connect(tmp_db)
    names = [r[1] for r in conn.execute("PRAGMA index_list(agents)").fetchall()]
    assert "idx_agents_signature" in names


def test_ensure_agents_columns_is_idempotent(tmp_db):
    conn = sqlite3.connect(tmp_db)
    database.ensure_agents_columns(conn)
    database.ensure_agents_columns(conn)  # 第二次不得抛错
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agents)").fetchall()]
    assert cols.count("task_signature") == 1


def test_task_signature_status_index_exists(tmp_db):
    """匹配查询按 (task_signature, status) 过滤，必须有对应索引且重复建不报错。"""
    conn = sqlite3.connect(tmp_db)
    database.ensure_agents_columns(conn)
    database.ensure_agents_columns(conn)  # 幂等：重复创建索引不得抛错
    names = [r[1] for r in conn.execute("PRAGMA index_list(agents)").fetchall()]
    assert "idx_agents_task_signature" in names
    cols = [r[2] for r in conn.execute("PRAGMA index_info(idx_agents_task_signature)").fetchall()]
    assert cols == ["task_signature", "status"]
