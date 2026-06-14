#!/usr/bin/env python3
"""
Agent Pool - 任务复杂度分析器

智能识别任务复杂度，决定注入等级：
- Layer 0: 核心层（简单任务）
- Layer 1: 增强层（中等任务）
- Layer 2: 专家层（复杂任务）
- Layer 3: 协作层（并行任务）
"""

from typing import Dict, List, Any, Optional
from dataclasses import dataclass


@dataclass
class TaskFeatures:
    """任务特征（兼容旧版API）"""
    description: str = ""  # 任务描述
    detected_domains: Optional[List[str]] = None
    complexity: str = "low"
    confidence: float = 0.0
    has_workflow_context: bool = False
    workflow_name: Optional[str] = None
    pattern_hash: Optional[str] = None
    task_type: str = "general"
    estimated_steps: int = 1
    required_capabilities: Optional[List[str]] = None  # 新增：匹配器需要
    domain_keywords: Optional[List[str]] = None  # 新增：专家创建需要
    
    @property
    def domains(self) -> List[str]:
        """
        安全访问 detected_domains，永不为 None
        
        用途：替代 task_features.detected_domains 的直接访问，
        避免 NoneType object is not iterable 错误
        
        Returns:
            List[str]: 检测到的领域列表，至少为空列表
        """
        return self.detected_domains or []


@dataclass
class ComplexityResult:
    """复杂度分析结果"""
    level: str  # low, medium, high
    needs_parallel: bool
    needs_expert_guidance: bool
    recommended_injection_level: int  # 0-3
    confidence: float  # 0.0-1.0
    reasons: List[str]


class TaskComplexityAnalyzer:
    """任务复杂度分析器"""
    
    def __init__(self):
        """初始化关键词库"""
        # 并行关键词（明确表示需要并行处理）
        self.parallel_keywords = [
            "批量", "并行", "多个", "分别", "同时",
            "批量处理", "批量分析", "并行执行", "多个文件"
        ]
        
        # 复杂任务关键词
        self.complex_keywords = [
            "分析", "设计", "优化", "重构", "架构",
            "深入研究", "全面分析", "系统设计"
        ]
        
        # 中等复杂度关键词
        self.medium_keywords = [
            "处理", "执行", "实现", "构建", "开发",
            "创建", "编写", "修改"
        ]
        
        # 简单任务关键词
        self.simple_keywords = [
            "列出", "显示", "读取", "下载", "获取",
            "查询", "检查", "验证"
        ]
    
    def analyze(self, task_description: str, context: Dict = None) -> ComplexityResult:
        """
        分析任务复杂度
        
        Args:
            task_description: 任务描述
            context: 任务上下文
        
        Returns:
            ComplexityResult: 复杂度分析结果
        """
        reasons = []
        
        # 1. 检测并行需求
        needs_parallel = self._detect_parallel_need(task_description, context)
        if needs_parallel:
            # 区分是关键词触发还是上下文触发
            if self._has_parallel_keywords(task_description):
                reasons.append("检测到并行关键词")
            elif context and (context.get("data_count", 0) > 10 or context.get("task_count", 0) > 3):
                reasons.append("数据规模需要并行处理")
            else:
                reasons.append("需要并行处理")
        
        # 2. 检测专家指导需求
        needs_expert = self._detect_expert_need(task_description)
        if needs_expert:
            reasons.append("检测到复杂任务关键词")
        
        # 3. 分析上下文复杂度
        context_complexity = self._analyze_context(context)
        if context_complexity > 0.7:
            reasons.append("上下文复杂度高")
        
        # 4. 计算关键词复杂度
        keyword_complexity = self._calculate_keyword_complexity(task_description)
        if keyword_complexity > 0.7:
            reasons.append("关键词复杂度高")
        
        # 5. 综合决策注入等级
        injection_level = self._decide_injection_level(
            needs_parallel=needs_parallel,
            needs_expert=needs_expert,
            context_complexity=context_complexity,
            keyword_complexity=keyword_complexity
        )
        
        # 6. 确定整体复杂度等级
        level = self._determine_level(injection_level)
        
        # 7. 计算置信度
        confidence = self._calculate_confidence(
            needs_parallel=needs_parallel,
            needs_expert=needs_expert,
            context_complexity=context_complexity,
            keyword_complexity=keyword_complexity
        )
        
        return ComplexityResult(
            level=level,
            needs_parallel=needs_parallel,
            needs_expert_guidance=needs_expert,
            recommended_injection_level=injection_level,
            confidence=confidence,
            reasons=reasons
        )
    
    def analyze_features(self, task_description: str, context: Dict = None) -> TaskFeatures:
        """
        分析任务特征（兼容旧版API）
        
        Returns:
            TaskFeatures: 任务特征对象
        """
        result = self.analyze(task_description, context)
        
        # 推断领域
        detected_domains = []
        if result.needs_expert_guidance:
            detected_domains.append("complex_analysis")
        if result.needs_parallel:
            detected_domains.append("parallel_processing")
        
        return TaskFeatures(
            detected_domains=detected_domains,
            complexity=result.level,
            confidence=result.confidence
        )
    
    def _detect_parallel_need(self, task_description: str, context: Dict) -> bool:
        """检测是否需要并行处理"""
        # 检查并行关键词（必须是明确的批量/并行表达）
        parallel_indicators = ["批量", "并行", "同时处理", "分别处理", "多个文件", "多个任务"]
        for indicator in parallel_indicators:
            if indicator in task_description:
                return True
        
        # 检查上下文中的数据规模
        if context:
            if context.get("data_count", 0) > 10:
                return True
            if context.get("task_count", 0) > 3:
                return True
            if context.get("parallel_required", False):
                return True
        
        return False
    
    def _has_parallel_keywords(self, task_description: str) -> bool:
        """检查是否包含并行关键词"""
        parallel_indicators = ["批量", "并行", "同时处理", "分别处理", "多个文件", "多个任务"]
        return any(indicator in task_description for indicator in parallel_indicators)
    
    def _detect_expert_need(self, task_description: str) -> bool:
        """检测是否需要专家指导"""
        for keyword in self.complex_keywords:
            if keyword in task_description:
                return True
        return False
    
    def _analyze_context(self, context: Dict) -> float:
        """分析上下文复杂度（0.0-1.0）"""
        if not context:
            return 0.0
        
        score = 0.0
        
        # 数据规模
        data_count = context.get("data_count", 0)
        if data_count > 100:
            score += 0.3
        elif data_count > 50:
            score += 0.2
        elif data_count > 10:
            score += 0.1
        
        # 任务复杂度标记
        if context.get("complexity") == "high":
            score += 0.3
        elif context.get("complexity") == "medium":
            score += 0.2
        
        # 多步骤任务
        if context.get("multi_step", False):
            score += 0.2
        
        # 依赖关系
        if context.get("has_dependencies", False):
            score += 0.2
        
        return min(score, 1.0)
    
    def _calculate_keyword_complexity(self, task_description: str) -> float:
        """计算关键词复杂度（0.0-1.0）"""
        desc_lower = task_description.lower()
        
        # 复杂关键词计数
        complex_count = sum(1 for kw in self.complex_keywords if kw in desc_lower)
        medium_count = sum(1 for kw in self.medium_keywords if kw in desc_lower)
        simple_count = sum(1 for kw in self.simple_keywords if kw in desc_lower)
        
        # 加权计算
        score = (complex_count * 0.4 + medium_count * 0.2) / max(complex_count + medium_count + simple_count, 1)
        
        return min(score, 1.0)
    
    def _decide_injection_level(self,
                                needs_parallel: bool,
                                needs_expert: bool,
                                context_complexity: float,
                                keyword_complexity: float) -> int:
        """决定注入等级（0-3）"""
        
        # Layer 3: 协作层（并行任务）
        if needs_parallel:
            return 3
        
        # Layer 2: 专家层（复杂任务且有专家字段）
        if needs_expert and context_complexity > 0.7:
            return 2
        
        # Layer 1: 增强层（中等任务）
        if context_complexity > 0.4 or keyword_complexity > 0.5:
            return 1
        
        # Layer 0: 核心层（简单任务）
        return 0
    
    def _determine_level(self, injection_level: int) -> str:
        """确定整体复杂度等级"""
        level_map = {
            0: "low",
            1: "medium",
            2: "high",
            3: "high"
        }
        return level_map.get(injection_level, "low")
    
    def _calculate_confidence(self,
                             needs_parallel: bool,
                             needs_expert: bool,
                             context_complexity: float,
                             keyword_complexity: float) -> float:
        """计算置信度"""
        # 基于信号数量计算置信度
        signals = 0
        if needs_parallel:
            signals += 1
        if needs_expert:
            signals += 1
        if context_complexity > 0.5:
            signals += 1
        if keyword_complexity > 0.5:
            signals += 1
        
        # 信号越多，置信度越高
        confidence = min(signals / 3.0, 1.0)
        
        return confidence


# 全局实例
task_analyzer = TaskComplexityAnalyzer()


if __name__ == "__main__":
    # 测试用例
    print("=" * 60)
    print("任务复杂度分析器测试")
    print("=" * 60)
    
    test_cases = [
        ("列出当前目录文件", None),
        ("执行命令", None),
        ("分析数据", {"data_count": 100}),
        ("设计架构并重构代码", {"complexity": "high"}),
        ("批量处理100个文件", None),
        ("并行分析多个数据源", {"parallel_required": True}),
    ]
    
    for task, context in test_cases:
        result = task_analyzer.analyze(task, context)
        print(f"\n任务: {task}")
        print(f"  复杂度: {result.level}")
        print(f"  注入等级: Layer {result.recommended_injection_level}")
        print(f"  需要并行: {result.needs_parallel}")
        print(f"  置信度: {result.confidence:.2f}")
        print(f"  原因: {', '.join(result.reasons) if result.reasons else '默认'}")
