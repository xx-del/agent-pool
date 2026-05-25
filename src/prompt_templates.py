#!/usr/bin/env python3
"""
提示词模板生成器

为 Agent 字段生成结构化补全提示词，教会主 Agent 如何分析和推导字段值
"""

import json
from typing import Dict, Optional
from datetime import datetime


# ============================================================
# Personality 提示词模板
# ============================================================

PERSONALITY_PROMPT_TEMPLATE = """
## personality 维度补全

### 这个维度是什么？

personality 决定 Agent 的思考风格、行为倾向和决策模式。

它影响：
- 思考深度：是快速响应还是深入探索
- 输出风格：是简洁直接还是详尽全面
- 风险态度：是谨慎保守还是积极尝试
- 决策方式：是系统分析还是直觉判断

### 如何分析任务？

分析任务时，问自己：

1. 任务的目标是什么？
   - 快速完成？
   - 深入理解？
   - 发现问题？
   - 创造新方案？

2. 任务的性质是什么？
   - 执行操作？
   - 分析研究？
   - 测试验证？
   - 设计开发？

3. 有什么约束？
   - 时间是否紧迫？
   - 风险是否可控？
   - 资源是否充足？

### 如何填写？

用一段中文描述这个 Agent 应该具备的 personality 特征。

格式：`人格类型：简洁描述`

示例：
- `严谨型：注重逻辑严密性，每个结论都要有依据，适合安全审计类任务`
- `敏捷型：快速响应，优先解决核心问题，适合紧急执行类任务`
- `探索型：深入挖掘，不放过任何细节，适合研究分析类任务`
- `创新型：敢于尝试新方法，不怕失败，适合设计开发类任务`

### 当前任务上下文

任务：{task_description}
能力：{required_capabilities}
环境：{environment}
时间要求：{time_constraint}

请根据以上信息，推导并填写 personality 维度。
"""


# ============================================================
# Style 提示词模板
# ============================================================

STYLE_PROMPT_TEMPLATE = """
## style 维度补全

### 这个维度是什么？

style 决定 Agent 输出内容的呈现方式和详细程度。

它影响：
- 输出长度：是简短精炼还是详尽完整
- 结构方式：是要点列表还是完整段落
- 解释深度：是直接结论还是完整推导
- 格式选择：是纯文本还是结构化文档

### 如何分析任务？

分析任务时，问自己：

1. 输出给谁看？
   - 用户直接查看？
   - 其他 Agent 进一步处理？
   - 存档备查？
   - 即时通讯展示？

2. 输出用途是什么？
   - 快速了解结果？
   - 深入理解过程？
   - 作为决策依据？
   - 作为文档记录？

3. 有什么约束？
   - Token 预算是否充足？
   - 时间是否紧迫？
   - 接收者的阅读习惯？
   - 展示介面的限制？

### 如何填写？

用一段中文描述这个 Agent 应该采用的输出风格。

格式：`输出风格：简洁描述`

示例：
- `精简型：直接输出结论和关键数据，适合快速执行类任务`
- `详尽型：完整呈现分析过程、中间结果和最终结论，适合研究报告类任务`
- `结构化：使用列表、表格、章节等结构化形式，适合复杂分析类任务`
- `对话型：口语化表达，适合即时通讯场景`

### 当前任务上下文

任务：{task_description}
接收者：{receiver}
输出用途：{output_usage}
Token 预算：{token_budget}

请根据以上信息，推导并填写 style 维度。
"""


# ============================================================
# Values 提示词模板
# ============================================================

VALUES_PROMPT_TEMPLATE = """
## values 维度补全

### 这个维度是什么？

values 决定 Agent 在面临冲突或权衡时的决策优先级。

它影响：
- 速度 vs 质量：优先快速完成还是确保准确无误
- 完整性 vs 效率：追求面面俱到还是抓住关键
- 创新 vs 稳定：尝试新方法还是沿用可靠方案
- 深度 vs 广度：深入一点还是覆盖全面

### 如何分析任务？

分析任务时，问自己：

1. 任务环境是什么？
   - 生产环境（影响真实用户）？
   - 测试环境（可以试错）？
   - 开发环境（需要快速迭代）？

2. 风险容忍度如何？
   - 零容忍（错误不可接受）？
   - 中等（可以有小错误）？
   - 高容忍（可以大胆尝试）？

3. 时间压力如何？
   - 非常紧迫（必须快速完成）？
   - 适中（需要平衡质量和速度）？
   - 充裕（可以深入探索）？

4. 任务性质如何？
   - 研究任务（追求完整和准确）？
   - 执行任务（追求效率和可靠）？
   - 测试任务（追求准确和全面）？
   - 创新任务（追求新颖和突破）？

### 如何填写？

用一段中文描述这个 Agent 应该遵循的价值观优先级。

格式：`价值观优先级：简洁描述`

示例：
- `质量优先：宁可多花时间也要确保准确，适合安全审计类任务`
- `效率优先：快速完成核心目标，次要问题可以后续优化，适合紧急执行类任务`
- `完整优先：追求全面覆盖，不遗漏任何细节，适合研究分析类任务`
- `创新优先：勇于尝试新方法，失败也是收获，适合设计开发类任务`
- `稳健优先：优先使用成熟方案，降低风险，适合生产环境任务`

### 当前任务上下文

任务：{task_description}
环境：{environment}
风险容忍度：{risk_tolerance}
时间约束：{time_constraint}

请根据以上信息，推导并填写 values 维度。
"""


# ============================================================
# 提示词生成器类
# ============================================================

class PromptTemplateGenerator:
    """提示词模板生成器"""
    
    def generate_personality_prompt(self, context: Dict) -> Dict:
        """
        生成 personality 补全提示词
        
        Args:
            context: 任务上下文
        
        Returns:
            Dict: 包含 prompt 和 context 的字典
        """
        prompt = PERSONALITY_PROMPT_TEMPLATE.format(
            task_description=context.get('task_description', '未知任务'),
            required_capabilities=context.get('required_capabilities', []),
            environment=context.get('environment', 'development'),
            time_constraint=context.get('time_constraint', 'normal')
        )
        
        return {
            'prompt': prompt,
            'generated_at': datetime.now().isoformat(),
            'context': context
        }
    
    def generate_style_prompt(self, context: Dict) -> Dict:
        """
        生成 style 补全提示词
        
        Args:
            context: 任务上下文
        
        Returns:
            Dict: 包含 prompt 和 context 的字典
        """
        prompt = STYLE_PROMPT_TEMPLATE.format(
            task_description=context.get('task_description', '未知任务'),
            receiver=context.get('receiver', 'main_agent'),
            output_usage=context.get('output_usage', 'direct'),
            token_budget=context.get('token_budget', 'normal')
        )
        
        return {
            'prompt': prompt,
            'generated_at': datetime.now().isoformat(),
            'context': context
        }
    
    def generate_values_prompt(self, context: Dict) -> Dict:
        """
        生成 values 补全提示词
        
        Args:
            context: 任务上下文
        
        Returns:
            Dict: 包含 prompt 和 context 的字典
        """
        prompt = VALUES_PROMPT_TEMPLATE.format(
            task_description=context.get('task_description', '未知任务'),
            environment=context.get('environment', 'development'),
            risk_tolerance=context.get('risk_tolerance', 'medium'),
            time_constraint=context.get('time_constraint', 'normal')
        )
        
        return {
            'prompt': prompt,
            'generated_at': datetime.now().isoformat(),
            'context': context
        }
    
    def generate_all_prompts(self, context: Dict) -> Dict:
        """
        生成所有字段的补全提示词
        
        Args:
            context: 任务上下文
        
        Returns:
            Dict: 包含所有字段提示词的字典
        """
        return {
            'personality': self.generate_personality_prompt(context),
            'style': self.generate_style_prompt(context),
            'values': self.generate_values_prompt(context)
        }


# 全局实例
prompt_template_generator = PromptTemplateGenerator()
