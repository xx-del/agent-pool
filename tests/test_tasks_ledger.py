import sqlite3

from database import init_db, execute_insert, execute_query


def test_tasks_table_has_ledger_columns(tmp_db):
    con = sqlite3.connect(tmp_db)
    cols = [r[1] for r in con.execute("PRAGMA table_info(tasks)").fetchall()]
    con.close()
    assert "task_description" in cols
    assert "error_category" in cols
    assert "candidates" in cols


def test_ensure_tasks_columns_migrates_legacy_table(tmp_path, monkeypatch):
    import config as config_mod
    import database as database_mod
    db_path = tmp_path / "legacy.db"
    monkeypatch.setattr(config_mod, "DB_PATH", db_path)
    monkeypatch.setattr(database_mod, "DB_PATH", db_path)
    monkeypatch.setattr(config_mod, "POOL_DIR", tmp_path)
    monkeypatch.setattr(database_mod, "POOL_DIR", tmp_path)

    con = sqlite3.connect(db_path)
    con.execute("""CREATE TABLE tasks (
        task_id TEXT PRIMARY KEY, agent_id TEXT, timestamp TEXT,
        status TEXT, strategy TEXT, duration REAL, error TEXT, error_message TEXT)""")
    con.execute("INSERT INTO tasks (task_id, agent_id, status) VALUES ('t-old', 'a1', 'running')")
    con.commit()
    con.close()

    init_db()

    con = sqlite3.connect(db_path)
    cols = [r[1] for r in con.execute("PRAGMA table_info(tasks)").fetchall()]
    row = con.execute("SELECT task_id, status, task_description, error_category, candidates FROM tasks WHERE task_id='t-old'").fetchone()
    con.close()
    assert "task_description" in cols
    assert row[1] == "running"
    assert row[2] == ""
    assert row[3] == ""
    assert row[4] == "[]"