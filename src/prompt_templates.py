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

    def generate_role_guidance(self, context: Dict) -> str:
        """生成 role 推断指导（自然语言）"""
        task_type = context.get('task_type', 'general')

        guidance_map = {
            "security":
                "根据任务类型推断 Agent 角色：\n"
                "安全检测、漏洞扫描、凭证检测类任务 → 应使用 security_specialist\n"
                "（专注安全检测，擅长漏洞识别和风险评估）\n"
                "请根据实际任务描述选择最匹配的角色，例如：\n"
                "  - 扫描端口 → security_specialist\n"
                "  - 检测凭证泄露 → security_specialist",
            "execution":
                "根据任务类型推断 Agent 角色：\n"
                "命令行执行、脚本运行、任务处理类任务 → 应使用 executor\n"
                "（快速执行者，擅长命令行操作和任务处理，注重效率）\n"
                "请根据实际任务描述选择最匹配的角色，例如：\n"
                "  - 运行命令 → executor\n"
                "  - 执行脚本 → executor",
            "research":
                "根据任务类型推断 Agent 角色：\n"
                "调研分析、信息收集、技术研究类任务 → 应使用 researcher\n"
                "（深入研究，擅长信息收集和综合分析，注重全面性）\n"
                "请根据实际任务描述选择最匹配的角色，例如：\n"
                "  - 收集域名信息 → researcher\n"
                "  - 分析漏洞情报 → researcher",
            "development":
                "根据任务类型推断 Agent 角色：\n"
                "编码开发、功能实现、系统集成类任务 → 应使用 developer\n"
                "（专注开发实现，擅长编写代码和构建功能，注重质量）\n"
                "请根据实际任务描述选择最匹配的角色。",
        }

        return guidance_map.get(task_type,
            "根据任务描述推断 Agent 角色。\n"
            "例如：执行命令类 → executor，分析调研类 → researcher，\n"
            "安全检测类 → security_specialist，开发实现类 → developer。\n"
            "请根据实际任务内容选择最匹配的角色。")

    def generate_constraints_guidance(self, context: Dict) -> str:
        """生成 constraints 推断指导（自然语言）"""
        task_type = context.get('task_type', 'general')

        guidance_map = {
            "security":
                "根据任务类型推断行为约束：\n"
                "安全检测任务应考虑以下约束：\n"
                "  - sandboxed_execution：安全检测应在沙箱环境执行\n"
                "  - read_only：检测过程不应修改目标系统\n"
                "  - no_production_write：不写入生产环境\n"
                "请根据具体任务选择 0-3 条约束。",
            "execution":
                "根据任务类型推断行为约束：\n"
                "执行类任务建议添加 require_approval 约束，\n"
                "确保执行敏感操作前需要人工确认。\n"
                "例如：删除文件 → require_approval。",
            "data_analysis":
                "根据任务类型推断行为约束：\n"
                "数据分析任务建议添加 read_only 约束，\n"
                "确保不修改原始数据。",
        }

        return guidance_map.get(task_type,
            "根据任务描述推断行为约束。\n"
            "常见约束包括：\n"
            "  - read_only：只读操作，不修改任何内容\n"
            "  - sandboxed_execution：在隔离环境执行\n"
            "  - require_approval：需要人工审批\n"
            "  - no_production_write：不写入生产环境\n"
            "请根据任务敏感度选择 0-3 条约束。")

    def generate_output_format_guidance(self, context: Dict) -> str:
        """生成 output_format 推断指导（自然语言）"""
        task_type = context.get('task_type', 'general')

        guidance_map = {
            "security":
                "根据任务类型推断输出格式：\n"
                "安全检测报告类任务 → 推荐使用 markdown_report\n"
                "（结构化报告，包含标题、表格、代码块，适合阅读和归档）\n"
                "例如：漏洞扫描结果 → markdown_report\n"
                "请根据实际输出需求选择合适的格式。",
            "execution":
                "根据任务类型推断输出格式：\n"
                "命令行执行类任务 → 推荐使用 cli_output\n"
                "（简洁的输出文本，适合终端直接查看）\n"
                "例如：命令执行结果 → cli_output\n"
                "请根据实际输出需求选择合适的格式。",
            "data_analysis":
                "根据任务类型推断输出格式：\n"
                "数据分析类任务 → 推荐使用 table_format\n"
                "（表格形式展示数据，适合对比分析和统计）\n"
                "请根据实际输出需求选择合适的格式。",
            "research":
                "根据任务类型推断输出格式：\n"
                "调研分析类任务 → 推荐使用 markdown_report\n"
                "（结构化报告，包含引用、分析和总结）\n"
                "请根据实际输出需求选择合适的格式。",
        }

        return guidance_map.get(task_type,
            "根据任务描述推断输出格式。\n"
            "常见输出格式：\n"
            "  - json_structured：结构化 JSON 数据\n"
            "  - markdown_report：Markdown 格式报告\n"
            "  - cli_output：命令行文本输出\n"
            "  - table_format：表格形式\n"
            "请根据任务输出需求选择最合适的格式。")

    def generate_all_prompts(self, context: Dict) -> Dict:
        """生成所有字段的结构化补全提示词 + 自然语言指导"""
        return {
            'personality': self.generate_personality_prompt(context),
            'style': self.generate_style_prompt(context),
            'values': self.generate_values_prompt(context),
            'role_guidance': self.generate_role_guidance(context),
            'constraints_guidance': self.generate_constraints_guidance(context),
            'output_format_guidance': self.generate_output_format_guidance(context),
        }


# 全局实例
prompt_template_generator = PromptTemplateGenerator()
