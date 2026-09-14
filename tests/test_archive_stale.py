"""归档写路径测试：scripts/archive_stale_tasks.py 的 report_stale / archive_stale。

背景：任务3 代码质量审查指出归档写路径零测试覆盖——旧用例只覆盖了
`cleanup-tasks --mode report` 的读分支，从未验证 archive_stale 的 UPDATE 行为。
本文件用 conftest.tmp_db 隔离库，直接注入 running 脏行验证写语义：
只改 status、不删行、days 阈值生效。
"""
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT / "src", _ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from datetime import datetime, timedelta


def _seed_running(task_id: str, timestamp: str, description: str = "") -> None:
    """插入一行 running 任务（列名对齐 src/database.py 的 tasks schema）。"""
    from database import execute_insert
    execute_insert(
        "INSERT INTO tasks (task_id, status, timestamp, task_description) "
        "VALUES (?, 'running', ?, ?)",
        (task_id, timestamp, description),
    )


def _count(where: str = "", params: tuple = ()) -> int:
    from database import execute_query
    sql = "SELECT COUNT(*) AS c FROM tasks"
    if where:
        sql += f" WHERE {where}"
    return execute_query(sql, params)[0]["c"]


def test_archive_stale_marks_running_as_unknown_stale(tmp_db):
    """早于阈值且无描述的 running → unknown_stale，且不删除任何行。"""
    from scripts.archive_stale_tasks import report_stale, archive_stale

    for i in range(3):
        _seed_running(f"t-{i}", "2000-01-01T00:00:00")

    assert report_stale(days=7)["stale_running"] >= 3
    assert report_stale(days=7)["all_running"] >= 3

    r = archive_stale(days=7, batch_size=10)
    assert r["archived"] >= 3
    assert r["days"] == 7

    # status 已变更，行数未减少（可回滚语义）
    assert _count("status='running'") == 0
    assert _count("status='unknown_stale'") >= 3
    assert _count() >= 3


def test_archive_stale_days_threshold_is_respected(tmp_db):
    """days 阈值必须真实生效：3 天前的行在 days=1 下归档，在 days=7 下不动。"""
    from scripts.archive_stale_tasks import report_stale, archive_stale

    recent = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%S")
    _seed_running("recent-1", recent)

    assert report_stale(days=7)["stale_running"] == 0
    assert report_stale(days=1)["stale_running"] == 1

    assert archive_stale(days=7, batch_size=10)["archived"] == 0
    assert _count("status='running'") == 1

    assert archive_stale(days=1, batch_size=10)["archived"] == 1
    assert _count("status='running'") == 0


def test_archive_stale_keeps_tasks_with_description(tmp_db):
    """有描述的行是真实任务，不能归档。"""
    from scripts.archive_stale_tasks import report_stale, archive_stale

    _seed_running("with-desc", "2000-01-01T00:00:00", description="真实长任务")
    _seed_running("no-desc", "2000-01-01T00:00:00", description="")

    assert report_stale(days=7)["stale_running"] == 1
    assert archive_stale(days=7, batch_size=10)["archived"] == 1

    assert _count("task_id='with-desc' AND status='running'") == 1
    assert _count("task_id='no-desc' AND status='unknown_stale'") == 1


def test_archive_stale_batch_size_limits_one_pass(tmp_db):
    """batch_size 限制单次归档行数（可分批推进）。"""
    from scripts.archive_stale_tasks import archive_stale

    for i in range(5):
        _seed_running(f"b-{i}", "2000-01-01T00:00:00")

    assert archive_stale(days=7, batch_size=2)["archived"] == 2
    assert _count("status='running'") == 3
    assert archive_stale(days=7, batch_size=10)["archived"] == 3
    assert _count("status='running'") == 0
