import json

import numpy as np

from orchestrator import Orchestrator
from database import execute_query, execute_update
from registry import registry
from embedding import get_embedding
from vector_indexer import VectorIndexer


def _agent_count() -> int:
    return execute_query("SELECT COUNT(*) AS c FROM agents")[0]["c"]


def _vector_at_cosine(query: np.ndarray, c: float) -> np.ndarray:
    """构造与 query 余弦相似度为 c 的单位向量（Gram-Schmidt，确定性，不依赖 embedding 模型刻度）。"""
    q = query.astype(np.float32)
    q = q / np.linalg.norm(q)
    rng = np.random.default_rng(42)
    u = rng.standard_normal(q.shape).astype(np.float32)
    u = u - q * float(u @ q)
    u_norm = np.linalg.norm(u)
    if u_norm < 1e-6:
        raise RuntimeError("Gram-Schmidt 构造失败：随机向量与 query 几乎平行")
    u = u / u_norm
    alpha = c / np.sqrt(1 - c * c)
    v = alpha * q + u
    return (v / np.linalg.norm(v)).astype(np.float32)


def _seed_borrowable_agent() -> str:
    """预置一个能命中 borrow 的源 agent（补 identity/experience 向量，模拟生产库已建索引）。

    任务「列出当前目录文件」的特征推断固定为 role=executor / personality=concise / task_type=general，
    结合 COMPREHENSIVE_WEIGHTS(identity 0.30, experience 0.35, description 0.35) 与
    identity sim=1.0 / experience sim=0.25 / description sim≈0.99，
    综合相似度 ≈ 0.30 + 0.088 + 0.347 ≈ 0.734，落入 borrow 区间 [0.65, 0.80)。
    """
    source_id = "agent-file-list-001"
    registry.add_agent({
        "id": source_id,
        "name": "文件列表工具1",
        "description": "列出当前目录文件 目录操作",
        "capabilities": ["文件操作", "ls"],
        "keywords": ["目录", "文件"],
    })
    role, personality, task_type = "executor", "concise", "general"
    identity_emb = VectorIndexer().generate_identity_embedding(role, personality)  # sim=1.0
    experience_emb = _vector_at_cosine(get_embedding(task_type), 0.25)  # sim=0.25
    execute_update(
        "UPDATE vectors SET identity_embedding=?, experience_embedding=?, role=?, personality=?, task_types=? WHERE agent_id=?",
        (identity_emb.astype(np.float32).tobytes(),
         experience_emb.astype(np.float32).tobytes(),
         role, personality, json.dumps([task_type]), source_id),
    )
    return source_id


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


def test_match_only_borrow_reuses_source_agent(tmp_db):
    """P2-1：预置源 agent 使任务命中 borrow——match_only 不 add_agent，且 plan agent_id 复用源 agent id。"""
    source_id = _seed_borrowable_agent()
    before = _agent_count()
    orch = Orchestrator(mode="plan")
    result = orch.batch_execute(
        [{"description": "列出当前目录文件"}, {"description": "获取当前目录文件清单"}],
        parallel=True, match_only=True,
    )

    after = _agent_count()
    assert after == before  # borrow 分支 match_only 不 add_agent（非 match_only 会新建 borrowed agent）

    plans = result.get("plans")
    assert plans and len(plans) == 2
    for plan in plans:
        # match_only 下 borrow 直接复用来源 agent id，而非新建 borrowed id
        assert plan["strategy"] == "borrow", f"预置 agent 后应命中 borrow，实际策略 {plan['strategy']}"
        assert plan["agent_id"] == source_id


def test_match_only_serial_returns_task_plans(tmp_db):
    """P2-3：hook 单 delegate 走 serial 分支——返回 plans + task_plans，映射在 task_plans。"""
    orch = Orchestrator(mode="plan")
    result = orch.batch_execute([{"description": "列出当前目录文件"}], parallel=True, match_only=True)
    # 单任务走 serial：返回 {"plans": [...], "task_plans": [...]}，映射在 task_plans
    tp = result["task_plans"]
    assert isinstance(tp, list) and len(tp) == 1
    assert tp[0]["task_id"].startswith("task-")
    assert tp[0]["agent_id"]
    assert tp[0]["strategy"] in ("reuse", "borrow", "generate", "reuse_specialist", "create_specialist")


def test_match_only_records_tasks_without_create_side_effect(tmp_db):
    """match_only=True 仍写 tasks 记账行（status=planned、description/candidates），但 agents/vectors 不增。

    plan/match_only 从未真正执行任务，记账行状态必须收口为 planned，不得写 running（R8）。
    """
    from database import execute_query as eq
    orch = Orchestrator(mode="plan")
    result = orch.batch_execute(
        [{"description": "列出当前目录文件"}, {"description": "获取系统当前时间"}],
        parallel=True, match_only=True,
    )
    task_id = result["plans"][0]["task_id"]
    row = eq("SELECT status, task_description FROM tasks WHERE task_id=?", (task_id,))[0]
    assert row["status"] == "planned"
    assert row["task_description"] == "列出当前目录文件"