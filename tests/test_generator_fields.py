#!/usr/bin/env python3
"""
测试 - generator 字段补全机制
验证新生成的 Agent 字段不代码填充，由主 Agent 查表推断
"""
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import pytest


class TestGeneratorFields:
    """Task 3: generator 不代码填充字段"""

    def test_new_agent_personality_is_none(self):
        """新 Agent 的 personality 为 None"""
        from generator import Generator
        gen = Generator()
        config = gen.generate("测试任务")
        assert config["personality"] is None, "personality 不应代码填充"
        assert config["style"] is None, "style 不应代码填充"
        assert config["values"] is None, "values 不应代码填充"

    def test_new_agent_has_field_prompts(self):
        """新 Agent 的 field_prompts 包含结构化数据"""
        from generator import Generator
        gen = Generator()
        config = gen.generate("测试任务")
        fp = json.loads(config["field_prompts"])
        assert "personality" in fp
        assert "style" in fp
        assert "values" in fp

    def test_field_prompts_has_options(self):
        """field_prompts 包含自然语言指导"""
        from generator import Generator
        gen = Generator()
        config = gen.generate("测试任务")
        fp = json.loads(config["field_prompts"])
        assert "personality" in fp
        assert isinstance(fp["personality"], str)
        assert "thorough" in fp["personality"] or "concise" in fp["personality"]
