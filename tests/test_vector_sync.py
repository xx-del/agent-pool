import sys
sys.path.insert(0, "src")

import hashlib

import numpy as np
import pytest

from database import execute_query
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