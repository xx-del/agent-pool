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

    def generate_personality_prompt(self, context: Dict) -> str:
        """生成 personality 推断指导（自然语言）"""
        task_type = context.get('task_type', 'general')

        text = (
            "personality 定义子 agent 执行任务时的性格特征，"
            "决定以什么态度处理问题。\n"
            "根据任务描述判断：\n"
            "  - 如果任务需要深入探索、不放过每个细节 → thorough\n"
            "  - 如果任务需要快速响应、优先解决核心问题 → concise\n"
            "  - 如果任务需要逻辑严密、每个结论有依据 → rigorous\n"
            "  - 如果任务需要创新方法、不怕失败 → creative\n"
            "  - 如果不确定或需要灵活应变 → balanced\n"
        )

        if task_type in ("security", "vulnerability_scan", "research"):
            text += "安全检测和研究类任务推荐 thorough（深入探索）。\n"
        elif task_type in ("execution", "cli_execution", "monitoring"):
            text += "执行类任务推荐 concise（快速响应）。\n"
        elif task_type == "data_analysis":
            text += "数据分析类任务推荐 rigorous（严谨验证）。\n"
        elif task_type == "development":
            text += "开发类任务推荐 creative（创新方法）。\n"

        text += "输出：一个英文单词，不超过 20 字节。"
        return text

    def generate_style_prompt(self, context: Dict) -> str:
        """生成 style 推断指导（自然语言）"""
        task_type = context.get('task_type', 'general')

        text = (
            "style 定义子 agent 的沟通风格，决定如何呈现过程和结果。\n"
            "根据任务描述判断：\n"
            "  - 如果任务需要详细记录过程、逐项说明 → detailed\n"
            "  - 如果任务需要简洁输出、只看结论 → concise\n"
            "  - 如果任务需要结构化报告、分门别类 → structured\n"
            "  - 如果任务需要对话式交互、逐步引导 → dialogue\n"
        )

        if task_type in ("security", "data_analysis"):
            text += "安全检测和数据分析类任务推荐 structured（结构化）。\n"
        elif task_type in ("execution", "cli_execution", "monitoring"):
            text += "执行类任务推荐 concise（简洁）。\n"
        elif task_type in ("research", "development"):
            text += "研究和开发类任务推荐 detailed（详细）。\n"

        text += "输出：一个英文单词，不超过 20 字节。"
        return text

    def generate_values_prompt(self, context: Dict) -> str:
        """生成 values 推断指导（自然语言）"""
        task_type = context.get('task_type', 'general')

        text = (
            "values 定义子 agent 的价值观优先级，决定取舍时的判断标准。\n"
            "根据任务描述判断：\n"
            "  - 如果任务要求结果精准无误 → accuracy\n"
            "  - 如果任务要求快速完成 → speed\n"
            "  - 如果任务要求全面覆盖、不遗漏 → completeness\n"
            "  - 如果任务要求安全可控、不造成损害 → safety\n"
            "  - 如果任务需要尝试新方法、探索未知 → innovation\n"
            "可选多个值，按优先级排序。\n"
        )

        if task_type in ("security", "vulnerability_scan"):
            text += "安全检测类任务推荐 accuracy, safety（精准优先，安全兜底）。\n"
        elif task_type == "credential_detection":
            text += "凭证检测类任务推荐 accuracy, safety（精准检测，安全处理）。\n"
        elif task_type in ("execution", "cli_execution", "urgent"):
            text += "执行类任务推荐 speed（速度优先）。\n"
        elif task_type in ("research",):
            text += "研究类任务推荐 completeness, accuracy（全面覆盖，精准分析）。\n"
        elif task_type == "development":
            text += "开发类任务推荐 innovation, accuracy（创新方法，确保正确）。\n"
        elif task_type in ("testing", "data_analysis"):
            text += "测试和分析类任务推荐 accuracy, completeness（精准全面）。\n"

        text += "输出：英文单词列表（逗号分隔），不超过 50 字节。"
        return text

    def generate_role_guidance(self, context: Dict) -> str:
        """生成 role 推断指导（自然语言，含字段定义+推理方法+字节限制）"""
        task_type = context.get('task_type', 'general')

        text = (
            "role 定义子 agent 的职能角色，决定以什么身份执行任务。\n"
            "根据任务描述判断：\n"
            "  - 安全检测、漏洞扫描、凭证排查 → security_specialist\n"
            "  - 命令执行、脚本运行、批量处理 → executor\n"
            "  - 信息收集、技术研究、情报分析 → researcher\n"
            "  - 编码开发、功能实现、系统构建 → developer\n"
            "  - 测试验证、缺陷发现 → tester\n"
            "  - 代码审查、质量检查 → code_reviewer\n"
            "  - 数据处理、统计分析 → data_analyst\n"
            "  - 任务协调、进度管理 → coordinator\n"
        )

        if task_type in ("security", "vulnerability_scan", "credential_detection"):
            text += "安全类任务推荐 security_specialist。\n"
        elif task_type in ("execution", "cli_execution"):
            text += "执行类任务推荐 executor。\n"
        elif task_type == "research":
            text += "研究类任务推荐 researcher。\n"
        elif task_type == "development":
            text += "开发类任务推荐 developer。\n"

        text += "输出：一个英文单词，不超过 30 字节。"
        return text

    def generate_constraints_guidance(self, context: Dict) -> str:
        """生成 constraints 推断指导（自然语言，含字段定义+推理方法+字节限制）"""
        task_type = context.get('task_type', 'general')

        text = (
            "constraints 定义子 agent 的行为边界——执行期间不能做什么。\n"
            "根据任务描述判断：\n"
            "  - 如果只查看不修改 → read_only\n"
            "  - 如果需要在隔离环境执行、不影响生产 → sandboxed_execution\n"
            "  - 如果敏感操作需要人工确认 → require_approval\n"
            "  - 如果禁止写入生产环境 → no_production_write\n"
            "  - 如果禁止网络访问（仅本地操作） → no_network_access\n"
            "  - 如果禁止写入数据库 → no_database_write\n"
            "可选多个值。\n"
        )

        if task_type in ("security", "vulnerability_scan"):
            text += "安全检测类任务推荐 sandboxed_execution, read_only（沙箱执行，只读检测）。\n"
        elif task_type == "execution":
            text += "执行类任务推荐 require_approval（敏感操作需审批）。\n"
        elif task_type == "data_analysis":
            text += "数据分析类任务推荐 read_only（只读操作）。\n"

        text += "输出：英文单词列表（逗号分隔），不超过 100 字节。"
        return text

    def generate_output_format_guidance(self, context: Dict) -> str:
        """生成 output_format 推断指导（自然语言，含字段定义+推理方法+字节限制）"""
        task_type = context.get('task_type', 'general')

        text = (
            "output_format 定义子 agent 结果的呈现格式。\n"
            "根据任务描述判断：\n"
            "  - 如果结果需要结构化报告、包含标题和表格 → markdown_report\n"
            "  - 如果结果需要程序解析、后续处理 → json_structured\n"
            "  - 如果结果只需终端查看、简洁明了 → cli_output\n"
            "  - 如果结果需要多行数据对比 → table_format\n"
            "  - 如果结果介于 CLI 和 Markdown 之间 → structured_text\n"
        )

        if task_type in ("security", "vulnerability_scan", "research"):
            text += "安全检测和研究类任务推荐 markdown_report（结构化报告）。\n"
        elif task_type in ("execution", "cli_execution"):
            text += "执行类任务推荐 cli_output（命令行输出）。\n"
        elif task_type == "data_analysis":
            text += "数据分析类任务推荐 table_format（表格形式）。\n"

        text += "输出：一个英文单词，不超过 30 字节。"
        return text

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
