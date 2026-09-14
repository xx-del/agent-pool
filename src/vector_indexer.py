#!/usr/bin/env python3
"""
Agent Pool - 向量索引增强模块

新增多维度向量索引：
- 身份向量（角色、人格、价值观）
- 经验向量（任务类型、专业度）
- 综合向量（加权组合）
"""

import json
import numpy as np
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple

from database import db_cursor, execute_insert, execute_update
from embedding import get_embedding, cosine_similarity
from config import EMBEDDING_DIM, COMPREHENSIVE_WEIGHTS


class VectorIndexer:
    """多维度向量索引器"""
    
    def __init__(self):
        self.dim = EMBEDDING_DIM
    
    # ============================================================
    # 向量组合
    # ============================================================
    
    def combine_embeddings(self, weighted_embeddings: List[Tuple[np.ndarray, float]]) -> np.ndarray:
        """
        加权组合多个向量
        
        Args:
            weighted_embeddings: [(embedding, weight), ...]
        
        Returns:
            np.ndarray: 组合后的向量（已归一化）
        """
        result = np.zeros(self.dim, dtype=np.float32)
        
        for embedding, weight in weighted_embeddings:
            if embedding is not None and len(embedding) == self.dim:
                result += embedding * weight
        
        # 归一化
        norm = np.linalg.norm(result)
        if norm > 0:
            result /= norm
        
        return result
    
    # ============================================================
    # 身份向量生成
    # ============================================================
    
    def generate_identity_embedding(self, role: str, personality: str, 
                                     values: List[str] = None) -> np.ndarray:
        """
        生成身份综合向量
        
        Args:
            role: 角色
            personality: 人格
            values: 价值观列表
        
        Returns:
            np.ndarray: 身份综合向量
        """
        # 1. 角色向量（权重 0.4）
        role_embedding = get_embedding(role) if role else None
        
        # 2. 人格向量（权重 0.3）
        personality_embedding = get_embedding(personality) if personality else None
        
        # 3. 价值观向量（权重 0.3）
        values_text = " ".join(values) if values else ""
        values_embedding = get_embedding(values_text) if values_text else None
        
        # 加权组合
        weighted = [
            (role_embedding, 0.4),
            (personality_embedding, 0.3),
            (values_embedding, 0.3)
        ]
        
        return self.combine_embeddings(weighted)
    
    # ============================================================
    # 经验向量生成
    # ============================================================
    
    def generate_experience_embedding(self, task_types: List[str], 
                                       description: str = None) -> np.ndarray:
        """
        生成经验综合向量
        
        Args:
            task_types: 任务类型列表
            description: Agent 描述
        
        Returns:
            np.ndarray: 经验综合向量
        """
        # 1. 任务类型向量（权重 0.7）
        task_types_text = " ".join(task_types) if task_types else ""
        task_types_embedding = get_embedding(task_types_text) if task_types_text else None
        
        # 2. 描述向量（权重 0.3）
        desc_embedding = get_embedding(description) if description else None
        
        # 加权组合
        weighted = [
            (task_types_embedding, 0.7),
            (desc_embedding, 0.3)
        ]
        
        return self.combine_embeddings(weighted)
    
    # ============================================================
    # 完整向量更新
    # ============================================================
    
    def update_agent_vectors(self, agent_id: str, agent_data: Dict[str, Any]) -> bool:
        """
        更新 Agent 的所有向量索引
        
        Args:
            agent_id: Agent ID
            agent_data: Agent 完整数据（包含 identity, capabilities, experience 等）
        
        Returns:
            bool: 是否成功
        """
        # 提取数据
        identity = agent_data.get("identity", {})
        capabilities = agent_data.get("capabilities", {})
        experience = agent_data.get("experience", {})
        
        role = identity.get("role", "executor")
        personality = identity.get("personality", "balanced")
        values = identity.get("values", [])
        style = identity.get("style", "detailed")
        
        primary_caps = capabilities.get("primary", [])
        task_types = experience.get("successful_task_types", [])
        description = agent_data.get("description", "")
        
        # 生成各维度向量
        role_embedding = get_embedding(role) if role else np.zeros(self.dim, dtype=np.float32)
        personality_embedding = get_embedding(personality) if personality else np.zeros(self.dim, dtype=np.float32)
        values_text = " ".join(values) if values else ""
        values_embedding = get_embedding(values_text) if values_text else np.zeros(self.dim, dtype=np.float32)
        
        task_types_text = " ".join(task_types) if task_types else ""
        task_types_embedding = get_embedding(task_types_text) if task_types_text else np.zeros(self.dim, dtype=np.float32)
        
        # 生成综合向量
        identity_embedding = self.generate_identity_embedding(role, personality, values)
        experience_embedding = self.generate_experience_embedding(task_types, description)
        
        # 计算专业度分数
        expertise_score = self._calc_expertise_score(experience)
        
        # 更新数据库
        now = datetime.now().isoformat()
        
        execute_update("""
            UPDATE vectors SET
                role = ?,
                role_embedding = ?,
                personality = ?,
                personality_embedding = ?,
                agent_values = ?,
                values_embedding = ?,
                style = ?,
                task_types = ?,
                task_types_embedding = ?,
                expertise_score = ?,
                identity_embedding = ?,
                experience_embedding = ?,
                updated_at = ?
            WHERE agent_id = ?
        """, (
            role,
            role_embedding.astype(np.float32).tobytes(),
            personality,
            personality_embedding.astype(np.float32).tobytes(),
            json.dumps(values),
            values_embedding.astype(np.float32).tobytes(),
            style,
            json.dumps(task_types),
            task_types_embedding.astype(np.float32).tobytes(),
            expertise_score,
            identity_embedding.astype(np.float32).tobytes(),
            experience_embedding.astype(np.float32).tobytes(),
            now,
            agent_id
        ))
        
        return True
    
    def _calc_expertise_score(self, experience: Dict) -> float:
        """计算专业度分数"""
        task_counts = experience.get("task_type_counts", {})
        success_count = sum(task_counts.values())
        
        # 基础分数 + 成功次数加成
        score = 0.3 + min(success_count * 0.05, 0.7)
        return min(score, 1.0)


# ============================================================
# 向量搜索增强
# ============================================================

class EnhancedVectorSearch:
    """增强的向量搜索"""
    
    def __init__(self):
        self.dim = EMBEDDING_DIM
    
    def search_by_identity(self, role: str, personality: str = None,
                           limit: int = 20) -> List[Dict[str, Any]]:
        """
        按身份搜索 Agent
        
        Args:
            role: 角色要求
            personality: 人格偏好
            limit: 返回数量
        
        Returns:
            List[Dict]: 搜索结果
        """
        # 生成查询向量
        query_embedding = VectorIndexer().generate_identity_embedding(
            role, personality or "balanced"
        )
        
        # 搜索 identity_embedding
        with db_cursor() as cursor:
            cursor.execute("""
                SELECT agent_id, identity_embedding, role, personality
                FROM vectors
                WHERE identity_embedding IS NOT NULL
            """)
            rows = cursor.fetchall()
        
        results = []
        for row in rows:
            vec_bytes = row["identity_embedding"]
            if vec_bytes is None:
                continue
            
            vec = np.frombuffer(vec_bytes, dtype=np.float32)
            similarity = cosine_similarity(query_embedding, vec)
            
            results.append({
                "agent_id": row["agent_id"],
                "similarity": similarity,
                "role": row["role"],
                "personality": row["personality"]
            })
        
        # 排序
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:limit]
    
    def search_by_experience(self, task_type: str, limit: int = 20) -> List[Dict[str, Any]]:
        """
        按经验搜索 Agent
        
        Args:
            task_type: 任务类型
            limit: 返回数量
        
        Returns:
            List[Dict]: 搜索结果
        """
        # 生成查询向量
        query_embedding = get_embedding(task_type)
        
        # 搜索 experience_embedding
        with db_cursor() as cursor:
            cursor.execute("""
                SELECT agent_id, experience_embedding, task_types, expertise_score
                FROM vectors
                WHERE experience_embedding IS NOT NULL
            """)
            rows = cursor.fetchall()
        
        results = []
        for row in rows:
            vec_bytes = row["experience_embedding"]
            if vec_bytes is None:
                continue
            
            vec = np.frombuffer(vec_bytes, dtype=np.float32)
            similarity = cosine_similarity(query_embedding, vec)
            
            # 加上专业度加成
            expertise_bonus = (row["expertise_score"] or 0) * 0.2
            final_score = similarity + expertise_bonus
            
            results.append({
                "agent_id": row["agent_id"],
                "similarity": final_score,
                "base_similarity": similarity,
                "expertise_score": row["expertise_score"],
                "task_types": json.loads(row["task_types"]) if row["task_types"] else []
            })
        
        # 排序
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:limit]
    
    def search_comprehensive(self, role: str, task_type: str, 
                             personality: str = None,
                             task_description: str = None,
                             required_capabilities: List[str] = None,
                             weights: Dict[str, float] = None) -> List[Dict[str, Any]]:
        """
        综合多维度搜索（identity + experience + description；capability 向量维度已弃用）
        
        Args:
            role: 角色
            task_type: 任务类型
            personality: 人格偏好
            task_description: 任务描述（用于描述搜索）
            required_capabilities: 所需能力列表（仅过滤标记；向量能力搜索需 weights['capability']>0）
            weights: 权重配置（与 config.COMPREHENSIVE_WEIGHTS 合并，缺省键用默认值）
        
        已知缺口（P2-4 记录，不在此实现）：
        task_type 推断缺口——task_analyzer.analyze_features 未填 task_type（恒 general），
        experience 维度区分度受限，列入后续修复（不做 task_type 注入，超本次范围）。
        
        Returns:
            List[Dict]: 搜索结果
        """
        # 权重单一来源：config.COMPREHENSIVE_WEIGHTS（P2-2：vector_indexer 内不再定义第二份默认权重），
        # 调用方显式 weights 仅做覆盖合并
        W = {**COMPREHENSIVE_WEIGHTS, **(weights or {})}
        
        # 1. 身份搜索（identity）- 权重 0.30
        identity_results = self.search_by_identity(role, personality, limit=50)
        identity_map = {r["agent_id"]: r["similarity"] for r in identity_results}
        
        # 2. 经验搜索（experience）- 权重 0.35
        experience_results = self.search_by_experience(task_type, limit=50)
        experience_map = {r["agent_id"]: r["similarity"] for r in experience_results}
        
        # 3. 能力搜索（capability）- 已弃用：capabilities_embedding 不再生成
        #    仅当调用方显式将 weights['capability']>0 时才启用向量能力搜索；
        #    显式能力过滤统一由 matcher._filter_by_capabilities 承担
        capability_map = {}
        if required_capabilities and W.get("capability", 0) > 0:
            capability_results = self._search_by_capabilities(required_capabilities, limit=50)
            capability_map = {r["agent_id"]: r["similarity"] for r in capability_results}
        
        # 4. 描述搜索（description）- 权重 0.35
        description_map = {}
        if task_description:
            description_results = self._search_by_description(task_description, limit=50)
            description_map = {r["agent_id"]: r["similarity"] for r in description_results}
        
        # 5. 合并结果
        all_agent_ids = set(identity_map.keys()) | set(experience_map.keys()) | \
                        set(capability_map.keys()) | set(description_map.keys())
        
        combined = []
        for agent_id in all_agent_ids:
            id_sim = identity_map.get(agent_id, 0.0)
            exp_sim = experience_map.get(agent_id, 0.0)
            cap_sim = capability_map.get(agent_id, 0.0)
            desc_sim = description_map.get(agent_id, 0.0)
            
            # 加权总分（W 由 COMPREHENSIVE_WEIGHTS 合并而来，四键必然存在——不再有旧值 fallback 漂移）
            total = (
                id_sim * W["identity"] +
                exp_sim * W["experience"] +
                cap_sim * W["capability"] +
                desc_sim * W["description"]
            )
            
            combined.append({
                "agent_id": agent_id,
                "similarity": total,
                "identity_similarity": id_sim,
                "experience_similarity": exp_sim,
                "capability_similarity": cap_sim,
                "description_similarity": desc_sim
            })
        
        # 排序
        combined.sort(key=lambda x: x["similarity"], reverse=True)
        return combined[:20]
    
    def _search_by_capabilities(self, required_capabilities: List[str], 
                                limit: int = 50) -> List[Dict[str, Any]]:
        """
        按能力搜索 Agent
        
        Args:
            required_capabilities: 所需能力列表
            limit: 返回数量
        
        Returns:
            List[Dict]: 搜索结果
        """
        # 生成能力查询向量
        cap_text = " ".join(required_capabilities)
        query_embedding = get_embedding(cap_text)
        
        # 搜索 capabilities_embedding
        with db_cursor() as cursor:
            cursor.execute("""
                SELECT agent_id, capabilities_embedding, capabilities
                FROM vectors
                WHERE capabilities_embedding IS NOT NULL
            """)
            rows = cursor.fetchall()
        
        results = []
        for row in rows:
            vec_bytes = row["capabilities_embedding"]
            if vec_bytes is None or len(vec_bytes) == 0:
                continue
            
            vec = np.frombuffer(vec_bytes, dtype=np.float32)
            if len(vec) == 0 or len(vec) != self.dim:
                continue
            
            similarity = cosine_similarity(query_embedding, vec)
            
            results.append({
                "agent_id": row["agent_id"],
                "similarity": similarity,
                "capabilities": json.loads(row["capabilities"]) if row["capabilities"] else []
            })
        
        # 排序
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:limit]
    
    def _search_by_description(self, task_description: str, 
                               limit: int = 50) -> List[Dict[str, Any]]:
        """
        按描述搜索 Agent
        
        Args:
            task_description: 任务描述
            limit: 返回数量
        
        Returns:
            List[Dict]: 搜索结果
        """
        # 生成查询向量
        query_embedding = get_embedding(task_description)
        
        # 搜索 description_embedding
        with db_cursor() as cursor:
            cursor.execute("""
                SELECT agent_id, description_embedding, description
                FROM vectors
                WHERE description_embedding IS NOT NULL
            """)
            rows = cursor.fetchall()
        
        results = []
        for row in rows:
            vec_bytes = row["description_embedding"]
            if vec_bytes is None or len(vec_bytes) == 0:
                continue
            
            vec = np.frombuffer(vec_bytes, dtype=np.float32)
            if len(vec) == 0 or len(vec) != self.dim:
                continue
            
            similarity = cosine_similarity(query_embedding, vec)
            
            results.append({
                "agent_id": row["agent_id"],
                "similarity": similarity,
                "description": row["description"]
            })
        
        # 排序
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:limit]


# 全局实例
vector_indexer = VectorIndexer()
enhanced_search = EnhancedVectorSearch()


if __name__ == "__main__":
    print("[*] 测试向量索引增强模块...")
    
    # 测试身份向量生成
    identity_vec = vector_indexer.generate_identity_embedding(
        "researcher", "rigorous", ["accuracy", "efficiency"]
    )
    print(f"  身份向量维度: {identity_vec.shape}")
    print(f"  身份向量模长: {np.linalg.norm(identity_vec):.4f}")
    
    # 测试经验向量生成
    exp_vec = vector_indexer.generate_experience_embedding(
        ["web_scraping", "data_cleaning"],
        "Web scraper and data processor"
    )
    print(f"  经验向量维度: {exp_vec.shape}")
    print(f"  经验向量模长: {np.linalg.norm(exp_vec):.4f}")
    
    print("[✓] 测试完成")
