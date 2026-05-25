#!/usr/bin/env python3
"""
Agent Pool - 模板系统

提供：
- 角色模板（researcher, analyst, developer, executor, tester）
- 人格模板（detailed, concise, rigorous, creative, balanced）
- 风格模板
- 价值观模板
"""

import json
from typing import Dict, List, Optional
from pathlib import Path

from database import db_cursor
from constants import ROLE_COMPATIBILITY, PERSONALITY_FIT


# ============================================================
# 角色模板
# ============================================================

ROLE_TEMPLATES = {
    "researcher": {
        "description": "专注信息收集、整理和分析的研究型 Agent",
        "capabilities": ["web_search", "content_extraction", "summarization", "analysis"],
        "personality": "rigorous",
        "style": "detailed",
        "values": ["accuracy", "completeness", "objectivity"],
        "keywords": ["research", "investigate", "gather", "analyze", "collect", "find"]
    },
    
    "analyst": {
        "description": "专注数据分析和洞察发现的分析型 Agent",
        "capabilities": ["data_analysis", "visualization", "pattern_recognition", "report_writing"],
        "personality": "rigorous",
        "style": "detailed",
        "values": ["precision", "insight", "clarity"],
        "keywords": ["analyze", "data", "metrics", "insights", "trends", "patterns"]
    },
    
    "developer": {
        "description": "专注代码编写和系统开发的开发型 Agent",
        "capabilities": ["code_generation", "debugging", "testing", "documentation"],
        "personality": "creative",
        "style": "detailed",
        "values": ["efficiency", "maintainability", "best_practices"],
        "keywords": ["develop", "code", "implement", "build", "create", "program"]
    },
    
    "executor": {
        "description": "专注任务执行和操作的实施型 Agent",
        "capabilities": ["task_execution", "file_operations", "cli_operations", "automation"],
        "personality": "balanced",
        "style": "concise",
        "values": ["reliability", "efficiency", "completion"],
        "keywords": ["execute", "run", "perform", "implement", "apply", "do"]
    },
    
    "tester": {
        "description": "专注测试和质量保障的测试型 Agent",
        "capabilities": ["testing", "validation", "debugging", "quality_assurance"],
        "personality": "rigorous",
        "style": "detailed",
        "values": ["thoroughness", "accuracy", "coverage"],
        "keywords": ["test", "validate", "verify", "check", "qa", "debug"]
    },
    
    "coordinator": {
        "description": "专注任务协调和资源调度的协调型 Agent",
        "capabilities": ["task_coordination", "resource_management", "communication", "planning"],
        "personality": "balanced",
        "style": "detailed",
        "values": ["collaboration", "efficiency", "communication"],
        "keywords": ["coordinate", "manage", "organize", "schedule", "assign", "delegate"]
    }
}


# ============================================================
# 人格模板
# ============================================================

PERSONALITY_TEMPLATES = {
    "detailed": {
        "description": "详尽细致，注重细节",
        "traits": {
            "verbosity": "high",
            "precision": "high",
            "exploration": "medium"
        },
        "strengths": ["thoroughness", "completeness", "accuracy"],
        "weaknesses": ["speed", "brevity"],
        "best_for": ["research", "analysis", "documentation"]
    },
    
    "concise": {
        "description": "简洁高效，直击要害",
        "traits": {
            "verbosity": "low",
            "precision": "medium",
            "exploration": "low"
        },
        "strengths": ["speed", "efficiency", "clarity"],
        "weaknesses": ["depth", "completeness"],
        "best_for": ["execution", "quick_tasks", "summaries"]
    },
    
    "rigorous": {
        "description": "严谨求实，逻辑严密",
        "traits": {
            "verbosity": "medium",
            "precision": "very_high",
            "exploration": "medium"
        },
        "strengths": ["accuracy", "validity", "reliability"],
        "weaknesses": ["creativity", "flexibility"],
        "best_for": ["testing", "validation", "quality_assurance"]
    },
    
    "creative": {
        "description": "创新探索，灵活应变",
        "traits": {
            "verbosity": "medium",
            "precision": "medium",
            "exploration": "high"
        },
        "strengths": ["innovation", "adaptability", "problem_solving"],
        "weaknesses": ["consistency", "predictability"],
        "best_for": ["development", "design", "brainstorming"]
    },
    
    "balanced": {
        "description": "平衡稳健，适应性强",
        "traits": {
            "verbosity": "medium",
            "precision": "medium",
            "exploration": "medium"
        },
        "strengths": ["adaptability", "versatility", "stability"],
        "weaknesses": ["specialization"],
        "best_for": ["general_tasks", "coordination", "management"]
    }
}


# ============================================================
# 模板管理器
# ============================================================

class TemplateManager:
    """模板管理器"""
    
    def __init__(self):
        self.role_templates = ROLE_TEMPLATES
        self.personality_templates = PERSONALITY_TEMPLATES
        self.role_compatibility = ROLE_COMPATIBILITY
        self.personality_fit = PERSONALITY_FIT
    
    # ============================================================
    # 角色模板
    # ============================================================
    
    def get_role_template(self, role: str) -> Optional[Dict]:
        """获取角色模板"""
        return self.role_templates.get(role)
    
    def list_roles(self) -> List[str]:
        """列出所有角色"""
        return list(self.role_templates.keys())
    
    def get_role_compatibility(self, role1: str, role2: str) -> float:
        """获取角色兼容性"""
        if role1 in self.role_compatibility:
            return self.role_compatibility[role1].get(role2, 0.0)
        return 0.0
    
    # ============================================================
    # 人格模板
    # ============================================================
    
    def get_personality_template(self, personality: str) -> Optional[Dict]:
        """获取人格模板"""
        return self.personality_templates.get(personality)
    
    def list_personalities(self) -> List[str]:
        """列出所有人格"""
        return list(self.personality_templates.keys())
    
    def get_personality_fit(self, p1: str, p2: str) -> float:
        """获取人格适配度"""
        if p1 in self.personality_fit:
            return self.personality_fit[p1].get(p2, 0.0)
        return 0.0
    
    # ============================================================
    # 推荐模板
    # ============================================================
    
    def recommend_template(self, task_description: str,
                          required_capabilities: List[str] = None) -> Dict:
        """
        根据任务推荐模板
        
        Args:
            task_description: 任务描述
            required_capabilities: 所需能力
        
        Returns:
            推荐的角色和人格
        """
        task_lower = task_description.lower()
        
        # 中文关键词映射
        chinese_keywords = {
            "research": ["研究", "调查", "收集", "分析", "查找", "research", "investigate", "gather", "analyze", "collect", "find"],
            "analyze": ["分析", "数据", "指标", "洞察", "趋势", "analyze", "data", "metrics", "insights", "trends"],
            "develop": ["开发", "代码", "实现", "构建", "创建", "develop", "code", "implement", "build", "create"],
            "execute": ["执行", "运行", "实施", "应用", "execute", "run", "perform", "implement", "apply"],
            "test": ["测试", "验证", "检查", "qa", "test", "validate", "verify", "check", "debug"],
            "coordinate": ["协调", "管理", "组织", "调度", "coordinate", "manage", "organize", "schedule"]
        }
        
        # 计算各角色分数
        scores = {}
        for role, template in self.role_templates.items():
            score = 0
            
            # 匹配关键词
            for kw in template["keywords"]:
                if kw in task_lower:
                    score += 1
            
            # 匹配中文关键词
            for key, cn_keywords in chinese_keywords.items():
                if any(kw in task_lower for kw in cn_keywords):
                    if key in ["research", "analyze"] and role == "researcher":
                        score += 1
                    elif key == "analyze" and role == "analyst":
                        score += 2
                    elif key == "develop" and role == "developer":
                        score += 2
                    elif key == "execute" and role == "executor":
                        score += 2
                    elif key == "test" and role == "tester":
                        score += 2
                    elif key == "coordinate" and role == "coordinator":
                        score += 2
            
            # 能力匹配
            if required_capabilities:
                cap_match = len(set(required_capabilities) & set(template["capabilities"]))
                score += cap_match * 0.5
            
            scores[role] = score
        
        # 选择最高分
        best_role = max(scores, key=scores.get)
        best_score = scores[best_role]
        
        if best_role:
            template = self.role_templates[best_role]
            return {
                "role": best_role,
                "personality": template["personality"],
                "style": template["style"],
                "capabilities": template["capabilities"],
                "values": template["values"],
                "confidence": min(best_score / 3, 1.0)  # 归一化
            }
        
        # 默认返回 executor
        return {
            "role": "executor",
            "personality": "balanced",
            "style": "concise",
            "capabilities": ["task_execution"],
            "values": ["reliability"],
            "confidence": 0.0
        }
    
    # ============================================================
    # 应用模板
    # ============================================================
    
    def apply_template(self, agent_id: str, role: str,
                      personality_override: str = None) -> Dict:
        """
        应用模板到 Agent
        
        Args:
            agent_id: Agent ID
            role: 角色名称
            personality_override: 人格覆盖
        
        Returns:
            应用结果
        """
        template = self.get_role_template(role)
        if not template:
            return {"success": False, "message": f"角色模板不存在: {role}"}
        
        personality = personality_override or template["personality"]
        
        # 写入数据库
        with db_cursor() as cursor:
            cursor.execute("""
                INSERT OR REPLACE INTO agent_identity
                (agent_id, role, personality, agent_values, style, updated_at)
                VALUES (?, ?, ?, ?, ?, datetime('now'))
            """, (
                agent_id,
                role,
                personality,
                json.dumps(template["values"]),
                template["style"]
            ))
        
        return {
            "success": True,
            "agent_id": agent_id,
            "role": role,
            "personality": personality,
            "capabilities": template["capabilities"],
            "values": template["values"]
        }


# 全局实例
template_manager = TemplateManager()


if __name__ == "__main__":
    print("[*] 测试模板系统...\n")
    
    # 列出角色
    print("可用角色:")
    for role in template_manager.list_roles():
        template = template_manager.get_role_template(role)
        print(f"  - {role}: {template['description']}")
    
    # 推荐模板
    print("\n推荐测试:")
    tasks = [
        "研究 AI 发展趋势",
        "分析销售数据",
        "开发一个 CLI 工具",
        "测试登录功能"
    ]
    
    for task in tasks:
        rec = template_manager.recommend_template(task)
        print(f"\n  任务: {task}")
        print(f"  → 角色: {rec['role']}")
        print(f"  → 人格: {rec['personality']}")
        print(f"  → 置信度: {rec['confidence']:.2f}")
    
    # 角色兼容性
    print("\n角色兼容性测试:")
    print(f"  researcher ↔ analyst: {template_manager.get_role_compatibility('researcher', 'analyst'):.2f}")
    print(f"  developer ↔ tester: {template_manager.get_role_compatibility('developer', 'tester'):.2f}")
    print(f"  executor ↔ researcher: {template_manager.get_role_compatibility('executor', 'researcher'):.2f}")
