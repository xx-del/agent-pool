#!/usr/bin/env python3
"""
Agent Pool - 向量迁移脚本

为现有 Agent 生成增强向量索引：
- 身份向量（role + personality + values）
- 经验向量（task_types + description）
- 各维度独立向量
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import json
import numpy as np
from datetime import datetime

from database import db_cursor, execute_update
from embedding import get_embedding, cosine_similarity
from config import EMBEDDING_DIM, DEFAULT_PERSONALITY, DEFAULT_MODEL, DEFAULT_STYLE
from registry import registry


# ============================================================
# 向量生成函数
# ============================================================

def generate_identity_embedding(role: str, personality: str, 
                                 values: list = None) -> np.ndarray:
    """生成身份综合向量"""
    dim = EMBEDDING_DIM
    
    # 1. 角色向量（权重 0.4）
    role_embedding = get_embedding(role) if role else None
    
    # 2. 人格向量（权重 0.3）
    personality_embedding = get_embedding(personality) if personality else None
    
    # 3. 价值观向量（权重 0.3）
    values = values or []  # 确保 values 不是 None
    values_text = " ".join(values) if values else ""
    values_embedding = get_embedding(values_text) if values_text else None
    
    # 加权组合
    result = np.zeros(dim, dtype=np.float32)
    
    if role_embedding is not None:
        result += role_embedding * 0.4
    if personality_embedding is not None:
        result += personality_embedding * 0.3
    if values_embedding is not None:
        result += values_embedding * 0.3
    
    # 归一化
    norm = np.linalg.norm(result)
    if norm > 0:
        result /= norm
    
    return result


def generate_experience_embedding(task_types: list, 
                                  description: str = None) -> np.ndarray:
    """生成经验综合向量"""
    dim = EMBEDDING_DIM
    
    # 1. 任务类型向量（权重 0.7）
    task_types = task_types or []  # 确保 task_types 不是 None
    task_types_text = " ".join(task_types) if task_types else ""
    task_types_embedding = get_embedding(task_types_text) if task_types_text else None
    
    # 2. 描述向量（权重 0.3）
    desc_embedding = get_embedding(description) if description else None
    
    # 加权组合
    result = np.zeros(dim, dtype=np.float32)
    
    if task_types_embedding is not None:
        result += task_types_embedding * 0.7
    if desc_embedding is not None:
        result += desc_embedding * 0.3
    
    # 归一化
    norm = np.linalg.norm(result)
    if norm > 0:
        result /= norm
    
    return result


def calc_expertise_score(experience: dict) -> float:
    """计算专业度分数"""
    task_counts = experience.get("task_type_counts", {})
    success_count = sum(task_counts.values())
    
    # 基础分数 + 成功次数加成
    score = 0.3 + min(success_count * 0.05, 0.7)
    return min(score, 1.0)


# ============================================================
# 数据库迁移
# ============================================================

def migrate_vectors():
    """迁移所有 Agent 的向量"""
    print("=" * 60)
    print("Agent Pool 向量迁移")
    print("=" * 60)
    
    # 获取所有 Agent
    agents = registry.query({"status": "active"})
    
    if not agents:
        print("[!] 没有找到活跃 Agent")
        return
    
    print(f"\n[*] 找到 {len(agents)} 个活跃 Agent")
    print("-" * 60)
    
    success_count = 0
    error_count = 0
    
    for agent in agents:
        agent_id = agent.get("id")
        name = agent.get("name", agent_id)
        
        try:
            print(f"\n[{agent_id}] {name}")
            
            # 提取数据
            role = agent.get("role", "executor")
            personality = agent.get("personality", DEFAULT_PERSONALITY) or DEFAULT_PERSONALITY
            values = agent.get("agent_values") or agent.get("values") or []
            style = agent.get("style", DEFAULT_STYLE) or DEFAULT_STYLE
            description = agent.get("description", "")
            task_types = agent.get("task_types") or []
            capabilities = agent.get("capabilities", [])
            
            # 从 stats 获取经验数据
            stats = agent.get("stats", {})
            experience = stats.get("experience", {})
            
            print(f"  角色: {role}")
            print(f"  人格: {personality}")
            print(f"  价值观: {values[:3] if values else '[]'}...")
            print(f"  风格: {style}")
            print(f"  任务类型: {task_types[:3] if task_types else '[]'}")
            
            # 生成各维度向量
            print("  生成向量...")
            
            role_embedding = get_embedding(role) if role else None
            personality_embedding = get_embedding(personality) if personality else None
            values_text = " ".join(values) if values else ""
            values_embedding = get_embedding(values_text) if values_text else None
            task_types_text = " ".join(task_types) if task_types else ""
            task_types_embedding = get_embedding(task_types_text) if task_types_text else None
            
            # 生成综合向量
            identity_embedding = generate_identity_embedding(role, personality, values)
            experience_embedding = generate_experience_embedding(task_types, description)
            
            # 计算专业度
            expertise_score = calc_expertise_score(experience)
            
            print(f"  专业度: {expertise_score:.2f}")
            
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
                role_embedding.astype(np.float32).tobytes() if role_embedding is not None else None,
                personality,
                personality_embedding.astype(np.float32).tobytes() if personality_embedding is not None else None,
                json.dumps(values),
                values_embedding.astype(np.float32).tobytes() if values_embedding is not None else None,
                style,
                json.dumps(task_types),
                task_types_embedding.astype(np.float32).tobytes() if task_types_embedding is not None else None,
                expertise_score,
                identity_embedding.astype(np.float32).tobytes(),
                experience_embedding.astype(np.float32).tobytes(),
                now,
                agent_id
            ))
            
            print("  [✓] 向量更新成功")
            success_count += 1
            
        except Exception as e:
            print(f"  [✗] 错误: {e}")
            error_count += 1
    
    # 统计
    print("\n" + "=" * 60)
    print(f"[✓] 迁移完成")
    print(f"  成功: {success_count}")
    print(f"  失败: {error_count}")
    print("=" * 60)


def add_missing_columns():
    """为现有数据库添加缺失的列（ALTER TABLE）"""
    print("\n[*] 检查并添加缺失的列...")
    
    from database import get_db_connection
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 需要添加的列
    agents_columns = [
        ("personality", "TEXT DEFAULT 'balanced'"),
        ("agent_values", "TEXT"),
        ("style", "TEXT DEFAULT 'detailed'"),
        ("task_types", "TEXT"),
        ("is_specialist", "INTEGER DEFAULT 0"),
        ("specialization_domain", "TEXT"),
        ("source_workflow", "TEXT"),
    ]
    
    vectors_columns = [
        ("role", "TEXT"),
        ("role_embedding", "BLOB"),
        ("personality", "TEXT"),
        ("personality_embedding", "BLOB"),
        ("agent_values", "TEXT"),
        ("values_embedding", "BLOB"),
        ("style", "TEXT"),
        ("task_types", "TEXT"),
        ("task_types_embedding", "BLOB"),
        ("expertise_score", "REAL DEFAULT 0.0"),
        ("identity_embedding", "BLOB"),
        ("experience_embedding", "BLOB"),
    ]
    
    added = 0
    
    for col_name, col_type in agents_columns:
        try:
            cursor.execute(f"ALTER TABLE agents ADD COLUMN {col_name} {col_type}")
            print(f"  [+] agents.{col_name}")
            added += 1
        except Exception as e:
            if "duplicate column name" in str(e).lower():
                pass  # 列已存在
            else:
                print(f"  [!] agents.{col_name}: {e}")
    
    for col_name, col_type in vectors_columns:
        try:
            cursor.execute(f"ALTER TABLE vectors ADD COLUMN {col_name} {col_type}")
            print(f"  [+] vectors.{col_name}")
            added += 1
        except Exception as e:
            if "duplicate column name" in str(e).lower():
                pass  # 列已存在
            else:
                print(f"  [!] vectors.{col_name}: {e}")
    
    conn.commit()
    conn.close()
    
    if added > 0:
        print(f"\n[✓] 添加了 {added} 个新列")
    else:
        print("\n[✓] 所有列已存在，无需添加")


if __name__ == "__main__":
    # 先添加缺失的列
    add_missing_columns()
    
    # 再迁移向量
    migrate_vectors()
