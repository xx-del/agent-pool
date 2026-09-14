#!/usr/bin/env python3
"""
Agent Pool - Vector Store 模块

向量存储与检索，使用 SQLite 存储向量数据。
"""

import json
import numpy as np
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple

from database import (
    db_cursor,
    execute_query,
    execute_insert,
    execute_update
)
from embedding import get_embedding, cosine_similarity
from config import EMBEDDING_DIM


class VectorStore:
    """向量存储"""
    
    def __init__(self):
        self.table = "vectors"
        self.dim = EMBEDDING_DIM
    
    # ============================================================
    # CRUD 操作
    # ============================================================
    
    def add_vector(self, agent_id: str, name: str, description: str,
                   capabilities: List[str] = None, keywords: List[str] = None,
                   stats: Dict = None) -> bool:
        """
        添加向量记录
        
        Args:
            agent_id: Agent ID
            name: 名称
            description: 描述
            capabilities: 能力列表
            keywords: 关键词列表
            stats: 统计信息
        
        Returns:
            bool: 是否成功
        """
        # 生成 embeddings（空描述/None 用零向量兜底，避免对 '' 调用真实 get_embedding，
        # 与 existed 分支的 new_desc 空值处理保持一致）
        desc_embedding = get_embedding(description) if description else np.zeros(self.dim, dtype=np.float32)
        # 弃用能力向量（2026-04-20）：不再生成 capabilities_embedding
        # 保留字段但值为零向量，避免数据库 schema 变更
        cap_embedding = np.zeros(self.dim, dtype=np.float32)
        
        now = datetime.now().isoformat()
        
        data = {
            "agent_id": agent_id,
            "name": name,
            "description": description,
            "description_embedding": desc_embedding.astype(np.float32).tobytes(),
            "capabilities": json.dumps(capabilities or []),
            "capabilities_embedding": cap_embedding.astype(np.float32).tobytes(),
            "keywords": json.dumps(keywords or []),
            "stats": json.dumps(stats or {}),
            "history": json.dumps([]),
            "created_at": now,
            "updated_at": now
        }
        
        execute_insert("""
            INSERT OR REPLACE INTO vectors (
                agent_id, name, description, description_embedding,
                capabilities, capabilities_embedding, keywords, stats,
                history, created_at, updated_at
            ) VALUES (
                :agent_id, :name, :description, :description_embedding,
                :capabilities, :capabilities_embedding, :keywords, :stats,
                :history, :created_at, :updated_at
            )
        """, data)
        
        return True
    
    def get_vector(self, agent_id: str) -> Optional[Dict[str, Any]]:
        """
        获取向量记录
        
        Args:
            agent_id: Agent ID
        
        Returns:
            Dict: 向量数据
        """
        with db_cursor() as cursor:
            cursor.execute(
                "SELECT * FROM vectors WHERE agent_id = ?",
                (agent_id,)
            )
            row = cursor.fetchone()
            
            if row is None:
                return None
            
            return self._row_to_dict(dict(row))
    
    def delete_vector(self, agent_id: str) -> bool:
        """
        删除向量记录
        
        Args:
            agent_id: Agent ID
        
        Returns:
            bool: 是否成功
        """
        rows = execute_update(
            "DELETE FROM vectors WHERE agent_id = ?",
            (agent_id,)
        )
        return rows > 0

    def sync_agent_vector(self, agent_id: str, description: Optional[str] = None,
                          keywords: Optional[List[str]] = None,
                          name: Optional[str] = None,
                          capabilities: Optional[List[str]] = None) -> bool:
        """画像变更后同步/重算向量（幂等；行缺失则创建）。

        用于：Evolver 应用优化、存量重嵌、外部字段更新。
        description/keywords 变更时重算 description_embedding。
        未传入的字段沿用向量行现值，避免全量重建。
        """
        rows = execute_query("SELECT * FROM vectors WHERE agent_id=?", (agent_id,))
        exists = bool(rows)

        if exists:
            row = rows[0]
            new_desc = description if description is not None else row.get("description", "")
            new_kws = keywords if keywords is not None else (json.loads(row["keywords"]) if row.get("keywords") else [])
            new_name = name if name is not None else row.get("name", agent_id)
            new_caps = capabilities if capabilities is not None else (json.loads(row["capabilities"]) if row.get("capabilities") else [])
            # 复用模块顶部导入的 get_embedding（可被测试 mock；不依赖方法内重导入）
            desc_embedding = get_embedding(new_desc) if new_desc else np.zeros(self.dim, dtype=np.float32)
            execute_update(
                "UPDATE vectors SET name=?, description=?, description_embedding=?, "
                "keywords=?, capabilities=?, updated_at=datetime('now') WHERE agent_id=?",
                (new_name, new_desc, desc_embedding.astype(np.float32).tobytes(),
                 json.dumps(new_kws), json.dumps(new_caps), agent_id)
            )
        else:
            # 行缺失：交 add_vector 创建（空描述由 add_vector 统一兜底为零向量）
            self.add_vector(agent_id, name or agent_id, description, capabilities, keywords)
        return True
    
    # ============================================================
    # 搜索
    # ============================================================
    
    def search_by_description(self, query: str, limit: int = 10,
                              capabilities: List[str] = None,
                              use_enhanced: bool = True) -> List[Dict[str, Any]]:
        """
        按描述搜索 Agent（多维度语义匹配）
        
        匹配维度（基础）：
        - description_embedding: 权重 0.85（核心语义）
        - capabilities_embedding: 权重 0.15（能力语义）
        
        匹配维度（增强，当 use_enhanced=True 时）：
        - identity_embedding: 身份向量（角色、人格、价值观）
        - experience_embedding: 经验向量（任务类型、专业度）
        
        Args:
            query: 查询文本
            limit: 返回数量限制
            capabilities: 所需能力（用于生成查询能力向量）
            use_enhanced: 是否使用增强多维度搜索
        
        Returns:
            List[Dict]: 搜索结果（包含 agent_id, similarity）
        """
        # 空查询处理
        if not query or not query.strip():
            return []
        
        # 生成查询向量
        query_vec = get_embedding(query)
        
        # 生成能力查询向量（如果有能力需求）
        cap_query_vec = None
        if capabilities and len(capabilities) > 0:
            cap_text = " ".join(capabilities)
            cap_query_vec = get_embedding(cap_text)
        
        # 获取所有向量（包含 role_embedding）
        with db_cursor() as cursor:
            cursor.execute(
                "SELECT agent_id, description_embedding, capabilities_embedding, capabilities, role_embedding FROM vectors"
            )
            rows = cursor.fetchall()
        
        # 计算相似度
        results = []
        for row in rows:
            stored_caps = json.loads(row["capabilities"]) if row["capabilities"] else []
            
            # 1. 描述语义相似度（核心）
            desc_bytes = row["description_embedding"]
            if desc_bytes is None or len(desc_bytes) == 0:
                continue
            
            desc_vec = np.frombuffer(desc_bytes, dtype=np.float32)
            desc_sim = cosine_similarity(query_vec, desc_vec)
            
            # 2. 能力语义相似度（补充）
            cap_sim = 0.0
            if cap_query_vec is not None:
                cap_bytes = row["capabilities_embedding"]
                if cap_bytes is not None and len(cap_bytes) > 0:
                    cap_vec = np.frombuffer(cap_bytes, dtype=np.float32)
                    # 检查是否为零向量（无能力时生成的默认值）
                    if np.any(cap_vec):
                        cap_sim = cosine_similarity(cap_query_vec, cap_vec)
            
            # 3. 角色语义相似度（替代能力维度）
            role_sim = 0.0
            role_bytes = row["role_embedding"] if "role_embedding" in row.keys() else None
            if role_bytes is not None and len(role_bytes) > 0:
                role_vec = np.frombuffer(role_bytes, dtype=np.float32)
                if np.any(role_vec):  # 检查是否为零向量
                    role_sim = cosine_similarity(query_vec, role_vec)
            
            # 4. 融合相似度
            # 弃用能力字段（2026-04-20）：能力只是标签，不参与向量计算
            # 使用 role 维度替代：desc_sim * 0.70 + role_sim * 0.30
            if role_sim > 0:
                final_sim = desc_sim * 0.70 + role_sim * 0.30
            else:
                final_sim = desc_sim
            
            result = {
                "agent_id": row["agent_id"],
                "similarity": final_sim,
                "desc_similarity": desc_sim,
                "cap_similarity": cap_sim,
                "role_similarity": role_sim,
                "capabilities": stored_caps
            }
            
            results.append(result)
        
        # 排序并返回
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:limit]
    
    def search_enhanced(self, query: str, limit: int = 10,
                        capabilities: List[str] = None,
                        role: str = None,
                        personality: str = None) -> List[Dict[str, Any]]:
        """
        增强多维度搜索（使用 identity_embedding + experience_embedding）
        
        Args:
            query: 查询文本
            limit: 返回数量限制
            capabilities: 所需能力
            role: 角色要求（可选）
            personality: 人格偏好（可选）
        
        Returns:
            List[Dict]: 搜索结果
        """
        from vector_indexer import EnhancedVectorSearch
        
        # 1. 基础搜索（description + capabilities）
        base_results = self.search_by_description(
            query, 
            limit=limit * 2,  # 取更多候选
            capabilities=capabilities,
            use_enhanced=False
        )
        
        # 2. 如果没有指定角色，直接返回基础结果
        if not role:
            return base_results[:limit]
        
        # 3. 增强搜索
        enhanced = EnhancedVectorSearch()
        
        # 3.1 身份搜索
        identity_results = enhanced.search_by_identity(role, personality, limit=limit * 2)
        identity_map = {r["agent_id"]: r["similarity"] for r in identity_results}
        
        # 3.2 经验搜索（使用 query 作为 task_type）
        experience_results = enhanced.search_by_experience(query, limit=limit * 2)
        experience_map = {r["agent_id"]: r["similarity"] for r in experience_results}
        
        # 4. 多维度融合
        combined = []
        for base_r in base_results:
            agent_id = base_r["agent_id"]
            
            # 基础分数
            base_sim = base_r["similarity"]
            
            # 身份分数（如果存在）
            id_sim = identity_map.get(agent_id, 0.0)
            
            # 经验分数（如果存在）
            exp_sim = experience_map.get(agent_id, 0.0)
            
            # 融合权重
            # 基础语义 0.4 + 身份匹配 0.3 + 经验匹配 0.3
            final_sim = base_sim * 0.4 + id_sim * 0.3 + exp_sim * 0.3
            
            combined.append({
                "agent_id": agent_id,
                "similarity": final_sim,
                "base_similarity": base_sim,
                "identity_similarity": id_sim,
                "experience_similarity": exp_sim,
                "capabilities": base_r["capabilities"]
            })
        
        # 排序
        combined.sort(key=lambda x: x["similarity"], reverse=True)
        return combined[:limit]
    
    def search_by_capabilities(self, capabilities: List[str],
                               query_text: str = None) -> List[Dict[str, Any]]:
        """
        按能力搜索 Agent
        
        Args:
            capabilities: 能力列表
            query_text: 查询文本（可选，用于语义匹配）
        
        Returns:
            List[Dict]: 搜索结果
        """
        # 如果有查询文本，先搜索
        if query_text:
            return self.search_by_description(
                query_text,
                capabilities=capabilities
            )
        
        # 否则只按能力过滤
        with db_cursor() as cursor:
            cursor.execute(
                "SELECT agent_id FROM vectors"
            )
            rows = cursor.fetchall()
        
        results = []
        for row in rows:
            agent_id = row["agent_id"]
            vector_data = self.get_vector(agent_id)
            
            if vector_data is None:
                continue
            
            stored_caps = set(vector_data.get("capabilities", []))
            if set(capabilities).issubset(stored_caps):
                results.append({
                    "agent_id": agent_id,
                    "similarity": 1.0  # 能力完全匹配
                })
        
        return results
    
    # ============================================================
    # 辅助方法
    # ============================================================
    
    def _row_to_dict(self, row: Dict) -> Dict[str, Any]:
        """转换数据库行到字典"""
        json_fields = ["capabilities", "keywords", "stats", "history"]
        
        result = dict(row)
        for field in json_fields:
            if field in result and isinstance(result[field], str):
                try:
                    result[field] = json.loads(result[field])
                except json.JSONDecodeError:
                    result[field] = []
        
        # 向量字段（不反序列化，太大）
        if "description_embedding" in result:
            del result["description_embedding"]
        if "capabilities_embedding" in result:
            del result["capabilities_embedding"]
        
        return result
    
    def update_stats(self, agent_id: str, stats: Dict[str, Any]):
        """
        更新统计信息
        
        Args:
            agent_id: Agent ID
            stats: 统计数据
        """
        execute_update("""
            UPDATE vectors SET stats = ?, updated_at = ?
            WHERE agent_id = ?
        """, (json.dumps(stats), datetime.now().isoformat(), agent_id))
    
    def add_history(self, agent_id: str, task_record: Dict[str, Any]):
        """
        添加历史记录
        
        Args:
            agent_id: Agent ID
            task_record: 任务记录
        """
        vector_data = self.get_vector(agent_id)
        if vector_data is None:
            return
        
        history = vector_data.get("history", [])
        history.append(task_record)
        
        # 只保留最近 100 条
        if len(history) > 100:
            history = history[-100:]
        
        execute_update("""
            UPDATE vectors SET history = ?, updated_at = ?
            WHERE agent_id = ?
        """, (json.dumps(history), datetime.now().isoformat(), agent_id))


# 全局实例
vector_store = VectorStore()


if __name__ == "__main__":
    print("[*] 测试 VectorStore...")
    
    # 搜索测试
    query = "执行终端命令"
    results = vector_store.search_by_description(query, limit=5)
    
    print(f"  查询: {query}")
    print(f"  结果数: {len(results)}")
    
    for r in results:
        print(f"    - {r['agent_id']}: {r['similarity']:.4f}")
    
    print("\n[✓] VectorStore 测试完成")
