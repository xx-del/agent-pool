"""僵尸 running 任务清理脚本测试（scripts/cleanup_stale_tasks.py）。

背景：线上 tasks 表 31,437 行中有 25,575 行为长期滞留的 running（81%），
扭曲失败率与并发统计。本脚本把超期 running 批量改为 --to 指定状态（默认 abandoned），
默认 dry-run，只有 --apply 才写库。

约定：
- `src/config.py` 的 DB_PATH 不读环境变量，因此测试一律通过 `--db <tmp>` 显式指定库路径，
  禁止用 `DB_PATH=...` 伪造。
- `--json` 输出单行 JSON 字典：{"scanned", "would_update", "updated", "to_status"}。
"""
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "scripts" / "cleanup_stale_tasks.py"


def _seed(tmp_db):
    """插入 3 行僵尸 running + 1 行 success（对照组不可被误改）。"""
    import database
    for i in range(3):
        database.execute_insert(
            "INSERT INTO tasks (task_id, agent_id, timestamp, status) VALUES (?,?,?,?)",
            (f"task-{i}", "a-1", "2026-01-01T00:00:00", "running"))
    database.execute_insert(
        "INSERT INTO tasks (task_id, agent_id, timestamp, status) VALUES (?,?,?,?)",
        ("task-ok", "a-1", "2026-01-01T00:00:00", "success"))


def _count(sql, params=()):
    import database
    return database.execute_query(sql, params, fetch="one")["c"]


def test_dry_run_reports_without_writing(tmp_db):
    """默认 dry-run：报告 3 行可更新，但库中 running 仍为 3 行。"""
    _seed(tmp_db)
    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--db", str(tmp_db), "--dry-run", "--json"],
        capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    data = json.loads(out.stdout)
    assert data["would_update"] == 3
    assert data["updated"] == 0
    assert data["scanned"] == 3
    assert data["to_status"] == "abandoned"
    assert _count("SELECT COUNT(*) c FROM tasks WHERE status='running'") == 3
    assert _count("SELECT COUNT(*) c FROM tasks WHERE status='abandoned'") == 0


def test_local_time_threshold_matches_local_timestamp(tmp_db):
    """1 小时前（本地时间）的 running 行：0h 阈值必须选中，2h 阈值必须不选中。

    回归 8h 时区偏移：旧实现用 datetime('now')（UTC）与本地 ISO 时间戳比较，
    本地时间比 UTC 早 8h，导致 1h 阈值下的行被误判为「未到期」。
    """
    import datetime as dt
    import database

    ts = (dt.datetime.now() - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S")
    database.execute_insert(
        "INSERT INTO tasks (task_id, agent_id, timestamp, status) VALUES (?,?,?,?)",
        ("task-local-1h", "a-1", ts, "running"))

    def run(hours):
        out = subprocess.run(
            [sys.executable, str(SCRIPT), "--db", str(tmp_db),
             "--older-than-hours", str(hours), "--json"],
            capture_output=True, text=True)
        assert out.returncode == 0, out.stderr
        return json.loads(out.stdout)

    assert run(0)["would_update"] == 1
    assert run(2)["would_update"] == 0


def test_apply_marks_abandoned(tmp_db):
    """--apply：3 行 running → abandoned，success 行保持原状。"""
    _seed(tmp_db)
    out = subprocess.run(
        [sys.executable, str(SCRIPT), "--db", str(tmp_db), "--apply", "--json"],
        capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    data = json.loads(out.stdout)
    assert data["updated"] == 3
    assert data["to_status"] == "abandoned"
    assert _count("SELECT COUNT(*) c FROM tasks WHERE status='running'") == 0
    assert _count("SELECT COUNT(*) c FROM tasks WHERE status='abandoned'") == 3
    assert _count("SELECT COUNT(*) c FROM tasks WHERE status='success'") == 1
