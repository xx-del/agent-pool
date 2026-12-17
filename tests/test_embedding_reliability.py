"""get_embedding 可靠性：keep_alive 常驻 + 超长截断（2026-12-16 计划任务 1/2）。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import embedding as embedding_mod


class FakeOllama:
    def __init__(self):
        self.calls = []

    def embeddings(self, **kwargs):
        self.calls.append(kwargs)
        return {"embedding": [0.1] * 768}


@pytest.fixture()
def fake_ollama(monkeypatch):
    fake = FakeOllama()
    monkeypatch.setattr(embedding_mod, "get_ollama_client", lambda: fake)
    return fake


def test_embedding_call_passes_keep_alive_negative_one(fake_ollama):
    embedding_mod.get_embedding("检测弱口令", use_cache=False)
    assert len(fake_ollama.calls) == 1
    assert fake_ollama.calls[0]["keep_alive"] == -1


def test_cache_hit_skips_api_call(tmp_db, fake_ollama):
    embedding_mod.get_embedding("缓存命中测试文本", use_cache=True)
    calls_after_first = len(fake_ollama.calls)
    embedding_mod.get_embedding("缓存命中测试文本", use_cache=True)
    assert len(fake_ollama.calls) == calls_after_first


def test_long_prompt_truncated_before_send(fake_ollama):
    embedding_mod.get_embedding("分析以下资产并分类。" * 1000, use_cache=False)
    assert len(fake_ollama.calls[0]["prompt"]) == 1000


def test_cache_key_derived_from_full_text(tmp_db, fake_ollama):
    text = "长任务描述" * 800
    embedding_mod.get_embedding(text, use_cache=True)
    assert len(fake_ollama.calls[0]["prompt"]) == 1000
    cached = embedding_mod.get_embedding_from_cache(embedding_mod.generate_cache_key(text))
    assert cached is not None
