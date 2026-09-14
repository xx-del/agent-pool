import json

from database import execute_query
from generator import generator


def test_generate_uses_profile_description_not_raw_task(tmp_db):
    aid = generator.generate_and_save("读取 urls.txt 中所有 URL 批量判断存活并提取标题")
    row = execute_query("SELECT description, keywords FROM agents WHERE id=?", (aid,))[0]
    assert "urls.txt" not in row["description"]
    assert len(row["description"]) <= 200
    kws = json.loads(row["keywords"] or "[]")
    assert "txt" not in kws  # 扩展名碎片不进关键词


def test_create_specialist_uses_profile_description_not_raw_task(tmp_db):
    task = "对目标 URL 运行漏洞扫描检测常见 web 漏洞"
    aid = generator.generate_and_save(
        task,
        is_specialist=1,
        specialization_domain="vulnerability-scan",
    )
    row = execute_query(
        "SELECT description, keywords, is_specialist FROM agents WHERE id=?",
        (aid,),
    )[0]
    assert row["is_specialist"] == 1  # create_specialist 生产链路
    assert row["description"] != task  # description 必须是画像，不是任务原文
    assert len(row["description"]) <= 200
    kws = json.loads(row["keywords"] or "[]")
    assert len(kws) > 0