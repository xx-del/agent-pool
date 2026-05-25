#!/usr/bin/env python3
"""
Agent Pool - 数据库迁移脚本

添加语义匹配相关的表和字段：
- task_patterns 表
- agents 表扩展字段
- tasks 表扩展字段
"""

import sys
import sqlite3
from pathlib import Path
from datetime import datetime

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from config import DB_PATH


def migrate():
    """执行数据库迁移"""
    print("[*] 开始数据库迁移...")
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # 1. 创建 task_patterns 表
        print("  [1/4] 创建 task_patterns 表...")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS task_patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pattern_hash TEXT NOT NULL,
                domain TEXT NOT NULL,
                keywords TEXT,
                capabilities TEXT,
                task_count INTEGER DEFAULT 0,
                success_count INTEGER DEFAULT 0,
                last_matched TEXT,
                specialist_agent_id TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)
        print("    ✓ task_patterns 表已创建")
        
        # 2. 为 agents 表添加字段
        print("  [2/4] 扩展 agents 表...")
        
        # 检查字段是否存在
        cursor.execute("PRAGMA table_info(agents)")
        columns = [row[1] for row in cursor.fetchall()]
        
        new_columns = [
            ("is_specialist", "INTEGER DEFAULT 0"),
            ("specialization_domain", "TEXT"),
            ("specialized_from", "TEXT"),
            ("task_pattern_id", "INTEGER")
        ]
        
        for col_name, col_type in new_columns:
            if col_name not in columns:
                try:
                    cursor.execute(f"ALTER TABLE agents ADD COLUMN {col_name} {col_type}")
                    print(f"    ✓ 添加字段: {col_name}")
                except sqlite3.OperationalError as e:
                    if "duplicate column name" not in str(e):
                        raise
                    print(f"    - 字段已存在: {col_name}")
        
        # 3. 为 tasks 表添加字段
        print("  [3/4] 扩展 tasks 表...")
        
        cursor.execute("PRAGMA table_info(tasks)")
        columns = [row[1] for row in cursor.fetchall()]
        
        new_columns = [
            ("domain", "TEXT"),
            ("complexity", "TEXT"),
            ("workflow_id", "TEXT"),
            ("pattern_hash", "TEXT")
        ]
        
        for col_name, col_type in new_columns:
            if col_name not in columns:
                try:
                    cursor.execute(f"ALTER TABLE tasks ADD COLUMN {col_name} {col_type}")
                    print(f"    ✓ 添加字段: {col_name}")
                except sqlite3.OperationalError as e:
                    if "duplicate column name" not in str(e):
                        raise
                    print(f"    - 字段已存在: {col_name}")
        
        # 4. 创建索引
        print("  [4/4] 创建索引...")
        
        indexes = [
            ("idx_task_patterns_domain", "task_patterns(domain)"),
            ("idx_task_patterns_hash", "task_patterns(pattern_hash)"),
            ("idx_agents_specialist", "agents(is_specialist)"),
            ("idx_agents_domain", "agents(specialization_domain)"),
            ("idx_tasks_domain", "tasks(domain)"),
            ("idx_tasks_pattern", "tasks(pattern_hash)")
        ]
        
        for idx_name, idx_def in indexes:
            try:
                cursor.execute(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {idx_def}")
                print(f"    ✓ 索引: {idx_name}")
            except sqlite3.OperationalError as e:
                print(f"    - 索引已存在: {idx_name}")
        
        # 提交事务
        conn.commit()
        
        print("\n[✓] 数据库迁移完成")
        
        # 显示迁移后的表结构
        print("\n[*] 迁移后的表结构:")
        
        cursor.execute("PRAGMA table_info(agents)")
        print("\n  agents 表字段:")
        for row in cursor.fetchall():
            print(f"    - {row[1]}: {row[2]}")
        
        cursor.execute("PRAGMA table_info(tasks)")
        print("\n  tasks 表字段:")
        for row in cursor.fetchall():
            print(f"    - {row[1]}: {row[2]}")
        
        cursor.execute("PRAGMA table_info(task_patterns)")
        print("\n  task_patterns 表字段:")
        for row in cursor.fetchall():
            print(f"    - {row[1]}: {row[2]}")
        
    except Exception as e:
        conn.rollback()
        print(f"\n[✗] 迁移失败: {e}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate()