from failure_clusterer import cluster_failures


def _row(strategy, cat, status, desc):
    return {"strategy": strategy, "error_category": cat, "status": status, "task_description": desc}


def test_cluster_requires_min_samples():
    rows = [_row("borrow", "timeout", "failed", "端口扫描任务")]
    out = cluster_failures(rows, min_samples=3)
    assert out["weaknesses"] == []


def test_cluster_flags_high_ratio_category():
    rows = ([_row("borrow", "timeout", "failed", "端口扫描任务")] * 4
            + [_row("borrow", "network", "failed", "端口扫描任务")] * 1
            + [_row("borrow", "", "success", "端口扫描任务")] * 5)
    out = cluster_failures(rows, min_samples=3, ratio_threshold=0.5)
    ws = out["weaknesses"]
    assert ws and ws[0]["strategy"] == "borrow" and ws[0]["error_category"] == "timeout"
    assert ws[0]["fail_count"] == 4
    assert 0.0 < ws[0]["ratio"] <= 1.0


def test_cluster_ignores_running_and_empty_desc():
    rows = [_row("borrow", "timeout", "running", "端口扫描任务"),
            _row("borrow", "timeout", "failed", "")]
    out = cluster_failures(rows, min_samples=1)
    assert out["weaknesses"] == []
    assert out["stats"]["counted"] == 0


def test_cluster_by_category_totals():
    rows = ([_row("borrow", "timeout", "failed", "扫描任务")] * 3
            + [_row("borrow", "", "success", "扫描任务")] * 7)
    out = cluster_failures(rows, min_samples=1)
    by_cat = {c["error_category"]: c for c in out["by_category"]}
    assert by_cat["timeout"]["fail_count"] == 3
    assert abs(out["stats"]["fail_rate"] - 0.3) < 1e-6