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


# ============================================================
# 任务 5：generate_and_save 按签名幂等（同签名同工作流不新建）
# ============================================================

from generator import generator  # noqa: E402


def _count_vector_writes(monkeypatch):
    """替身向量写入的真实调用点（实例方法），返回写入记录列表。

    registry._sync_to_vector_store 与 generator.generate_and_save 都会调用
    vector_store.vector_store.add_vector，故只统计「新增写入次数」而不假设 1 次。
    """
    import vector_store
    calls = []
    monkeypatch.setattr(
        vector_store.vector_store, "add_vector",
        lambda **kw: calls.append(kw) or True,
    )
    return calls


def test_second_generate_returns_existing_agent(tmp_db, monkeypatch):
    """同签名（仅日期不同）+ 同工作流：返回同一 id，且第二次不写向量。"""
    calls = _count_vector_writes(monkeypatch)

    a = generator.generate_and_save("步骤: 备份旧文件 20261202", source_workflow="电力数据")
    writes_after_first = len(calls)
    b = generator.generate_and_save("步骤: 备份旧文件 20261203", source_workflow="电力数据")

    assert writes_after_first > 0
    assert a == b
    assert len(calls) == writes_after_first      # 第二次不重复写向量


def test_different_workflow_creates_separate_agent(tmp_db, monkeypatch):
    """同签名不同工作流：互不复用，各自新建。"""
    _count_vector_writes(monkeypatch)

    a = generator.generate_and_save("步骤: 备份旧文件", source_workflow="电力数据")
    b = generator.generate_and_save("步骤: 备份旧文件", source_workflow="凭证检测")

    assert a != b


def test_reuse_refreshes_updated_at(tmp_db, monkeypatch):
    """复用路径必须 touch 旧 agent 的 updated_at，而不是留下陈旧时间。"""
    from database import execute_update

    _count_vector_writes(monkeypatch)

    a = generator.generate_and_save("步骤: 备份旧文件", source_workflow="电力数据")
    execute_update("UPDATE agents SET updated_at='2000-01-01T00:00:00' WHERE id=?", (a,))
    b = generator.generate_and_save("步骤: 备份旧文件", source_workflow="电力数据")

    assert a == b
    assert registry.get_agent(a)["updated_at"] > "2000-01-01T00:00:00"


# ============================================================
# 任务 10：execute() 的 task_id 必须秒内唯一（时间戳碰撞修复）
# ============================================================

def _same_second_orch(monkeypatch, fixed_ts=1796193598.0):
    """构造 plan 模式编排器：时间冻结在同一秒，且不触网、不写向量。

    冻结 time.time 是为了让「同一秒内连续两次 execute」可确定复现，
    而不是靠运气等到两次调用落在同一秒。
    """
    import orchestrator as orch_mod
    import vector_store

    monkeypatch.setattr(vector_store.vector_store, "add_vector", lambda **kw: None)
    monkeypatch.setattr(orch_mod.time, "time", lambda: fixed_ts)

    fake_agent = {
        "id": "a-fixed", "name": "fixed", "description": "固定测试 Agent",
        "capabilities": [], "keywords": [], "role": "assistant",
        "personality": "严谨", "style": "简洁", "values": ["准确"],
        "total_tasks": 0, "success_rate": 0.0, "avg_duration": 0.0,
    }
    monkeypatch.setattr(orch_mod.registry, "get_agent", lambda agent_id: dict(fake_agent))
    return Orchestrator(mode="plan")


def _execute_twice_same_second(orch):
    kwargs = dict(agent_id="a-fixed", source_workflow="电力调度系统识别")
    first = orch.execute("步骤: 备份旧文件", **kwargs)
    second = orch.execute("步骤: 备份旧文件", **kwargs)
    return first, second


def test_execute_twice_in_same_second_gets_distinct_task_ids(tmp_db, monkeypatch):
    """同一秒内连续两次 execute 都不得抛异常，且 task_id 必须不同。"""
    orch = _same_second_orch(monkeypatch)
    first, second = _execute_twice_same_second(orch)

    assert first["success"] is True
    assert second["success"] is True
    assert first["task_id"] != second["task_id"]


def test_execute_task_ids_keep_prefix_and_are_unique_in_db(tmp_db, monkeypatch):
    """两次 execute 落库的 task_id 均保留 task- 前缀、长度合理且互不相同。"""
    orch = _same_second_orch(monkeypatch)
    first, second = _execute_twice_same_second(orch)

    rows = execute_query(
        "SELECT task_id FROM tasks WHERE task_id IN (?, ?)",
        (first["task_id"], second["task_id"]),
        fetch="all",
    )
    ids = [r["task_id"] for r in rows]
    assert len(ids) == 2
    assert len(set(ids)) == 2
    assert all(tid.startswith("task-") and len(tid) > 6 for tid in ids)


# ============================================================
# 任务 11：execute() 与 batch 一致按模式记账（plan→planned，execute→running）
# ============================================================

def _mode_orch(monkeypatch, mode, fixed_ts=1796193600.0):
    """按指定 mode 构造编排器：时间冻结、不写向量、不让 registry 触网。"""
    import orchestrator as orch_mod
    import vector_store

    monkeypatch.setattr(vector_store.vector_store, "add_vector", lambda **kw: None)
    monkeypatch.setattr(orch_mod.time, "time", lambda: fixed_ts)

    fake_agent = {
        "id": "a-fixed", "name": "fixed", "description": "固定测试 Agent",
        "capabilities": [], "keywords": [], "role": "assistant",
        "personality": "严谨", "style": "简洁", "values": ["准确"],
        "total_tasks": 0, "success_rate": 0.0, "avg_duration": 0.0,
    }
    monkeypatch.setattr(orch_mod.registry, "get_agent", lambda agent_id: dict(fake_agent))
    return Orchestrator(mode=mode)


def test_execute_in_plan_mode_records_planned(tmp_db, monkeypatch):
    """plan 模式的 execute() 只产出计划、不真正执行，记账状态必须是 planned。"""
    orch = _mode_orch(monkeypatch, mode="plan")
    result = orch.execute(
        "步骤: 备份旧文件",
        agent_id="a-fixed",
        source_workflow="电力调度系统识别",
    )

    row = execute_query(
        "SELECT status FROM tasks WHERE task_id=?", (result["task_id"],), fetch="one")
    assert row["status"] == "planned"


def test_execute_in_execute_mode_keeps_running(tmp_db, monkeypatch):
    """execute 模式是真实执行路径，初始记账仍必须是 running（不能变成 planned）。"""
    orch = _mode_orch(monkeypatch, mode="execute")
    result = orch.execute(
        "步骤: 备份旧文件",
        agent_id="a-fixed",
        source_workflow="电力调度系统识别",
    )

    row = execute_query(
        "SELECT status FROM tasks WHERE task_id=?", (result["task_id"],), fetch="one")
    assert row["status"] == "running"
