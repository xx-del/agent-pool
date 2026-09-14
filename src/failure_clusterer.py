"""失败聚类：把真实完结任务聚合成可行动的弱点报表（规则式统计，可解释）。

只统计 status ∈ {success, failed} 且 task_description 非空的行——
running / 无描述行属脏数据，必须排除（否则统计被扭曲）。
"""
from typing import Dict, List, Any

VALID_STATUS = ("success", "failed")


def _is_counted(row: Dict) -> bool:
    status = str(row.get("status") or "")
    desc = str(row.get("task_description") or "").strip()
    return status in VALID_STATUS and bool(desc)


def cluster_failures(rows: List[Dict], min_samples: int = 3,
                     ratio_threshold: float = 0.4,
                     fail_rate_threshold: float = 0.3) -> Dict[str, Any]:
    """聚合失败样本 → 弱点报表。"""
    counted = [r for r in rows if _is_counted(r)]
    total = len(counted)
    failed = [r for r in counted if r["status"] == "failed"]

    stats = {
        "counted": total,
        "failed": len(failed),
        "fail_rate": (len(failed) / total) if total else 0.0,
    }

    cat_counts: Dict[str, int] = {}
    for r in failed:
        cat = (r.get("error_category") or "unknown").strip() or "unknown"
        cat_counts[cat] = cat_counts.get(cat, 0) + 1
    by_category = sorted(
        ({"error_category": c, "fail_count": n,
          "share": n / len(failed) if failed else 0.0} for c, n in cat_counts.items()),
        key=lambda x: x["fail_count"], reverse=True,
    )

    strat_total: Dict[str, int] = {}
    strat_fail: Dict[str, int] = {}
    strat_cat: Dict[str, Dict[str, int]] = {}
    for r in counted:
        s = r.get("strategy") or "unrouted"
        strat_total[s] = strat_total.get(s, 0) + 1
        if r["status"] == "failed":
            strat_fail[s] = strat_fail.get(s, 0) + 1
            cat = (r.get("error_category") or "unknown").strip() or "unknown"
            bucket = strat_cat.setdefault(s, {})
            bucket[cat] = bucket.get(cat, 0) + 1
    by_strategy = sorted(
        ({"strategy": s, "total": strat_total[s], "fail_count": strat_fail.get(s, 0),
          "fail_rate": strat_fail.get(s, 0) / strat_total[s] if strat_total[s] else 0.0}
         for s in strat_total),
        key=lambda x: x["fail_rate"], reverse=True,
    )

    weaknesses = []
    for s, cats in strat_cat.items():
        s_fail = strat_fail.get(s, 0)
        s_rate = s_fail / strat_total[s] if strat_total[s] else 0.0
        if s_fail < min_samples or s_rate < fail_rate_threshold:
            continue
        for cat, n in cats.items():
            ratio = n / s_fail
            if ratio >= ratio_threshold:
                weaknesses.append({
                    "strategy": s,
                    "error_category": cat,
                    "fail_count": n,
                    "fail_rate": round(s_rate, 4),
                    "ratio": round(ratio, 4),
                })
    weaknesses.sort(key=lambda x: (x["fail_count"], x["ratio"]), reverse=True)

    return {"stats": stats, "by_category": by_category,
            "by_strategy": by_strategy, "weaknesses": weaknesses}


def fetch_failure_rows(limit: int = 5000) -> List[Dict]:
    """从 tasks 表取真实完结样本（只取有描述的，防脏数据）。"""
    from database import execute_query
    return execute_query("""
        SELECT strategy, error_category, status, task_description
        FROM tasks
        WHERE status IN ('success','failed')
          AND task_description IS NOT NULL AND task_description != ''
        ORDER BY rowid DESC LIMIT ?
    """, (limit,))