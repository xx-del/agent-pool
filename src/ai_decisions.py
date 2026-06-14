"""
AI 决策接口 - 定义需要 AI 判断的决策点

职责边界：
- 代码负责：数据存储、向量检索、任务执行
- AI 负责：语义判断、优化建议、并行决策
"""

from typing import Dict, List, Optional
from dataclasses import dataclass


@dataclass
class AIDecision:
    """AI 决策结果"""
    decision_type: str  # "task_success" | "should_parallel" | "optimization"
    result: bool
    confidence: float  # 0.0 - 1.0
    reasoning: str
    metadata: Dict = None


class AIDecisionInterface:
    """AI 决策接口"""
    
    @staticmethod
    def evaluate_task_success(task_result: Dict) -> AIDecision:
        """
        AI 评估任务是否成功
        
        Args:
            task_result: delegate_task 返回结果
        
        Returns:
            AIDecision: 成功/失败判断 + 置信度 + 理由
        
        判断标准：
        - ✅ 所有预期输出文件存在
        - ✅ 输出内容符合要求
        - ✅ 无未处理的错误
        
        示例：
        ```python
        result = delegate_task(...)
        decision = AIDecisionInterface.evaluate_task_success(result)
        
        if decision.result:
            agent_pool.record_task_completion(task_id, "success")
        else:
            agent_pool.record_task_completion(task_id, "failed", error=decision.reasoning)
        ```
        """
        # 此函数由 Hermes AI 实现
        # 代码层只负责调用和记录结果
        raise NotImplementedError("AI decision required")
    
    @staticmethod
    def should_parallelize(tasks: List[Dict]) -> AIDecision:
        """
        AI 判断是否应该并行执行
        
        Args:
            tasks: 待执行任务列表
        
        Returns:
            AIDecision: 是否并行 + 理由
        
        判断标准：
        - 任务之间是否有依赖关系？
        - 任务是否相互独立？
        - 任务数量是否适合并行？
        
        示例：
        ```python
        tasks = [task1, task2, task3]
        decision = AIDecisionInterface.should_parallelize(tasks)
        
        if decision.result:
            delegate_task(tasks=tasks)
        else:
            for task in tasks:
                delegate_task(goal=task)
        ```
        """
        # 此函数由 Hermes AI 实现
        # 需要理解任务依赖关系
        raise NotImplementedError("AI decision required")
    
    @staticmethod
    def generate_optimization_suggestion(agent_performance: Dict) -> AIDecision:
        """
        AI 生成优化建议
        
        Args:
            agent_performance: Agent 性能数据
        
        Returns:
            AIDecision: 优化建议 + 置信度
        
        判断标准：
        - 成功率是否低于阈值？
        - 是否有常见错误模式？
        - 是否需要调整配置？
        
        示例：
        ```python
        agent_stats = agent_pool.get_agent_stats(agent_id)
        decision = AIDecisionInterface.generate_optimization_suggestion(agent_stats)
        
        if decision.confidence > 0.8:
            agent_pool.apply_optimization(agent_id, decision.metadata["changes"])
        ```
        """
        # 此函数由 Hermes AI 实现
        # 需要理解业务上下文
        raise NotImplementedError("AI decision required")
