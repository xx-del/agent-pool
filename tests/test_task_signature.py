"""任务签名 _task_signature 的纯函数测试。"""

from generator import _task_signature, generator


def test_same_step_different_date_same_signature():
    a = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_2)\n把 20261202 的 dianli.txt 备份")
    b = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_2)\n把 20261203 的 dianli.txt 备份")
    assert a == b


def test_different_steps_differ():
    a = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_1)")
    b = _task_signature("## 步骤: 删除旧输出 (ID: root_电力数据_step_2)")
    assert a != b
    # 同一 step ID、不同步骤名也必须区分（身份由步骤名承担，不由 ID 承担）
    c = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_2)")
    d = _task_signature("## 步骤: 删除旧输出 (ID: root_电力数据_step_2)")
    assert c != d


def test_whitespace_is_normalized():
    assert _task_signature("步骤:  备份\n\n旧文件") == _task_signature("步骤: 备份 旧文件")


def test_signature_is_16_hex_chars():
    s = _task_signature("任意任务描述")
    assert len(s) == 16 and all(c in "0123456789abcdef" for c in s)


# --- generate() 契约：description 保留任务原文，签名/来源工作流进 config ---

TASK = ("## 步骤: 解析日期范围 (ID: root_电力数据_step_1)\n"
        "**做什么**: 解析用户输入的日期，确定要处理的日期列表")


def test_description_keeps_task_text():
    cfg = generator.generate(TASK, source_workflow="电力数据")
    assert cfg["description"].startswith("## 步骤: 解析日期范围")
    assert "通用任务" not in cfg["description"]


def test_config_carries_signature_and_workflow():
    cfg = generator.generate(TASK, source_workflow="电力数据")
    assert cfg["task_signature"] and len(cfg["task_signature"]) == 16
    assert cfg["source_workflow"] == "电力数据"


def test_profile_keywords_still_present():
    cfg = generator.generate(TASK, source_workflow="电力数据")
    assert cfg["keywords"]  # 画像关键词仍进 keywords


# --- K1a：两个入口的文本头部不同（hook 带 `## 任务` 标题行，CLI 不带）---

STEP_BODY = ("## 步骤: 备份旧文件 (ID: root_电力数据_step_1)\n"
             "把 20261202 的 dianli.txt 备份到 bak/20261202")


def test_task_heading_prefix_is_stripped():
    assert _task_signature("## 任务\n" + STEP_BODY) == _task_signature(STEP_BODY)
    # 标题行后不跟换行（直接接下一段标题）也必须归一到同一形式
    assert _task_signature("## 任务" + STEP_BODY) == _task_signature(STEP_BODY)


def test_heading_date_and_step_id_differences_all_normalized():
    a = ("## 任务\n## 步骤: 备份旧文件 (ID: root_电力数据_step_1)\n"
         "把 20261202 的 dianli.txt 备份到 bak/20261202")
    b = ("## 步骤: 备份旧文件 (ID: root_电力数据_step_7)\n"
         "把 20261203 的 dianli.txt 备份到 bak/20261203")
    assert _task_signature(a) == _task_signature(b)


# --- K3：复用命中但配置漂移——告警 + 落 preferences['config_drift']，返回值不变 ---

def test_reuse_records_model_drift_and_returns_old_id(tmp_db, monkeypatch, caplog):
    import logging

    import vector_store
    from database import execute_query
    from registry import registry

    monkeypatch.setattr(vector_store.vector_store, "add_vector", lambda **kw: None)

    first = generator.generate_and_save("步骤: 备份旧文件", model="glm-5",
                                        source_workflow="电力数据")
    with caplog.at_level(logging.WARNING, logger="generator"):
        second = generator.generate_and_save("步骤: 备份旧文件", model="deepseek-v4",
                                             source_workflow="电力数据")

    assert second == first  # 复用是已裁定行为：漂移不改返回值、不新建
    assert execute_query("SELECT COUNT(*) AS c FROM agents",
                         fetch="one")["c"] == 1
    prefs = registry.get_agent(first)["preferences"]
    assert prefs["config_drift"]["model"] == ["glm-5", "deepseek-v4"]
    assert any("配置漂移" in r.getMessage() for r in caplog.records)
