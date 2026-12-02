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
