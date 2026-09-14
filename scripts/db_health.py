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


def vector_health(conn) -> dict:
    """向量健康：agents 覆盖率 + description 与 agents 不一致数 + 孤儿向量数。

    P2-6：coverage 基于 agents JOIN vectors 统计"有向量行的 agent 数"，
    而非 vectors 总数——避免孤儿向量（agents 无对应行的残留行）虚增覆盖率 >100%。
    """
    try:
        row = conn.execute(
            """
            SELECT
              (SELECT COUNT(*) FROM agents) AS total,
              (SELECT COUNT(*) FROM agents a JOIN vectors v ON v.agent_id=a.id) AS with_vec,
              (SELECT COUNT(*) FROM agents a JOIN vectors v ON v.agent_id=a.id
                WHERE v.description IS DISTINCT FROM a.description) AS stale_desc,
              (SELECT COUNT(*) FROM vectors v LEFT JOIN agents a ON a.id=v.agent_id
                WHERE a.id IS NULL) AS orphans
            """
        ).fetchone()
        total = row[0] or 0
        with_vec = row[1] or 0
        stale_desc = row[2] or 0
        orphans = row[3] or 0
        return {
            "total_agents": total,
            "with_vector": with_vec,
            "coverage_pct": round((with_vec / total * 100), 2) if total else 0.0,
            "stale_description": stale_desc,
            "orphan_vectors": orphans,
        }
    except sqlite3.DatabaseError as e:
        return {"error": f"ERROR: {e}"}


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
        report["vectors"] = vector_health(conn)
        conn.close()
    except sqlite3.DatabaseError as e:
        report["error"] = f"打开失败: {e}"
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    run_report()