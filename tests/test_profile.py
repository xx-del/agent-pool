from matcher import SmartMatcher
from profile import build_agent_profile, clean_keywords


def test_build_agent_profile_is_structured_not_raw():
    task = "读取 /x/data/urls.txt 中所有 URL，批量请求判断存活状态并提取页面标题，输出结果到 urls_info.json"
    profile = build_agent_profile(task)
    assert "url" in profile["description"].lower()
    # 强断言替换弱代理：扩展名 token 不得进入关键词
    assert "txt" not in profile["keywords"]
    assert "json" not in profile["keywords"]
    assert "urls.txt" not in profile["keywords"]
    assert "urls_info.json" not in profile["keywords"]
    # 中文整句不得整体收为关键词
    assert "批量请求判断存活状态并提取页面标题" not in profile["keywords"]
    assert len(profile["description"]) <= 200


def test_build_agent_profile_contains_domain_and_type():
    task = "对目标 URL 列表进行批量信息提取，识别后台登录页"
    profile = build_agent_profile(task)
    assert profile["description"]
    assert "url" in profile["description"].lower()
    # 短中文信号词保留（长句"…进行批量信息提取…">8字按 P2-3 丢弃）
    assert "识别后台登录页" in profile["description"]


def test_clean_keywords_removes_corruption_and_limits():
    raw = ["\\u6587\\u4ef6\\u7684\\u7ed3\\u6784", "web", "web", "search", "browse", "a", "x" * 60]
    kws = clean_keywords(raw)
    assert sorted(kws) == sorted(["web", "search", "browse"])
    assert len(kws) <= 20


def test_clean_keywords_dedup_and_order():
    kws = clean_keywords(["url", "提取", "url", "批量", "解析"])
    assert kws == sorted(["url", "提取", "批量", "解析"])


def test_extract_keeps_underscore_domain_terms():
    """P1-1：含下划线的领域连接词是画像信号词，必须保留而非误杀。"""
    profile = build_agent_profile("执行 tcp_scan 与 port_scan 进行深度的 deep_scan 探测")
    for w in ("tcp_scan", "port_scan", "deep_scan"):
        assert w in profile["keywords"]


def test_extract_limits_chinese_term_length():
    """P2-3：中文整句不得作为关键词收录，>8 字 token 丢弃，短中文词保留。"""
    long_cn = "批量请求判断存活状态并提取页面标题"
    profile = build_agent_profile(f"{long_cn}，端口扫描")
    assert long_cn not in profile["keywords"]
    assert "端口扫描" in profile["keywords"]
    for k in profile["keywords"]:
        if k[0] >= "\u4e00":
            assert len(k) <= 8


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