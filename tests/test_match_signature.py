"""任务 6：matcher 阶段 0 —— 任务签名直命中。

同一段步骤描述第二次 match 必须走确定性签名复用（similarity=1.0），
而不是继续落到 embedding 阈值（0.60/0.75）永远达不到的 generate。
"""

import vector_store
from generator import generator
from matcher import matcher


def _disable_vectors(monkeypatch):
    """测试不碰真实向量索引：置空 add_vector。"""
    monkeypatch.setattr(vector_store.vector_store, "add_vector", lambda **kw: None)


def test_second_match_reuses_agent(tmp_db, monkeypatch):
    """同一描述第二次匹配：签名直命中，reuse 1.0。"""
    _disable_vectors(monkeypatch)
    task = "步骤: 解析日期范围 20261202"
    aid = generator.generate_and_save(task, source_workflow="电力数据")

    r = matcher.match(task, workflow_context={"workflow_name": "电力数据"})

    assert r.strategy == "reuse"
    assert r.similarity == 1.0
    assert r.agent_id == aid


def test_match_respects_exclude_ids(tmp_db, monkeypatch):
    """命中但 id 在 exclude_ids 中：跳过直命中，不得复用该 agent。"""
    _disable_vectors(monkeypatch)
    task = "步骤: 解析日期范围"
    aid = generator.generate_and_save(task, source_workflow="电力数据")
    ctx = {"workflow_name": "电力数据"}

    # 前提：不排除时确实直命中（没有这一条，排除断言会空转）
    r_hit = matcher.match(task, workflow_context=ctx)
    assert r_hit.strategy == "reuse" and r_hit.agent_id == aid

    r = matcher.match(task, exclude_ids=[aid], workflow_context=ctx)
    assert not (r.strategy == "reuse" and r.agent_id == aid)


def test_match_without_workflow_still_hits(tmp_db, monkeypatch):
    """无 workflow_context 时按签名仍直命中（source_workflow 不受限）。"""
    _disable_vectors(monkeypatch)
    task = "步骤: 解析日期范围"
    aid = generator.generate_and_save(task, source_workflow=None)

    r = matcher.match(task)

    assert r.strategy == "reuse"
    assert r.agent_id == aid
