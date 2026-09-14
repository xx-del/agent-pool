import sys
from pathlib import Path

sys.path.insert(0, "src")
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import hashlib
import json

import numpy as np
import pytest

from database import execute_query, execute_insert, execute_update
from vector_store import vector_store


@pytest.fixture(autouse=True)
def _mock_embedding(monkeypatch):
    """embedding 依赖 Ollama（慢/外部服务），mock 为依赖输入文本的哈希向量：
    保证 tmp_db 测试快且稳，同时保留"输入变化 → 向量变化"的语义断言。"""
    from config import EMBEDDING_DIM

    def fake_embedding(text: str) -> np.ndarray:
        digest = hashlib.sha256(text.encode()).digest()
        vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
        for i in range(EMBEDDING_DIM):
            vec[i] = (digest[i % len(digest)] / 255.0) - 0.5
        return vec

    monkeypatch.setattr("vector_store.get_embedding", fake_embedding)


def test_sync_agent_vector_updates_description_embedding(tmp_db):
    vector_store.add_vector("a1", "a1", "旧描述 扫描", capabilities=[], keywords=["scan"])
    before = execute_query(
        "SELECT description_embedding FROM vectors WHERE agent_id='a1'"
    )[0]["description_embedding"]
    vector_store.sync_agent_vector("a1", description="新描述 提取 URL", keywords=["url", "parse"])
    after = execute_query(
        "SELECT description_embedding, keywords FROM vectors WHERE agent_id='a1'"
    )[0]
    assert after["keywords"] == '["url", "parse"]'
    assert after["description_embedding"] != before  # 向量已重算


def test_sync_agent_vector_creates_row_if_missing(tmp_db):
    """向量行缺失时 sync 应创建（幂等）。"""
    from database import execute_insert
    execute_insert("INSERT INTO agents (id, name, description) VALUES ('a2','a2','desc')")
    vector_store.sync_agent_vector("a2", description="desc")
    rows = execute_query("SELECT agent_id FROM vectors WHERE agent_id='a2'")
    assert len(rows) == 1


# ============================================================
# T3 质量审查回归：P1 + P2-1..6
# ============================================================

def test_rollback_optimization_preserves_vector_metadata(tmp_db):
    """P1: 回滚走 sync 保留元数据列——add_vector 整行重建会抹掉 role/personality/
    agent_values/stats/history/created_at，且与 apply 的 sync 路径不对称"""
    import json as _json
    from evolver import evolver, Optimization
    from registry import registry

    registry.add_agent({"id": "rb-a", "name": "rb", "role": "assistant",
                        "description": "旧描述", "capabilities": ["base"], "keywords": [],
                        "personality": "p", "style": "s", "values": "v"})
    # 注入向量元数据列哨兵值（add_vector 整行重建时会清空/重置这些列）
    execute_update(
        "UPDATE vectors SET role=?, personality=?, agent_values=?, stats=?, history=?, created_at=? WHERE agent_id=?",
        ("ROLE-SENTINEL", "PERSONALITY-SENTINEL", "VALUES-SENTINEL",
         '{"score": 1}', '["h1"]', "2030-01-01T00:00:00", "rb-a"),
    )

    opt = Optimization("rb-a", "2026-09-13T00:00:00", {"keywords": ["new-kw"]}, "r", "e", 0.9)
    assert evolver.apply_optimization("rb-a", opt) is True
    lineage = evolver._query_lineage("rb-a")[0]
    assert evolver._rollback_optimization("rb-a", lineage["optimization_id"]) is True

    row = execute_query("SELECT * FROM vectors WHERE agent_id='rb-a'")[0]
    assert row["role"] == "ROLE-SENTINEL"
    assert row["personality"] == "PERSONALITY-SENTINEL"
    assert row["agent_values"] == "VALUES-SENTINEL"
    assert row["stats"] == '{"score": 1}'
    assert row["history"] == '["h1"]'
    assert row["created_at"] == "2030-01-01T00:00:00"
    # 向量内容确已还原为变更前关键词
    assert _json.loads(row["keywords"]) == []


def test_sync_empty_description_uses_zero_vector(tmp_db):
    """P2-1/P2-5: 空描述兜底一致——行缺失分支不触发真实 get_embedding('')，向量为全零"""
    execute_insert("INSERT INTO agents (id, name, description) VALUES ('a3','a3','')")
    assert vector_store.sync_agent_vector("a3", description="") is True
    row = execute_query("SELECT description_embedding FROM vectors WHERE agent_id='a3'")[0]
    vec = np.frombuffer(row["description_embedding"], dtype=np.float32)
    assert not np.any(vec)


def test_evolver_vector_sync_fail_open_logs_searchable_marker(tmp_db, monkeypatch, capsys):
    """P2-2/P2-5: get_embedding 抛异常时 apply 不阻断（fail-open），且失败日志带可检索标识"""
    from evolver import evolver, Optimization
    from registry import registry

    registry.add_agent({"id": "fo-a", "name": "fo", "role": "assistant",
                        "description": "d", "capabilities": [], "keywords": [],
                        "personality": "p", "style": "s", "values": "v"})

    def boom(text):
        raise RuntimeError("embedding down")

    monkeypatch.setattr("vector_store.get_embedding", boom)
    opt = Optimization("fo-a", "2026-09-13T00:00:00", {"keywords": ["x"]}, "r", "e", 0.9)
    assert evolver.apply_optimization("fo-a", opt) is True
    out = capsys.readouterr().out
    assert "[Evolver] vector-sync failed" in out


def test_reembed_rebuild_rows_carries_name_caps_keywords(tmp_db):
    """P2-3: 向量行缺失重建时携带 agents 表真值 name/capabilities/keywords（非默认空值）"""
    import reembed_vectors as rv

    execute_insert(
        "INSERT INTO agents (id, name, description, capabilities, keywords) "
        "VALUES ('rb1','真名','描述1','[\"parse\",\"scan\"]','[\"kw1\",\"kw2\"]')"
    )
    rows = rv.build_candidates()
    assert {r["id"] for r in rows} == {"rb1"}
    fixed, failed = rv.rebuild_rows(rows, vector_store)
    assert (fixed, failed) == (1, 0)
    row = execute_query("SELECT name, capabilities, keywords FROM vectors WHERE agent_id='rb1'")[0]
    assert row["name"] == "真名"
    assert json.loads(row["capabilities"]) == ["parse", "scan"]
    assert json.loads(row["keywords"]) == ["kw1", "kw2"]


def test_reembed_row_failure_isolated_and_counted(tmp_db):
    """P2-4: 单行重建失败不中断后续行，结束时统计 failed 数"""
    import reembed_vectors as rv

    class FlakyStore:
        def sync_agent_vector(self, agent_id, **kwargs):
            if agent_id == "bad":
                raise RuntimeError("boom")
            return True

    rows = [
        {"id": "bad", "name": "n", "description": "d", "capabilities": "[]", "keywords": "[]"},
        {"id": "good", "name": "n2", "description": "d2", "capabilities": None, "keywords": None},
    ]
    fixed, failed = rv.rebuild_rows(rows, FlakyStore())
    assert (fixed, failed) == (1, 1)


def test_vector_health_coverage_counts_agents_with_orphan(tmp_db):
    """P2-6: coverage 基于 agents JOIN 统计有向量行的 agent 数（孤儿向量不虚增），并输出孤儿行数"""
    import sqlite3
    import db_health

    execute_insert("INSERT INTO agents (id, name, description) VALUES ('h1','h1','desc')")
    vector_store.sync_agent_vector("h1", description="desc")
    # 孤儿向量：agents 表无对应行
    execute_insert("INSERT INTO vectors (agent_id, name, description) VALUES ('orphan','o','d')")
    con = sqlite3.connect(tmp_db)
    vh = db_health.vector_health(con)
    con.close()
    assert vh["total_agents"] == 1
    assert vh["with_vector"] == 1
    assert vh["coverage_pct"] == 100.0
    assert vh["orphan_vectors"] == 1