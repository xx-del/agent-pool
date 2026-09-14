#!/usr/bin/env python3
"""归档长期 running 脏任务：无描述且早于 N 天的 running → unknown_stale。

为什么：tasks 表 88% 为 running（旧建行/测试残留），会扭曲失败率统计。
本操作只改 status 字段，不删除任何行（可回滚：unknown_stale → running）。

注意：tasks 表的创建/更新时间列名为 `timestamp`（ISO 文本，可与 datetime('now') 比较），
并非 `created_at`（该列在本 schema 中不存在），故 SQL 使用 `timestamp`。

用法: python3 scripts/archive_stale_tasks.py [--days 7] [--batch 2000]
"""
import sys, os, argparse
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


def report_stale(days: int = 7) -> dict:
    from database import execute_query
    row = execute_query("""
        SELECT COUNT(*) AS c FROM tasks
        WHERE status='running'
          AND (task_description IS NULL OR task_description='')
          AND timestamp < datetime('now', ?)
    """, (f"-{days} days",))[0]
    total = execute_query("SELECT COUNT(*) AS c FROM tasks WHERE status='running'")[0]["c"]
    return {"stale_running": row["c"], "all_running": total, "days": days}


def archive_stale(days: int = 7, batch_size: int = 2000) -> dict:
    from database import execute_update
    n = execute_update("""
        UPDATE tasks SET status='unknown_stale'
        WHERE rowid IN (
            SELECT rowid FROM tasks
            WHERE status='running'
              AND (task_description IS NULL OR task_description='')
              AND timestamp < datetime('now', ?)
            LIMIT ?
        )
    """, (f"-{days} days", batch_size))
    return {"archived": n if isinstance(n, int) else 0, "days": days}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--batch", type=int, default=2000)
    ap.add_argument("--mode", choices=["report", "archive"], default="report")
    args = ap.parse_args()
    if args.mode == "report":
        print(report_stale(args.days))
    else:
        print(archive_stale(args.days, args.batch))


if __name__ == "__main__":
    main()