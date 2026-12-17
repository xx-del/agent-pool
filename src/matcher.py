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
import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime

from logger import logger
from profile import build_agent_profile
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
from generator import _task_signature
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
                 message: str = "", task_features: TaskFeatures = None,
                 candidates: List[Dict] = None):
        self.strategy = strategy  # reuse / borrow / generate / reuse_specialist / create_specialist
        self.agent_id = agent_id
        self.similarity = similarity
        self.config = config or {}
        self.message = message
        self.task_features = task_features  # 任务特征
        self.candidates = candidates or []  # LLM仲裁候选池
    
    def to_dict(self) -> Dict[str, Any]:
        result = {
            "strategy": self.strategy,
            "agent_id": self.agent_id,
            "similarity": self.similarity,
            "config": self.config,
            "message": self.message
        }
        if self.candidates:
            result["candidates"] = self.candidates
        if self.task_features:
            result["task_features"] = {
                "complexity": self.task_features.complexity,
                "domains": self.task_features.domains,  # 使用安全属性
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
        # 阶段 0: 任务签名直命中（确定性复用）
        # ========================================
        # 同一段步骤描述（日期/ID 归一化后）→ 同一签名。命中即复用，
        # 不再交给永远达不到 0.60/0.75 阈值的 embedding 匹配。
        signature = _task_signature(task_description)
        workflow_name = (workflow_context or {}).get("workflow_name")
        hit = registry.find_by_signature(signature, workflow_name)
        if hit and hit["id"] not in exclude_ids:
            logger.info(f"阶段0: 签名直命中 {hit['id']}")
            return MatchResult(
                strategy="reuse",
                agent_id=hit["id"],
                similarity=1.0,
                config=hit,
                message=f"签名直命中（同步骤复用）: {hit['id']}"
            )
        
        # ========================================
        # 阶段 1: 任务特征分析
        # ========================================
        logger.info("阶段1: 分析任务特征...")
        task_features = task_analyzer.analyze_features(task_description, None)

        # 如果有工作流上下文，标记
        if workflow_context:
            task_features.has_workflow_context = True
            task_features.workflow_name = workflow_context.get("workflow_name")

        logger.info(f"  复杂度: {task_features.complexity}")
        logger.info(f"  领域: {task_features.domains}")  # 使用安全属性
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
            task_features,
            workflow_name=workflow_name
        )

    def _check_agent_relevance(self, task_description: str, agent_info: str, threshold: float = 0.3) -> bool:
        """检查 Agent 与任务描述的相关性

        使用关键词匹配方法，避免 embedding 对短文本的不精确判断。

        Args:
            task_description: 任务描述
            agent_info: Agent ID 或 description
            threshold: 关键词重叠阈值（默认 0.3）

        Returns:
            是否相关
        """
        # 提取任务关键词（中文分词 + 英文单词）
        import re
        task_words = set(re.findall(r'[\u4e00-\u9fa5]+|[a-zA-Z]+', task_description.lower()))
        # 过滤停用词
        stopwords = {'的', '是', '在', '和', '与', '或', '有', '无', '不', '为', '了', '对', '将', '被', '把', '等', '时', '中', '上', '下', '内', '外', '前', '后', '这', '那', '该', '此', '其', '如', '若', '则', '但', '而', '且', '或', '也', '都', '就', '才', '只', '仅', '最', '很', '更', '还', '又', '再', '已', '正', '要', '会', '能', '可', '应', '需', '须', 'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should', 'may', 'might', 'must', 'can', 'to', 'of', 'in', 'for', 'on', 'with', 'at', 'by', 'from', 'as', 'into', 'through', 'during', 'before', 'after', 'above', 'below', 'between', 'under', 'again', 'further', 'then', 'once', 'and', 'but', 'or', 'nor', 'so', 'yet', 'both', 'each', 'few', 'more', 'most', 'other', 'some', 'such', 'no', 'not', 'only', 'own', 'same', 'than', 'too', 'very', 's', 't', 'just', 'don', 'now', 'agent', '执行', '检测', '脚本', '步骤', '条件', '满足'}
        task_keywords = task_words - stopwords
        task_keywords = {w for w in task_keywords if len(w) > 1}  # 过滤单字符

        # 提取 Agent 信息关键词
        agent_words = set(re.findall(r'[\u4e00-\u9fa5]+|[a-zA-Z]+', agent_info.lower()))
        agent_keywords = agent_words - stopwords
        agent_keywords = {w for w in agent_keywords if len(w) > 1}

        # 计算关键词重叠率
        if not task_keywords:
            return True  # 任务无关键词，默认通过

        overlap = task_keywords & agent_keywords
        overlap_ratio = len(overlap) / len(task_keywords) if task_keywords else 0

        if overlap_ratio < threshold:
            logger.warning(
                f"Agent 与任务不相关: {agent_info[:50]}... "
                f"(关键词重叠率: {overlap_ratio:.2f} < {threshold}, "
                f"任务关键词: {task_keywords}, Agent关键词: {agent_keywords}, 重叠: {overlap})"
            )
            return False

        logger.debug(
            f"Agent 与任务相关: {agent_info[:50]}... "
            f"(关键词重叠率: {overlap_ratio:.2f}, 重叠: {overlap})"
        )
        return True

    def _find_specialist(self, task_features: TaskFeatures, workflow_name: str = None) -> Optional[Dict]:
        """查找专家 Agent（增强版：工作流隔离 + 相关性校验）

        修复要点：
        1. 三级候选池（同工作流 > 通用 > 跨工作流）
        2. 跨工作流专家需要相关性验证
        3. 相关性检查失败时尝试其他候选者
        """
        from config import DOMAIN_KEYWORDS
        
        if not task_features.domains:  # 使用安全属性
            return None
        
        # 按领域查找专家
        for domain in task_features.domains:  # 使用安全属性
            agents = registry.query({
                "is_specialist": 1,
                "specialization_domain": domain,
                "status": "active"
            })

            if not agents:
                continue

            # ========================================
            # 修复1: 三级候选池（严格工作流隔离）
            # ========================================
            same_workflow_candidates = []
            generic_candidates = []
            cross_workflow_candidates = []

            for agent in agents:
                source_workflow = agent.get("source_workflow")

                if workflow_name and source_workflow == workflow_name:
                    # 同工作流专家（最高优先级）
                    same_workflow_candidates.append(agent)
                elif source_workflow is None or source_workflow == "":
                    # 通用专家（中等优先级）
                    generic_candidates.append(agent)
                else:
                    # 跨工作流专家（最低优先级）
                    cross_workflow_candidates.append(agent)

            # ========================================
            # 修复2: 按优先级选择，增强版：领域关键词优先
            # ========================================
            def select_best(candidates: List[Dict], min_success_rate: float = 0.5) -> Optional[Dict]:
                """选择最佳候选者（增强版：领域关键词优先）
                
                匹配优先级：
                1. 领域关键词匹配（最高优先级）
                2. description 字段相关性
                3. ID 相关性（降低阈值到 0.2）
                """
                
                for candidate in candidates:
                    total_tasks = candidate.get("total_tasks", 0)
                    success_rate = candidate.get("success_rate", 0)
                    
                    # 新建专家允许复用
                    if total_tasks == 0:
                        # 检查领域关键词匹配
                        domain_keywords = DOMAIN_KEYWORDS.get(domain, [])
                        task_desc = task_features.description.lower()
                        if any(kw in task_desc for kw in domain_keywords):
                            logger.info(f"[Matcher] 领域关键词匹配（新建专家）: {domain}")
                            return candidate
                        continue
                    
                    # 有任务历史需要满足阈值
                    if success_rate < min_success_rate:
                        continue
                    
                    # 1. 领域关键词匹配（最高优先级）
                    domain_keywords = DOMAIN_KEYWORDS.get(domain, [])
                    task_desc = task_features.description.lower()
                    if any(kw in task_desc for kw in domain_keywords):
                        logger.info(f"[Matcher] 领域关键词匹配: {domain}")
                        return candidate
                    
                    # 2. description 字段相关性
                    candidate_desc = candidate.get("description", "")
                    if candidate_desc:
                        is_relevant = self._check_agent_relevance(
                            task_features.description, candidate_desc, threshold=0.3
                        )
                        if is_relevant:
                            logger.info(f"[Matcher] description 字段匹配通过")
                            return candidate
                    
                    # 3. ID 相关性（降低阈值）
                    candidate_id = candidate.get("id", "") or candidate.get("agent_id", "")
                    is_relevant = self._check_agent_relevance(
                        task_features.description, candidate_id, threshold=0.2
                    )
                    if is_relevant:
                        logger.info(f"[Matcher] ID 关键词匹配通过（阈值降低）")
                        return candidate
                    
                    logger.warning(f"[Matcher] 专家相关性不足: {candidate_id[:30]}...")
                
                return None

            # 1. 优先选择同工作流专家
            candidate = select_best(same_workflow_candidates, min_success_rate=0.5)
            if candidate:
                logger.info(f"[Matcher] 选择同工作流专家: {candidate.get('id', '')[:50]}...")
                return candidate

            # 2. 其次选择通用专家
            candidate = select_best(generic_candidates, min_success_rate=0.5)
            if candidate:
                logger.info(f"[Matcher] 选择通用专家: {candidate.get('id', '')[:50]}...")
                return candidate

            # 3. 最后选择跨工作流专家（需要更高成功率）
            candidate = select_best(
                cross_workflow_candidates,
                min_success_rate=0.8  # 更高阈值
            )
            if candidate:
                logger.warning(
                    f"[Matcher] 使用跨工作流专家: {candidate.get('id', '')[:50]}... "
                    f"(source_workflow={candidate.get('source_workflow')})"
                )
                return candidate

        return None

    def _build_candidate_pool(self, results: List[Dict],
                               task_description: str,
                               limit: int = 5) -> List[Dict]:
        """构建仲裁候选池——从 Top N 中提取完整 Agent 档案"""
        from registry import registry

        candidates = []
        for r in results[:limit]:
            agent = registry.get_agent(r["agent_id"])
            if not agent:
                continue
            candidates.append({
                "agent_id": r["agent_id"],
                "similarity": r["similarity"],
                "name": agent.get("name", ""),
                "role": agent.get("role", ""),
                "description": agent.get("description", "")[:200],
                "capabilities": agent.get("capabilities", []),
                "total_tasks": agent.get("total_tasks", 0),
                "success_rate": agent.get("success_rate", 0),
                "personality": agent.get("personality", "balanced"),
                "is_specialist": agent.get("is_specialist", 0),
                "specialization_domain": agent.get("specialization_domain", ""),
                "breakdown": {
                    "desc_similarity": r.get("desc_similarity", 0),
                    "cap_similarity": r.get("cap_similarity", 0),
                    "role_similarity": r.get("role_similarity", 0),
                }
            })
        return candidates

    def _try_borrow_for_specialist(self, task_description: str,
                                    task_features: TaskFeatures,
                                    required_capabilities: List[str]) -> Dict:
        """为专家创建尝试借用配置"""
        # 查找相似 Agent 作为基础
        # 兜底：embedding 源头不可用（Ollama 挂/500）时降级为基础模板，不抛穿 match()
        try:
            search_results = vector_store.search_by_description(
                task_description,
                capabilities=required_capabilities,
                limit=5
            )
        except Exception as e:
            logger.error(f"  专家借用搜索失败: {e}，降级为基础专家配置")
            search_results = []
        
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
                        task_features: TaskFeatures,
                        workflow_name: str = None) -> MatchResult:
        """标准匹配流程（多维度综合搜索）

        Args:
            workflow_name: 工作流名称，用于优先匹配同工作流 agent
        """
        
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
            try:
                comprehensive_results = self._fallback_description_search(
                    task_description, required_capabilities
                )
            except Exception as e:
                logger.error(f"  描述搜索失败: {e}，降级为生成新 Agent")
                comprehensive_results = []
        
        # 4. 工作流优先：如果有工作流上下文，优先同工作流 agent
        if workflow_name and comprehensive_results:
            wf_results = []
            other_results = []
            for r in comprehensive_results:
                agent = registry.get_agent(r.get("agent_id", ""))
                if agent and agent.get("source_workflow") == workflow_name:
                    wf_results.append(r)
                else:
                    other_results.append(r)
            if wf_results:
                logger.info(f"  同工作流 agent 优先: {len(wf_results)} 个")
                comprehensive_results = wf_results + other_results

        # 5. 过滤排除的 IDs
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
                    required_capabilities,
                    task_features
                )
                
                # 构建候选池（附加信息，不改变策略）
                candidates = self._build_candidate_pool(
                    comprehensive_results, task_description, limit=5
                )
                
                return MatchResult(
                    strategy="borrow",
                    agent_id=agent_id,
                    similarity=similarity,
                    config=borrowed_config,
                    candidates=candidates,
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
        domains = task_features.domains  # 使用安全属性，永不为 None
        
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
        domains = task_features.domains  # 使用安全属性，永不为 None
        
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
                                 required_capabilities: List[str] = None,
                                 task_features: TaskFeatures = None) -> Dict:
        """创建借用配置"""
        profile = build_agent_profile(
            task_description,
            task_type=getattr(task_features, "task_type", None) if task_features else None,
            domains=list(task_features.domains or []) if task_features else None,
        )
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
            "description": profile["description"],
            "model": source_agent.get("model", DEFAULT_MODEL),
            "skills": source_agent.get("skills", []),
            "capabilities": merged_caps,
            "preferences": source_agent.get("preferences", {}),
            "keywords": profile["keywords"],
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
        profile = build_agent_profile(
            task_description,
            task_type=getattr(task_features, "task_type", None),
            domains=list(task_features.domains or []),
        )
        merged_keywords = list(dict.fromkeys(profile["keywords"] + (task_features.domain_keywords or [])))[:20]
        timestamp = datetime.now().strftime("%Y-%m-%d-%H%M%S-%f")[:26]  # 精确到微秒
        random_suffix = uuid.uuid4().hex[:8]  # 添加 8 位随机字符确保唯一性
        domain = task_features.domains[0] if task_features.domains else "general"
        
        new_id = f"{domain}-specialist-{timestamp}-{random_suffix}"
        
        # 合并能力
        source_caps = set(source_agent.get("capabilities", []))
        required_caps = set(required_capabilities or [])
        feature_caps = set(task_features.required_capabilities or [])  # ← 添加 or [] 防止 None
        merged_caps = list(source_caps | required_caps | feature_caps)
        
        return {
            "id": new_id,
            "name": f"{domain} 专家",
            "role": "specialist",
            "description": profile["description"],
            "model": source_agent.get("model", DEFAULT_MODEL),
            "skills": source_agent.get("skills", []),
            "capabilities": merged_caps,
            "preferences": source_agent.get("preferences", {}),
            "keywords": merged_keywords,
            "evolvable": True,
            "is_specialist": 1,
            "specialization_domain": domain,
            "specialized_from": source_agent["id"]
        }
    
    def _generate_base_specialist_config(self, task_description: str,
                                          task_features: TaskFeatures,
                                          required_capabilities: List[str]) -> Dict:
        """生成基础专家配置（无借用源）"""
        profile = build_agent_profile(
            task_description,
            task_type=getattr(task_features, "task_type", None),
            domains=list(task_features.domains or []),
        )
        timestamp = datetime.now().strftime("%Y-%m-%d-%H%M%S-%f")[:26]  # 精确到微秒
        random_suffix = uuid.uuid4().hex[:8]  # 添加 8 位随机字符确保唯一性
        domain = task_features.domains[0] if task_features.domains else "general"
        
        new_id = f"{domain}-specialist-{timestamp}-{random_suffix}"
        
        return {
            "id": new_id,
            "name": f"{domain} 专家",
            "role": "specialist",
            "description": profile["description"],
            "model": DEFAULT_MODEL,
            "skills": [],
            "capabilities": list(set(required_capabilities or []) | set(task_features.required_capabilities or [])),
            "preferences": {},
            "keywords": profile["keywords"],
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