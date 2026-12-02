import json

from orchestrator import Orchestrator
from database import execute_query


def test_batch_execute_returns_plans_and_records_tasks(tmp_db):
    orch = Orchestrator(mode="plan")
    tasks = [{"description": "列出当前目录文件"}, {"description": "获取系统当前时间"}]
    result = orch.batch_execute(tasks, parallel=True)

    assert result.get("type") == "tool_call_request"
    plans = result.get("plans")
    assert plans is not None and len(plans) == 2

    for i, plan in enumerate(plans):
        assert plan["task_id"].startswith("task-")
        assert plan["agent_id"]
        assert plan["strategy"] in ("reuse", "borrow", "generate", "reuse_specialist", "create_specialist")
        assert plan["description"] == tasks[i]["description"]
        rows = execute_query("SELECT * FROM tasks WHERE task_id = ?", (plan["task_id"],))
        # plan 模式只产出计划、不执行任务，记账行状态为 planned（R8）
        assert rows and rows[0]["status"] == "planned"
        assert rows[0]["agent_id"] == plan["agent_id"]
        # —— 新增：ledger 字段 ——
        assert rows[0]["task_description"] == tasks[i]["description"]
        cands = json.loads(rows[0]["candidates"])
        assert isinstance(cands, list) and len(cands) >= 1
        selected = [c for c in cands if c.get("selected")]
        assert selected and selected[0]["agent_id"] == plan["agent_id"]
        assert selected[0]["strategy"] == plan["strategy"]
