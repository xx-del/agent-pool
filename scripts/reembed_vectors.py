#!/usr/bin/env python3
"""存量向量重嵌——agents 与 vectors 不一致时修复 description 向量。
用法: python3 scripts/reembed_vectors.py [--batch 200] [--dry-run]

P2-3：候选行同时携带 agents 表的 name/capabilities/keywords，向量行缺失重建时
      不再用默认空值（name=agent_id / caps=[] / kws=[]），保留画像真值。
P2-4：逐行 try/except 隔离失败，结束时输出 failed 计数，单行失败不中断后续。
"""
import sys, argparse, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


def parse_list(value):
    """解析 agents 表 capabilities/keywords 列（JSON 文本或已解析列表）。"""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    try:
        parsed = json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return []
    return parsed if isinstance(parsed, list) else []


def build_candidates():
    from database import execute_query
    return execute_query("""
        SELECT a.id, a.name, a.description, a.capabilities, a.keywords,
               (SELECT v.description FROM vectors v WHERE v.agent_id = a.id) AS v_desc
        FROM agents a
        WHERE (SELECT COUNT(*) FROM vectors v WHERE v.agent_id = a.id) = 0
           OR (SELECT v.description FROM vectors v WHERE v.agent_id = a.id) IS DISTINCT FROM a.description
    """)


def rebuild_rows(rows, store, batch=200, progress=True):
    """逐行重建向量行：单行失败不中断，返回 (fixed, failed)。"""
    fixed = 0
    failed = 0
    for r in rows:
        try:
            store.sync_agent_vector(
                r["id"],
                description=r.get("description"),
                name=r.get("name"),
                capabilities=parse_list(r.get("capabilities")),
                keywords=parse_list(r.get("keywords")),
            )
            fixed += 1
            if progress and fixed % batch == 0:
                print(f"[reembed] 已处理 {fixed}")
        except Exception as e:
            failed += 1
            print(f"  [!] [reembed] row {str(r.get('id'))[:60]} failed: {e}")
    return fixed, failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=200)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    from vector_store import vector_store

    rows = build_candidates()
    print(f"[reembed] 待修复候选: {len(rows)}")
    if args.dry_run:
        for r in rows[:10]:
            print(f"  {r['id'][:60]}  v_desc={str(r['v_desc'])[:40]!r}")
        return
    fixed, failed = rebuild_rows(rows, vector_store, batch=args.batch)
    print(f"[reembed] 完成: 修复 {fixed}, 失败 {failed}")


if __name__ == "__main__":
    main()