#!/usr/bin/env python3
"""
提示词模板生成器（结构化版本）

为 Agent 字段生成结构化补全提示词，使用枚举+任务映射表替代自由文本。
主 Agent 查表即可推断字段值，无需 LLM 自由发挥。
"""

import json
from typing import Dict, Optional, Any, List
from datetime import datetime


# ============================================================
# Personality 结构化定义
# ============================================================

PERSONALITY_OPTIONS = ["thorough", "concise", "rigorous", "creative", "balanced"]

PERSONALITY_TASK_MAPPING = {
    "security": "thorough",
    "vulnerability_scan": "thorough",
    "credential_detection": "rigorous",
    "execution": "concise",
    "cli_execution": "concise",
    "data_analysis": "rigorous",
    "research": "thorough",
    "development": "creative",
    "testing": "rigorous",
    "monitoring": "concise",
}

PERSONALITY_DEFAULT = "balanced"

PERSONALITY_DESCRIPTIONS = {
    "thorough": "深入探索，不放过任何细节，适合安全审计/研究类任务",
    "concise": "快速响应，优先解决核心问题，适合执行类任务",
    "rigorous": "注重逻辑严密性，每个结论都要有依据，适合检测/分析类任务",
    "creative": "敢于尝试新方法，不怕失败，适合设计开发类任务",
    "balanced": "根据具体情况灵活调整",
}


# ============================================================
# Style 结构化定义
# ============================================================

STYLE_OPTIONS = ["detailed", "concise", "structured", "dialogue"]

STYLE_TASK_MAPPING = {
    "security": "structured",
    "research": "detailed",
    "execution": "concise",
    "cli_execution": "concise",
    "data_analysis": "structured",
    "report": "detailed",
    "monitoring": "concise",
    "development": "detailed",
}

STYLE_DEFAULT = "detailed"


# ============================================================
# Values 结构化定义
# ============================================================

VALUES_OPTIONS = ["accuracy", "speed", "completeness", "safety", "innovation"]

VALUES_TASK_MAPPING = {
    "security": ["accuracy", "safety"],
    "vulnerability_scan": ["accuracy", "completeness"],
    "credential_detection": ["accuracy", "safety"],
    "execution": ["speed"],
    "urgent": ["speed"],
    "research": ["completeness", "accuracy"],
    "development": ["innovation", "accuracy"],
    "testing": ["accuracy", "completeness"],
    "monitoring": ["accuracy", "speed"],
}

VALUES_DEFAULT = ["accuracy", "completeness"]


# ============================================================
# 验证与推断函数
# ============================================================

def validate_field_value(field: str, value) -> Any:
    """验证字段值，无效值回退到默认

    Args:
        field: 字段名 (personality/style/values)
        value: 待验证的值

    Returns:
        有效值或默认值
    """
    if field == "personality":
        return value if value in PERSONALITY_OPTIONS else PERSONALITY_DEFAULT
    elif field == "style":
        return value if value in STYLE_OPTIONS else STYLE_DEFAULT
    elif field == "values":
        if isinstance(value, list) and all(v in VALUES_OPTIONS for v in value):
            return value
        return VALUES_DEFAULT
    return value


def infer_field_from_task(field: str, task_type: str) -> Any:
    """根据任务类型推断字段值

    Args:
        field: 字段名 (personality/style/values)
        task_type: 任务类型 (security/execution/data_analysis/...)

    Returns:
        推荐的字段值
    """
    if field == "personality":
        return PERSONALITY_TASK_MAPPING.get(task_type, PERSONALITY_DEFAULT)
    elif field == "style":
        return STYLE_TASK_MAPPING.get(task_type, STYLE_DEFAULT)
    elif field == "values":
        return VALUES_TASK_MAPPING.get(task_type, VALUES_DEFAULT)
    return None


# ============================================================
# 提示词生成器类（保持向后兼容）
# ============================================================

class PromptTemplateGenerator:
    """提示词模板生成器（结构化版本）"""

    def generate_personality_prompt(self, context: Dict) -> Dict:
        """生成 personality 补全提示词（结构化）"""
        task_type = context.get('task_type', 'general')
        recommended = infer_field_from_task('personality', task_type)

        return {
            'type': 'enum',
            'field': 'personality',
            'options': PERSONALITY_OPTIONS,
            'recommended': recommended,
            'task_mapping': PERSONALITY_TASK_MAPPING,
            'default': PERSONALITY_DEFAULT,
            'descriptions': PERSONALITY_DESCRIPTIONS,
            'generated_at': datetime.now().isoformat(),
        }

    def generate_style_prompt(self, context: Dict) -> Dict:
        """生成 style 补全提示词（结构化）"""
        task_type = context.get('task_type', 'general')
        recommended = infer_field_from_task('style', task_type)

        return {
            'type': 'enum',
            'field': 'style',
            'options': STYLE_OPTIONS,
            'recommended': recommended,
            'task_mapping': STYLE_TASK_MAPPING,
            'default': STYLE_DEFAULT,
            'generated_at': datetime.now().isoformat(),
        }

    def generate_values_prompt(self, context: Dict) -> Dict:
        """生成 values 补全提示词（结构化）"""
        task_type = context.get('task_type', 'general')
        recommended = infer_field_from_task('values', task_type)

        return {
            'type': 'enum_array',
            'field': 'values',
            'options': VALUES_OPTIONS,
            'recommended': recommended,
            'task_mapping': VALUES_TASK_MAPPING,
            'default': VALUES_DEFAULT,
            'generated_at': datetime.now().isoformat(),
        }

    def generate_all_prompts(self, context: Dict) -> Dict:
        """生成所有字段的结构化补全提示词"""
        return {
            'personality': self.generate_personality_prompt(context),
            'style': self.generate_style_prompt(context),
            'values': self.generate_values_prompt(context),
        }


# 全局实例
prompt_template_generator = PromptTemplateGenerator()
