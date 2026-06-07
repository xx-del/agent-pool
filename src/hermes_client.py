#!/usr/bin/env python3
"""
Agent Pool - Hermes Client 模块

封装 Hermes 原生工具调用，支持 subagent 创建和并行执行。
"""

import json
from typing import Dict, List, Any, Optional
from datetime import datetime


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
        # 构建任务描述
        task_description = self._build_task_description(agent_config, task)

        # 永久禁用工具限制 - 生产环境中工具限制导致大量失败
        # 工具限制的问题：
        # 1. CAPABILITY_TO_TOOLSETS 缺少关键工具（如 delegation）
        # 2. 子agent无法调用delegate_task，导致工作流失败
        # 3. 维护工具映射复杂度高，容易出错
        #
        # 解决方案：不限制工具集，让子agent使用所有可用工具
        # 子agent已通过goal和context约束行为，无需额外的工具限制
        #
        # 注意：_infer_toolsets() 方法和 CAPABILITY_TO_TOOLSETS 映射已弃用但保留向后兼容
        toolsets = None  # None = 所有可用工具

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
                    "max_iterations": task.get("max_iterations", 50)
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
                        "max_iterations": task.get("max_iterations", 50)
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
                # 解决方案：不限制工具集，让子agent使用所有可用工具
                # 子agent已通过goal和context约束行为，无需额外的工具限制
                #
                # 注意：_infer_toolsets() 方法和 CAPABILITY_TO_TOOLSETS 映射已弃用但保留向后兼容
                toolsets = None  # None = 所有可用工具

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
                "agent_count": len(tasks)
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
                    # 解决方案：不限制工具集，让子agent使用所有可用工具
                    # 子agent已通过goal和context约束行为，无需额外的工具限制
                    #
                    # 注意：_infer_toolsets() 方法和 CAPABILITY_TO_TOOLSETS 映射已弃用但保留向后兼容
                    toolsets = None  # None = 所有可用工具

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
        """构建任务描述（包含 personality/style/values）"""
        parts = []
        
        # 基本信息
        parts.append(f"## 任务")
        parts.append(task.get("description", ""))
        
        # Agent 角色和性格
        if agent_config.get("role"):
            parts.append(f"\n## 你的角色")
            role_desc = f"你是一个 {agent_config['role']}，专门负责: {agent_config.get('description', '')}"
            
            # 添加性格特征
            personality = agent_config.get("personality_desc") or agent_config.get("personality")
            if personality:
                personality_traits = {
                    "detailed": "你倾向于深入分析，提供详尽的信息和完整的推导过程。",
                    "concise": "你倾向于简洁高效，直击要害，避免冗余。",
                    "rigorous": "你倾向于严谨求实，注重逻辑严密性和准确性。",
                    "creative": "你倾向于创新探索，灵活应变，尝试新方法。",
                    "balanced": "你倾向于平衡稳健，根据情况灵活调整。"
                }
                if personality in personality_traits:
                    role_desc += f"\n{personality_traits[personality]}"
                else:
                    role_desc += f"\n{personality}"
            
            parts.append(role_desc)
        
        # 输出风格
        style = agent_config.get("style_desc") or agent_config.get("style")
        if style:
            style_guidance = {
                "detailed": "\n## 输出风格\n请提供详细的输出，包含完整的推导过程和解释。",
                "concise": "\n## 输出风格\n请提供简洁的输出，直接给出结论和关键信息。"
            }
            if style in style_guidance:
                parts.append(style_guidance[style])
            else:
                parts.append(f"\n## 输出风格\n{style}")
        
        # 价值观优先级
        values = agent_config.get("values_desc") or agent_config.get("values")
        if values:
            values_guidance = "\n## 决策优先级\n"
            if isinstance(values, list) and len(values) > 0:
                values_guidance += f"在冲突场景下，按以下优先级决策: {', '.join(values)}"
            elif isinstance(values, str):
                values_guidance += f"在冲突场景下，优先考虑: {values}"
            parts.append(values_guidance)
        
        # 技能提示
        if agent_config.get("skills"):
            parts.append(f"\n## 可用技能")
            parts.append(f"你可以使用以下技能: {', '.join(agent_config['skills'])}")
        
        # Handoff 能力说明
        parts.append(f"\n## 接力能力")
        parts.append("""如果你发现任务需要并行处理多个子任务，你可以请求接力：

返回以下 JSON 格式：
```json
{
    "status": "handoff",
    "summary": "需要并行处理的说明",
    "completed": ["已完成的步骤"],
    "pending_tasks": [
        {"description": "子任务1", "capabilities": ["能力列表"]},
        {"description": "子任务2", "capabilities": ["能力列表"]}
    ],
    "final_goal": "所有子任务完成后需要做的最终目标"
}
```

或在输出中添加标记：
HANDOFF: {"summary": "...", "pending_tasks": [...], "final_goal": "..."}

agent-pool 会帮你并行执行子任务，然后完成最终目标。
""")
        
        # 上下文
        if task.get("context"):
            parts.append(f"\n## 上下文")
            if isinstance(task["context"], dict):
                parts.append(json.dumps(task["context"], ensure_ascii=False, indent=2))
            else:
                parts.append(str(task["context"]))
        
        return "\n".join(parts)
    
    def _build_context(self, agent_config: Dict, task: Dict) -> str:
        """构建传递给 subagent 的上下文"""
        context_parts = []
        
        context_parts.append(f"Agent ID: {agent_config.get('id', 'unknown')}")
        context_parts.append(f"角色: {agent_config.get('role', 'assistant')}")
        context_parts.append(f"能力: {', '.join(agent_config.get('capabilities', []))}")
        
        if task.get("context"):
            context_parts.append(f"\n任务上下文:\n{json.dumps(task['context'], ensure_ascii=False)}")
        
        return "\n".join(context_parts)
    
    def _infer_toolsets(self, capabilities: List[str]) -> List[str]:
        """
        根据能力推断所需工具集
        
        Args:
            capabilities: 能力列表
        
        Returns:
            List[str]: 工具集列表
        """
        # 能力到工具集映射（从 config 导入）
        from config import CAPABILITY_TO_TOOLSETS
        
        toolsets = set()
        for cap in capabilities:
            if cap in CAPABILITY_TO_TOOLSETS:
                toolsets.update(CAPABILITY_TO_TOOLSETS[cap])
        
        # 默认工具集
        if not toolsets:
            toolsets = {"terminal", "file"}
        
        return list(toolsets)
    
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