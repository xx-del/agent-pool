import json
import sqlite3

import pytest

import config
import database
from evolver import evolver, Optimization, PerformanceAnalysis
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


def test_migration_from_legacy_key_value_memory(tmp_path, monkeypatch):
    """P1-1: 旧复合主键 (agent_id, key) 结构的 memory 库经 init_db 重建为列式并迁移数据"""
    db_path = tmp_path / "legacy.db"
    con = sqlite3.connect(db_path)
    con.execute(
        "CREATE TABLE memory (agent_id TEXT, key TEXT, value TEXT, created_at TEXT, "
        "PRIMARY KEY (agent_id, key))"
    )
    con.execute(
        "INSERT INTO memory (agent_id, key, value, created_at) VALUES "
        "('legacy-a', 'learnings', ?, '2026-01-01T00:00:00')",
        (json.dumps(["legacy-learning"]),),
    )
    con.commit()
    con.close()

    monkeypatch.setattr(config, "DB_PATH", db_path)
    monkeypatch.setattr(database, "DB_PATH", db_path)
    monkeypatch.setattr(config, "POOL_DIR", tmp_path)
    monkeypatch.setattr(database, "POOL_DIR", tmp_path)
    database.init_db()

    con = sqlite3.connect(db_path)
    cols = [r[1] for r in con.execute("PRAGMA table_info(memory)").fetchall()]
    assert "key" not in cols
    assert "learnings" in cols
    assert "preferences" in cols
    assert "optimization_history" in cols
    row = con.execute(
        "SELECT agent_id, learnings FROM memory WHERE agent_id = ?", ("legacy-a",)
    ).fetchone()
    assert row is not None
    assert json.loads(row[1]) == ["legacy-learning"]
    con.close()

    # execute_update 兜底 INSERT ... ON CONFLICT(agent_id) 不应再抛错，且能写入 optimization_history
    assert execute_update(
        "UPDATE memory SET optimization_history = ?, updated_at = ? WHERE agent_id = ?",
        (json.dumps([{"changes": {}, "reason": "r"}]), "2026-09-13T00:00:00", "legacy-a"),
    ) == 1
    con = sqlite3.connect(db_path)
    row = con.execute(
        "SELECT optimization_history FROM memory WHERE agent_id = ?", ("legacy-a",)
    ).fetchone()
    assert json.loads(row[0]) == [{"changes": {}, "reason": "r"}]
    con.close()


def test_get_memory_tolerates_dirty_json(tmp_db):
    """P1-2: memory 列内容为非法 JSON 时 _get_memory 回退默认值而不是崩溃"""
    execute_update(
        "UPDATE memory SET learnings = ?, preferences = ?, optimization_history = ? WHERE agent_id = ?",
        ("{bad json", "{also bad", "[nope", "dirty-mem"),
    )
    mem = evolver._get_memory("dirty-mem")
    assert mem == {"learnings": [], "preferences": {}, "optimization_history": []}


def test_get_stats_tolerates_dirty_json(tmp_db):
    """P1-2: stats 列内容为非法 JSON 时 _get_stats 回退默认值而不是崩溃"""
    con = sqlite3.connect(tmp_db)
    con.execute("ALTER TABLE stats ADD COLUMN capability_scores TEXT")
    con.execute("ALTER TABLE stats ADD COLUMN recent_tasks TEXT")
    con.execute(
        "INSERT INTO stats (agent_id, capability_scores, recent_tasks, success_rate) "
        "VALUES (?, ?, ?, ?)",
        ("dirty-stats", "{bad", "[bad", 0.5),
    )
    con.commit()
    con.close()

    stats = evolver._get_stats("dirty-stats")
    assert stats["capability_scores"] == {}
    assert stats["recent_tasks"] == []


def test_verify_skips_legacy_lineage_without_before_changes(tmp_db):
    """P2-1: 旧谱系记录无 before_changes 快照时跳过验证，不落 0.0 基线误判 improved"""
    from registry import registry

    registry.add_agent({"id": "legacy-verify", "name": "lv", "role": "assistant",
                        "description": "d", "capabilities": ["a"], "keywords": [],
                        "personality": "p", "style": "s", "values": "v"})
    for i in range(5):
        execute_insert(
            "INSERT INTO tasks (task_id, agent_id, timestamp, status) VALUES (?, ?, ?, 'success')",
            (f"lv-{i}", "legacy-verify", "2026-09-13T00:00:00"))
    # 旧谱系行不含 before_changes/before_score 快照（缺失列由 ensure_lineage_columns 补默认 '{}'/0.0）
    execute_insert(
        "INSERT INTO optimization_lineage "
        "(optimization_id, agent_id, source, related_experiences, effect_verified, rollback_available, created_at) "
        "VALUES (?, ?, 'auto', '[]', 0, 1, ?)",
        ("opt-legacy", "legacy-verify", "2026-09-13T00:00:00"))
    result = evolver._verify_optimization_effect("legacy-verify", "opt-legacy")
    assert result["verified"] is False
    assert "跳过" in result["reason"]
    row = evolver._query_lineage("legacy-verify")[0]
    assert row["effect_verified"] == 0


def test_verify_uses_before_score_not_confidence(tmp_db):
    from registry import registry
    registry.add_agent({"id": "verify-agent", "name": "va", "role": "assistant",
                        "description": "d", "capabilities": ["a"], "keywords": [],
                        "personality": "p", "style": "s", "values": "v"})
    # agent 当前 success_rate 设为 0.7，before_score 必须精确等于它而非 confidence 0.9
    execute_update("UPDATE agents SET success_rate = ? WHERE id = ?", (0.7, "verify-agent"))
    opt = Optimization("verify-agent", "2026-09-13T00:00:00", {"keywords": ["x"]},
                       "r", "e", 0.9)
    evolver.apply_optimization("verify-agent", opt)
    row = evolver._query_lineage("verify-agent")[0]
    assert float(row["before_score"]) == 0.7
    assert float(row["before_score"]) != 0.9


def test_optimization_does_not_pollute_description(tmp_db):
    from registry import registry
    registry.add_agent({"id": "clean-agent", "name": "ca", "role": "assistant",
                        "description": "干净的描述", "capabilities": ["a"], "keywords": [],
                        "personality": "p", "style": "s", "values": "v"})

    # 直接构造 declining 分析（带 failure_patterns），触发 description 类型建议的生成路径
    analysis = PerformanceAnalysis(
        agent_id="clean-agent", timestamp="2026-09-13T00:00:00",
        score=0.3, success_rate=0.3, avg_duration=60.0, total_tasks=10,
        recent_trend="declining", capability_usage={},
        failure_patterns=["TimeoutError: 3次"], recommendations=[],
    )
    rec = {"type": "description", "priority": "high", "reason": "成功率呈下降趋势",
           "suggestion": "更新 Agent 描述以更准确反映其能力范围"}
    changes = evolver._generate_changes(analysis, rec)
    assert "description" not in changes
    assert changes["preferences"]["known_issues"] == ["TimeoutError: 3次"]

    opt = Optimization("clean-agent", "2026-09-13T00:00:00", changes, "r", "e", 0.9)
    assert evolver.apply_optimization("clean-agent", opt) is True

    # 落库断言：preferences 已知问题已写入，description 未含"已知问题"文本
    agent = registry.get_agent("clean-agent")
    assert "已知问题" not in agent["description"]
    assert agent["preferences"]["known_issues"] == ["TimeoutError: 3次"]