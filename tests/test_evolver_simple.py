"""
简化版 Evolver 测试

测试核心功能：
1. 判断是否需要优化（基于成功率）
2. 生成优化建议（简单规则）
"""

import pytest
import sys
import os

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))


def test_should_optimize_low_success_rate(tmp_db):
    """测试低成功率触发优化"""
    from evolver_simple import SimpleEvolver
    
    evolver = SimpleEvolver()
    
    # 模拟低成功率 Agent
    # 需要先创建测试数据
    from database import execute_insert, execute_update
    
    agent_id = "test-agent-low-success"
    
    # 创建 Agent
    execute_insert("""
        INSERT OR REPLACE INTO agents (id, name, role, success_rate)
        VALUES (?, ?, ?, 0.3)
    """, (agent_id, agent_id, "worker"))
    
    # 创建足够的任务
    for i in range(15):
        execute_insert("""
            INSERT INTO tasks (agent_id, task_id, status, timestamp)
            VALUES (?, ?, 'failed', datetime('now'))
        """, (agent_id, f"task-{i}"))
    
    # 测试
    result = evolver.should_optimize(agent_id)
    
    assert result is True, "低成功率应触发优化"


def test_should_not_optimize_high_success_rate(tmp_db):
    """测试高成功率不触发优化"""
    from evolver_simple import SimpleEvolver
    
    evolver = SimpleEvolver()
    
    # 模拟高成功率 Agent
    from database import execute_insert, execute_update
    
    agent_id = "test-agent-high-success"
    
    # 创建 Agent
    execute_insert("""
        INSERT OR REPLACE INTO agents (id, name, role, success_rate)
        VALUES (?, ?, ?, 0.8)
    """, (agent_id, agent_id, "worker"))
    
    # 创建足够的成功任务
    for i in range(15):
        execute_insert("""
            INSERT INTO tasks (agent_id, task_id, status, timestamp)
            VALUES (?, ?, 'success', datetime('now'))
        """, (agent_id, f"task-success-{i}"))
    
    # 测试
    result = evolver.should_optimize(agent_id)
    
    assert result is False, "高成功率不应触发优化"


def test_should_not_optimize_few_tasks(tmp_db):
    """测试任务数不足不触发优化"""
    from evolver_simple import SimpleEvolver
    
    evolver = SimpleEvolver()
    
    # 模拟任务数少的 Agent
    from database import execute_insert
    
    agent_id = "test-agent-few-tasks"
    
    # 创建 Agent
    execute_insert("""
        INSERT OR REPLACE INTO agents (id, name, role, success_rate)
        VALUES (?, ?, ?, 0.2)
    """, (agent_id, agent_id, "worker"))
    
    # 创建少量失败任务
    for i in range(5):
        execute_insert("""
            INSERT INTO tasks (agent_id, task_id, status, timestamp)
            VALUES (?, ?, 'failed', datetime('now'))
        """, (agent_id, f"task-few-{i}"))
    
    # 测试
    result = evolver.should_optimize(agent_id)
    
    assert result is False, "任务数不足不应触发优化"


def test_generate_suggestions(tmp_db):
    """测试优化建议生成"""
    from evolver_simple import SimpleEvolver
    
    evolver = SimpleEvolver()
    
    # 模拟 Agent
    from database import execute_insert
    
    agent_id = "test-agent-suggestions"
    
    # 创建 Agent
    execute_insert("""
        INSERT OR REPLACE INTO agents (id, name, role, success_rate, keywords)
        VALUES (?, ?, ?, 0.3, '[]')
    """, (agent_id, agent_id, "worker"))
    
    # 创建失败任务
    for i in range(12):
        execute_insert("""
            INSERT INTO tasks (agent_id, task_id, status, error, timestamp)
            VALUES (?, ?, 'failed', 'timeout', datetime('now'))
        """, (agent_id, f"task-suggest-{i}"))
    
    # 测试
    suggestions = evolver.generate_suggestions(agent_id)
    
    assert isinstance(suggestions, list), "应返回列表"
    assert len(suggestions) > 0, "应生成建议"
    assert "reason" in suggestions[0], "应包含原因"
    assert "changes" in suggestions[0], "应包含修改建议"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
