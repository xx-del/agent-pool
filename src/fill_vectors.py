#!/usr/bin/env python3
"""
批量填充 Agent 向量索引

为现有 Agent 生成多维度向量：
- identity_embedding (角色、人格、价值观)
- experience_embedding (任务类型、专业度)
- personality_embedding, values_embedding 等
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import json
from database import db_cursor, execute_query
from registry import registry
from vector_indexer import VectorIndexer
from embedding import get_embedding
import numpy as np

def fill_agent_vectors():
    """为所有 Agent 填充扩展向量"""
    
    indexer = VectorIndexer()
    
    # 获取所有 Agent
    agents = registry.query({"status": "active"})
    
    print(f"找到 {len(agents)} 个活跃 Agent")
    
    success_count = 0
    error_count = 0
    
    for agent in agents:
        agent_id = agent["id"]
        print(f"\n处理 Agent: {agent_id}")
        
        try:
            # 构造 agent_data
            # 处理 capabilities（可能是列表或 JSON 字符串）
            capabilities = agent.get("capabilities", [])
            if isinstance(capabilities, str):
                capabilities = json.loads(capabilities)
            
            # 处理 values（可能是列表或 JSON 字符串）
            values = agent.get("values", [])
            if isinstance(values, str):
                values = json.loads(values)
            
            agent_data = {
                "description": agent.get("description", ""),
                "identity": {
                    "role": agent.get("role", "executor"),
                    "personality": agent.get("personality", "balanced"),
                    "values": values,
                    "style": agent.get("style", "detailed")
                },
                "capabilities": {
                    "primary": capabilities
                },
                "experience": {
                    "successful_task_types": [],
                    "task_type_counts": {}
                }
            }
            
            # 从 stats 解析经验数据
            stats = agent.get("optimized_by_evolver")
            if stats:
                try:
                    stats_data = json.loads(stats)
                    if isinstance(stats_data, list):
                        # 提取成功的任务类型
                        for entry in stats_data:
                            if entry.get("success"):
                                task_type = entry.get("task_type", "")
                                if task_type:
                                    agent_data["experience"]["successful_task_types"].append(task_type)
                                count = agent_data["experience"]["task_type_counts"].get(task_type, 0)
                                agent_data["experience"]["task_type_counts"][task_type] = count + 1
                except:
                    pass
            
            # 更新向量
            indexer.update_agent_vectors(agent_id, agent_data)
            
            print(f"  ✓ 成功更新向量")
            success_count += 1
            
        except Exception as e:
            print(f"  ✗ 失败: {e}")
            error_count += 1
    
    print(f"\n{'='*50}")
    print(f"完成: 成功 {success_count}, 失败 {error_count}")
    
    return success_count, error_count

if __name__ == "__main__":
    fill_agent_vectors()
