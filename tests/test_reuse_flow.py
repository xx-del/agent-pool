"""任务 7：plan 模式任务状态记为 planned，batch generate 分支传递 source_workflow。"""

from database import execute_query
from orchestrator import Orchestrator


def test_match_only_records_planned_not_running(tmp_db, monkeypatch):
    """match_only=True 的记账行状态必须是 planned，而不是永远停住的 running。"""
    import vector_store

    monkeypatch.setattr(vector_store.vector_store, "add_vector", lambda **kw: None)
    orch = Orchestrator(mode="plan")
    orch.batch_execute([{"description": "步骤: 备份旧文件 20261202"}], match_only=True)

    rows = execute_query("SELECT status FROM tasks", fetch="all")
    assert rows and all(r["status"] == "planned" for r in rows)


def test_batch_generate_passes_source_workflow(tmp_db, monkeypatch):
    """batch 的 generate 分支必须把 task.source_workflow 传给 generator；
    同时 _record_task_start 的默认状态保持 running（真实执行路径行为不变）。"""
    import orchestrator as orch_mod
    import vector_store

    monkeypatch.setattr(vector_store.vector_store, "add_vector", lambda **kw: None)

    captured = {}

    def fake_generate(description, capabilities=None, model=None, **kwargs):
        captured["description"] = description
        captured.update(kwargs)
        return "agent-generated"

    monkeypatch.setattr(orch_mod.generator, "generate_and_save", fake_generate)
    monkeypatch.setattr(orch_mod.registry, "get_agent", lambda agent_id: {})

    orch = Orchestrator(mode="plan")
    orch.batch_execute(
        [{"description": "步骤: 备份旧文件", "source_workflow": "电力调度系统识别"}],
        match_only=False,
    )

    assert captured.get("source_workflow") == "电力调度系统识别"

    # plan 模式不落带签名的 agent（此处 generator 已替身，仅作守卫）
    signed = execute_query(
        "SELECT source_workflow FROM agents WHERE task_signature IS NOT NULL",
        fetch="all",
    )
    assert signed == []

    # 默认参数不得改变真实执行路径：不传 status 时仍是 running
    orch._record_task_start("task-default", "a-default", "描述", "reuse")
    row = execute_query(
        "SELECT status FROM tasks WHERE task_id='task-default'", fetch="one")
    assert row["status"] == "running"


# ============================================================
# 任务 4：registry 落 source_workflow / task_signature + 按签名查找
# ============================================================

from registry import registry  # noqa: E402


def _cfg(name="A", sig="0123456789abcdef", wf="电力数据"):
    return {"id": f"a-{name}", "name": name, "description": "d", "capabilities": [],
            "keywords": [], "source_workflow": wf, "task_signature": sig}


def _mute_vector(monkeypatch):
    """切断向量同步，测试不依赖 ollama。

    registry._sync_to_vector_store 内部 `from vector_store import vector_store`
    后调用实例方法，故必须替身实例方法才能真实生效。
    """
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None, raising=False)
    monkeypatch.setattr(vector_store.vector_store, "add_vector", lambda **kw: None)


def test_add_agent_persists_workflow_and_signature(tmp_db, monkeypatch):
    _mute_vector(monkeypatch)
    agent_id = registry.add_agent(_cfg())
    got = registry.get_agent(agent_id)
    assert got["source_workflow"] == "电力数据"
    assert got["task_signature"] == "0123456789abcdef"


def test_find_by_signature_scoped_to_workflow(tmp_db, monkeypatch):
    _mute_vector(monkeypatch)
    registry.add_agent(_cfg())
    assert registry.find_by_signature("0123456789abcdef", "电力数据")["id"] == "a-A"
    assert registry.find_by_signature("0123456789abcdef", "别的流程") is None


def test_find_by_signature_trims_workflow(tmp_db, monkeypatch):
    _mute_vector(monkeypatch)
    registry.add_agent(_cfg(wf="电力数据"))
    assert registry.find_by_signature("0123456789abcdef", " 电力数据 ")["id"] == "a-A"


def test_find_by_signature_ignores_inactive(tmp_db, monkeypatch):
    from database import execute_update
    _mute_vector(monkeypatch)
    registry.add_agent(_cfg())
    execute_update("UPDATE agents SET status='disabled' WHERE id='a-A'")
    assert registry.find_by_signature("0123456789abcdef", "电力数据") is None
