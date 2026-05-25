#!/usr/bin/env python3
"""
Agent Pool - 专业化触发器模块

判断是否应该创建专家 Agent：
- 重复任务检测
- 成功率分析
- 工作流任务识别
"""

from typing import List, Dict, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass

from config import (
    SPECIALIST_MIN_TASKS,
    SPECIALIST_MIN_SUCCESS_RATE,
    SPECIALIST_MAX_COUNT,
    SPECIALIST_EXPIRE_DAYS
)
from database import execute_query
from task_analyzer import TaskFeatures, task_analyzer


# ============================================================
# 数据类定义
# ============================================================

@dataclass
class SpecializationDecision:
    """专业化决策"""
    should_create: bool                 # 是否创建专家
    reason: str                         # 原因
    source_agent_id: Optional[str]      # 参考的 Agent ID
    domain: Optional[str]               # 专家领域
    confidence: float                   # 置信度
    task_count: int = 0                 # 相关任务数
    success_rate: float = 0.0           # 成功率


# ============================================================
# 专业化触发器
# ============================================================

class SpecializationTrigger:
    """专业化触发器"""
    
    def __init__(self):
        self.min_tasks = SPECIALIST_MIN_TASKS
        self.min_success_rate = SPECIALIST_MIN_SUCCESS_RATE
        self.max_specialists = SPECIALIST_MAX_COUNT
        self.expire_days = SPECIALIST_EXPIRE_DAYS
    
    def should_create_specialist(self, 
                                  task_features: TaskFeatures,
                                  matched_agent_id: str = None) -> SpecializationDecision:
        """
        判断是否应该创建专家 Agent
        
        Args:
            task_features: 任务特征
            matched_agent_id: 匹配到的 Agent ID（如果有）
        
        Returns:
            SpecializationDecision: 专业化决策
        """
        # 1. 检查专家数量上限
        if self._get_specialist_count() >= self.max_specialists:
            return SpecializationDecision(
                should_create=False,
                reason="专家 Agent 数量已达上限",
                source_agent_id=None,
                domain=None,
                confidence=0.0
            )
        
        # 2. 规则1: 工作流任务 → 先检查是否有可复用专家
        if task_features.has_workflow_context:
            domain = task_features.detected_domains[0] if task_features.detected_domains else "workflow"
            
            # 新增：检查是否已有该领域的专家
            existing_specialist = self._find_specialist(domain)
            if existing_specialist:
                return SpecializationDecision(
                    should_create=False,
                    reason=f"已有该领域专家: {existing_specialist}",
                    source_agent_id=existing_specialist,
                    domain=domain,
                    confidence=0.95
                )
            
            # 没有专家才创建
            return SpecializationDecision(
                should_create=True,
                reason="工作流任务，建议创建专用 Agent",
                source_agent_id=matched_agent_id,
                domain=domain,
                confidence=0.9,
                task_count=1
            )
        
        # 3. 规则2: 单一领域 + 高置信度 → 检查历史
        if len(task_features.detected_domains) == 1 and task_features.confidence >= 0.7:
            domain = task_features.detected_domains[0]
            
            # 检查是否已有该领域的专家
            existing_specialist = self._find_specialist(domain)
            if existing_specialist:
                return SpecializationDecision(
                    should_create=False,
                    reason=f"已有该领域专家: {existing_specialist}",
                    source_agent_id=existing_specialist,
                    domain=domain,
                    confidence=0.95
                )
            
            # 检查相似任务历史
            task_count, success_rate = self._count_similar_tasks(
                task_features.pattern_hash,
                domain
            )
            
            if task_count >= self.min_tasks:
                return SpecializationDecision(
                    should_create=True,
                    reason=f"同类任务执行 {task_count} 次，满足专业化条件",
                    source_agent_id=matched_agent_id,
                    domain=domain,
                    confidence=0.85,
                    task_count=task_count,
                    success_rate=success_rate
                )
        
        # 4. 规则3: 重复任务模式
        if task_features.pattern_hash:
            task_count, success_rate = self._count_similar_tasks(
                task_features.pattern_hash,
                None
            )
            
            if task_count >= self.min_tasks and success_rate >= self.min_success_rate:
                domain = task_features.detected_domains[0] if task_features.detected_domains else "general"
                return SpecializationDecision(
                    should_create=True,
                    reason=f"重复任务模式，执行 {task_count} 次，成功率 {success_rate:.0%}",
                    source_agent_id=matched_agent_id,
                    domain=domain,
                    confidence=0.8,
                    task_count=task_count,
                    success_rate=success_rate
                )
        
        # 5. 默认不创建
        return SpecializationDecision(
            should_create=False,
            reason="不满足专业化条件",
            source_agent_id=matched_agent_id,
            domain=None,
            confidence=0.0
        )
    
    def _get_specialist_count(self) -> int:
        """获取专家 Agent 数量"""
        rows = execute_query(
            "SELECT COUNT(*) as count FROM agents WHERE is_specialist = 1 AND status = 'active'"
        )
        if rows:
            return rows[0].get("count", 0)
        return 0
    
    def _find_specialist(self, domain: str) -> Optional[str]:
        """查找领域专家"""
        rows = execute_query(
            """SELECT id FROM agents 
               WHERE is_specialist = 1 
               AND specialization_domain = ?
               AND status = 'active'
               LIMIT 1""",
            (domain,)
        )
        if rows:
            return rows[0].get("id")
        return None
    
    def _count_similar_tasks(self, pattern_hash: str, 
                             domain: str = None) -> tuple:
        """
        统计相似任务
        
        Returns:
            tuple: (task_count, success_rate)
        """
        # 按模式哈希查找
        if pattern_hash:
            # 先检查 task_patterns 表是否存在
            try:
                rows = execute_query(
                    """SELECT task_count, success_count FROM task_patterns 
                       WHERE pattern_hash = ?""",
                    (pattern_hash,)
                )
                if rows:
                    row = rows[0]
                    count = row.get("task_count", 0)
                    success = row.get("success_count", 0)
                    rate = success / count if count > 0 else 0.0
                    return count, rate
            except:
                pass  # 表可能不存在
        
        # 从 tasks 表按领域统计
        if domain:
            rows = execute_query(
                """SELECT COUNT(*) as count, 
                          SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) as success_count
                   FROM tasks 
                   WHERE domain = ?""",
                (domain,)
            )
            if rows:
                row = rows[0]
                count = row.get("count", 0)
                success = row.get("success_count", 0)
                rate = success / count if count > 0 else 0.0
                return count, rate
        
        return 0, 0.0
    
    def check_specialist_expiry(self) -> List[str]:
        """
        检查过期的专家 Agent
        
        Returns:
            List[str]: 过期的专家 Agent ID 列表
        """
        expire_date = (datetime.now() - timedelta(days=self.expire_days)).isoformat()
        
        rows = execute_query(
            """SELECT id FROM agents 
               WHERE is_specialist = 1 
               AND last_used < ?
               AND status = 'active'""",
            (expire_date,)
        )
        
        return [row.get("id") for row in rows]
    
    def recommend_specialist_creation(self, agent_id: str) -> Optional[Dict]:
        """
        分析 Agent 的任务历史，推荐是否创建专家
        
        Args:
            agent_id: Agent ID
        
        Returns:
            Optional[Dict]: 推荐结果
        """
        # 获取该 Agent 的任务历史
        rows = execute_query(
            """SELECT task_id, status, domain, capabilities 
               FROM tasks 
               WHERE agent_id = ? 
               ORDER BY timestamp DESC 
               LIMIT 50""",
            (agent_id,)
        )
        
        if not rows or len(rows) < self.min_tasks:
            return None
        
        # 按领域分组统计
        domain_stats = {}
        for row in rows:
            domain = row.get("domain") or "general"
            if domain not in domain_stats:
                domain_stats[domain] = {"count": 0, "success": 0}
            domain_stats[domain]["count"] += 1
            if row.get("status") == "success":
                domain_stats[domain]["success"] += 1
        
        # 找出高频高成功率的领域
        for domain, stats in domain_stats.items():
            count = stats["count"]
            success = stats["success"]
            rate = success / count if count > 0 else 0.0
            
            if count >= self.min_tasks and rate >= self.min_success_rate:
                return {
                    "domain": domain,
                    "task_count": count,
                    "success_rate": rate,
                    "source_agent": agent_id,
                    "reason": f"执行 {domain} 任务 {count} 次，成功率 {rate:.0%}"
                }
        
        return None


# ============================================================
# 全局实例
# ============================================================

specialization_trigger = SpecializationTrigger()


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    print("[*] 测试 SpecializationTrigger...")
    
    # 测试用例
    test_cases = [
        {
            "description": "执行 masscan 端口扫描，IP 列表位于 /tmp/scan_ips.txt",
            "has_workflow": False
        },
        {
            "description": "工作流: 资产收集流程 步骤 1.1 解析日期范围",
            "has_workflow": True
        },
        {
            "description": "读取文件内容",
            "has_workflow": False
        }
    ]
    
    for tc in test_cases:
        print(f"\n{'='*60}")
        print(f"任务: {tc['description']}")
        
        # 分析任务
        features = task_analyzer.analyze(tc['description'])
        if tc.get('has_workflow'):
            features.has_workflow_context = True
        
        print(f"特征: 复杂度={features.complexity}, 领域={features.detected_domains}")
        print(f"置信度: {features.confidence:.2f}")
        
        # 判断是否创建专家
        decision = specialization_trigger.should_create_specialist(features)
        
        print(f"决策: {'创建专家' if decision.should_create else '不创建'}")
        print(f"原因: {decision.reason}")
        print(f"置信度: {decision.confidence:.2f}")
    
    print(f"\n{'='*60}")
    print("[✓] SpecializationTrigger 测试完成")