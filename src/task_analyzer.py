#!/usr/bin/env python3
"""
Agent Pool - 任务分析器模块

分析任务描述，提取语义特征：
- 任务复杂度（低/中/高）
- 领域关键词
- 工作流上下文检测
- 任务类型分类
"""

import re
import hashlib
from typing import List, Dict, Optional, Set
from dataclasses import dataclass, field
from datetime import datetime

from config import (
    DOMAIN_KEYWORDS,
    COMPLEXITY_LOW_KEYWORDS,
    COMPLEXITY_HIGH_KEYWORDS,
    CAPABILITIES
)


# ============================================================
# 数据类定义
# ============================================================

@dataclass
class TaskFeatures:
    """任务特征"""
    description: str                                    # 原始描述
    complexity: str                                     # 复杂度: low/medium/high
    domain_keywords: List[str] = field(default_factory=list)  # 领域关键词
    detected_domains: List[str] = field(default_factory=list) # 检测到的领域
    has_workflow_context: bool = False                  # 是否工作流任务
    workflow_name: Optional[str] = None                 # 工作流名称
    task_type: str = "generic"                          # 任务类型
    estimated_steps: int = 1                            # 预估步骤数
    required_capabilities: List[str] = field(default_factory=list)  # 推断的能力
    confidence: float = 0.5                             # 分析置信度
    pattern_hash: str = ""                              # 任务模式哈希


# ============================================================
# 任务分析器
# ============================================================

class TaskAnalyzer:
    """任务特征分析器"""
    
    def __init__(self):
        self.domain_keywords = DOMAIN_KEYWORDS
        self.complexity_low_threshold = COMPLEXITY_LOW_KEYWORDS
        self.complexity_high_threshold = COMPLEXITY_HIGH_KEYWORDS
        
        # 工作流关键词
        self.workflow_keywords = [
            "工作流", "workflow", "步骤", "step", "阶段", "phase",
            "流程", "process", "pipeline", "任务", "task"
        ]
        
        # 复杂度关键词
        self.complexity_keywords = {
            "low": [
                "读取", "列出", "显示", "查看", "获取", "打印",
                "read", "list", "show", "get", "print", "cat"
            ],
            "high": [
                "分析", "评估", "优化", "设计", "重构", "迁移",
                "analyze", "evaluate", "optimize", "design", "refactor",
                "ai", "智能", "分类", "评分", "检测", "扫描"
            ]
        }
    
    def analyze(self, task_description: str, 
                required_capabilities: List[str] = None) -> TaskFeatures:
        """
        分析任务特征
        
        Args:
            task_description: 任务描述
            required_capabilities: 显式指定的能力
        
        Returns:
            TaskFeatures: 任务特征
        """
        # 1. 基础信息
        description = task_description.strip()
        
        # 2. 提取领域关键词
        domain_keywords, detected_domains = self._extract_domain_keywords(description)
        
        # 3. 分析复杂度
        complexity = self._analyze_complexity(description, domain_keywords)
        
        # 4. 检测工作流上下文
        has_workflow, workflow_name = self._detect_workflow_context(description)
        
        # 5. 分类任务类型
        task_type = self._classify_task_type(description, detected_domains)
        
        # 6. 预估步骤数
        estimated_steps = self._estimate_steps(description, complexity)
        
        # 7. 推断能力需求
        inferred_caps = self._infer_capabilities(
            description, 
            detected_domains,
            required_capabilities
        )
        
        # 8. 计算置信度
        confidence = self._calculate_confidence(
            domain_keywords, 
            detected_domains, 
            complexity
        )
        
        # 9. 生成模式哈希
        pattern_hash = self._generate_pattern_hash(description, detected_domains)
        
        return TaskFeatures(
            description=description,
            complexity=complexity,
            domain_keywords=domain_keywords,
            detected_domains=detected_domains,
            has_workflow_context=has_workflow,
            workflow_name=workflow_name,
            task_type=task_type,
            estimated_steps=estimated_steps,
            required_capabilities=inferred_caps,
            confidence=confidence,
            pattern_hash=pattern_hash
        )
    
    def _extract_domain_keywords(self, description: str) -> tuple:
        """提取领域关键词"""
        found_keywords = []
        detected_domains = []
        
        desc_lower = description.lower()
        
        for domain, keywords in self.domain_keywords.items():
            for keyword in keywords:
                if keyword.lower() in desc_lower:
                    found_keywords.append(keyword)
                    if domain not in detected_domains:
                        detected_domains.append(domain)
        
        return found_keywords, detected_domains
    
    def _analyze_complexity(self, description: str, 
                           domain_keywords: List[str]) -> str:
        """
        分析任务复杂度
        
        规则:
        - 低: 单步操作、无领域关键词、简单动词
        - 中: 多步操作、有领域关键词、需要上下文
        - 高: AI分析、复杂逻辑、多领域交叉
        """
        # 关键词数量
        keyword_count = len(domain_keywords)
        
        # 检查低复杂度关键词
        low_keywords = sum(1 for k in self.complexity_keywords["low"] 
                          if k in description.lower())
        
        # 检查高复杂度关键词
        high_keywords = sum(1 for k in self.complexity_keywords["high"] 
                           if k in description.lower())
        
        # 检查多步骤特征
        multi_step_patterns = [
            r"并\s*", r"然后", r"之后", r"接着",  # 中文连接词
            r"\s+and\s+", r"\s+then\s+", r"\s+after\s+",  # 英文连接词
            r"步骤", r"step", r"阶段", r"phase"
        ]
        has_multi_step = any(re.search(p, description, re.IGNORECASE) 
                            for p in multi_step_patterns)
        
        # 复杂度判断
        if high_keywords >= 2 or keyword_count >= 5:
            return "high"
        elif has_multi_step or keyword_count >= 3 or high_keywords >= 1:
            return "medium"
        elif low_keywords >= 1 and keyword_count <= 2:
            return "low"
        elif keyword_count <= self.complexity_low_threshold:
            return "low"
        else:
            return "medium"
    
    def _detect_workflow_context(self, description: str) -> tuple:
        """检测工作流上下文"""
        desc_lower = description.lower()
        
        # 检查工作流关键词
        has_workflow = any(kw in desc_lower for kw in self.workflow_keywords)
        
        # 尝试提取工作流名称
        workflow_name = None
        patterns = [
            r"工作流[：:]\s*([^\s,，]+)",
            r"workflow[：:]\s*([^\s,，]+)",
            r"步骤\s*(\d+)",
            r"step\s*(\d+)"
        ]
        
        for pattern in patterns:
            match = re.search(pattern, description, re.IGNORECASE)
            if match:
                workflow_name = match.group(1)
                break
        
        return has_workflow, workflow_name
    
    def _classify_task_type(self, description: str, 
                           detected_domains: List[str]) -> str:
        """分类任务类型"""
        desc_lower = description.lower()
        
        # AI 分析任务
        if any(kw in desc_lower for kw in ["ai", "智能", "分析", "分类", "评分"]):
            return "ai_analysis"
        
        # 文件操作
        if any(kw in desc_lower for kw in ["文件", "读取", "写入", "file", "read", "write"]):
            return "file_operation"
        
        # 网络操作
        if any(kw in desc_lower for kw in ["url", "http", "网站", "域名", "下载"]):
            return "network_operation"
        
        # 安全扫描
        if any(kw in desc_lower for kw in ["扫描", "检测", "端口", "凭证", "安全"]):
            return "security_scan"
        
        # 数据处理
        if any(kw in desc_lower for kw in ["解析", "转换", "处理", "parse", "process"]):
            return "data_processing"
        
        # CLI 执行
        if any(kw in desc_lower for kw in ["执行", "命令", "终端", "execute", "cli", "shell"]):
            return "cli_execution"
        
        # 根据领域推断
        if detected_domains:
            return f"{detected_domains[0]}_task"
        
        return "generic"
    
    def _estimate_steps(self, description: str, complexity: str) -> int:
        """预估步骤数"""
        # 基于复杂度的基础步骤
        base_steps = {
            "low": 1,
            "medium": 2,
            "high": 4
        }
        
        # 检查连接词数量
        connectors = ["并", "然后", "之后", "and", "then", "after"]
        connector_count = sum(1 for c in connectors if c in description.lower())
        
        # 额外步骤
        extra_steps = min(connector_count, 3)
        
        return base_steps.get(complexity, 2) + extra_steps
    
    def _infer_capabilities(self, description: str,
                           detected_domains: List[str],
                           explicit_caps: List[str] = None) -> List[str]:
        """推断能力需求"""
        capabilities = set(explicit_caps or [])
        
        # 根据领域推断能力
        domain_to_capability = {
            "date_parsing": ["cli_execution", "file_operations"],
            "dns_resolution": ["cli_execution", "network_operation"],
            "port_scanning": ["security", "cli_execution"],
            "url_analysis": ["web_research", "data_analysis"],
            "credential_detection": ["security", "cli_execution"],
            "file_processing": ["file_operations"],
            "ai_analysis": ["data_analysis", "document_processing"]
        }
        
        for domain in detected_domains:
            if domain in domain_to_capability:
                capabilities.update(domain_to_capability[domain])
        
        # 根据关键词推断
        desc_lower = description.lower()
        
        if any(kw in desc_lower for kw in ["终端", "命令", "cli", "shell"]):
            capabilities.add("cli_execution")
        
        if any(kw in desc_lower for kw in ["文件", "file", "读取", "写入"]):
            capabilities.add("file_operations")
        
        if any(kw in desc_lower for kw in ["网络", "web", "http", "url"]):
            capabilities.add("web_research")
        
        if any(kw in desc_lower for kw in ["分析", "数据", "统计"]):
            capabilities.add("data_analysis")
        
        if any(kw in desc_lower for kw in ["安全", "扫描", "检测"]):
            capabilities.add("security")
        
        return list(capabilities)
    
    def _calculate_confidence(self, domain_keywords: List[str],
                             detected_domains: List[str],
                             complexity: str) -> float:
        """计算分析置信度"""
        confidence = 0.5
        
        # 有关键词 +0.2
        if domain_keywords:
            confidence += 0.2
        
        # 检测到领域 +0.1
        if detected_domains:
            confidence += 0.1
        
        # 单一领域 +0.1（更确定）
        if len(detected_domains) == 1:
            confidence += 0.1
        
        # 低复杂度更确定 +0.1
        if complexity == "low":
            confidence += 0.1
        
        # 高复杂度不太确定 -0.1
        if complexity == "high":
            confidence -= 0.1
        
        return min(1.0, max(0.0, confidence))
    
    def _generate_pattern_hash(self, description: str,
                               detected_domains: List[str]) -> str:
        """生成任务模式哈希（用于识别相似任务）"""
        # 提取关键特征
        features = []
        
        # 领域
        if detected_domains:
            features.append(",".join(sorted(detected_domains)))
        
        # 动词（简化）
        verbs = re.findall(r"[\u4e00-\u9fa5]+", description)[:3]  # 前3个中文词
        if verbs:
            features.append(",".join(verbs))
        
        # 生成哈希
        feature_str = "|".join(features)
        return hashlib.md5(feature_str.encode()).hexdigest()[:16]
    
    def get_strategy_hint(self, features: TaskFeatures) -> Dict:
        """
        根据任务特征给出策略建议
        
        Returns:
            Dict: 策略建议
        """
        hint = {
            "recommended_strategy": None,
            "should_create_specialist": False,
            "reason": ""
        }
        
        # 低复杂度 + 简单类型 → REUSE 通用
        if features.complexity == "low" and features.task_type in ["file_operation", "cli_execution"]:
            hint["recommended_strategy"] = "reuse"
            hint["reason"] = "低复杂度任务，建议复用通用 Agent"
        
        # 单一领域 + 高置信度 → 查找专家
        elif len(features.detected_domains) == 1 and features.confidence >= 0.7:
            hint["recommended_strategy"] = "reuse_specialist"
            hint["should_create_specialist"] = True
            hint["reason"] = f"单一领域任务 ({features.detected_domains[0]})，建议使用专家 Agent"
        
        # 多领域 + 高复杂度 → GENERATE
        elif len(features.detected_domains) > 2 and features.complexity == "high":
            hint["recommended_strategy"] = "generate"
            hint["reason"] = "多领域交叉的复杂任务，建议生成专用 Agent"
        
        # 工作流任务 → 创建专家
        elif features.has_workflow_context:
            hint["recommended_strategy"] = "borrow"
            hint["should_create_specialist"] = True
            hint["reason"] = "工作流任务，建议创建专用 Agent"
        
        # 默认 → BORROW
        else:
            hint["recommended_strategy"] = "borrow"
            hint["reason"] = "中等复杂度任务，建议借用配置"
        
        return hint


# ============================================================
# 全局实例
# ============================================================

task_analyzer = TaskAnalyzer()


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    print("[*] 测试 TaskAnalyzer...")
    
    test_cases = [
        "读取文件 /etc/passwd 并显示内容",
        "解析日期范围 20260411 到 20260415 并生成日期列表文件",
        "使用 AI 分析所有 JSON 数据中的 URL 并分类",
        "执行 masscan 端口扫描，IP 列表位于 /tmp/scan_ips.txt",
        "检测代码中的敏感凭证泄露",
        "工作流: 资产收集流程 步骤 1.1 解析日期范围",
    ]
    
    for desc in test_cases:
        print(f"\n{'='*60}")
        print(f"任务: {desc}")
        
        features = task_analyzer.analyze(desc)
        hint = task_analyzer.get_strategy_hint(features)
        
        print(f"复杂度: {features.complexity}")
        print(f"领域: {features.detected_domains}")
        print(f"类型: {features.task_type}")
        print(f"置信度: {features.confidence:.2f}")
        print(f"预估步骤: {features.estimated_steps}")
        print(f"推荐策略: {hint['recommended_strategy']}")
        print(f"原因: {hint['reason']}")
        print(f"创建专家: {hint['should_create_specialist']}")
    
    print(f"\n{'='*60}")
    print("[✓] TaskAnalyzer 测试完成")