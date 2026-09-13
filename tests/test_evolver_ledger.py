import json
import sqlite3

from evolver import evolver, Optimization
from database import execute_update, execute_insert


def test_new_db_memory_table_has_column_schema(tmp_db):
    con = sqlite3.connect(tmp_db)
    cols = [r[1] for r in con.execute("PRAGMA table_info(memory)").fetchall()]
    con.close()
    assert "learnings" in cols
    assert "optimization_history" in cols

    execute_update(
        "UPDATE memory SET optimization_history = ?, updated_at = ? WHERE agent_id = ?",
        (json.dumps([{"changes": {}, "reason": "r"}]), "2026-09-13T00:00:00", "agent-x"),
    )
    memory = evolver._get_memory("agent-x")
    assert memory["optimization_history"] == [{"changes": {}, "reason": "r"}]


def test_rollback_restores_before_changes(tmp_db):
    from registry import registry

    registry.add_agent({"id": "rollback-agent", "name": "ra", "role": "assistant",
                        "description": "原始描述", "capabilities": ["a"], "keywords": ["k"],
                        "personality": "p", "style": "s", "values": "v"})
    assert registry.get_agent("rollback-agent")["description"] == "原始描述"

    opt = Optimization(
        agent_id="rollback-agent", timestamp="2026-09-13T00:00:00",
        changes={"description": "被污染的描述", "status": "needs_review"},
        reason="测试", expected_improvement="x", confidence=0.5,
    )
    assert evolver.apply_optimization("rollback-agent", opt) is True
    assert registry.get_agent("rollback-agent")["description"] == "被污染的描述"

    rows = evolver._query_lineage("rollback-agent")
    opt_id = rows[0]["optimization_id"]
    assert evolver._rollback_optimization("rollback-agent", opt_id) is True

    agent = registry.get_agent("rollback-agent")
    assert agent["description"] == "原始描述"
    assert agent["status"] == "active"


def test_verify_uses_before_score_not_confidence(tmp_db):
    from registry import registry
    registry.add_agent({"id": "verify-agent", "name": "va", "role": "assistant",
                        "description": "d", "capabilities": ["a"], "keywords": [],
                        "personality": "p", "style": "s", "values": "v"})
    opt = Optimization("verify-agent", "2026-09-13T00:00:00", {"keywords": ["x"]},
                       "r", "e", 0.9)
    evolver.apply_optimization("verify-agent", opt)
    row = evolver._query_lineage("verify-agent")[0]
    assert float(row["before_score"]) != 0.9


def test_optimization_does_not_pollute_description(tmp_db):
    from registry import registry
    registry.add_agent({"id": "clean-agent", "name": "ca", "role": "assistant",
                        "description": "干净的描述", "capabilities": ["a"], "keywords": [],
                        "personality": "p", "style": "s", "values": "v"})
    from database import execute_insert
    for i in range(3):
        execute_insert(
            "INSERT INTO tasks (task_id, agent_id, timestamp, status, error) VALUES (?, ?, ?, 'failed', ?)",
            (f"t-{i}", "clean-agent", "2026-09-13T00:00:00", "TimeoutError"))
    analysis = evolver.analyze_agent("clean-agent")
    desc_recs = [r for r in analysis.recommendations if r["type"] == "description"]
    if desc_recs:
        changes = evolver._generate_changes(analysis, desc_recs[0])
        assert "description" not in changes
        assert changes.get("preferences", {}).get("known_issues") or changes.get("preferences")