# src/task_completion.py
"""
任务完成管理器 - 独立模块

职责：
1. 记录任务完成状态
2. 更新 Agent 成功率
3. 提供查询接口

设计原则：
- 独立模块，不修改现有代码
- 向后兼容，现有代码继续工作
- 可选使用，AI 决定何时调用
"""

from typing import Dict, Optional
from database import execute_query, execute_update

class TaskCompletionManager:
    """任务完成管理器"""
    
    def record_completion(self, task_id: str, status: str, 
                          duration: Optional[float] = None,
                          error: Optional[str] = None) -> Dict:
        """
        记录任务完成状态
        
        Args:
            task_id: 任务 ID
            status: 任务状态（success/failed）
            duration: 执行时长（秒）
            error: 错误信息（失败时）
        
        Returns:
            {"success": True, "task_id": str}
        """
        # 更新任务状态
        execute_update("""
            UPDATE tasks 
            SET status = ?, duration = ?, error = ?, error_message = ?
            WHERE task_id = ?
        """, (status, duration, error, error, task_id))
        
        # 获取 agent_id 并更新成功率
        task = execute_query("SELECT agent_id FROM tasks WHERE task_id = ?", (task_id,))
        if task:
            agent_id = task[0]["agent_id"]
            self._update_agent_success_rate(agent_id)
        
        return {"success": True, "task_id": task_id}
    
    def _update_agent_success_rate(self, agent_id: str):
        """更新 Agent 成功率"""
        stats = execute_query("""
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) as success_count
            FROM tasks 
            WHERE agent_id = ?
        """, (agent_id,))
        
        if stats and stats[0]["total"] > 0:
            success_rate = stats[0]["success_count"] / stats[0]["total"]
            execute_update("""
                UPDATE agents 
                SET success_rate = ?, updated_at = datetime('now')
                WHERE id = ?
            """, (success_rate, agent_id))
    
    def get_task_status(self, task_id: str) -> Optional[Dict]:
        """获取任务状态"""
        result = execute_query("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
        return result[0] if result else None
