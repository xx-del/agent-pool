import json

from database import execute_query
from generator import generator


def test_generate_keeps_raw_task_description(tmp_db):
    """generate() 的 description 保留任务原文（≤4000），画像串改存 preferences。

    旧契约把 description 写成画像串，导致同一工作流步骤下次匹配相似度崩到阈值以下、
    复用率恒为 0（b68ab31 已修正）。这里锁住新契约：description 是任务原文，
    画像串不污染 description，而是落在 preferences['profile_description']。
    """
    task = "读取 urls.txt 中所有 URL 批量判断存活并提取标题"
    aid = generator.generate_and_save(task)
    row = execute_query(
        "SELECT description, keywords, preferences FROM agents WHERE id=?",
        (aid,),
    )[0]

    # description 保留任务原文，并按 4000 字上限截断（防污染上限）
    assert row["description"] == task[:4000]
    assert row["description"].startswith(task[:50])
    assert len(row["description"]) <= 4000

    # 画像串不得混入 description，但必须留在 preferences 里（画像没丢）
    prefs = json.loads(row["preferences"] or "{}")
    profile_description = prefs.get("profile_description")
    assert profile_description  # 画像串仍被保留
    assert profile_description not in row["description"]

    kws = json.loads(row["keywords"] or "[]")
    assert "txt" not in kws  # 扩展名碎片不进关键词


def test_create_specialist_keeps_raw_task_description(tmp_db):
    """create_specialist 链路同样保留任务原文作为 description。

    is_specialist=1 时 name 仍是 Specialist: …，但 description 仍是任务原文
    （≤4000），画像串进 preferences['profile_description']，不得回写 description。
    """
    task = "对目标 URL 运行漏洞扫描检测常见 web 漏洞"
    aid = generator.generate_and_save(
        task,
        is_specialist=1,
        specialization_domain="vulnerability-scan",
    )
    row = execute_query(
        "SELECT name, description, keywords, preferences, is_specialist FROM agents WHERE id=?",
        (aid,),
    )[0]
    assert row["is_specialist"] == 1  # create_specialist 生产链路
    assert row["name"].startswith("Specialist:")  # 专家命名不变

    # description 是任务原文（≤4000），不是画像串
    assert row["description"] == task[:4000]
    assert row["description"].startswith(task[:50])
    assert len(row["description"]) <= 4000

    prefs = json.loads(row["preferences"] or "{}")
    profile_description = prefs.get("profile_description")
    assert profile_description  # 画像串仍被保留
    assert profile_description not in row["description"]

    kws = json.loads(row["keywords"] or "[]")
    assert len(kws) > 0
