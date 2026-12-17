"""回退链韧性：embedding 后端不可用时 match 降级 generate 而非抛异常。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import matcher as matcher_mod


def _kill_both(*args, **kwargs):
    raise RuntimeError("embedding backend down")


def test_match_returns_generate_when_embedding_backend_down(tmp_db, monkeypatch):
    monkeypatch.setattr(matcher_mod.enhanced_search, "search_comprehensive", _kill_both)
    monkeypatch.setattr(matcher_mod.vector_store, "search_by_description", _kill_both)
    result = matcher_mod.matcher.match("测试任务：验证回退链兜底", [])
    assert result.strategy == "generate"
