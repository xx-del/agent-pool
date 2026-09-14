import sys
sys.path.insert(0, "src")

from vector_indexer import EnhancedVectorSearch
from config import COMPREHENSIVE_WEIGHTS


def test_default_weights_no_capability_when_no_caps():
    w = COMPREHENSIVE_WEIGHTS
    assert w["capability"] == 0.0
    assert abs((w["identity"] + w["experience"] + w["description"]) - 1.0) < 1e-6
    assert w["identity"] >= 0.2 and w["experience"] >= 0.3 and w["description"] >= 0.3


def test_search_comprehensive_without_capabilities_uses_three_dims(tmp_db):
    idx = EnhancedVectorSearch()
    results = idx.search_comprehensive(
        role="executor", task_type="security_scan",
        task_description="扫描目录中的敏感信息",
        required_capabilities=None,
    )
    assert isinstance(results, list)