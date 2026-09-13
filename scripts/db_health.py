#!/usr/bin/env python3
"""agent-pool DB 健康检测：PRAGMA integrity_check + 表行数报告。"""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from config import DB_PATH


def check_integrity(conn) -> dict:
    row = conn.execute("PRAGMA integrity_check").fetchone()
    detail = row[0] if row else "unknown"
    return {"ok": detail == "ok", "detail": detail}


def row_counts(conn) -> dict:
    counts = {}
    for table in ("agents", "tasks", "stats", "memory", "optimization_lineage"):
        try:
            counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        except sqlite3.DatabaseError as e:
            counts[table] = f"ERROR: {e}"
    return counts


def run_report() -> dict:
    report = {"db_path": str(DB_PATH)}
    if not Path(DB_PATH).exists():
        report["integrity"] = {"ok": False, "detail": "db not found"}
        report["error"] = "数据库不存在"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return report
    try:
        conn = sqlite3.connect(DB_PATH)
        report["integrity"] = check_integrity(conn)
        report["rows"] = row_counts(conn)
        conn.close()
    except sqlite3.DatabaseError as e:
        report["error"] = f"打开失败: {e}"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    run_report()