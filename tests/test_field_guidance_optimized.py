#!/usr/bin/env python3
"""
测试 - 所有 6 个字段的自然语言指导（优化版）

验证：
- 所有字段返回 str（非 dict）
- 包含字段定义 + 推理方法 + 场景示例 + 输出约束
- 总字节 < 5000
"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import pytest


class TestFieldGuidanceFormat:
    """所有 6 个字段为自然语言文本"""

    def test_all_six_fields_are_strings(self):
        """generate_all_prompts 返回 6 个字符串"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        ctx = {"task_type": "security", "task_description": "执行漏洞扫描"}
        fp = gen.generate_all_prompts(ctx)
        assert len(fp) == 6, f"应有 6 个字段, 当前 {len(fp)}"
        for k, v in fp.items():
            assert isinstance(v, str), f"{k} 应为字符串, 当前 {type(v).__name__}"

    def test_total_bytes_under_5000(self):
        """整个 field_prompts 不超过 5000 字节"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        ctx = {"task_type": "security", "task_description": "执行漏洞扫描"}
        fp = gen.generate_all_prompts(ctx)
        total = sum(len(json.dumps(v, ensure_ascii=False).encode('utf-8')) for v in fp.values())
        assert total < 5000, f"总字节 {total} 超过 5000"


class TestPersonalityGuidance:
    """personality 指导验证"""

    def test_has_field_definition(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_personality_prompt({"task_type": "security"})
        assert isinstance(result, str)
        assert any(k in result for k in ["personality", "性格", "态度", "定义"])

    def test_has_reasoning_method(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_personality_prompt({"task_type": "security"})
        assert "如果" in result or "则" in result or "判断" in result or "推断" in result

    def test_has_scenario_examples(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_personality_prompt({"task_type": "security"})
        assert "thorough" in result or "concise" in result or "rigorous" in result

    def test_has_output_constraint(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_personality_prompt({"task_type": "security"})
        assert any(k in result for k in ["字节", "字符", "字数", "不超过"])

    def test_no_code_mapping(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_personality_prompt({"task_type": "security"})
        assert "task_mapping" not in result
        assert '"options"' not in result
        assert '"type"' not in result


class TestStyleGuidance:
    """style 指导验证"""

    def test_has_field_definition(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_style_prompt({"task_type": "security"})
        assert isinstance(result, str)
        assert any(k in result for k in ["style", "风格", "沟通"])

    def test_has_reasoning_method(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_style_prompt({"task_type": "security"})
        assert "如果" in result or "则" in result or "判断" in result

    def test_has_scenario_examples(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_style_prompt({"task_type": "security"})
        assert "structured" in result or "detailed" in result or "concise" in result

    def test_has_output_constraint(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_style_prompt({"task_type": "security"})
        assert any(k in result for k in ["字节", "字符", "字数", "不超过"])

    def test_no_code_mapping(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_style_prompt({"task_type": "security"})
        assert "task_mapping" not in result


class TestValuesGuidance:
    """values 指导验证"""

    def test_has_field_definition(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_values_prompt({"task_type": "security"})
        assert isinstance(result, str)
        assert any(k in result for k in ["values", "价值观", "价值", "优先级", "取舍"])

    def test_has_reasoning_method(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_values_prompt({"task_type": "security"})
        assert "如果" in result or "则" in result or "判断" in result

    def test_has_scenario_examples(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_values_prompt({"task_type": "security"})
        assert "accuracy" in result or "safety" in result or "speed" in result

    def test_has_output_constraint(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_values_prompt({"task_type": "security"})
        assert any(k in result for k in ["字节", "字符", "字数", "不超过"])

    def test_no_code_mapping(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_values_prompt({"task_type": "security"})
        assert "task_mapping" not in result


class TestRoleGuidance:
    """role 指导验证"""

    def test_has_field_definition(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_role_guidance({"task_type": "security"})
        assert isinstance(result, str)
        assert any(k in result for k in ["role", "角色", "职能"])

    def test_has_reasoning_method(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_role_guidance({"task_type": "security"})
        assert "如果" in result or "则" in result or "判断" in result

    def test_has_scenario_examples(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_role_guidance({"task_type": "security"})
        assert "security_specialist" in result or "executor" in result

    def test_has_output_constraint(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_role_guidance({"task_type": "security"})
        assert any(k in result for k in ["字节", "字符", "字数", "不超过"])

    def test_no_code_mapping(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_role_guidance({"task_type": "security"})
        assert "task_mapping" not in result


class TestConstraintsGuidance:
    """constraints 指导验证"""

    def test_has_field_definition(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_constraints_guidance({"task_type": "security"})
        assert isinstance(result, str)
        assert any(k in result for k in ["constraints", "约束", "边界", "不能"])

    def test_has_reasoning_method(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_constraints_guidance({"task_type": "security"})
        assert "如果" in result or "则" in result or "判断" in result

    def test_has_scenario_examples(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_constraints_guidance({"task_type": "security"})
        assert "sandboxed" in result or "read_only" in result

    def test_has_output_constraint(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_constraints_guidance({"task_type": "security"})
        assert any(k in result for k in ["字节", "字符", "字数", "不超过"])

    def test_no_code_mapping(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_constraints_guidance({"task_type": "security"})
        assert "task_mapping" not in result


class TestOutputFormatGuidance:
    """output_format 指导验证"""

    def test_has_field_definition(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_output_format_guidance({"task_type": "security"})
        assert isinstance(result, str)
        assert any(k in result for k in ["output", "输出", "格式"])

    def test_has_reasoning_method(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_output_format_guidance({"task_type": "security"})
        assert "如果" in result or "则" in result or "判断" in result

    def test_has_scenario_examples(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_output_format_guidance({"task_type": "security"})
        assert "markdown" in result or "report" in result or "json" in result

    def test_has_output_constraint(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_output_format_guidance({"task_type": "security"})
        assert any(k in result for k in ["字节", "字符", "字数", "不超过"])

    def test_no_code_mapping(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_output_format_guidance({"task_type": "security"})
        assert "task_mapping" not in result


class TestTaskTypeVariation:
    """不同任务类型生成不同指导"""

    def test_security_and_execution_personality_differ(self):
        """security 和 execution 的 personality 指导不同"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        sec = gen.generate_personality_prompt({"task_type": "security"})
        exe = gen.generate_personality_prompt({"task_type": "execution"})
        assert sec != exe, "不同类型应有不同的推荐"

    def test_security_and_execution_role_differ(self):
        """security 和 execution 的 role 指导不同"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        sec = gen.generate_role_guidance({"task_type": "security"})
        exe = gen.generate_role_guidance({"task_type": "execution"})
        assert sec != exe
