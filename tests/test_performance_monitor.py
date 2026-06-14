"""
性能监控测试

测试核心功能：
1. Agent 性能统计
2. Agent 池概览
3. 性能趋势分析
"""

import pytest
import sys
import os

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))


def test_get_agent_stats():
    """测试获取 Agent 统计数据"""
    from performance_monitor import PerformanceMonitor
    from database import execute_insert
    
    monitor = PerformanceMonitor()
    
    # 创建测试 Agent
    agent_id = "test-monitor-agent"
    execute_insert("""
        INSERT OR REPLACE INTO agents (id, name, role, success_rate)
        VALUES (?, ?, ?, 0.6)
    """, (agent_id, agent_id, "worker"))
    
    # 创建测试任务
    for i in range(10):
        execute_insert("""
            INSERT INTO tasks (agent_id, task_id, status, duration, timestamp)
            VALUES (?, ?, 'success', 1.5, datetime('now'))
        """, (agent_id, f"task-monitor-{i}"))
    
    # 测试
    stats = monitor.get_agent_stats(agent_id)
    
    assert "total_tasks" in stats
    assert "success_rate" in stats
    assert "avg_duration" in stats
    assert "recent_trend" in stats
    assert stats["total_tasks"] >= 10


def test_get_pool_overview():
    """测试获取 Agent 池概览"""
    from performance_monitor import PerformanceMonitor
    
    monitor = PerformanceMonitor()
    
    overview = monitor.get_pool_overview()
    
    assert "total_agents" in overview
    assert "active_agents" in overview
    assert "avg_success_rate" in overview
    assert overview["total_agents"] >= 0


def test_get_agent_stats_no_data():
    """测试无数据 Agent 的统计"""
    from performance_monitor import PerformanceMonitor
    
    monitor = PerformanceMonitor()
    
    # 不存在的 Agent
    stats = monitor.get_agent_stats("non-existent-agent")
    
    assert stats["total_tasks"] == 0
    assert stats["success_rate"] == 0.0
    assert stats["recent_trend"] == "no_data"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
