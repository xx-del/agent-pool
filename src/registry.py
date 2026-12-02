#!/usr/bin/env python3
"""
Agent Pool - Registry 模块

Agent 注册表管理，提供 CRUD 操作和查询功能。
"""

import json
from datetime import datetime
from typing import Optional, List, Dict, Any

from database import (
    db_cursor,
    db_transaction,
    execute_query,
    execute_insert,
    execute_update,
    execute_batch
)
from config import (
    DEFAULT_MODEL,
    DEFAULT_PROVIDER,
    AGENTS_DIR
)


class Registry:
    """Agent 注册表"""
    
    def __init__(self):
        self.table = "agents"
    
    # ============================================================
    # 基础 CRUD
    # ============================================================
    
    def add_agent(self, agent_data: Dict[str, Any]) -> str:
        """
        添加 Agent
        
        Args:
            agent_data: Agent 配置数据
        
        Returns:
            str: Agent ID
        """
        agent_id = agent_data["id"]
        now = datetime.now().isoformat()
        
        # 准备数据
        data = {
            "id": agent_id,
            "name": agent_data.get("name", agent_id),
            "role": agent_data.get("role", "assistant"),
            "personality": agent_data.get("personality"),  # 保留 None，让 field_completer 检测
            "personality_desc": agent_data.get("personality_desc"),  # 新增：描述字段
            "style": agent_data.get("style"),  # 保留 None，让 field_completer 检测
            "style_desc": agent_data.get("style_desc"),  # 新增：描述字段
            "values": json.dumps(agent_data.get("values")) if agent_data.get("values") is not None else None,  # 保留 None
            "values_desc": agent_data.get("values_desc"),  # 新增：描述字段
            "description": agent_data.get("description", ""),
            "model": agent_data.get("model", DEFAULT_MODEL),
            "skills": json.dumps(agent_data.get("skills", [])),
            "capabilities": json.dumps(agent_data.get("capabilities", [])),
            "preferences": json.dumps(agent_data.get("preferences", {})),
            "keywords": json.dumps(agent_data.get("keywords", [])),
            "field_prompts": agent_data.get("field_prompts", "{}"),  # 新增：字段补全提示词
            "created_at": now,
            "updated_at": now,
            "last_used": None,
            "status": "active",
            "total_tasks": 0,
            "success_rate": 0.0,
            "avg_duration": 0.0,
            "evolvable": 1 if agent_data.get("evolvable", True) else 0,
            "optimized_by_evolver": json.dumps(agent_data.get("optimized_by_evolver", [])),
            "is_specialist": agent_data.get("is_specialist", 0),
            "specialization_domain": agent_data.get("specialization_domain"),
            "source_workflow": agent_data.get("source_workflow"),
            "task_signature": agent_data.get("task_signature")
        }
        
        execute_insert("""
            INSERT INTO agents (
                id, name, role, personality, personality_desc, style, style_desc, "values", values_desc, description, model, skills, capabilities,
                preferences, keywords, field_prompts, created_at, updated_at, last_used,
                status, total_tasks, success_rate, avg_duration, evolvable,
                optimized_by_evolver, is_specialist, specialization_domain,
                source_workflow, task_signature
            ) VALUES (
                :id, :name, :role, :personality, :personality_desc, :style, :style_desc, :values, :values_desc, :description, :model, :skills, :capabilities,
                :preferences, :keywords, :field_prompts, :created_at, :updated_at, :last_used,
                :status, :total_tasks, :success_rate, :avg_duration, :evolvable,
                :optimized_by_evolver, :is_specialist, :specialization_domain,
                :source_workflow, :task_signature
            )
        """, data)
        
        # 自动同步到向量存储
        self._sync_to_vector_store(agent_data)
        
        # 更新统计
        self._update_registry_stats()
        
        return agent_id
    
    def get_agent(self, agent_id: str) -> Optional[Dict[str, Any]]:
        """
        获取 Agent
        
        Args:
            agent_id: Agent ID
        
        Returns:
            Dict: Agent 数据，不存在返回 None
        """
        row = execute_query(
            "SELECT * FROM agents WHERE id = ?",
            (agent_id,),
            fetch="one"
        )
        
        if row is None:
            return None
        
        return self._row_to_dict(row)
    
    def update_agent(self, agent_id: str, updates: Dict[str, Any]) -> bool:
        """
        更新 Agent
        
        Args:
            agent_id: Agent ID
            updates: 更新字段
        
        Returns:
            bool: 是否成功
        """
        # 处理 JSON 字段
        json_fields = ["skills", "capabilities", "preferences", "keywords", "optimized_by_evolver"]
        for field in json_fields:
            if field in updates and not isinstance(updates[field], str):
                updates[field] = json.dumps(updates[field])
        
        updates["updated_at"] = datetime.now().isoformat()
        
        # 转义 SQLite 关键字（values 是保留字）
        escaped_updates = {}
        for k, v in updates.items():
            if k == "values":
                escaped_updates['"values"'] = v
            else:
                escaped_updates[k] = v
        
        set_clause = ", ".join([f"{k} = ?" for k in escaped_updates.keys()])
        values = list(escaped_updates.values()) + [agent_id]
        
        rows = execute_update(
            f"UPDATE agents SET {set_clause} WHERE id = ?",
            tuple(values)
        )
        
        return rows > 0
    
    def delete_agent(self, agent_id: str) -> bool:
        """
        删除 Agent
        
        Args:
            agent_id: Agent ID
        
        Returns:
            bool: 是否成功
        """
        rows = execute_update(
            "DELETE FROM agents WHERE id = ?",
            (agent_id,)
        )
        
        if rows > 0:
            self._update_registry_stats()
            return True
        
        return False
    
    # ============================================================
    # 查询
    # ============================================================
    
    def list_agents(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        列出所有 Agent
        
        Args:
            status: 状态过滤（可选）
        
        Returns:
            List[Dict]: Agent 列表
        """
        if status:
            rows = execute_query(
                "SELECT * FROM agents WHERE status = ? ORDER BY created_at DESC",
                (status,)
            )
        else:
            rows = execute_query(
                "SELECT * FROM agents ORDER BY created_at DESC"
            )
        
        return [self._row_to_dict(row) for row in rows]
    
    def query(self, conditions: Optional[Dict] = None,
              capabilities: Optional[List[str]] = None, 
              status: str = "active") -> List[Dict[str, Any]]:
        """
        查询符合条件的 Agent
        
        Args:
            conditions: 查询条件字典（支持 is_specialist, specialization_domain 等）
            capabilities: 能力列表（可选）
            status: 状态
        
        Returns:
            List[Dict]: Agent 列表
        """
        # 构建查询条件
        sql = "SELECT * FROM agents WHERE status = ?"
        params = [status]
        
        if conditions:
            for key, value in conditions.items():
                if key == "status":
                    continue  # 已处理
                sql += f" AND {key} = ?"
                params.append(value)
        
        rows = execute_query(sql, tuple(params))
        
        agents = [self._row_to_dict(row) for row in rows]
        
        # 过滤能力
        if capabilities:
            filtered = []
            for agent in agents:
                agent_caps = set(agent.get("capabilities", []))
                required_caps = set(capabilities)
                if required_caps.issubset(agent_caps):
                    filtered.append(agent)
            agents = filtered
        
        return agents
    
    def search_by_keyword(self, keyword: str) -> List[Dict[str, Any]]:
        """
        按关键词搜索 Agent
        
        Args:
            keyword: 关键词
        
        Returns:
            List[Dict]: Agent 列表
        """
        keyword_lower = keyword.lower()
        rows = execute_query(
            "SELECT * FROM agents WHERE status = 'active'"
        )
        
        agents = []
        for row in rows:
            agent = self._row_to_dict(row)
            keywords = [k.lower() for k in agent.get("keywords", [])]
            if keyword_lower in keywords:
                agents.append(agent)
        
        return agents
    
    def find_by_signature(self, signature: str, source_workflow: Optional[str] = None,
                          status: str = "active") -> Optional[Dict[str, Any]]:
        """
        按任务签名查找可复用 Agent（可限定来源工作流）
        
        复用候选按历史表现排序：success_rate 高者优先，其次最近使用。
        本方法不改写任何状态（touch 由调用方负责）。
        
        Args:
            signature: 任务签名（normalize 后的稳定 hash）
            source_workflow: 来源工作流（可选，比较时双方 trim）
            status: 状态过滤，默认 active
        
        Returns:
            Dict: Agent 数据，无匹配返回 None
        """
        if not signature:
            return None
        
        sql = "SELECT * FROM agents WHERE task_signature = ? AND status = ?"
        params: List[Any] = [signature, status]
        
        if source_workflow is not None:
            sql += " AND trim(source_workflow) = trim(?)"
            params.append(source_workflow)
        
        sql += " ORDER BY success_rate DESC, COALESCE(last_used, '') DESC LIMIT 1"
        
        row: Any = execute_query(sql, tuple(params), fetch="one")
        if row is None:
            return None
        
        return self._row_to_dict(row)
    
    def touch_agent(self, agent_id: str) -> bool:
        """刷新 Agent 的 updated_at（复用已存在 Agent 时调用）。

        单条 UPDATE，不动统计与向量：复用不是执行，不应写放大。
        """
        rows = execute_update(
            "UPDATE agents SET updated_at = ? WHERE id = ?",
            (datetime.now().isoformat(), agent_id)
        )
        return rows > 0
    
    # ============================================================
    # 统计更新
    # ============================================================
    
    def update_agent_stats(self, agent_id: str, success: bool, duration: float):
        """
        更新 Agent 统计信息
        
        Args:
            agent_id: Agent ID
            success: 是否成功
            duration: 执行耗时（秒）
        """
        agent = self.get_agent(agent_id)
        if agent is None:
            return
        
        total_tasks = agent["total_tasks"] + 1
        
        # 成功率 EMA
        old_rate = agent["success_rate"]
        new_rate = 1.0 if success else 0.0
        from config import SUCCESS_RATE_ALPHA, AVG_DURATION_ALPHA
        success_rate = old_rate * (1 - SUCCESS_RATE_ALPHA) + new_rate * SUCCESS_RATE_ALPHA
        
        # 平均耗时 EMA
        old_duration = agent["avg_duration"]
        avg_duration = old_duration * (1 - AVG_DURATION_ALPHA) + duration * AVG_DURATION_ALPHA
        
        execute_update("""
            UPDATE agents SET 
                total_tasks = ?,
                success_rate = ?,
                avg_duration = ?,
                last_used = ?,
                updated_at = ?
            WHERE id = ?
        """, (
            total_tasks,
            success_rate,
            avg_duration,
            datetime.now().isoformat(),
            datetime.now().isoformat(),
            agent_id
        ))
    
    def get_agent_stats(self, agent_id: str) -> Dict[str, Any]:
        """
        获取 Agent 统计信息
        
        Args:
            agent_id: Agent ID
        
        Returns:
            Dict: 统计信息(total_tasks, success_rate, avg_duration)
        """
        agent = self.get_agent(agent_id)
        if agent is None:
            return {}
        
        return {
            "total_tasks": agent.get("total_tasks", 0),
            "success_rate": agent.get("success_rate", 0.0),
            "avg_duration": agent.get("avg_duration", 0.0),
            "last_used": agent.get("last_used"),
            "status": agent.get("status", "unknown")
        }
    
    # ============================================================
    # 辅助方法
    # ============================================================
    
    def _row_to_dict(self, row: Dict) -> Dict[str, Any]:
        """转换数据库行到字典(反序列化 JSON 字段)"""
        json_fields = ["skills", "capabilities", "preferences", "keywords", "optimized_by_evolver"]
        
        result = dict(row)
        for field in json_fields:
            if field in result and isinstance(result[field], str):
                try:
                    result[field] = json.loads(result[field])
                except json.JSONDecodeError:
                    result[field] = []
        
        # 布尔值
        if "evolvable" in result:
            result["evolvable"] = bool(result["evolvable"])
        
        return result
    
    def _update_registry_stats(self):
        """更新注册表统计"""
        with db_cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM agents")
            total = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM agents WHERE status = 'active'")
            active = cursor.fetchone()[0]
        
        execute_update(
            "INSERT OR REPLACE INTO registry_meta (key, value) VALUES (?, ?)",
            ("total_agents", str(total))
        )
        execute_update(
            "INSERT OR REPLACE INTO registry_meta (key, value) VALUES (?, ?)",
            ("active_agents", str(active))
        )
    
    def _sync_to_vector_store(self, agent_data: Dict[str, Any]) -> None:
        """
        自动同步 Agent 到向量存储（延迟导入避免循环依赖）
        
        Args:
            agent_data: Agent 配置数据
        """
        try:
            # 延迟导入避免循环依赖
            from vector_store import vector_store
            
            vector_store.add_vector(
                agent_id=agent_data["id"],
                name=agent_data.get("name", agent_data["id"]),
                description=agent_data.get("description", ""),
                capabilities=agent_data.get("capabilities", []),
                keywords=agent_data.get("keywords", [])
            )
            print(f"[Registry] 向量同步成功: {agent_data['id']}")
        except Exception as e:
            # 向量同步失败不影响 Agent 创建，仅记录日志
            print(f"[Registry] 向量同步失败（不影响创建）: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取注册表统计"""
        with db_cursor() as cursor:
            cursor.execute("SELECT key, value FROM registry_meta")
            rows = cursor.fetchall()
            
        stats = {}
        for row in rows:
            key = row["key"]
            value = row["value"]
            
            # 类型转换
            if key in ["total_agents", "active_agents"]:
                value = int(value)
            
            stats[key] = value
        
        return stats


# 全局实例
registry = Registry()


if __name__ == "__main__":
    print("[*] 测试 Registry...")
    
    # 列出所有 agents
    agents = registry.list_agents()
    print(f"  当前 Agent 数量: {len(agents)}")
    
    # 统计
    stats = registry.get_stats()
    print(f"  统计: {stats}")
    
    print("[✓] Registry 测试完成")
