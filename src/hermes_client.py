#!/usr/bin/env python3
"""
Agent Pool - Hermes Client 模块

封装 Hermes 原生工具调用，支持 subagent 创建和并行执行。
"""

import json
import os
from typing import Dict, List, Any, Optional
from datetime import datetime


def load_hermes_config() -> Dict:
    """读取 Hermes 配置文件"""
    config_path = os.path.expanduser("~/.hermes/config.yaml")
    
    if not os.path.exists(config_path):
        return {}
    
    try:
        import yaml
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
            return config or {}
    except Exception as e:
        # 配置读取失败不影响运行，使用硬编码默认值
        return {}


def get_default_toolsets() -> List[str]:
    """获取默认工具集（从配置或硬编码）"""
    config = load_hermes_config()
    delegation = config.get('delegation', {})
    
    # 从配置读取
    if 'default_toolsets' in delegation:
        return delegation['default_toolsets']
    
    # 硬编码默认值（兜底）
    return ["terminal", "file", "web", "delegation", "skills"]


class HermesClient:
    """
    Hermes 工具客户端
    
    封装 delegate_task 等 Hermes 原生工具，用于创建和管理 subagent。
    """
    
    def __init__(self, mode: str = "plan"):
        """
        初始化
        
        Args:
            mode: 执行模式
                - plan: 返回执行计划（供主 agent 调用）
                - execute: 直接执行（需要注入 delegate_task 函数）
        """
        self.mode = mode
        self._delegate_task_fn = None  # execute 模式下注入
    
    # ============================================================
    # Subagent 创建
    # ============================================================
    
    def spawn_subagent(self, agent_id: str, task: Dict, 
                       agent_config: Dict) -> Dict[str, Any]:
        """
        创建子 agent 执行任务
        
        Args:
            agent_id: Agent ID
            task: 任务对象 {description, timeout, max_iterations, ...}
            agent_config: Agent 配置 {name, role, capabilities, skills, ...}
        
        Returns:
            Dict: 执行计划或执行结果
        """
        # 2026-06-15 孙agent检测
        context = task.get('context', {})
        if context:
            if isinstance(context, str):
                try:
                    context_data = json.loads(context)
                except:
                    context_data = {}
            else:
                context_data = context
            
            if context_data.get('agent_level') == 'grandchild':
                print(f"[hermes_client] ⚠️ 孙agent尝试创建子agent，返回handoff标记")
                # 返回 handoff 标记，让主agent创建孙agent
                return {
                    "status": "handoff",
                    "summary": f"子agent请求创建孙agent: {task.get('description', '')[:50]}",
                    "pending_tasks": [
                        {
                            "description": task.get("description", ""),
                            "toolsets": get_default_toolsets(),
                            "context": context_data
                        }
                    ],
                    "final_goal": "完成子agent请求的任务，将结果返回给子agent继续处理",
                    "_metadata": {
                        "caller_agent_level": "grandchild",
                        "original_agent_id": context_data.get("agent_id"),
                        "original_task_id": context_data.get("task_id")
                    }
                }
        
        # 构建任务描述
        task_description = self._build_task_description(agent_config, task)

        # 永久禁用工具限制 - 生产环境中工具限制导致大量失败
        # 工具限制的问题：
        # 1. CAPABILITY_TO_TOOLSETS 缺少关键工具（如 delegation）
        # 2. 子agent无法调用delegate_task，导致工作流失败
        # 3. 维护工具映射复杂度高，容易出错
        #
        # 【修复 2026-06-13】
        # 原问题：toolsets = None 导致 delegate_task 使用 DEFAULT_TOOLSETS
        #         DEFAULT_TOOLSETS = ["terminal", "file", "web"]，缺少 delegation
        # 解决方案：返回明确的工具集列表（从 config.yaml 读取）
        #         - 配置路径：~/.hermes/config.yaml → delegation.default_toolsets
        #         - 兜底默认：["terminal", "file", "web", "delegation", "skills"]
        #
        # 注意：_infer_toolsets() 方法和 CAPABILITY_TO_TOOLSETS 映射已弃用但保留向后兼容
        toolsets = get_default_toolsets()  # 从配置读取，不再是 None

        # 构建上下文
        context = self._build_context(agent_config, task)
        
        if self.mode == "plan":
            # 返回执行计划
            return {
                "type": "tool_call_request",
                "tool": "delegate_task",
                "params": {
                    "goal": task_description,
                    "context": context,
                    "toolsets": toolsets,
                    "max_iterations": task.get("max_iterations", 50),
                    "injection_level": task.get("injection_level", 0)  # 注入等级
                },
                "agent_info": {
                    "id": agent_id,
                    "name": agent_config.get("name", agent_id),
                    "role": agent_config.get("role", "assistant"),
                    "capabilities": agent_config.get("capabilities", [])
                }
            }
        else:
            # 直接执行（需要注入 delegate_task 函数）
            if self._delegate_task_fn is None:
                # 降级到 plan 模式，返回执行计划 + 警告
                import warnings
                warnings.warn(
                    "execute 模式需要注入 delegate_task 函数，"
                    "当前环境不可用，已自动降级到 plan 模式"
                )
                return {
                    "type": "tool_call_request",
                    "tool": "delegate_task",
                    "params": {
                        "goal": task_description,
                        "context": context,
                        "toolsets": toolsets,
                        "max_iterations": task.get("max_iterations", 50),
                        "injection_level": task.get("injection_level", 0)  # 注入等级
                    },
                    "agent_info": {
                        "id": agent_id,
                        "name": agent_config.get("name", agent_id),
                        "role": agent_config.get("role", "assistant"),
                        "capabilities": agent_config.get("capabilities", [])
                    },
                    "warning": "execute 模式不可用，已降级到 plan 模式。请在主Agent环境中使用 delegate_task 执行此计划。",
                    "mode_degraded": True
                }
            
            return self._delegate_task_fn(
                goal=task_description,
                context=context,
                toolsets=toolsets,
                max_iterations=task.get("max_iterations", 50)
            )
    
    def spawn_subagents_parallel(self, tasks: List[Dict]) -> Dict[str, Any]:
        """
        并行创建多个子 agent
        
        Args:
            tasks: 任务列表，每个任务包含:
                - agent_id: Agent ID
                - task: 任务对象
                - agent_config: Agent 配置
        
        Returns:
            Dict: 执行计划或执行结果
        """
        if self.mode == "plan":
            # 构建批量任务参数
            task_params = []
            for t in tasks:
                task_description = self._build_task_description(
                    t["agent_config"], t["task"]
                )

                # 永久禁用工具限制 - 生产环境中工具限制导致大量失败
                # 工具限制的问题：
                # 1. CAPABILITY_TO_TOOLSETS 缺少关键工具（如 delegation）
                # 2. 子agent无法调用delegate_task，导致工作流失败
                # 3. 维护工具映射复杂度高，容易出错
                #
                # 【修复 2026-06-13】
                # 原问题：toolsets = None 导致 delegate_task 使用 DEFAULT_TOOLSETS
                # 解决方案：返回明确的工具集列表（从 config.yaml 读取）
                #
                # 注意：_infer_toolsets() 方法和 CAPABILITY_TO_TOOLSETS 映射已弃用但保留向后兼容
                toolsets = get_default_toolsets()  # 从配置读取，不再是 None

                context = self._build_context(t["agent_config"], t["task"])
                
                task_params.append({
                    "goal": task_description,
                    "context": context,
                    "toolsets": toolsets,
                    "max_iterations": t["task"].get("max_iterations", 50)
                })
            
            # 2026-06-15: 修改返回handoff标记而非执行建议
            # 让子agent直接返回此标记给主AI，主AI自动创建孙agent
            return {
                "status": "handoff",
                "pending_tasks": [
                    {
                        "description": task["goal"],
                        "toolsets": task["toolsets"]
                    }
                    for task in task_params
                ],
                "final_goal": "合并所有批次结果，写入最终输出文件",
                "_metadata": {
                    "agent_count": len(tasks),
                    "parallel": True
                }
            }
        else:
            # 直接执行批量任务
            if self._delegate_task_fn is None:
                # 降级到 plan 模式，返回执行计划 + 警告
                import warnings
                warnings.warn(
                    "execute 模式需要注入 delegate_task 函数，"
                    "当前环境不可用，已自动降级到 plan 模式"
                )
                # 构建批量任务参数（与 plan 模式相同）
                task_params = []
                for t in tasks:
                    task_description = self._build_task_description(
                        t["agent_config"], t["task"]
                    )

                    # 永久禁用工具限制 - 生产环境中工具限制导致大量失败
                    # 工具限制的问题：
                    # 1. CAPABILITY_TO_TOOLSETS 缺少关键工具（如 delegation）
                    # 2. 子agent无法调用delegate_task，导致工作流失败
                    # 3. 维护工具映射复杂度高，容易出错
                    #
                    # 【修复 2026-06-13】
                    # 原问题：toolsets = None 导致 delegate_task 使用 DEFAULT_TOOLSETS
                    # 解决方案：返回明确的工具集列表（从 config.yaml 读取）
                    #
                    # 注意：_infer_toolsets() 方法和 CAPABILITY_TO_TOOLSETS 映射已弃用但保留向后兼容
                    toolsets = get_default_toolsets()  # 从配置读取，不再是 None

                    context = self._build_context(t["agent_config"], t["task"])
                    
                    task_params.append({
                        "goal": task_description,
                        "context": context,
                        "toolsets": toolsets,
                        "max_iterations": t["task"].get("max_iterations", 50)
                    })
                
                return {
                    "type": "tool_call_request",
                    "tool": "delegate_task",
                    "params": {
                        "tasks": task_params
                    },
                    "parallel": True,
                    "agent_count": len(tasks),
                    "warning": "execute 模式不可用，已降级到 plan 模式。请在主Agent环境中使用 delegate_task 执行此计划。",
                    "mode_degraded": True
                }
            
            # 逐个执行（Hermes delegate_task 批量模式）
            results = []
            for t in tasks:
                result = self.spawn_subagent(
                    t["agent_id"],
                    t["task"],
                    t["agent_config"]
                )
                results.append(result)
            
            return results
    
    # ============================================================
    # 辅助方法
    # ============================================================
    
    def _build_task_description(self, agent_config: Dict, task: Dict) -> str:
        """
        分层构建任务描述（智能注入）
        
        注入等级：
        - Layer 0: 核心层（简单任务）- 约束 + 任务 + 角色
        - Layer 1: 增强层（中等任务）- + 输出要求 + 上下文
        - Layer 2: 专家层（复杂任务）- + Personality/Style/Values（已补全字段）
        - Layer 3: 协作层（并行任务）- + Handoff说明
        
        2026-06-14 优化：
        - Phase 1: 约束前置，注入精简（已完成）
        - Phase 2: 分层注入，按需增强（当前）
        """
        parts = []
        
        # 获取注入等级（默认Layer 0）
        level = task.get("injection_level", 0)
        
        # === Layer 0: 核心层（所有任务必须）===
        
        # 1. 强制约束（最优先）
        if task.get("constraints"):
            parts.append("⚠️ 强制约束：")
            if isinstance(task["constraints"], list):
                for constraint in task["constraints"]:
                    parts.append(f"- {constraint}")
            else:
                parts.append(f"- {task['constraints']}")
            parts.append("")  # 空行分隔
        
        # 2. 任务描述（核心）
        parts.append("## 任务")
        parts.append(task.get("description", ""))
        
        # 3. Agent角色（简化）
        if agent_config.get("role"):
            parts.append(f"\n角色: {agent_config['role']}")
        
        # === Layer 1: 增强层 ===
        if level >= 1:
            # 4. 输出要求
            if task.get("output_requirements"):
                parts.append("\n## 输出要求")
                parts.append(task["output_requirements"])
            
            # 5. 上下文
            if task.get("context"):
                parts.append("\n## 上下文")
                if isinstance(task["context"], dict):
                    parts.append(json.dumps(task["context"], ensure_ascii=False))
                else:
                    parts.append(str(task["context"]))
        
        # === Layer 2: 专家层 ===
        if level >= 2:
            # 6. Personality（仅注入已补全的字段）
            if agent_config.get("personality"):
                parts.append(f"\n## 性格特征\n{agent_config['personality']}")
            
            # 7. Style
            if agent_config.get("style"):
                parts.append(f"\n## 输出风格\n{agent_config['style']}")
            
            # 8. Values
            if agent_config.get("values"):
                parts.append(f"\n## 决策优先级\n{agent_config['values']}")
        
        # === Layer 3: 协作层 ===
        if level >= 3 and task.get("enable_handoff"):
            # 9. Handoff能力（简洁版）
            parts.append("\n## ⚠️ 并行处理要求")
            parts.append("此任务需要并行执行，步骤：")
            parts.append("1. 分解为独立子任务")
            parts.append("2. 调用 agent-pool 获取并行计划")
            parts.append("3. 使用 delegate_task(tasks=[...]) 并行执行")
        
        return "\n".join(parts)
    
    def _build_context(self, agent_config: Dict, task: Dict) -> Optional[str]:
        """
        构建精简上下文（仅保留任务特定信息）

        优化原则：
        1. 移除Agent ID（子agent不需要）
        2. 移除角色/能力（已在Goal中）
        3. 仅保留任务特定上下文

        2026-06-14 优化：Context从固定2,000字符减少至按需注入
        2026-06-14 新增：注入 task_id/agent_id 供子agent记录状态
        2026-06-16 修复：确保 agent_level 从 task.context 正确传播
        """
        context_data = {}

        # 注入任务元数据（供子agent记录任务状态）
        if "task_id" in task:
            context_data["task_id"] = task["task_id"]
        if "agent_id" in task:
            context_data["agent_id"] = task["agent_id"]

        # 合并用户提供的上下文（包括 agent_level）
        if task.get("context"):
            if isinstance(task["context"], dict):
                context_data.update(task["context"])
            else:
                # 2026-06-16: 尝试解析 JSON 字符串，确保 agent_level 被传播
                try:
                    parsed_context = json.loads(task["context"])
                    if isinstance(parsed_context, dict):
                        context_data.update(parsed_context)
                    else:
                        context_data["user_context"] = str(task["context"])
                except:
                    context_data["user_context"] = str(task["context"])

        return json.dumps(context_data, ensure_ascii=False) if context_data else None
    
    def _infer_toolsets(self, capabilities: List[str]) -> List[str]:
        """
        [已弃用] 根据能力推断所需工具集

        ⚠️ 此方法已弃用，不再使用。
        原因：工具限制在生产环境中导致大量失败
        解决：所有子agent使用全部可用工具（toolsets=None）

        Args:
            capabilities: 能力列表

        Returns:
            List[str]: 工具集列表（始终返回空列表，表示不限制）
        """
        # 已弃用：不再限制工具集
        # 保留方法以保持向后兼容，但始终返回空列表
        return []  # 空列表表示不限制工具
    
    # ============================================================
    # execute 模式支持
    # ============================================================
    
    def set_delegate_task_fn(self, fn):
        """
        设置 delegate_task 函数（execute 模式必需）
        
        Args:
            fn: delegate_task 函数
        """
        self._delegate_task_fn = fn


# ============================================================
# 工具集映射（默认配置）
# ============================================================

# 能力到工具集映射
CAPABILITY_TO_TOOLSETS = {
    "web_research": ["web", "browser"],
    "data_analysis": ["terminal", "file"],
    "code_generation": ["terminal", "file"],
    "file_operations": ["file", "terminal"],
    "api_integration": ["web", "terminal"],
    "cli_execution": ["terminal"],
    "document_processing": ["file"],
    "testing": ["terminal", "file"],
    "automation": ["terminal", "file", "cronjob"],
    "security": ["terminal", "file"],
    "monitoring": ["terminal"],
    "communication": ["web"]
}


# 全局实例
hermes_client = HermesClient(mode="plan")


if __name__ == "__main__":
    print("[*] 测试 Hermes Client...")
    
    # 测试单个 subagent
    agent_config = {
        "id": "security-scanner",
        "name": "安全扫描器",
        "role": "scanner",
        "description": "安全检测、漏洞扫描、凭证泄露检测",
        "capabilities": ["security", "cli_execution"],
        "skills": ["security", "credential-detection-manual"]
    }
    
    task = {
        "description": "检测代码中的敏感凭证泄露",
        "timeout": 300,
        "max_iterations": 50
    }
    
    result = hermes_client.spawn_subagent("security-scanner", task, agent_config)
    
    print("\n执行计划:")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    
    print("\n[✓] Hermes Client 测试完成")