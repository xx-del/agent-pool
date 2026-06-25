#!/usr/bin/env python3
"""
测试 - 新增字段的自然语言推断指导

验证 role/constraints/output_format 的提示词是自然语言文本（非代码映射）
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import pytest


class TestRoleGuidance:
    """role 推断指导（自然语言，非代码映射）"""

    def test_generate_role_guidance_returns_string(self):
        """role 指导是自然语言文本"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_role_guidance({"task_type": "security"})
        assert isinstance(result, str), "应为自然语言文本"
        assert 50 < len(result) < 1500, "字数适中"

    def test_role_guidance_reflects_task_type(self):
        """不同任务类型的指导不同"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        sec = gen.generate_role_guidance({"task_type": "security"})
        exe = gen.generate_role_guidance({"task_type": "execution"})
        assert sec != exe, "不同类型应不同指导"

    def test_role_guidance_has_no_code_mapping(self):
        """role 指导不含 task_mapping/options 等代码结构"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_role_guidance({"task_type": "security"})
        assert "task_mapping" not in result
        assert '"options"' not in result
        assert '"type"' not in result

    def test_role_guidance_teaches_inference_method(self):
        """role 指导教推断方法而非给固定值"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_role_guidance({"task_type": "security"})
        keywords = ["推断", "判断", "根据", "适合", "选择", "建议"]
        assert any(k in result for k in keywords), \
            f"应包含推理方法指导，当前文本: {result[:100]}"

    def test_role_guidance_mentions_examples(self):
        """role 指导包含判断方法示例"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_role_guidance({"task_type": "security"})
        assert "判断" in result or "匹配" in result or "推荐" in result or \
            "security_specialist" in result, "应包含角色示例"


class TestConstraintsGuidance:
    """constraints 推断指导（自然语言）"""

    def test_generate_constraints_guidance_returns_string(self):
        """constraints 指导是自然语言文本"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_constraints_guidance({"task_type": "security"})
        assert isinstance(result, str)
        assert 50 < len(result) < 1500

    def test_constraints_guidance_reflects_task_type(self):
        """不同任务类型的约束指导不同"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        sec = gen.generate_constraints_guidance({"task_type": "security"})
        dev = gen.generate_constraints_guidance({"task_type": "development"})
        assert sec != dev

    def test_constraints_guidance_has_no_code_mapping(self):
        """constraints 指导不含代码映射结构"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_constraints_guidance({"task_type": "security"})
        assert "task_mapping" not in result

    def test_constraints_guidance_teaches_inference(self):
        """constraints 指导教推断方法"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_constraints_guidance({"task_type": "security"})
        assert any(k in result for k in ["推断", "判断", "根据", "适合", "约束"])


class TestOutputFormatGuidance:
    """output_format 推断指导（自然语言）"""

    def test_generate_output_format_guidance_returns_string(self):
        """output_format 指导是自然语言文本"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_output_format_guidance({"task_type": "execution"})
        assert isinstance(result, str)
        assert 50 < len(result) < 1500

    def test_output_format_guidance_reflects_task_type(self):
        """不同任务类型的输出格式指导不同"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        sec = gen.generate_output_format_guidance({"task_type": "security"})
        exe = gen.generate_output_format_guidance({"task_type": "execution"})
        assert sec != exe

    def test_output_format_guidance_teaches_inference(self):
        """output_format 指导教推断方法"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        result = gen.generate_output_format_guidance({"task_type": "security"})
        assert any(k in result for k in ["推断", "判断", "根据", "适合", "格式"])


class TestGenerateAllPrompts:
    """generate_all_prompts 包含新的指导字段"""

    def test_all_prompts_has_three_new_fields(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        ctx = {"task_type": "security"}
        result = gen.generate_all_prompts(ctx)
        assert "role_guidance" in result
        assert "constraints_guidance" in result
        assert "output_format_guidance" in result

    def test_new_fields_are_strings(self):
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        ctx = {"task_type": "security"}
        result = gen.generate_all_prompts(ctx)
        assert isinstance(result["role_guidance"], str)
        assert isinstance(result["constraints_guidance"], str)
        assert isinstance(result["output_format_guidance"], str)

    def test_existing_fields_unchanged(self):
        """原有字段格式不变（全部为 str）"""
        from prompt_templates import PromptTemplateGenerator
        gen = PromptTemplateGenerator()
        ctx = {"task_type": "security"}
        result = gen.generate_all_prompts(ctx)
        assert "personality" in result
        assert isinstance(result["personality"], str)
        assert "thorough" in result["personality"]
