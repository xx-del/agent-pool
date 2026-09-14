import json

from profile import build_agent_profile, clean_keywords


def test_build_agent_profile_is_structured_not_raw():
    task = "读取 /x/data/urls.txt 中所有 URL，批量请求判断存活状态并提取页面标题，输出结果到 urls_info.json"
    profile = build_agent_profile(task)
    assert "url" in profile["description"].lower() or "URL" in profile["description"]
    assert "urls.txt" not in profile["description"]
    assert "urls_info.json" not in profile["description"]
    assert len(profile["description"]) <= 200


def test_build_agent_profile_contains_domain_and_type():
    task = "对目标 URL 列表进行批量信息提取，识别后台登录页"
    profile = build_agent_profile(task)
    assert profile["description"]
    for w in ("url", "提取"):
        assert w in profile["description"].lower()


def test_clean_keywords_removes_corruption_and_limits():
    raw = ["\\u6587\\u4ef6\\u7684\\u7ed3\\u6784", "web", "web", "search", "browse", "a", "x" * 60]
    kws = clean_keywords(raw)
    assert sorted(kws) == sorted(["web", "search", "browse"])
    assert len(kws) <= 20


def test_clean_keywords_dedup_and_order():
    kws = clean_keywords(["url", "提取", "url", "批量", "解析"])
    assert kws == sorted(["url", "提取", "批量", "解析"])


from matcher import SmartMatcher


def test_borrowed_description_is_profile_not_raw_task(tmp_db):
    """borrow 创建 agent 的 description 必须是画像，不是任务原文。"""
    source = {
        "id": "src-agent", "name": "源agent", "role": "executor",
        "personality": "balanced", "style": "concise", "values": [],
        "description": "擅长 URL 解析", "model": "default", "skills": [],
        "capabilities": ["url_analysis"], "preferences": {}, "evolvable": True,
        "is_specialist": 0,
    }
    m = SmartMatcher()
    task = "读取 urls.txt 中所有 URL 批量判断存活并提取标题输出到 urls_info.json"
    cfg = m._create_borrowed_config(source, task, None, None)
    assert cfg["description"] != task
    assert "urls.txt" not in cfg["description"]
    assert "urls_info.json" not in cfg["description"]
    assert len(cfg["description"]) <= 200
    assert isinstance(cfg["keywords"], list) and len(cfg["keywords"]) > 0