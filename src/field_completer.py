#!/usr/bin/env python3
"""
字段补全执行器

在 Agent 执行后解析补全结果并持久化
"""

import json
import re
from typing import Dict, Optional

from database import execute_update
from templates import template_manager


class FieldCompleter:
    """字段补全执行器"""
    
    def detect_missing_fields(self, agent: Dict) -> list:
        """
        检测缺失的字段
        
        Args:
            agent: Agent 配置
        
        Returns:
            缺失字段列表
        """
        missing = []
        
        for field in ["personality", "style", "values"]:
            value = agent.get(field)
            if value is None or value == "" or value == "None":
                missing.append(field)
        
        return missing
    
    def parse_completion_from_output(self, output_text: str) -> Optional[Dict]:
        """
        从 Agent 输出中解析补全结果
        
        Args:
            output_text: Agent 输出文本
        
        Returns:
            补全结果字典，或 None（未找到）
        """
        # 查找 [FIELD_COMPLETION]...[/FIELD_COMPLETION] 标记
        pattern = r'\[FIELD_COMPLETION\](.*?)\[/FIELD_COMPLETION\]'
        match = re.search(pattern, output_text, re.DOTALL)
        
        if not match:
            return None
        
        try:
            completion_json = match.group(1).strip()
            # 提取 JSON（可能被 markdown 代码块包裹）
            if "```json" in completion_json:
                completion_json = completion_json.split("```json")[1].split("```")[0].strip()
            elif "```" in completion_json:
                completion_json = completion_json.split("```")[1].split("```")[0].strip()
            
            result = json.loads(completion_json)
            return result
        except json.JSONDecodeError as e:
            print(f"[!] 解析补全结果失败: {e}")
            return None
    
    def build_completion_instruction(self, field_prompts: Dict, missing_fields: list) -> str:
        """
        构建字段补全指令
        
        Args:
            field_prompts: 字段提示词
            missing_fields: 缺失字段列表
        
        Returns:
            补全指令文本
        """
        if not missing_fields:
            return ""
        
        instruction = """
## 字段补全任务

你是一个新创建的 Agent，需要根据当前任务上下文补全以下字段。

"""
        
        for field in missing_fields:
            field_data = field_prompts.get(field)
            if field_data:
                instruction += f"### {field.upper()}\n\n"
                instruction += f"{field_data.get('prompt', '请补全此字段')}\n\n"
        
        instruction += """
请在输出开始处先输出补全结果（JSON 格式）：

[FIELD_COMPLETION]
{
  "personality": "xxx",
  "personality_desc": "该性格特点的详细描述",
  "style": "xxx",
  "style_desc": "该风格特点的详细描述",
  "values": ["xxx"],
  "values_desc": "这些价值观的详细描述"
}
[/FIELD_COMPLETION]

然后再执行任务。

**注意**：
- 每个字段需同时输出「值」和「描述」（_desc 后缀）
- 描述应具体说明为什么选择这个值
- values 是数组格式

"""
        
        return instruction
    
    def persist_completed_fields(self, agent_id: str, fields: Dict) -> bool:
        """
        持久化补全的字段
        
        Args:
            agent_id: Agent ID
            fields: 补全的字段值（包含原字段和 _desc 字段）
        
        Returns:
            是否成功
        """
        try:
            updates = []
            values_list = []
            
            # 定义字段映射：原字段 -> [原字段名, desc字段名]
            field_mapping = {
                "personality": ("personality", "personality_desc"),
                "style": ("style", "style_desc"),
                "values": ("values", "values_desc")
            }
            
            for field, value in fields.items():
                # 处理原字段
                if field in ["personality", "style", "values"]:
                    # values 是 SQL 关键字，需要用双引号包裹
                    field_name = f'"{field}"' if field == "values" else field
                    
                    if isinstance(value, list):
                        updates.append(f"{field_name} = ?")
                        values_list.append(json.dumps(value))
                    else:
                        updates.append(f"{field_name} = ?")
                        values_list.append(value)
                
                # 处理 _desc 字段
                elif field.endswith("_desc"):
                    base_field = field[:-5]  # 移除 "_desc" 后缀
                    if base_field in ["personality", "style", "values"]:
                        updates.append(f"{field} = ?")
                        values_list.append(value)
            
            if not updates:
                return False
            
            updates.append("updated_at = ?")
            values_list.extend([
                __import__('datetime').datetime.now().isoformat(),
                agent_id
            ])
            
            sql = f"UPDATE agents SET {', '.join(updates)} WHERE id = ?"
            
            execute_update(sql, values_list)
            
            print(f"[✓] 字段已持久化: {list(fields.keys())}")
            
            return True
        
        except Exception as e:
            print(f"[!] 持久化失败: {e}")
            return False


# 单例
field_completer = FieldCompleter()
