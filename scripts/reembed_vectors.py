#!/usr/bin/env python3
"""存量向量重嵌——agents 与 vectors 不一致时修复 description 向量。
用法: python3 scripts/reembed_vectors.py [--batch 200] [--dry-run]
"""
import sys, argparse, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=200)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    from database import execute_query
    from vector_store import vector_store

    rows = execute_query("""
        SELECT a.id, a.description,
               (SELECT v.description FROM vectors v WHERE v.agent_id = a.id) AS v_desc
        FROM agents a
        WHERE (SELECT COUNT(*) FROM vectors v WHERE v.agent_id = a.id) = 0
           OR (SELECT v.description FROM vectors v WHERE v.agent_id = a.id) IS DISTINCT FROM a.description
    """)
    print(f"[reembed] 待修复候选: {len(rows)}")
    if args.dry_run:
        for r in rows[:10]:
            print(f"  {r['id'][:60]}  v_desc={str(r['v_desc'])[:40]!r}")
        return
    fixed = 0
    for r in rows:
        vector_store.sync_agent_vector(r["id"], description=r["description"])
        fixed += 1
        if fixed % args.batch == 0:
            print(f"[reembed] 已处理 {fixed}")
    print(f"[reembed] 完成: {fixed}")

if __name__ == "__main__":
    main()