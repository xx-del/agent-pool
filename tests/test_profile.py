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