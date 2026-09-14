import sys
sys.path.insert(0, "src")

import numpy as np

from vector_indexer import EnhancedVectorSearch, VectorIndexer
from config import COMPREHENSIVE_WEIGHTS
from registry import registry
from database import execute_update


def test_default_weights_no_capability_when_no_caps():
    w = COMPREHENSIVE_WEIGHTS
    assert w["capability"] == 0.0
    assert abs((w["identity"] + w["experience"] + w["description"]) - 1.0) < 1e-6
    assert w["identity"] >= 0.2 and w["experience"] >= 0.3 and w["description"] >= 0.3


def _seed_identity_agent() -> str:
    """预置一条 identity 向量，使综合搜索返回非空结果（否则能力断言对空列表恒真）。"""
    aid = "agent-weight-src-001"
    registry.add_agent({
        "id": aid,
        "name": "权重测试源",
        "description": "测试用源 agent",
        "capabilities": ["web_search"],
        "keywords": ["测试"],
    })
    role, personality = "executor", "balanced"
    identity_emb = VectorIndexer().generate_identity_embedding(role, personality)
    execute_update(
        "UPDATE vectors SET identity_embedding=?, role=?, personality=? WHERE agent_id=?",
        (identity_emb.astype(np.float32).tobytes(), role, personality, aid),
    )
    return aid


def test_search_comprehensive_without_capabilities_skips_vector_capability_search(tmp_db, monkeypatch):
    """P1-1 守卫锁定：未声明 required_capabilities 时不得触发能力向量搜索；capability 维度不参与计分。"""
    _seed_identity_agent()
    idx = EnhancedVectorSearch()
    calls = []
    monkeypatch.setattr(
        idx, "_search_by_capabilities",
        lambda *a, **k: calls.append(("called", a)) or [],
    )
    results = idx.search_comprehensive(
        role="executor", task_type="security_scan",
        task_description="扫描目录中的敏感信息",
        required_capabilities=None,
    )
    # 守卫生效：无 required_capabilities 时 _search_by_capabilities 未被调用
    assert calls == [], "守卫生效：无 required_capabilities 时不得调用 _search_by_capabilities"
    # capability 维度未参与：预置 identity 向量后结果非空，且 capability_similarity 恒 0
    assert results, "预置 identity 向量后应返回非空结果"
    assert all(r["capability_similarity"] == 0.0 for r in results)


def test_search_comprehensive_explicit_caps_zero_weight_skips_vector_search(tmp_db, monkeypatch):
    """P1-1 守卫锁定（强）：显式 required_capabilities 但 capability 权重默认 0 时仍不触发能力向量搜索；
    显式能力过滤统一由 matcher._filter_by_capabilities 承担。"""
    _seed_identity_agent()
    idx = EnhancedVectorSearch()
    calls = []
    monkeypatch.setattr(
        idx, "_search_by_capabilities",
        lambda *a, **k: calls.append(("called", a)) or [],
    )
    results = idx.search_comprehensive(
        role="executor", task_type="security_scan",
        task_description="扫描目录中的敏感信息",
        required_capabilities=["web_search"],  # 显式能力声明，但默认 weights capability=0
    )
    assert calls == [], "capability 权重为 0 时能力向量搜索必须跳过（默认权重下即使显式声明能力也不调用）"
    assert results
    assert all(r["capability_similarity"] == 0.0 for r in results)