#!/usr/bin/env python3
"""
数据迁移脚本 - 从 Node.js 版本迁移到 Python 版本

将 JSON 文件数据导入 SQLite 数据库。
"""

import json
from pathlib import Path
from datetime import datetime

# 添加 src 到路径
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from config import (
    OLD_POOL_DIR,
    OLD_CONFIG_FILE,
    OLD_VECTORS_FILE,
    OLD_MEMORY_FILE,
    OLD_STATS_FILE,
    OLD_HISTORY_FILE
)
from database import execute_insert, execute_update, get_db_connection
from registry import registry
from vector_store import vector_store
from embedding import get_embedding
import numpy as np


def load_json(file_path: Path) -> dict:
    """加载 JSON 文件"""
    if not file_path.exists():
        print(f"  [!] 文件不存在: {file_path}")
        return {}
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"  [!] 加载失败: {file_path} - {e}")
        return {}


def migrate_agents(config_data: dict) -> int:
    """
    迁移 Agent 配置
    
    Args:
        config_data: config.json 数据
    
    Returns:
        int: 迁移数量
    """
    print("\n[1] 迁移 Agents...")
    
    agents = config_data.get("agents", [])
    if not agents:
        print("  没有找到 Agent 数据")
        return 0
    
    count = 0
    for agent in agents:
        try:
            agent_id = registry.add_agent(agent)
            print(f"  [✓] {agent_id}")
            count += 1
        except Exception as e:
            if "UNIQUE constraint" in str(e):
                print(f"  [跳过] {agent.get('id')} - 已存在")
            else:
                print(f"  [!] {agent.get('id')} - {e}")
    
    return count


def migrate_vectors(vectors_data: dict) -> int:
    """
    迁移向量数据
    
    Args:
        vectors_data: vectors.json 数据
    
    Returns:
        int: 迁移数量
    """
    print("\n[2] 迁移 Vectors...")
    
    vectors = vectors_data.get("vectors", [])
    if not vectors:
        print("  没有找到向量数据")
        return 0
    
    count = 0
    for vec in vectors:
        agent_id = vec.get("agentId")
        if not agent_id:
            continue
        
        try:
            # 重新生成 embedding（更可靠）
            description = vec.get("description", "")
            capabilities = vec.get("capabilities", [])
            keywords = vec.get("keywords", [])
            
            vector_store.add_vector(
                agent_id=agent_id,
                name=vec.get("name", agent_id),
                description=description,
                capabilities=capabilities,
                keywords=keywords,
                stats=vec.get("stats", {})
            )
            
            print(f"  [✓] {agent_id}")
            count += 1
        except Exception as e:
            print(f"  [!] {agent_id} - {e}")
    
    return count


def migrate_memory(memory_data: dict) -> int:
    """
    迁移记忆数据
    
    Args:
        memory_data: memory.json 数据
    
    Returns:
        int: 迁移数量
    """
    print("\n[3] 迁移 Memory...")
    
    memories = memory_data.get("memories", {})
    if not memories:
        print("  没有找到记忆数据")
        return 0
    
    count = 0
    now = datetime.now().isoformat()
    
    for agent_id, mem in memories.items():
        try:
            execute_insert("""
                INSERT OR REPLACE INTO memory (
                    agent_id, version, learnings, preferences,
                    optimization_history, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                agent_id,
                mem.get("version", "1.0.0"),
                json.dumps(mem.get("learnings", [])),
                json.dumps(mem.get("preferences", {})),
                json.dumps(mem.get("optimizationHistory", [])),
                now,
                now
            ))
            
            print(f"  [✓] {agent_id}")
            count += 1
        except Exception as e:
            print(f"  [!] {agent_id} - {e}")
    
    return count


def migrate_stats(stats_data: dict) -> int:
    """
    迁移统计数据
    
    Args:
        stats_data: stats.json 数据
    
    Returns:
        int: 迁移数量
    """
    print("\n[4] 迁移 Stats...")
    
    agent_stats = stats_data.get("agentStats", {})
    if not agent_stats:
        print("  没有找到统计数据")
        return 0
    
    count = 0
    now = datetime.now().isoformat()
    
    for agent_id, stats in agent_stats.items():
        try:
            execute_insert("""
                INSERT OR REPLACE INTO stats (
                    agent_id, total_tasks, success_tasks, failed_tasks,
                    success_rate, total_duration_seconds, avg_duration_seconds,
                    capability_scores, recent_tasks, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                agent_id,
                stats.get("totalTasks", 0),
                stats.get("successTasks", 0),
                stats.get("failedTasks", 0),
                stats.get("successRate", 0.0),
                stats.get("totalDuration", 0.0),
                stats.get("avgDuration", 0.0),
                json.dumps(stats.get("capabilityScores", {})),
                json.dumps(stats.get("recentTasks", [])),
                now,
                now
            ))
            
            print(f"  [✓] {agent_id}")
            count += 1
        except Exception as e:
            print(f"  [!] {agent_id} - {e}")
    
    return count


def migrate_history(history_file: Path) -> int:
    """
    迁移任务历史
    
    Args:
        history_file: history.jsonl 文件路径
    
    Returns:
        int: 迁移数量
    """
    print("\n[5] 迁移 History...")
    
    if not history_file.exists():
        print("  没有找到历史文件")
        return 0
    
    count = 0
    with open(history_file, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                record = json.loads(line.strip())
                
                execute_insert("""
                    INSERT INTO tasks (
                        task_id, agent_id, timestamp, status, duration,
                        capabilities, error, error_message, strategy, failure_type
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    record.get("taskId", f"migrated-{count}"),
                    record.get("agentId"),
                    record.get("timestamp"),
                    record.get("status", "unknown"),
                    record.get("duration"),
                    json.dumps(record.get("capabilities", [])),
                    record.get("error"),
                    record.get("errorMessage"),
                    record.get("strategy"),
                    record.get("failureType")
                ))
                
                count += 1
            except Exception as e:
                pass  # 静默跳过错误
    
    print(f"  [✓] 迁移 {count} 条历史记录")
    return count


def main():
    """主入口"""
    print("=" * 60)
    print("Agent Pool 数据迁移")
    print("=" * 60)
    
    print(f"\n源目录: {OLD_POOL_DIR}")
    
    # 检查源目录
    if not OLD_POOL_DIR.exists():
        print(f"\n[!] 源目录不存在，无需迁移")
        return
    
    # 加载数据
    print("\n加载源数据...")
    config_data = load_json(OLD_CONFIG_FILE)
    vectors_data = load_json(OLD_VECTORS_FILE)
    memory_data = load_json(OLD_MEMORY_FILE)
    stats_data = load_json(OLD_STATS_FILE)
    
    # 迁移
    agent_count = migrate_agents(config_data)
    vector_count = migrate_vectors(vectors_data)
    memory_count = migrate_memory(memory_data)
    stats_count = migrate_stats(stats_data)
    history_count = migrate_history(OLD_HISTORY_FILE)
    
    # 更新统计
    registry._update_registry_stats()
    
    print("\n" + "=" * 60)
    print("迁移完成:")
    print(f"  Agents: {agent_count}")
    print(f"  Vectors: {vector_count}")
    print(f"  Memory: {memory_count}")
    print(f"  Stats: {stats_count}")
    print(f"  History: {history_count}")
    print("=" * 60)


if __name__ == "__main__":
    main()