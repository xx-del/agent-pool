"""
简化版 Evolver - 仅保留核心优化功能

职责：
1. 判断是否需要优化（基于成功率）
2. 生成优化建议（简单规则）
3. 应用优化（更新 Agent 配置）

移除功能：
- 自适应阈值（过度设计）
- 谱系追踪（从未使用）
- 经验传播（从未使用）
"""

from typing import Dict, List, Optional
from database import execute_query, execute_update
import json


class SimpleEvolver:
    """简化版 Agent 优化器"""
    
    def __init__(self):
        self.min_tasks = 10  # 最小任务数
        self.low_success_threshold = 0.5  # 低成功率阈值
    
    def should_optimize(self, agent_id: str) -> bool:
        """
        判断是否需要优化
        
        规则：
        1. 任务数 >= min_tasks
        2. 成功率 < low_success_threshold
        
        Args:
            agent_id: Agent ID
            
        Returns:
            bool: 是否需要优化
        """
        stats = execute_query("""
            SELECT 
                COUNT(*) as total,
                AVG(CASE WHEN status = 'success' THEN 1.0 ELSE 0.0 END) as success_rate
            FROM tasks 
            WHERE agent_id = ?
        """, (agent_id,))
        
        if not stats or stats[0]["total"] < self.min_tasks:
            return False
        
        success_rate = stats[0]["success_rate"] or 0
        return success_rate < self.low_success_threshold
    
    def generate_suggestions(self, agent_id: str) -> List[Dict]:
        """
        生成优化建议（简单规则）
        
        规则：
        1. 分析失败任务模式
        2. 提取常见错误
        3. 建议添加关键词
        
        Args:
            agent_id: Agent ID
            
        Returns:
            List[Dict]: 优化建议列表
        """
        suggestions = []
        
        # 获取 Agent 信息
        agent = execute_query("SELECT * FROM agents WHERE id = ?", (agent_id,))
        if not agent:
            return suggestions
        
        agent = agent[0]
        
        # 获取失败任务模式
        failures = execute_query("""
            SELECT error, error_message, COUNT(*) as count
            FROM tasks
            WHERE agent_id = ? AND status = 'failed'
            GROUP BY error
            ORDER BY count DESC
            LIMIT 3
        """, (agent_id,))
        
        if failures:
            for failure in failures:
                # 解析现有关键词
                keywords = json.loads(agent.get("keywords", "[]"))
                
                suggestions.append({
                    "type": "error_pattern",
                    "reason": f"常见错误：{failure['error']} ({failure['count']}次)",
                    "changes": {
                        "keywords": keywords + [failure["error"]]
                    }
                })
        
        return suggestions
    
    def apply_optimization(self, agent_id: str, changes: Dict) -> bool:
        """
        应用优化
        
        Args:
            agent_id: Agent ID
            changes: 修改内容
            
        Returns:
            bool: 是否成功
        """
        try:
            for field, value in changes.items():
                # 序列化 JSON 字段
                if field in ["keywords", "capabilities"]:
                    value = json.dumps(value) if isinstance(value, list) else value
                
                execute_update(f"""
                    UPDATE agents 
                    SET {field} = ?, updated_at = datetime('now')
                    WHERE id = ?
                """, (value, agent_id))
            
            return True
        except Exception as e:
            print(f"优化应用失败: {e}")
            return False


# 创建全局实例（替代原 evolver）
evolver = SimpleEvolver()
