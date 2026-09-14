import sqlite3

from database import init_db, execute_insert, execute_query
from error_classifier import classify_error
from orchestrator import Orchestrator
from task_completion import TaskCompletionManager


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


def test_record_task_end_writes_error_category(tmp_db):
    execute_insert(
        "INSERT INTO tasks (task_id, agent_id, status) VALUES ('t-e1', 'a1', 'running')")
    orch = Orchestrator(mode="plan")
    orch._record_task_end("t-e1", False, 5.0,
                          {"error": "TimeoutError", "error_message": "timed out"})
    row = execute_query("SELECT status, error_category FROM tasks WHERE task_id='t-e1'")[0]
    assert row["status"] == "failed"
    assert row["error_category"] == "timeout"


def test_record_task_end_success_category_empty(tmp_db):
    execute_insert(
        "INSERT INTO tasks (task_id, agent_id, status) VALUES ('t-e2', 'a1', 'running')")
    orch = Orchestrator(mode="plan")
    orch._record_task_end("t-e2", True, 3.0, {})
    row = execute_query("SELECT status, error_category FROM tasks WHERE task_id='t-e2'")[0]
    assert row["status"] == "success"
    assert row["error_category"] == ""


def test_record_completion_writes_error_category(tmp_db):
    execute_insert(
        "INSERT INTO tasks (task_id, agent_id, status) VALUES ('t-e3', 'a1', 'running')")
    TaskCompletionManager().record_completion(
        task_id="t-e3", status="failed", duration=9.0, error="ConnectionError: network down")
    row = execute_query("SELECT error_category FROM tasks WHERE task_id='t-e3'")[0]
    assert row["error_category"] == "network"