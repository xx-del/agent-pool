#!/usr/bin/env python3
"""
Agent Pool - Matcher 模块 (语义增强版)

智能匹配 Agent，支持：
- REUSE: 复用现有 Agent
- BORROW: 借用配置创建新 Agent
- GENERATE: 生成全新 Agent
- REUSE_SPECIALIST: 使用专家 Agent
- CREATE_SPECIALIST: 创建专家 Agent
"""

import json
from typing import Optional, List, Dict, Any
from datetime import datetime

from logger import logger
from config import (
    REUSE_THRESHOLD,
    BORROW_THRESHOLD,
    DEFAULT_MODEL,
    CAPABILITIES,
    COMPREHENSIVE_WEIGHTS,
    DEFAULT_PERSONALITY,
    DEFAULT_STYLE
)
from registry import registry
from vector_store import vector_store
from embedding import get_embedding, cosine_similarity
from task_analyzer import TaskFeatures, task_analyzer
from specialization import SpecializationDecision, specialization_trigger
from templates import template_manager
from vector_indexer import enhanced_search
from similarity import similarity_calculator, SimilarityCalculator


class MatchResult:
    """匹配结果"""
    
    def __init__(self, strategy: str, agent_id: str = None,
                 similarity: float = 0.0, config: Dict = None,
                 message: str = "", task_features: TaskFeatures = None):
        self.strategy = strategy  # reuse / borrow / generate / reuse_specialist / create_specialist
        self.agent_id = agent_id
        self.similarity = similarity
        self.config = config or {}
        self.message = message
        self.task_features = task_features  # 任务特征
    
    def to_dict(self) -> Dict[str, Any]:
        result = {
            "strategy": self.strategy,
            "agent_id": self.agent_id,
            "similarity": self.similarity,
            "config": self.config,
            "message": self.message
        }
        if self.task_features:
            result["task_features"] = {
                "complexity": self.task_features.complexity,
                "domains": self.task_features.detected_domains,
                "confidence": self.task_features.confidence
            }
        return result


class SmartMatcher:
    """智能匹配器（语义增强版）"""
    
    def __init__(self):
        self.reuse_threshold = REUSE_THRESHOLD
        self.borrow_threshold = BORROW_THRESHOLD
    
    def match(self, task_description: str, 
              required_capabilities: List[str] = None,
              exclude_ids: List[str] = None,
              workflow_context: Dict = None) -> MatchResult:
        """
        智能匹配 Agent
        
        职责分离：支持无能力声明模式
        - 无 required_capabilities：完全依赖推断
        - 有 required_capabilities：作为过滤条件
        
        Args:
            task_description: 任务描述
            required_capabilities: 所需能力列表（可选）
            exclude_ids: 排除的 Agent ID 列表
            workflow_context: 工作流上下文
        
        Returns:
            MatchResult: 匹配结果
        """
        exclude_ids = exclude_ids or []
        
        # ========================================
        # 阶段 1: 任务特征分析
        # ========================================
        logger.info("阶段1: 分析任务特征...")
        task_features = task_analyzer.analyze(task_description, required_capabilities)

        # 如果有工作流上下文，标记
        if workflow_context:
            task_features.has_workflow_context = True
            task_features.workflow_name = workflow_context.get("workflow_name")

        logger.info(f"  复杂度: {task_features.complexity}")
        logger.info(f"  领域: {task_features.detected_domains}")
        logger.info(f"  置信度: {task_features.confidence:.2f}")
        
        # ========================================
        # 阶段 2: 查找专家 Agent
        # ========================================
        logger.info("阶段2: 查找专家 Agent...")
        workflow_name = workflow_context.get("workflow_name") if workflow_context else None
        specialist = self._find_specialist(task_features, workflow_name)

        if specialist:
            logger.info(f"  找到专家: {specialist['id']}")
            return MatchResult(
                strategy="reuse_specialist",
                agent_id=specialist["id"],
                similarity=0.90,  # 专家匹配高分
                config=specialist,
                message=f"使用专家 Agent {specialist['id']} (领域: {specialist.get('specialization_domain')})",
                task_features=task_features
            )
        
        # ========================================
        # 阶段 3: 检查是否应该创建专家
        # ========================================
        logger.info("阶段3: 检查专业化条件...")
        spec_decision = specialization_trigger.should_create_specialist(
            task_features,
            matched_agent_id=None
        )

        if spec_decision.should_create:
            logger.info(f"  满足专业化条件: {spec_decision.reason}")
            # 先尝试 BORROW 配置
            borrowed_config = self._try_borrow_for_specialist(
                task_description,
                task_features,
                required_capabilities
            )
            
            return MatchResult(
                strategy="create_specialist",
                similarity=0.0,
                config=borrowed_config,
                message=f"创建专家 Agent: {spec_decision.reason}",
                task_features=task_features
            )
        
        # ========================================
        # 阶段 4: 标准匹配流程
        # ========================================
        logger.info("阶段4: 标准匹配流程...")
        return self._standard_match(
            task_description,
            required_capabilities,
            exclude_ids,
            task_features
        )
    
    def _find_specialist(self, task_features: TaskFeatures, workflow_name: str = None) -> Optional[Dict]:
        """查找专家 Agent
        
        Args:
            task_features: 任务特征
            workflow_name: 工作流名称（如果有工作流上下文）
        
        Returns:
            匹配的专家 Agent 或 None
        """
        if not task_features.detected_domains:
            return None
        
        # 按领域查找专家
        for domain in task_features.detected_domains:
            agents = registry.query({
                "is_specialist": 1,
                "specialization_domain": domain,
                "status": "active"
            })
            
            if agents:
                # 工作流上下文隔离：优先匹配同工作流专家，其次匹配通用专家
                candidate = None
                for agent in agents:
                    source_workflow = agent.get("source_workflow")
                    
                    # 同工作流专家优先
                    if workflow_name and source_workflow == workflow_name:
                        candidate = agent
                        break
                    
                    # 通用专家（无工作流来源）作为备选
                    if source_workflow is None or source_workflow == "":
                        if candidate is None:
                            candidate = agent
                
                if candidate is None:
                    # 无工作流上下文时，取第一个
                    candidate = agents[0]
                
                # 新建专家 success_rate=0，允许复用
                # 有任务历史的专家要求 success_rate >= 0.5
                total_tasks = candidate.get("total_tasks", 0)
                success_rate = candidate.get("success_rate", 0)
                
                if total_tasks == 0 or success_rate >= 0.5:
                    return candidate
        
        return None
    
    def _try_borrow_for_specialist(self, task_description: str,
                                    task_features: TaskFeatures,
                                    required_capabilities: List[str]) -> Dict:
        """为专家创建尝试借用配置"""
        # 查找相似 Agent 作为基础
        search_results = vector_store.search_by_description(
            task_description,
            capabilities=required_capabilities,
            limit=5
        )
        
        if search_results:
            best = search_results[0]
            source_agent = registry.get_agent(best["agent_id"])
            
            if source_agent:
                return self._create_specialist_config(
                    source_agent,
                    task_description,
                    task_features,
                    required_capabilities
                )
        
        # 没有可借用的配置，生成基础配置
        return self._generate_base_specialist_config(
            task_description,
            task_features,
            required_capabilities
        )
    
    def _standard_match(self, task_description: str,
                        required_capabilities: List[str],
                        exclude_ids: List[str],
                        task_features: TaskFeatures) -> MatchResult:
        """标准匹配流程（多维度综合搜索）"""
        
        # ========================================
        # 阶段 A: 多维度综合搜索
        # ========================================
        logger.info("阶段 A: 多维度综合搜索...")

        # 1. 推断角色和人格
        role = self._infer_role_from_features(task_features)
        personality = self._infer_personality_from_features(task_features)
        task_type = task_features.task_type

        logger.info(f"  推断角色: {role}")
        logger.info(f"  推断人格: {personality}")
        logger.info(f"  任务类型: {task_type}")

        # 2. 调用增强搜索（完整4维度）
        comprehensive_results = []

        try:
            comprehensive_results = enhanced_search.search_comprehensive(
                role=role,
                task_type=task_type,
                personality=personality,
                task_description=task_description,
                required_capabilities=required_capabilities,
                weights=COMPREHENSIVE_WEIGHTS
            )
            logger.info(f"  找到 {len(comprehensive_results)} 个候选 Agent")
        except Exception as e:
            logger.error(f"  增强搜索失败: {e}，回退到描述搜索")

        # 3. 如果增强搜索无结果，回退到描述搜索
        if not comprehensive_results:
            logger.info("回退到描述搜索...")
            comprehensive_results = self._fallback_description_search(
                task_description, required_capabilities
            )
        
        # 4. 过滤排除的 IDs
        comprehensive_results = [
            r for r in comprehensive_results 
            if r.get("agent_id") not in exclude_ids
        ]
        
        if not comprehensive_results:
            return MatchResult(
                strategy="generate",
                message="没有找到匹配的 Agent，将生成新 Agent",
                task_features=task_features
            )
        
        # 5. 能力过滤（可选）
        # 无能力声明时，信任推断结果，跳过过滤
        if required_capabilities:
            comprehensive_results = self._filter_by_capabilities(
                comprehensive_results, required_capabilities
            )
            
            if not comprehensive_results:
                return MatchResult(
                    strategy="generate",
                    message="没有找到满足能力要求的 Agent，将生成新 Agent",
                    task_features=task_features
                )
        # else: 使用推断的 task_features.required_capabilities，不过滤
        # 职责分离：Agent池信任自己的推断能力
        
        # 6. 取最高分
        best = comprehensive_results[0]
        similarity = best.get("similarity", 0.0)
        agent_id = best.get("agent_id")

        logger.info(f"  最佳匹配: {agent_id} (相似度: {similarity:.4f})")
        
        # ========================================
        # 阶段 B: 策略选择
        # ========================================
        agent = registry.get_agent(agent_id)
        
        # 删除"低复杂度+能力匹配 → REUSE"逻辑
        # 原因：统一使用固定阈值，禁止根据复杂度调整策略
        
        # 使用固定阈值（禁止根据复杂度调整）
        reuse_threshold = 0.75
        borrow_threshold = 0.60

        logger.info(f"  固定阈值: REUSE={reuse_threshold}, BORROW={borrow_threshold}")
        
        # 获取相似度分解信息（如果有）
        breakdown = best.get("breakdown")
        breakdown_info = ""
        if breakdown:
            breakdown_info = f" [角色:{breakdown.get('role', 0):.2f} 经验:{breakdown.get('experience', 0):.2f} 人格:{breakdown.get('personality', 0):.2f} 能力:{breakdown.get('capability', 0):.2f}]"
        
        # 相似度判断（自适应阈值）
        if similarity >= reuse_threshold:
            if agent and agent.get("status") == "active":
                return MatchResult(
                    strategy="reuse",
                    agent_id=agent_id,
                    similarity=similarity,
                    config=agent,
                    message=f"复用 Agent {agent_id} (相似度: {similarity:.4f}){breakdown_info}",
                    task_features=task_features
                )
        
        elif similarity >= borrow_threshold:
            if agent:
                borrowed_config = self._create_borrowed_config(
                    agent, 
                    task_description,
                    required_capabilities
                )
                return MatchResult(
                    strategy="borrow",
                    agent_id=agent_id,
                    similarity=similarity,
                    config=borrowed_config,
                    message=f"借用 Agent {agent_id} 配置 (相似度: {similarity:.4f}){breakdown_info}",
                    task_features=task_features
                )
        
        # GENERATE: 生成新 Agent
        return MatchResult(
            strategy="generate",
            similarity=similarity,
            message=f"相似度过低 ({similarity:.4f})，将生成新 Agent",
            task_features=task_features
        )
    
    def _fallback_description_search(self, task_description: str,
                                      required_capabilities: List[str]) -> List[Dict]:
        """回退到描述搜索"""
        results = vector_store.search_by_description(
            task_description,
            capabilities=required_capabilities,
            limit=20
        )
        return results
    
    def _filter_by_capabilities(self, results: List[Dict], 
                                 required_capabilities: List[str]) -> List[Dict]:
        """按能力过滤结果"""
        filtered = []
        required_caps = set(required_capabilities)
        
        for result in results:
            agent_id = result.get("agent_id")
            agent = registry.get_agent(agent_id)
            
            if agent:
                agent_caps = set(agent.get("capabilities", []))
                if required_caps.issubset(agent_caps):
                    filtered.append(result)
        
        return filtered
    
    def _infer_role_from_features(self, task_features: TaskFeatures) -> str:
        """从任务特征推断角色"""
        task_type = task_features.task_type
        domains = task_features.detected_domains
        
        # 任务类型到角色映射
        type_to_role = {
            "cli_execution": "executor",
            "file_operation": "executor",
            "security_scan": "scanner",
            "ai_analysis": "analyst",
            "data_processing": "analyst",
            "network_operation": "researcher"
        }
        
        if task_type in type_to_role:
            return type_to_role[task_type]
        
        # 领域到角色映射
        domain_to_role = {
            "port_scanning": "scanner",
            "credential_detection": "scanner",
            "url_analysis": "researcher",
            "date_parsing": "executor",
            "dns_resolution": "executor",
            "file_processing": "executor",
            "ai_analysis": "analyst"
        }
        
        if domains:
            for domain in domains:
                if domain in domain_to_role:
                    return domain_to_role[domain]
        
        return "executor"
    
    def _infer_personality_from_features(self, task_features: TaskFeatures) -> str:
        """从任务特征推断人格"""
        complexity = task_features.complexity
        domains = task_features.detected_domains
        
        # 高复杂度 → detailed/rigorous
        if complexity == "high":
            # 安全相关 → rigorous
            if "credential_detection" in domains or "port_scanning" in domains:
                return "rigorous"
            return "detailed"
        
        # 低复杂度 → concise
        if complexity == "low":
            return "concise"
        
        # 中等复杂度 → balanced
        return DEFAULT_PERSONALITY
    
    def _create_borrowed_config(self, source_agent: Dict,
                                 task_description: str,
                                 required_capabilities: List[str] = None) -> Dict:
        """创建借用配置"""
        timestamp = datetime.now().strftime("%Y-%m-%d-%H%M%S-%f")[:26]  # 精确到微秒
        safe_name = task_description[:30].replace(" ", "-").lower()
        safe_name = "".join(c if c.isalnum() or c == "-" else "" for c in safe_name)
        new_id = f"{safe_name}-borrowed-{timestamp}"
        
        # 合并能力
        source_caps = set(source_agent.get("capabilities", []))
        required_caps = set(required_capabilities or [])
        merged_caps = list(source_caps | required_caps)
        
        # 获取模板推荐
        template_rec = template_manager.recommend_template(task_description, required_capabilities)
        
        return {
            "id": new_id,
            "name": f"Borrowed from {source_agent.get('name', source_agent['id'])}",
            "role": source_agent.get("role", template_rec["role"]),
            "personality": source_agent.get("personality", template_rec["personality"]),
            "style": source_agent.get("style", template_rec["style"]),
            "values": source_agent.get("values", template_rec["values"]),
            "description": task_description,
            "model": source_agent.get("model", DEFAULT_MODEL),
            "skills": source_agent.get("skills", []),
            "capabilities": merged_caps,
            "preferences": source_agent.get("preferences", {}),
            "keywords": source_agent.get("keywords", []),
            "evolvable": True,
            "is_specialist": 0,
            "borrowed_from": source_agent["id"],
            "borrow_strategy": True
        }
    
    def _create_specialist_config(self, source_agent: Dict,
                                   task_description: str,
                                   task_features: TaskFeatures,
                                   required_capabilities: List[str]) -> Dict:
        """创建专家 Agent 配置"""
        timestamp = datetime.now().strftime("%Y-%m-%d-%H%M%S-%f")[:26]  # 精确到微秒
        domain = task_features.detected_domains[0] if task_features.detected_domains else "general"
        
        new_id = f"{domain}-specialist-{timestamp}"
        
        # 合并能力
        source_caps = set(source_agent.get("capabilities", []))
        required_caps = set(required_capabilities or [])
        feature_caps = set(task_features.required_capabilities)
        merged_caps = list(source_caps | required_caps | feature_caps)
        
        return {
            "id": new_id,
            "name": f"{domain} 专家",
            "role": "specialist",
            "description": task_description,
            "model": source_agent.get("model", DEFAULT_MODEL),
            "skills": source_agent.get("skills", []),
            "capabilities": merged_caps,
            "preferences": source_agent.get("preferences", {}),
            "keywords": list(set(source_agent.get("keywords", []) + task_features.domain_keywords)),
            "evolvable": True,
            "is_specialist": 1,
            "specialization_domain": domain,
            "specialized_from": source_agent["id"]
        }
    
    def _generate_base_specialist_config(self, task_description: str,
                                          task_features: TaskFeatures,
                                          required_capabilities: List[str]) -> Dict:
        """生成基础专家配置（无借用源）"""
        timestamp = datetime.now().strftime("%Y-%m-%d-%H%M%S-%f")[:26]  # 精确到微秒
        domain = task_features.detected_domains[0] if task_features.detected_domains else "general"
        
        new_id = f"{domain}-specialist-{timestamp}"
        
        return {
            "id": new_id,
            "name": f"{domain} 专家",
            "role": "specialist",
            "description": task_description,
            "model": DEFAULT_MODEL,
            "skills": [],
            "capabilities": list(set(required_capabilities or []) | set(task_features.required_capabilities)),
            "preferences": {},
            "keywords": task_features.domain_keywords,
            "evolvable": True,
            "is_specialist": 1,
            "specialization_domain": domain,
            "specialized_from": None
        }
    
    def get_strategy_description(self, strategy: str) -> str:
        """获取策略描述"""
        descriptions = {
            "reuse": "相似度 >= 0.75，直接复用现有 Agent",
            "borrow": "相似度 0.60-0.75，借用配置创建新 Agent",
            "generate": "相似度 < 0.60，生成全新的 Agent",
            "reuse_specialist": "使用专家 Agent（领域匹配）",
            "create_specialist": "创建专家 Agent（满足专业化条件）"
        }
        return descriptions.get(strategy, "未知策略")


# ============================================================
# 全局实例
# ============================================================

matcher = SmartMatcher()


# ============================================================
# 兼容旧接口
# ============================================================

def match(task_description: str,
          required_capabilities: List[str] = None,
          exclude_ids: List[str] = None) -> MatchResult:
    """兼容旧接口的匹配函数"""
    return matcher.match(task_description, required_capabilities, exclude_ids)


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    logger.info("测试 SmartMatcher...")

    test_cases = [
        "读取文件 /etc/passwd 并显示内容",
        "解析日期范围 20260411 到 20260415 并生成日期列表文件",
        "使用 AI 分析所有 JSON 数据中的 URL 并分类",
        "执行 masscan 端口扫描，IP 列表位于 /tmp/scan_ips.txt",
        "检测代码中的敏感凭证泄露",
        "工作流: 资产收集流程 步骤 1.1 解析日期范围",
    ]

    for desc in test_cases:
        logger.info(f"\n{'='*60}")
        logger.info(f"任务: {desc}")

        result = matcher.match(desc)

        logger.info(f"策略: {result.strategy}")
        logger.info(f"相似度: {result.similarity:.4f}")
        logger.info(f"消息: {result.message}")
        if result.agent_id:
            logger.info(f"Agent ID: {result.agent_id}")

    logger.info(f"\n{'='*60}")
    logger.info("SmartMatcher 测试完成")