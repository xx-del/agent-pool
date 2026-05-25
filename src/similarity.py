#!/usr/bin/env python3
"""
Agent Pool - 多维度相似度计算模块

实现四维度相似度计算：
- 角色相似度（权重 0.35）
- 经验相似度（权重 0.30）
- 人格相似度（权重 0.15）
- 能力相似度（权重 0.20）
"""

import json
import numpy as np
from typing import Dict, List, Any, Optional

from database import db_cursor
from embedding import get_embedding, cosine_similarity
from constants import ROLE_COMPATIBILITY, PERSONALITY_FIT, MATCH_WEIGHTS, MATCH_THRESHOLDS


class SimilarityCalculator:
    """多维度相似度计算器"""
    
    # ============================================================
    # 角色相似度
    # ============================================================
    
    @staticmethod
    def calc_role_similarity(task_role: str, agent_role: str) -> float:
        """
        计算角色相似度
        
        Args:
            task_role: 任务所需角色
            agent_role: Agent 角色
        
        Returns:
            float: 相似度 (0.0 - 1.0)
        """
        if not task_role or not agent_role:
            return 0.3  # 默认值
        
        # 查表
        compatibility = ROLE_COMPATIBILITY.get(task_role, {})
        return compatibility.get(agent_role, 0.3)
    
    # ============================================================
    # 经验相似度
    # ============================================================
    
    @staticmethod
    def calc_experience_similarity(task_type: str, agent: Dict) -> float:
        """
        计算经验相似度
        
        Args:
            task_type: 任务类型
            agent: Agent 数据（包含 experience 字段）
        
        Returns:
            float: 相似度 (0.0 - 1.0)
        """
        experience = agent.get("experience", {})
        
        # 1. 检查是否成功过该类型任务
        task_counts = experience.get("task_type_counts", {})
        if task_type in task_counts:
            count = task_counts[task_type]
            # 成功次数越多，分数越高
            # 基础 0.5，每次成功 +0.1，最高 1.0
            return min(0.5 + count * 0.1, 1.0)
        
        # 2. 检查相似任务类型（向量相似度）
        successful_types = experience.get("successful_task_types", [])
        if successful_types:
            # 计算任务类型与成功类型的相似度
            task_vec = get_embedding(task_type)
            
            max_sim = 0.0
            for successful_type in successful_types:
                type_vec = get_embedding(successful_type)
                sim = cosine_similarity(task_vec, type_vec)
                max_sim = max(max_sim, sim)
            
            # 取最高相似度
            return max_sim
        
        # 3. 无经验数据
        return 0.3
    
    # ============================================================
    # 人格相似度
    # ============================================================
    
    @staticmethod
    def calc_personality_similarity(task_style: str, agent_personality: str) -> float:
        """
        计算人格相似度
        
        Args:
            task_style: 任务风格要求
            agent_personality: Agent 人格
        
        Returns:
            float: 相似度 (0.0 - 1.0)
        """
        if not task_style or not agent_personality:
            return 0.5  # 默认值
        
        # 查表
        fit = PERSONALITY_FIT.get(task_style, {})
        return fit.get(agent_personality, 0.5)
    
    # ============================================================
    # 能力相似度
    # ============================================================
    
    @staticmethod
    def calc_capability_similarity(required_caps: List[str], agent_caps: List[str]) -> float:
        """
        计算能力相似度（Jaccard 相似度）
        
        Args:
            required_caps: 所需能力
            agent_caps: Agent 能力
        
        Returns:
            float: 相似度 (0.0 - 1.0)
        """
        if not required_caps:
            return 0.5  # 无要求时返回中等分数
        
        if not agent_caps:
            return 0.0
        
        required_set = set(required_caps)
        agent_set = set(agent_caps)
        
        # Jaccard 相似度
        intersection = len(required_set & agent_set)
        union = len(required_set | agent_set)
        
        if union == 0:
            return 0.0
        
        return intersection / union
    
    # ============================================================
    # 综合相似度
    # ============================================================
    
    def calc_total_similarity(self, task: Dict, agent: Dict,
                               weights: Dict[str, float] = None) -> Dict[str, float]:
        """
        计算综合相似度
        
        Args:
            task: 任务特征（role, type, style, required_capabilities）
            agent: Agent 数据
            weights: 权重配置
        
        Returns:
            Dict: 包含各维度相似度和总分
        """
        # 默认权重
        W = weights or {
            "role": 0.35,
            "experience": 0.30,
            "personality": 0.15,
            "capability": 0.20
        }
        
        # 提取任务特征
        task_role = task.get("role", "executor")
        task_type = task.get("type", "general")
        task_style = task.get("style", "detailed")
        required_caps = task.get("required_capabilities", [])
        
        # 提取 Agent 特征
        identity = agent.get("identity", {})
        agent_role = identity.get("role", "executor")
        agent_personality = identity.get("personality", "balanced")
        
        capabilities = agent.get("capabilities", {})
        if isinstance(capabilities, list):
            agent_caps = capabilities
        else:
            agent_caps = capabilities.get("primary", [])
        
        # 各维度相似度
        s_role = self.calc_role_similarity(task_role, agent_role)
        s_exp = self.calc_experience_similarity(task_type, agent)
        s_personality = self.calc_personality_similarity(task_style, agent_personality)
        s_cap = self.calc_capability_similarity(required_caps, agent_caps)
        
        # 加权求和
        total = (
            s_role * W["role"] +
            s_exp * W["experience"] +
            s_personality * W["personality"] +
            s_cap * W["capability"]
        )
        
        return {
            "total": total,
            "role": s_role,
            "experience": s_exp,
            "personality": s_personality,
            "capability": s_cap,
            "weights": W
        }
    
    # ============================================================
    # 自适应阈值
    # ============================================================
    
    @staticmethod
    def get_adaptive_thresholds(complexity: str) -> Dict[str, float]:
        """
        根据任务复杂度调整阈值
        
        Args:
            complexity: 任务复杂度 (low/medium/high)
        
        Returns:
            Dict: 阈值配置
        """
        THRESHOLDS = {
            "low": {"reuse": 0.70, "borrow": 0.50},
            "medium": {"reuse": 0.75, "borrow": 0.55},
            "high": {"reuse": 0.80, "borrow": 0.60}
        }
        return THRESHOLDS.get(complexity, THRESHOLDS["medium"])


# 全局实例
similarity_calculator = SimilarityCalculator()


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    print("[*] 测试相似度计算模块...\n")
    
    # 测试角色相似度
    print("[1] 角色相似度测试:")
    test_cases = [
        ("researcher", "researcher"),
        ("researcher", "analyst"),
        ("researcher", "executor"),
        ("developer", "tester"),
        ("developer", "developer")
    ]
    
    for task_role, agent_role in test_cases:
        sim = SimilarityCalculator.calc_role_similarity(task_role, agent_role)
        print(f"  {task_role} -> {agent_role}: {sim:.2f}")
    
    # 测试人格相似度
    print("\n[2] 人格相似度测试:")
    test_cases = [
        ("detailed", "rigorous"),
        ("detailed", "innovative"),
        ("creative", "innovative"),
        ("safe", "conservative")
    ]
    
    for task_style, agent_personality in test_cases:
        sim = SimilarityCalculator.calc_personality_similarity(task_style, agent_personality)
        print(f"  {task_style} -> {agent_personality}: {sim:.2f}")
    
    # 测试能力相似度
    print("\n[3] 能力相似度测试:")
    test_cases = [
        (["web_research", "data_analysis"], ["web_research", "data_analysis", "report_writing"]),
        (["cli_execution"], ["web_research"]),
        (["web_research"], [])
    ]
    
    for required, agent in test_cases:
        sim = SimilarityCalculator.calc_capability_similarity(required, agent)
        print(f"  {required} -> {agent}: {sim:.2f}")
    
    # 测试综合相似度
    print("\n[4] 综合相似度测试:")
    task = {
        "role": "researcher",
        "type": "web_scraping",
        "style": "detailed",
        "required_capabilities": ["web_research", "data_analysis"]
    }
    
    agent = {
        "identity": {
            "role": "researcher",
            "personality": "rigorous"
        },
        "capabilities": {
            "primary": ["web_research", "data_analysis", "report_writing"]
        },
        "experience": {
            "task_type_counts": {"web_scraping": 3, "data_cleaning": 2},
            "successful_task_types": ["web_scraping", "data_cleaning"]
        }
    }
    
    result = similarity_calculator.calc_total_similarity(task, agent)
    print(f"  总分: {result['total']:.4f}")
    print(f"  角色: {result['role']:.2f} (权重 {result['weights']['role']})")
    print(f"  经验: {result['experience']:.2f} (权重 {result['weights']['experience']})")
    print(f"  人格: {result['personality']:.2f} (权重 {result['weights']['personality']})")
    print(f"  能力: {result['capability']:.2f} (权重 {result['weights']['capability']})")
    
    # 测试自适应阈值
    print("\n[5] 自适应阈值测试:")
    for complexity in ["low", "medium", "high"]:
        thresholds = SimilarityCalculator.get_adaptive_thresholds(complexity)
        print(f"  {complexity}: REUSE={thresholds['reuse']}, BORROW={thresholds['borrow']}")
    
    print("\n[✓] 测试完成")
