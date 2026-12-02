#!/usr/bin/env python3
"""
Agent Pool - Orchestrator 模块

Agent 编排器，支持：
- plan/execute 双模式执行
- 并行任务执行
- 自动优化（Evolver）
"""

import json
import time
import uuid
from datetime import datetime
from typing import Dict, List, Any, Optional

from config import (
    DEFAULT_MODEL,
    DEFAULT_TIMEOUT,
    MAX_CONCURRENT_AGENTS
)
from matcher import matcher, MatchResult
from generator import generator
from registry import registry
from vector_store import vector_store
from database import execute_insert, execute_update, db_cursor
from error_classifier import classify_error
from hermes_client import hermes_client, HermesClient
from evolver import evolver
from field_completer import field_completer


class Orchestrator:
    """
    Agent 编排器
    
    支持两种执行模式：
    - plan: 返回执行计划（供主 agent 使用 delegate_task 执行）
    - execute: 直接执行（需要注入 delegate_task 函数）
    
    支持自动优化：
    - 任务完成后检测是否需要优化
    - 自动应用优化提升 Agent 性能
    """
    
    def __init__(self, mode: str = "plan"):
        """
        初始化
        
        Args:
            mode: 执行模式
                - plan: 返回执行计划
                - execute: 直接执行
        """
        self.mode = mode
        self.max_concurrent = MAX_CONCURRENT_AGENTS
        self.default_timeout = DEFAULT_TIMEOUT
        self.hermes = HermesClient(mode=mode)
        self._mode_degraded = False  # 记录是否降级
        
        # 检查 execute 模式是否可用
        if mode == "execute":
            print(f"[Orchestrator] 模式: {mode}")
            print(f"[Orchestrator] 注意: execute 模式需要注入 delegate_task 函数")
            print(f"[Orchestrator] 如果不可用将自动降级到 plan 模式")
    
    def execute(self, task_description: str,
                required_capabilities: List[str] = None,
                model: str = None,
                timeout: int = None,
                context: Dict = None,
                max_iterations: int = 50,
                agent_id: str = None,
                source_workflow: str = None,
                constraints: List[str] = None,
                output_requirements: str = None) -> Dict[str, Any]:
        """
        执行任务（主入口）
        
        Args:
            task_description: 任务描述
            required_capabilities: 所需能力
            model: 模型名称
            timeout: 超时时间
            context: 执行上下文
            max_iterations: 最大迭代次数
            agent_id: 指定 Agent ID（跳过匹配，直接使用）
            output_requirements: 输出要求
            source_workflow: 来源工作流名称（用于专家匹配隔离）
            constraints: 强制约束列表
        
        Returns:
            Dict: 执行计划或执行结果
        """
        start_time = time.time()
        # 短随机后缀：秒级时间戳不足以区分同一秒内的连续调用，
        # 而 tasks.task_id 是主键，重复插入会直接 IntegrityError。
        task_id = f"task-{int(start_time)}-{uuid.uuid4().hex[:6]}"
        
        # 2026-06-15 孙agent检测：禁止直接创建孙agent
        if context:
            if isinstance(context, str):
                try:
                    context_data = json.loads(context)
                except:
                    context_data = {}
            else:
                context_data = context
            
            # 检测孙agent标识
            if context_data.get('agent_level') == 'grandchild':
                # 孙agent禁止创建子agent，返回错误提示
                print(f"[orchestrator] ⚠️ 孙agent尝试创建子agent，已拒绝")
                print(f"[orchestrator] agent_id: {context_data.get('agent_id', 'unknown')}")
                print(f"[orchestrator] task_id: {context_data.get('task_id', 'unknown')}")
                print(f"[orchestrator] 提示: 请返回任务完成状态")
                
                # 记录到文件（便于统计）
                from pathlib import Path
                log_file = Path("/tmp/grandchild_intercept.log")
                log_entry = {
                    "timestamp": time.time(),
                    "agent_id": context_data.get('agent_id'),
                    "task_id": context_data.get('task_id'),
                    "action": "intercepted_grandchild_creation"
                }
                try:
                    with open(log_file, "a") as f:
                        f.write(json.dumps(log_entry) + "\n")
                except:
                    pass  # 静默失败，不影响主流程
                
                return {
                    "error": "⚠️ 孙agent禁止直接创建子agent",
                    "hint": "孙agent不应直接创建子agent，请将子任务交回主AI",
                    "example": {
                        "status": "error",
                        "pending_tasks": [{
                            "description": task_description,
                            "capabilities": required_capabilities or []
                        }],
                        "final_goal": "完成任务"
                    }
                }
        
        print(f"\n[Orchestrator] 开始执行任务: {task_description}")
        print(f"[Orchestrator] 模式: {self.mode}")
        
        # 0. 如果指定了 agent_id，跳过匹配直接使用
        if agent_id:
            agent_config = registry.get_agent(agent_id)
            if not agent_config:
                return {"error": f"Agent {agent_id} 不存在"}

            match_result = MatchResult(
                strategy="arbitrate_selected",
                agent_id=agent_id,
                similarity=1.0,
                config=agent_config,
                message=f"LLM 仲裁选定 Agent: {agent_id}"
            )
        else:
            # 1. 匹配 Agent（传递工作流上下文）
            workflow_context = {"workflow_name": source_workflow} if source_workflow else None
            match_result = matcher.match(task_description, required_capabilities, workflow_context=workflow_context)
        
        print(f"[Orchestrator] 匹配策略: {match_result.strategy}")
        print(f"[Orchestrator] {match_result.message}")
        
        # 2. 根据策略获取/创建 Agent
        agent_id = None
        agent_config = None
        
        if match_result.strategy == "reuse":
            agent_id = match_result.agent_id
            agent_config = match_result.config
            
        elif match_result.strategy == "reuse_specialist":
            # 复用专家 Agent
            agent_id = match_result.agent_id
            agent_config = match_result.config
            
        elif match_result.strategy == "borrow":
            # 创建借用的 Agent
            agent_config = match_result.config
            source_agent_id = match_result.config.get("source_agent_id") or match_result.agent_id
            agent_id = registry.add_agent(agent_config)
            
            # 添加向量
            vector_store.add_vector(
                agent_id=agent_id,
                name=agent_config["name"],
                description=agent_config["description"],
                capabilities=agent_config["capabilities"],
                keywords=agent_config["keywords"]
            )
            
            # 记录谱系关系
            if source_agent_id:
                self._record_lineage(agent_id, source_agent_id, "borrow")
                print(f"[Orchestrator] 记录谱系: {source_agent_id} -> {agent_id}")
            
        elif match_result.strategy == "create_specialist":
            # 创建专家 Agent：使用 generator 并标记 is_specialist=1
            task_features = match_result.task_features
            specialization_domain = task_features.domains[0] if task_features and task_features.domains else None
            
            agent_id = generator.generate_and_save(
                task_description,
                required_capabilities,
                model,
                is_specialist=1,
                specialization_domain=specialization_domain,
                source_workflow=source_workflow
            )
            agent_config = registry.get_agent(agent_id)
            print(f"[Orchestrator] 创建专家 Agent: {agent_id} (领域: {specialization_domain})")
            
        elif match_result.strategy == "arbitrate_selected":
            # LLM 仲裁选定，直接使用现有 Agent
            agent_id = match_result.agent_id
            agent_config = match_result.config
            print(f"[Orchestrator] 使用仲裁选定 Agent: {agent_id}")
            
        else:  # generate
            # 生成新 Agent
            agent_id = generator.generate_and_save(
                task_description,
                required_capabilities,
                model,
                source_workflow=source_workflow
            )
            agent_config = registry.get_agent(agent_id)
        
        print(f"[Orchestrator] 使用 Agent: {agent_id}")
        
        # 3. 记录任务开始
        # plan 模式只产出计划、永不执行，与 batch_execute 保持一致记 'planned'，
        # 否则工作任务行会永远停在 running 成为僵尸；execute 才是真实执行路径。
        self._record_task_start(task_id, agent_id, task_description, match_result.strategy,
                                status="planned" if self.mode == "plan" else "running")

        # 4. 分析任务复杂度（2026-06-14 Phase 2新增）
        from task_analyzer import task_analyzer
        # 2026-06-16: 解析 context 字符串为字典（task_analyzer 期望字典）
        context_for_analysis = context
        if context and isinstance(context, str):
            try:
                context_for_analysis = json.loads(context)
            except:
                context_for_analysis = {"raw_context": context}
        complexity = task_analyzer.analyze(task_description, context_for_analysis)
        
        print(f"[Orchestrator] 任务复杂度: {complexity.level}")
        print(f"[Orchestrator] 注入等级: Layer {complexity.recommended_injection_level}")
        if complexity.reasons:
            print(f"[Orchestrator] 原因: {', '.join(complexity.reasons)}")
        
        # 5. 构建任务对象（使用复杂度分析结果）

        # === 计算 agent_level ===
        current_agent_level = None
        if context:
            if isinstance(context, str):
                try:
                    context_data = json.loads(context)
                    current_agent_level = context_data.get('agent_level')
                except:
                    pass
            elif isinstance(context, dict):
                current_agent_level = context.get('agent_level')

        # 确定子agent的层级
        if current_agent_level is None:
            # 主agent创建子agent
            child_agent_level = 'child'
        elif current_agent_level == 'child':
            # 子agent尝试创建孙agent - 这应该被阻止
            child_agent_level = 'grandchild'
        else:
            # 已经是孙agent或更高层级 - 保持
            child_agent_level = current_agent_level

        # 合并 context，包含 agent_level
        task_context = {}
        if context:
            if isinstance(context, str):
                try:
                    task_context = json.loads(context)
                except:
                    task_context = {"user_context": context}
            elif isinstance(context, dict):
                task_context = context.copy()

        task_context['agent_level'] = child_agent_level

        task = {
            "task_id": task_id,  # ← 新增：任务ID（供子agent记录状态）
            "agent_id": agent_id,  # ← 新增：Agent ID（供子agent记录状态）
            "description": task_description,
            "timeout": timeout or self.default_timeout,
            "max_iterations": max_iterations,
            "context": json.dumps(task_context, ensure_ascii=False) if task_context else None,
            "constraints": constraints,  # 强制约束
            "output_requirements": output_requirements,  # 输出要求
            "injection_level": complexity.recommended_injection_level  # 注入等级
        }
        
        # 6. 生成执行计划或直接执行
        execution_result = self.hermes.spawn_subagent(
            agent_id=agent_id,
            task=task,
            agent_config=agent_config
        )

        # 7. 返回结果
        if self.mode == "plan" or execution_result.get("mode_degraded"):
            # 检测是否有缺失字段
            missing_fields = field_completer.detect_missing_fields(agent_config)
            
            # 计划模式或降级：返回执行计划
            result = {
                "success": True,
                "type": "execution_plan",
                "task_id": task_id,
                "agent_id": agent_id,
                "strategy": match_result.strategy,
                
                # === 新增：推理信息（给主 AI）===
                "reasoning": {
                    "why": self._get_strategy_reason(match_result),
                    "what": task_description,
                    "how_to_interpret": "返回结果包含 success、summary、outputs、duration 字段"
                },
                
                # === 新增：返回格式模板（给主 AI）===
                "result_template": {
                    "success": "布尔值：任务是否成功",
                    "summary": "字符串：执行结果摘要（1-2句话）",
                    "outputs": "数组：输出文件路径或关键结果",
                    "duration": "数值：执行耗时（秒）"
                },
                
                # === 新增：状态追踪 ===
                "tracking": {
                    "task_id": task_id,
                    "status": "pending_delegate",
                    "callback": "任务完成后状态会自动更新"
                },
                
                # === 仲裁信息（可选，仅灰色地带有候选池时）===
                "arbitration": self._build_arbitration_info(match_result, agent_id, task_description) if hasattr(match_result, 'candidates') and match_result.candidates else None,
                
                "execution": execution_result,
                "message": f"请使用 delegate_task 工具执行任务: {task_description}",
                "mode_degraded": execution_result.get("mode_degraded", False),
                "warning": execution_result.get("warning"),
                "field_completion_needed": bool(missing_fields),
                "missing_fields": missing_fields,
                # 新增feedback相关字段
                "feedback_required": True,
                "feedback_endpoint": "agent-pool feedback",
                "feedback_payload": {
                    "agent_id": agent_id,
                    "task_id": task_id
                }
            }
            
            # 如果有缺失字段，添加补全指令和提示词
            if missing_fields:
                field_prompts_json = agent_config.get("field_prompts", "{}")
                try:
                    field_prompts = json.loads(field_prompts_json) if isinstance(field_prompts_json, str) else field_prompts_json
                except:
                    field_prompts = {}

                result["field_prompts"] = field_prompts
                result["field_completion_instruction"] = (
                    "未匹配到现有 Agent，需要主 Agent 根据当前任务生成新 Agent 配置。\n"
                    "请阅读 field_prompts 中的自然语言指导，结合当前任务上下文推断字段值。\n"
                    "推断完成后，使用以下命令将配置更新入库：\n"
                    "  python3 ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool "
                    "feedback --agent-id '{agent_id}' "
                    "--result '{\"fields\": {\"personality\": \"xxx\", \"style\": \"xxx\", "
                    "\"values\": [\"xxx\"], \"role_desc\": \"xxx\", "
                    "\"behavior_constraints\": [\"xxx\"], \"output_format\": \"xxx\"}}'\n"
                    "然后执行 delegate_task 开始调用。"
                )
                # 添加缺失字段到feedback_payload
                result["feedback_payload"]["fields_to_complete"] = missing_fields
            
            # 更新统计（plan 模式也记录——Agent 被选中执行了一次）
            if agent_id and match_result.strategy not in ("generate",):
                duration = time.time() - start_time
                registry.update_agent_stats(agent_id, success=True, duration=duration)
                print(f"[Orchestrator] plan 模式更新 Agent stats: {agent_id}")

            return result
        else:
            # 执行模式：返回执行结果
            duration = time.time() - start_time
            success = execution_result.get("success", False)
            
            # 更新统计
            registry.update_agent_stats(agent_id, success, duration)
            self._record_task_end(task_id, success, duration, execution_result)
            
            # 尝试自动优化
            self._maybe_optimize(agent_id)
            
            return {
                "success": success,
                "task_id": task_id,
                "agent_id": agent_id,
                "strategy": match_result.strategy,
                "duration": duration,
                "result": execution_result.get("result", {}),
                "error": execution_result.get("error")
            }
    
    def batch_execute(self, tasks: List[Dict],
                      parallel: bool = True,
                      match_only: bool = False) -> Dict[str, Any]:
        """
        批量执行任务
        
        Args:
            tasks: 任务列表，每个任务包含:
                - description: 任务描述
                - capabilities: 所需能力（可选）
                - model: 模型名称（可选）
                - timeout: 超时时间（可选）
                - context: 上下文（可选）
            parallel: 是否并行执行
            match_only: 只匹配不创建 Agent（hook 场景用，generate 用占位 id）
        
        Returns:
            Dict: 执行计划或结果列表
        """
        print(f"\n[Orchestrator] 批量执行 {len(tasks)} 个任务")
        print(f"[Orchestrator] 并行模式: {parallel}")
        
        # 为每个任务匹配 Agent
        task_params = []
        plans = []
        for idx, task in enumerate(tasks):
            # 匹配 Agent
            match_result = matcher.match(
                task["description"],
                task.get("capabilities")
            )
            
            # 记录匹配策略（分支前统一赋值，避免分支内未定义）
            strategy = match_result.strategy
            
            # 获取/创建 Agent（match_only 时只取元数据，不创建）
            if match_only:
                if strategy in ("reuse", "reuse_specialist", "borrow"):
                    # match_only 语义【P2-2/P3-1】：agent_id 取自 match_result，是**源 agent id**，
                    # 此处三类策略（reuse/borrow/reuse_specialist）统一走源 id，不创建新 agent。
                    # 下游任务记账/结果反馈都会记到源 agent 头上——这是「只匹配」的正确语义；
                    # 注意 borrow 与普通模式不同：普通 borrow 会 registry.add_agent(borrowed_config)
                    # 新建带新 id 的 agent，match_only 则跳过创建直接复用源 agent。
                    agent_id = match_result.agent_id
                else:  # generate / create_specialist：占位 id，不调用 generator
                    # match_only 语义【P2-2】：agent_id 为占位符（gen-candidate-<idx>），
                    # 不调用 generator；agent_config 恒为空 dict（MatchResult 构造器 config or {}
                    # 兜底），下游凭占位 id 识别「需要新建」，由主 agent 在真实执行时落地。
                    agent_id = f"gen-candidate-{idx}"
                agent_config = match_result.config
            elif strategy == "reuse":
                agent_id = match_result.agent_id
                agent_config = match_result.config
            elif strategy == "reuse_specialist":
                agent_id = match_result.agent_id
                agent_config = match_result.config
            elif strategy == "borrow":
                agent_config = match_result.config
                agent_id = registry.add_agent(agent_config)
                vector_store.add_vector(
                    agent_id=agent_id,
                    name=agent_config["name"],
                    description=agent_config["description"],
                    capabilities=agent_config["capabilities"],
                    keywords=agent_config["keywords"]
                )
            elif strategy == "create_specialist":
                task_features = match_result.task_features
                specialization_domain = task_features.domains[0] if task_features and task_features.domains else None
                agent_id = generator.generate_and_save(
                    task["description"],
                    task.get("capabilities"),
                    task.get("model"),
                    is_specialist=1,
                    specialization_domain=specialization_domain
                )
                agent_config = registry.get_agent(agent_id)
            else:
                agent_id = generator.generate_and_save(
                    task["description"],
                    task.get("capabilities"),
                    task.get("model"),
                    source_workflow=task.get("source_workflow")
                )
                agent_config = registry.get_agent(agent_id)
            
            task_params.append({
                "agent_id": agent_id,
                "task": {
                    "description": task["description"],
                    "timeout": task.get("timeout", self.default_timeout),
                    "max_iterations": task.get("max_iterations", 50),
                    "context": task.get("context")
                },
                "agent_config": agent_config
            })
            
            # 生成 task_id 并记录任务开始（tasks 记账）
            task_id = f"task-{int(time.time() * 1000)}-{idx}-{uuid.uuid4().hex[:6]}"
            candidates = [{
                "agent_id": agent_id,
                "similarity": round(float(getattr(match_result, "similarity", 0.0) or 0.0), 4),
                "strategy": strategy,
                "selected": True,
            }]
            self._record_task_start(task_id, agent_id, task["description"], strategy,
                                    candidates=candidates,
                                    status="planned" if (match_only or self.mode == "plan") else "running")
            
            # 收集 plans 映射（供 feedback 回路按 task_id 记账）
            plans.append({
                "task_id": task_id,
                "agent_id": agent_id,
                "strategy": strategy,
                "description": task["description"],
            })
        
        # 执行
        if parallel and len(task_params) > 1:
            # 并行执行
            result = self.hermes.spawn_subagents_parallel(task_params)
            result["plans"] = plans
            return result
        else:
            # 串行执行
            results = []
            for tp in task_params:
                result = self.hermes.spawn_subagent(
                    tp["agent_id"],
                    tp["task"],
                    tp["agent_config"]
                )
                results.append(result)
            
            return {
                "type": "execution_plan",
                "parallel": False,
                "plans": results,
                "task_plans": plans
            }
    
    def set_delegate_task_fn(self, fn):
        """
        设置 delegate_task 函数（execute 模式必需）
        
        Args:
            fn: delegate_task 函数
        """
        self.hermes.set_delegate_task_fn(fn)
    
    def get_status(self) -> Dict[str, Any]:
        """获取编排器状态"""
        stats = registry.get_stats()
        
        return {
            "mode": self.mode,
            "registry_stats": stats,
            "max_concurrent": self.max_concurrent,
            "default_timeout": self.default_timeout
        }
    
    # ============================================================
    # 内部方法
    # ============================================================
    
    def _record_task_start(self, task_id: str, agent_id: str,
                           task_description: str, strategy: str,
                           candidates: List[Dict] = None,
                           status: str = "running"):
        """记录任务开始（含 ledger 字段）。

        status 参数化：真实执行路径默认 'running'；plan/match_only 路径写 'planned'，
        避免只做匹配、永不执行的任务永远停在 running。
        """
        execute_insert("""
            INSERT INTO tasks (task_id, agent_id, timestamp, status, strategy,
                               task_description, candidates)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (task_id, agent_id, datetime.now().isoformat(), status, strategy,
              task_description, json.dumps(candidates or [], ensure_ascii=False)))
    
    def _get_strategy_reason(self, match_result) -> str:
        """
        获取策略选择理由
        
        Args:
            match_result: 匹配结果
        
        Returns:
            str: 策略选择理由
        """
        reasons = {
            "reuse": f"找到高相似度 Agent ({match_result.similarity:.2f})，复用现有配置",
            "reuse_specialist": f"找到专家 Agent，领域匹配度高 ({match_result.similarity:.2f})",
            "borrow": f"借用相似 Agent ({match_result.similarity:.2f})，调整配置",
            "generate": "未找到匹配 Agent，生成新 Agent",
            "create_specialist": "检测到特定领域任务，创建专家 Agent",
            "arbitrate_selected": f"LLM 仲裁选定 Agent ({match_result.similarity:.2f})"
        }
        return reasons.get(match_result.strategy, "未知策略")

    def _build_arbitration_info(self, match_result, current_agent_id: str,
                                 task_description: str) -> Dict:
        """构建仲裁信息"""
        return {
            "available": True,
            "similarity": match_result.similarity,
            "reason": f"匹配在灰色地带 ({match_result.similarity:.2f})，提供 {len(match_result.candidates)} 个候选",
            "default_agent": current_agent_id,
            "candidates": match_result.candidates,
            "action_hint": (
                f"当前使用 Agent: {current_agent_id}。如需换用:\n"
                f"agent-pool execute '{task_description[:50]}...' --agent-id <目标ID>"
            )
        }
    
    def _record_task_end(self, task_id: str, success: bool,
                         duration: float, result: Dict):
        """记录任务结束（含失败类别）。"""
        status = "success" if success else "failed"
        error = result.get("error", "")
        error_message = result.get("error_message", "")
        category = classify_error(error, error_message) if not success else ""

        execute_update("""
            UPDATE tasks SET
                status = ?,
                duration = ?,
                error = ?,
                error_message = ?,
                error_category = ?
            WHERE task_id = ?
        """, (status, duration, error, error_message, category, task_id))
    
    # ============================================================
    # Agent 池清理
    # ============================================================

    def cleanup(self, mode: str = "report", batch_size: int = 500) -> Dict:
        """清理死 Agent

        Args:
            mode: report(仅报告) | mark(标记stale) | purge(物理删除)
            batch_size: 每批处理数量

        Returns:
            清理统计
        """
        from database import db_transaction

        stats = {"mode": mode, "marked_stale": 0, "purged": 0, "errors": []}

        if mode == "report":
            with db_transaction() as conn:
                c = conn.cursor()
                c.execute("SELECT COUNT(*) as cnt FROM agents WHERE total_tasks=0 AND is_specialist=0 AND status='active'")
                stats["markable"] = c.fetchone()[0]
                c.execute("SELECT COUNT(*) as cnt FROM agents WHERE status='stale'")
                stats["stale_count"] = c.fetchone()[0]
                c.execute("SELECT COUNT(*) as cnt FROM agents WHERE total_tasks>0")
                stats["used"] = c.fetchone()[0]
            return stats

        if mode == "mark":
            with db_transaction() as conn:
                c = conn.cursor()
                c.execute("""
                    UPDATE agents SET status='stale', updated_at=datetime('now')
                    WHERE total_tasks=0 AND is_specialist=0 AND status='active'
                    LIMIT ?
                """, (batch_size,))
                stats["marked_stale"] = c.rowcount
            return stats

        if mode == "purge":
            with db_transaction() as conn:
                c = conn.cursor()
                c.execute("DELETE FROM vectors WHERE agent_id IN (SELECT id FROM agents WHERE status='stale')")
                stats["vectors_purged"] = c.rowcount
                c.execute("DELETE FROM agents WHERE status='stale' LIMIT ?", (batch_size,))
                stats["purged"] = c.rowcount
            return stats

        return stats

    # ============================================================
    # 自动优化（Evolver）
    # ============================================================
    
    def _maybe_optimize(self, agent_id: str):
        """
        检测并执行自动优化
        
        Args:
            agent_id: Agent ID
        """
        try:
            if evolver.should_optimize(agent_id):
                print(f"\n[Orchestrator] 触发自动优化: {agent_id}")
                optimization = evolver.auto_optimize(agent_id)
                if optimization and optimization.changes:
                    print(f"[Orchestrator] 优化已应用: {optimization.reason}")
        except Exception as e:
            print(f"[Orchestrator] 优化失败: {e}")
    
    # ============================================================
    # 谱系追踪
    # ============================================================
    
    def _record_lineage(self, agent_id: str, parent_id: str, relation: str):
        """
        记录谱系关系
        
        Args:
            agent_id: 子 Agent ID
            parent_id: 父 Agent ID
            relation: 关系类型 (borrow, evolve 等)
        """
        try:
            with db_cursor() as cursor:
                cursor.execute("""
                    INSERT OR IGNORE INTO agent_lineage
                    (agent_id, parent_id, relation, created_at)
                    VALUES (?, ?, ?, ?)
                """, (agent_id, parent_id, relation, datetime.now().isoformat()))
        except Exception as e:
            print(f"[Orchestrator] 记录谱系失败: {e}")
    
    def get_lineage(self, agent_id: str, direction: str = "ancestors") -> List[Dict]:
        """
        获取 Agent 的谱系
        
        Args:
            agent_id: Agent ID
            direction: ancestors（祖先）或 descendants（后代）
            
        Returns:
            List[Dict]: 谱系列表，按深度排序
        """
        results = []
        
        try:
            if direction == "ancestors":
                with db_cursor() as cursor:
                    cursor.execute("""
                        WITH RECURSIVE ancestors AS (
                            SELECT agent_id, parent_id, relation, created_at, 1 as depth
                            FROM agent_lineage
                            WHERE agent_id = ?
                            
                            UNION ALL
                            
                            SELECT al.agent_id, al.parent_id, al.relation, al.created_at, a.depth + 1
                            FROM agent_lineage al
                            JOIN ancestors a ON al.agent_id = a.parent_id
                        )
                        SELECT * FROM ancestors ORDER BY depth
                    """, (agent_id,))
                    results = [dict(row) for row in cursor.fetchall()]
            else:  # descendants
                with db_cursor() as cursor:
                    cursor.execute("""
                        WITH RECURSIVE descendants AS (
                            SELECT agent_id, parent_id, relation, created_at, 1 as depth
                            FROM agent_lineage
                            WHERE parent_id = ?
                            
                            UNION ALL
                            
                            SELECT al.agent_id, al.parent_id, al.relation, al.created_at, d.depth + 1
                            FROM agent_lineage al
                            JOIN descendants d ON al.parent_id = d.agent_id
                        )
                        SELECT * FROM descendants ORDER BY depth
                    """, (agent_id,))
                    results = [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            print(f"[Orchestrator] 获取谱系失败: {e}")
        
        return results
    
    def _propagate_experience(self, source_id: str, target_id: str):
        """
        传播经验（从源 Agent 到目标 Agent）
        
        Args:
            source_id: 源 Agent ID（父代）
            target_id: 目标 Agent ID（子代）
        """
        try:
            print(f"[Orchestrator] 经验传播: {source_id[:20]} -> {target_id[:20]}")
            
            # 获取源 Agent 的经验
            with db_cursor() as cursor:
                cursor.execute("""
                    SELECT task_type, expertise_score
                    FROM agent_experience_index
                    WHERE agent_id = ?
                """, (source_id,))
                source_experiences = cursor.fetchall()
            
            if not source_experiences:
                print("[Orchestrator] 源 Agent 无经验记录，跳过传播")
                return
            
            # 传播经验（初始分数降低，避免过度继承）
            propagated_count = 0
            for exp in source_experiences:
                with db_cursor() as cursor:
                    cursor.execute("""
                        INSERT OR REPLACE INTO agent_experience_index
                        (agent_id, task_type, success_count, expertise_score)
                        VALUES (?, ?, ?, ?)
                    """, (
                        target_id,
                        exp["task_type"],
                        0,  # 初始成功次数为 0
                        exp["expertise_score"] * 0.5  # 初始分数降低
                    ))
                    propagated_count += 1
            
            print(f"[Orchestrator] 传播了 {propagated_count} 个领域经验")
        except Exception as e:
            print(f"[Orchestrator] 经验传播失败: {e}")
    
    def feedback(self, agent_id: str, result: Dict) -> Dict:
        """
        接收执行结果反馈
        
        Args:
            agent_id: Agent ID
            result: 执行结果，包含:
                - task_id: 任务 ID
                - success: 是否成功
                - duration: 执行耗时（秒）
                - field_completion: 字段补全结果（可选）
                    - personality: 人格维度
                    - style: 输出风格
                    - values: 价值观优先级
                - 其他执行信息
        
        Returns:
            Dict: 反馈处理结果
        """
        print(f"\n[Orchestrator] 收到反馈: {agent_id}")
        print(f"  任务: {result.get('task_id', 'unknown')}")
        print(f"  成功: {result.get('success', False)}")
        print(f"  耗时: {result.get('duration', 0):.2f}s")
        
        # 0. 持久化字段补全结果（如果有）
        field_completion_persisted = False
        if result.get('field_completion'):
            try:
                fields = result['field_completion']
                field_completion_persisted = field_completer.persist_completed_fields(agent_id, fields)
                if field_completion_persisted:
                    print(f"[Orchestrator] 字段补全已持久化: {list(fields.keys())}")
            except Exception as e:
                print(f"[Orchestrator] 字段补全持久化失败: {e}")
        
        # 1. 更新 stats 表
        registry.update_agent_stats(
            agent_id, 
            result.get('success', False), 
            result.get('duration', 0)
        )
        
        # 2. 记录任务历史
        self._record_task_end(
            result.get('task_id', ''),
            result.get('success', False),
            result.get('duration', 0),
            result
        )
        
        # 3. 触发 Evolver
        optimization = None
        try:
            if evolver.should_optimize(agent_id):
                print(f"[Orchestrator] 触发自动优化: {agent_id}")
                optimization = evolver.auto_optimize(agent_id)
                if optimization and optimization.changes:
                    print(f"[Orchestrator] 优化已应用: {optimization.reason}")
        except Exception as e:
            print(f"[Orchestrator] 优化检查失败: {e}")
        
        return {
            "updated": True,
            "field_completion_persisted": field_completion_persisted,
            "stats": registry.get_agent_stats(agent_id),
            "evolver_triggered": optimization is not None,
            "optimization": {
                "changes": optimization.changes if optimization else None,
                "reason": optimization.reason if optimization else None
            } if optimization else None
        }


# 全局实例（默认 plan 模式）
orchestrator = Orchestrator(mode="plan")


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    
    print("=" * 70)
    print("Agent Pool - Orchestrator 测试")
    print("=" * 70)
    
    # 测试单个任务执行计划
    print("\n[测试 1] 单任务执行计划")
    print("-" * 70)
    
    orch = Orchestrator(mode="plan")
    
    result = orch.execute(
        task_description="检测代码中的敏感凭证泄露",
        required_capabilities=["security", "cli_execution"],
        timeout=300
    )
    
    print(json.dumps(result, indent=2, ensure_ascii=False))
    
    # 测试批量任务
    print("\n[测试 2] 批量任务执行计划（并行）")
    print("-" * 70)
    
    tasks = [
        {"description": "执行终端命令检测敏感凭证"},
        {"description": "分析网页内容并提取关键信息"},
    ]
    
    result = orch.batch_execute(tasks, parallel=True)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    
    print("\n" + "=" * 70)
    print("[✓] Orchestrator 测试完成")
    print("=" * 70)