"""
性能监控模块 - 提供 Agent 性能数据查询

功能：
1. Agent 性能统计
2. Agent 池概览
3. 性能趋势分析
"""

from typing import Dict, List
from database import execute_query
from datetime import datetime, timedelta


class PerformanceMonitor:
    """性能监控器"""
    
    def get_agent_stats(self, agent_id: str) -> Dict:
        """
        获取 Agent 统计数据
        
        Args:
            agent_id: Agent ID
            
        Returns:
            Dict: {
                "total_tasks": int,
                "success_rate": float,
                "avg_duration": float,
                "recent_trend": str  # "improving" | "declining" | "stable" | "no_data"
            }
        """
        stats = execute_query("""
            SELECT 
                COUNT(*) as total_tasks,
                AVG(CASE WHEN status = 'success' THEN 1.0 ELSE 0.0 END) as success_rate,
                AVG(duration) as avg_duration
            FROM tasks 
            WHERE agent_id = ?
        """, (agent_id,))
        
        if not stats or stats[0]["total_tasks"] == 0:
            return {
                "total_tasks": 0,
                "success_rate": 0.0,
                "avg_duration": 0.0,
                "recent_trend": "no_data"
            }
        
        # 计算趋势（最近7天 vs 总体）
        recent_stats = execute_query("""
            SELECT 
                AVG(CASE WHEN status = 'success' THEN 1.0 ELSE 0.0 END) as recent_success_rate
            FROM tasks 
            WHERE agent_id = ? 
            AND timestamp > datetime('now', '-7 days')
        """, (agent_id,))
        
        overall_rate = stats[0]["success_rate"] or 0
        recent_rate = recent_stats[0]["recent_success_rate"] if recent_stats else 0
        
        if recent_rate > overall_rate + 0.1:
            trend = "improving"
        elif recent_rate < overall_rate - 0.1:
            trend = "declining"
        else:
            trend = "stable"
        
        return {
            "total_tasks": stats[0]["total_tasks"],
            "success_rate": overall_rate,
            "avg_duration": stats[0]["avg_duration"] or 0,
            "recent_trend": trend
        }
    
    def get_pool_overview(self) -> Dict:
        """
        获取 Agent 池概览
        
        Returns:
            Dict: {
                "total_agents": int,
                "active_agents": int,
                "avg_success_rate": float
            }
        """
        overview = execute_query("""
            SELECT 
                COUNT(*) as total_agents,
                SUM(CASE WHEN success_rate > 0 THEN 1 ELSE 0 END) as agents_with_data,
                AVG(success_rate) as avg_success_rate
            FROM agents
        """)
        
        if not overview:
            return {
                "total_agents": 0,
                "active_agents": 0,
                "avg_success_rate": 0.0
            }
        
        return {
            "total_agents": overview[0]["total_agents"],
            "active_agents": overview[0]["agents_with_data"],
            "avg_success_rate": overview[0]["avg_success_rate"] or 0.0
        }
