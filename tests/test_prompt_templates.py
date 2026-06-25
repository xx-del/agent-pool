#!/usr/bin/env python3
"""
测试 - prompt_templates 标准化
验证枚举+任务映射表结构
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest


class TestPersonalityStructure:
    """Task 1: personality 枚举+映射表"""

    def test_personality_options_are_enum(self):
        from prompt_templates import PERSONALITY_OPTIONS
        assert isinstance(PERSONALITY_OPTIONS, list)
        assert len(PERSONALITY_OPTIONS) >= 3
        assert "thorough" in PERSONALITY_OPTIONS
        assert "concise" in PERSONALITY_OPTIONS
        assert "balanced" in PERSONALITY_OPTIONS

    def test_personality_task_mapping(self):
        from prompt_templates import PERSONALITY_TASK_MAPPING
        assert "security" in PERSONALITY_TASK_MAPPING
        assert PERSONALITY_TASK_MAPPING["security"] == "thorough"
        assert PERSONALITY_TASK_MAPPING["execution"] == "concise"

    def test_personality_has_default(self):
        from prompt_templates import PERSONALITY_DEFAULT
        assert PERSONALITY_DEFAULT == "balanced"


class TestStyleStructure:
    """Task 1: style 枚举+映射表"""

    def test_style_options_are_enum(self):
        from prompt_templates import STYLE_OPTIONS
        assert isinstance(STYLE_OPTIONS, list)
        assert len(STYLE_OPTIONS) >= 3
        assert "detailed" in STYLE_OPTIONS
        assert "concise" in STYLE_OPTIONS

    def test_style_has_default(self):
        from prompt_templates import STYLE_DEFAULT
        assert STYLE_DEFAULT == "detailed"


class TestValuesStructure:
    """Task 1: values 枚举+映射表"""

    def test_values_options_are_enum(self):
        from prompt_templates import VALUES_OPTIONS
        assert isinstance(VALUES_OPTIONS, list)
        assert "accuracy" in VALUES_OPTIONS
        assert "safety" in VALUES_OPTIONS

    def test_values_has_default(self):
        from prompt_templates import VALUES_DEFAULT
        assert len(VALUES_DEFAULT) >= 2


class TestValidateFieldValue:
    """Task 1: 字段验证"""

    def test_valid_personality_value(self):
        from prompt_templates import validate_field_value
        assert validate_field_value("personality", "thorough") == "thorough"
        assert validate_field_value("personality", "balanced") == "balanced"

    def test_invalid_personality_fallback(self):
        from prompt_templates import validate_field_value
        assert validate_field_value("personality", "invalid") == "balanced"
        assert validate_field_value("personality", None) == "balanced"

    def test_invalid_values_fallback(self):
        from prompt_templates import validate_field_value
        assert validate_field_value("values", ["invalid"]) == ["accuracy", "completeness"]
        assert validate_field_value("values", None) == ["accuracy", "completeness"]


class TestInferFieldFromTask:
    """Task 1: 任务推断"""

    def test_infer_personality_from_security(self):
        from prompt_templates import infer_field_from_task
        assert infer_field_from_task("personality", "security") == "thorough"

    def test_infer_personality_from_execution(self):
        from prompt_templates import infer_field_from_task
        assert infer_field_from_task("personality", "execution") == "concise"

    def test_infer_style_default(self):
        from prompt_templates import infer_field_from_task
        result = infer_field_from_task("style", "unknown_task")
        assert result == "detailed"

    def test_infer_values_from_security(self):
        from prompt_templates import infer_field_from_task
        result = infer_field_from_task("values", "security")
        assert "accuracy" in result
        assert "safety" in result
