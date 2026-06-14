# tests/test_task_completion.py
import pytest
import sys
import os

# 添加 src 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from task_completion import TaskCompletionManager
from database import execute_insert, execute_query

def test_record_task_completion():
    """测试任务完成记录"""
    manager = TaskCompletionManager()
    
    # 创建测试任务
    agent_id = "test-agent-001"
    task_id = "test-task-001"
    
    # 先插入一个测试任务
    execute_insert("""
        INSERT INTO tasks (agent_id, task_id, status, timestamp)
        VALUES (?, ?, 'running', datetime('now'))
    """, (agent_id, task_id))
    
    # 记录任务完成
    result = manager.record_completion(
        task_id=task_id,
        status="success",
        duration=1.5
    )
    
    assert result["success"] is True
    assert result["task_id"] == task_id
    
    # 验证任务状态已更新
    task = execute_query("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
    assert task[0]["status"] == "success"
    assert task[0]["duration"] == 1.5
