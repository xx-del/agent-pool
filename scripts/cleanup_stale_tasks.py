#!/usr/bin/env python3
"""清理长期滞留的 running 任务（僵尸任务）。

为什么：线上 tasks 表 31,437 行中有 25,575 行（81%）长期停在 running——
旧版本建行后异常退出、测试残留、worker 崩溃都不会回写终态。这些行会扭曲
失败率、并发统计与匹配权重，且永远不会自然消失。

安全语义：
- 默认 **dry-run**，只统计不写库；必须显式传 `--apply` 才会 UPDATE。
- 只改 `status` 字段，不删除任何行（可用 `--to running` 之外的相反操作回滚：
  把 abandoned 行按 timestamp 批量改回 running）。
- 只动 `--status` 指定的源状态，且只动 `--older-than-hours` 之前的行；
  其它状态（success/failed）永远不会被触碰。

关于 `--db`：`src/config.py` 的 DB_PATH 不读环境变量，所以这里必须用
`--db <path>` 显式指定目标库（脚本内部改写 database.DB_PATH 并重置连接）。
默认值仍是 `config.DB_PATH`。

用法：
    python3 scripts/cleanup_stale_tasks.py                       # dry-run 看数字
    python3 scripts/cleanup_stale_tasks.py --json                # 单行 JSON
    python3 scripts/cleanup_stale_tasks.py --db /tmp/x.db --apply
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

STATUS_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _bind_db(db_path: Path) -> None:
    """把 database 模块指向显式 db 路径（DB_PATH 不读环境变量，只能这样绑定）。"""
    import database

    database.reset_db_connection()
    database.DB_PATH = db_path
    database.POOL_DIR = db_path.parent


def _count(sql: str, params: tuple) -> int:
    from database import execute_query

    row = execute_query(sql, params, fetch="one")
    return int(row["c"]) if row else 0


def _local_cutoff(older_than_hours: int) -> str:
    """本地时区 cutoff，返回 naive ISO 文本。

    tasks.timestamp 写入的是**本地时间**的 ISO 文本（如 2026-01-01T00:00:00），
    而 SQLite 的 datetime('now') 是 **UTC**。两者直接比较会整体偏移一个时区差
    （实测 CST 下 1h 阈值少算约 580 行），所以 cutoff 一律在 Python 侧按本地
    时间算好再作为参数传入，库里只做 datetime(?) 解析，不混用两套时区语义。
    """
    cutoff = datetime.now() - timedelta(hours=int(older_than_hours))
    return cutoff.strftime("%Y-%m-%dT%H:%M:%S")


def run(db_path: Path, status: str = "running", to_status: str = "abandoned",
        older_than_hours: int = 24, apply: bool = False) -> dict:
    """统计并（可选）更新超期任务，返回 {scanned, would_update, updated, to_status}。"""
    _bind_db(db_path)

    cutoff = _local_cutoff(older_than_hours)
    # datetime(timestamp)：tasks.timestamp 是 ISO 文本（形如 2026-01-01T00:00:00），
    # 直接字符串比较会因 'T' 与空格的大小关系在“同一天”上误判，故统一交给 SQLite 解析。
    # 两侧都是本地时间（cutoff 来自 Python），不再使用 datetime('now') 的 UTC 语义。
    where = (
        "status = ? AND timestamp IS NOT NULL "
        "AND datetime(timestamp) < datetime(?)"
    )
    params = (status, cutoff)

    scanned = _count("SELECT COUNT(*) AS c FROM tasks WHERE status = ?", (status,))
    would_update = _count(f"SELECT COUNT(*) AS c FROM tasks WHERE {where}", params)

    updated = 0
    if apply and would_update:
        from database import execute_update

        updated = execute_update(
            f"UPDATE tasks SET status = ? WHERE {where}",
            (to_status,) + params,
        )
        if not isinstance(updated, int):
            updated = 0

    return {
        "scanned": scanned,
        "would_update": would_update,
        "updated": updated,
        "to_status": to_status,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="清理长期滞留的 running 任务（默认 dry-run，不写库）")
    ap.add_argument("--db", default=None,
                    help="SQLite 库路径（默认 src/config.py 的 DB_PATH；不读环境变量）")
    ap.add_argument("--status", default="running", help="源状态（默认 running）")
    ap.add_argument("--to", dest="to_status", default="abandoned",
                    help="目标状态（默认 abandoned）")
    ap.add_argument("--older-than-hours", type=int, default=24,
                    help="仅处理早于 N 小时的行（默认 24）")
    ap.add_argument("--dry-run", action="store_true", help="只统计不写库（默认行为）")
    ap.add_argument("--apply", action="store_true", help="真正执行 UPDATE")
    ap.add_argument("--json", action="store_true", help="输出单行 JSON 结果")
    args = ap.parse_args(argv)

    for label, value in (("--status", args.status), ("--to", args.to_status)):
        if not STATUS_RE.match(value or ""):
            ap.error(f"{label} 必须是合法状态标识符，收到: {value!r}")
    if args.status == args.to_status:
        ap.error("--to 不能与 --status 相同")
    if args.older_than_hours < 0:
        ap.error("--older-than-hours 不能为负")

    if args.db:
        db_path = Path(args.db).expanduser().resolve()
    else:
        import config

        db_path = Path(config.DB_PATH)

    if not db_path.exists():
        ap.error(f"数据库不存在: {db_path}")

    apply = bool(args.apply) and not args.dry_run

    result = run(db_path, status=args.status, to_status=args.to_status,
                 older_than_hours=args.older_than_hours, apply=apply)

    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        mode = "APPLY" if apply else "DRY-RUN"
        print(f"[{mode}] db={db_path}")
        print(f"  status={args.status} -> {args.to_status} "
              f"(older than {args.older_than_hours}h)")
        print(f"  scanned={result['scanned']} "
              f"would_update={result['would_update']} "
              f"updated={result['updated']}")
        if not apply:
            print("  未写库；确认无误后加 --apply 执行。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
