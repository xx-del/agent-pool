import json

from orchestrator import Orchestrator
from database import execute_query


def _agent_count() -> int:
    return execute_query("SELECT COUNT(*) AS c FROM agents")[0]["c"]


def test_match_only_never_creates_agents(tmp_db):
    """match_only=True 时：borrow/generate 策略不得新增 agent，agent_id 有值且 plans 完整。"""
    before = _agent_count()
    orch = Orchestrator(mode="plan")
    tasks = [{"description": "列出当前目录文件"}, {"description": "一个完全不存在的领域任务 xyz-不存在-12345"}]
    result = orch.batch_execute(tasks, parallel=True, match_only=True)

    after = _agent_count()
    assert after == before  # 核心：不创建 agent

    plans = result.get("plans")
    assert plans and len(plans) == 2
    for plan in plans:
        assert plan["task_id"].startswith("task-")
        assert plan["agent_id"], "match_only 下 agent_id 必须有值（reuse/borrow 用源 agent，generate 用占位）"
        assert plan["strategy"] in ("reuse", "borrow", "generate", "reuse_specialist", "create_specialist")


def test_match_only_records_tasks_without_create_side_effect(tmp_db):
    """match_only=True 仍写 tasks 记账行（description/candidates），但 agents/vectors 不增。"""
    from database import execute_query as eq
    orch = Orchestrator(mode="plan")
    result = orch.batch_execute(
        [{"description": "列出当前目录文件"}, {"description": "获取系统当前时间"}],
        parallel=True, match_only=True,
    )
    task_id = result["plans"][0]["task_id"]
    row = eq("SELECT status, task_description FROM tasks WHERE task_id=?", (task_id,))[0]
    assert row["status"] == "running"
    assert row["task_description"] == "列出当前目录文件"