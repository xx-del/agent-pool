"""回退链韧性：embedding 后端不可用时 match 降级 generate 而非抛异常。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import matcher as matcher_mod


def _kill_ollama_backend(*args, **kwargs):
    raise RuntimeError("embedding backend down (ollama source killed)")


def test_match_returns_generate_when_embedding_backend_down(tmp_db, monkeypatch):
    # 杀点下沉到 embedding 源头：get_ollama_client 是所有模块 get_embedding 的唯一出口，
    # 一个杀点覆盖 增强搜索→捕获→回退→捕获→generate 全链（含专家借用等旁路）
    monkeypatch.setattr("embedding.get_ollama_client", _kill_ollama_backend)
    result = matcher_mod.matcher.match("测试任务：验证回退链兜底", [])
    assert result.strategy == "generate"


def test_specialist_borrow_degrades_to_base_config_when_embedding_down(tmp_db, monkeypatch):
    """专家借用分支：embedding 源头挂时 match 降级 create_specialist 基础模板，而非抛异常。"""
    # 阶段3 强制满足专业化条件，确保进入 _try_borrow_for_specialist 借用分支
    monkeypatch.setattr(
        matcher_mod.specialization_trigger,
        "should_create_specialist",
        lambda *args, **kwargs: matcher_mod.SpecializationDecision(
            should_create=True,
            reason="测试：满足专业化条件",
            source_agent_id=None,
            domain=None,
            confidence=1.0,
        ),
    )
    # 杀点下沉到 embedding 源头：get_ollama_client 是所有模块 get_embedding 调用的唯一出口
    monkeypatch.setattr("embedding.get_ollama_client", _kill_ollama_backend)
    result = matcher_mod.matcher.match("测试任务：专家借用路径 embedding 兜底", [])
    assert result.strategy == "create_specialist"
    assert result.config, "降级后应有基础模板配置"
