#!/usr/bin/env python3
"""
Agent Pool - 数据库迁移脚本

重构数据库结构，支持：
- Agent 身份（角色、人格、价值观、风格）
- 经验索引（任务类型、成功率、专业度分数）
- 多维度向量索引
"""

import sqlite3
from pathlib import Path
from datetime import datetime
import json

# 导入统一定义的常量
from constants import ROLE_COMPATIBILITY, PERSONALITY_FIT, MATCH_WEIGHTS, MATCH_THRESHOLDS

# 数据库路径
POOL_DIR = Path.home() / ".hermes" / "agents-pool"
DB_PATH = POOL_DIR / "agent_pool.db"


def migrate_database():
    """执行数据库迁移"""
    
    print("[*] 开始数据库迁移...")
    print(f"  数据库路径: {DB_PATH}")
    
    # 备份数据库
    backup_path = POOL_DIR / f"agent_pool.db.backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    print(f"  备份到: {backup_path}")
    
    import shutil
    shutil.copy(DB_PATH, backup_path)
    
    # 连接数据库
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # ========================================
        # 1. 新增 agent_identity 表
        # ========================================
        print("\n[1] 创建 agent_identity 表...")
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS agent_identity (
                agent_id TEXT PRIMARY KEY,
                role TEXT NOT NULL DEFAULT 'executor',
                personality TEXT NOT NULL DEFAULT 'balanced',
                agent_values TEXT,              -- JSON array (renamed from 'values')
                style TEXT DEFAULT 'detailed',
                template_id TEXT,
                created_at TEXT,
                updated_at TEXT,
                FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
            )
        """)
        
        # 创建索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_agent_identity_role ON agent_identity(role)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_agent_identity_personality ON agent_identity(personality)")
        
        print("  ✓ agent_identity 表创建成功")
        
        # ========================================
        # 2. 新增 agent_experience_index 表
        # ========================================
        print("\n[2] 创建 agent_experience_index 表...")
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS agent_experience_index (
                agent_id TEXT NOT NULL,
                task_type TEXT NOT NULL,
                success_count INTEGER DEFAULT 0,
                failure_count INTEGER DEFAULT 0,
                last_success_at TEXT,
                last_failure_at TEXT,
                expertise_score REAL DEFAULT 0.0,
                created_at TEXT,
                updated_at TEXT,
                PRIMARY KEY (agent_id, task_type),
                FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
            )
        """)
        
        # 创建索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_experience_agent ON agent_experience_index(agent_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_experience_type ON agent_experience_index(task_type)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_experience_score ON agent_experience_index(expertise_score)")
        
        print("  ✓ agent_experience_index 表创建成功")
        
        # ========================================
        # 2.5 新增 agent_lineage 表
        # ========================================
        print("\n[2.5] 创建 agent_lineage 表...")
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS agent_lineage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_id TEXT NOT NULL,
                parent_id TEXT NOT NULL,
                relation TEXT NOT NULL DEFAULT 'borrow',
                created_at TEXT,
                FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE,
                FOREIGN KEY (parent_id) REFERENCES agents(id) ON DELETE CASCADE
            )
        """)
        
        # 创建索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_lineage_agent ON agent_lineage(agent_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_lineage_parent ON agent_lineage(parent_id)")
        
        print("  ✓ agent_lineage 表创建成功")
        
        # ========================================
        # 3. 扩展 vectors 表
        # ========================================
        print("\n[3] 扩展 vectors 表字段...")
        
        # 检查字段是否已存在
        cursor.execute("PRAGMA table_info(vectors)")
        columns = [col[1] for col in cursor.fetchall()]
        
        # 新增身份向量字段
        new_columns = [
            ("role", "TEXT"),
            ("role_embedding", "BLOB"),
            ("personality", "TEXT"),
            ("personality_embedding", "BLOB"),
            ("agent_values", "TEXT"),  # renamed from 'values' (reserved word)
            ("values_embedding", "BLOB"),
            ("style", "TEXT"),
            ("task_types", "TEXT"),
            ("task_types_embedding", "BLOB"),
            ("expertise_score", "REAL DEFAULT 0.0"),
            ("identity_embedding", "BLOB"),
            ("experience_embedding", "BLOB")
        ]
        
        for col_name, col_type in new_columns:
            if col_name not in columns:
                cursor.execute(f"ALTER TABLE vectors ADD COLUMN {col_name} {col_type}")
                print(f"  + 新增字段: {col_name}")
        
        print("  ✓ vectors 表扩展成功")
        
        # ========================================
        # 4. 迁移现有数据
        # ========================================
        print("\n[4] 迁移现有 Agent 数据...")
        
        # 获取所有 Agent
        cursor.execute("SELECT id, role, description FROM agents")
        agents = cursor.fetchall()
        
        migrated_count = 0
        for agent_id, role, description in agents:
            # 创建 agent_identity 记录
            cursor.execute("""
                INSERT OR IGNORE INTO agent_identity (agent_id, role, personality, style, created_at, updated_at)
                VALUES (?, ?, 'balanced', 'detailed', ?, ?)
            """, (agent_id, role or 'executor', datetime.now().isoformat(), datetime.now().isoformat()))
            
            migrated_count += 1
        
        print(f"  ✓ 迁移了 {migrated_count} 个 Agent 身份数据")
        
        # ========================================
        # 5. 创建配置表
        # ========================================
        print("\n[5] 创建配置表...")
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS match_config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                description TEXT,
                updated_at TEXT
            )
        """)
        
        # 插入默认配置（使用 constants.py 统一定义）
        default_configs = [
            ("match_weights", json.dumps(MATCH_WEIGHTS), 
             "多维度匹配权重"),
            ("match_thresholds_low", json.dumps(MATCH_THRESHOLDS["low"]), 
             "低复杂度匹配阈值"),
            ("match_thresholds_medium", json.dumps(MATCH_THRESHOLDS["medium"]), 
             "中复杂度匹配阈值"),
            ("match_thresholds_high", json.dumps(MATCH_THRESHOLDS["high"]), 
             "高复杂度匹配阈值"),
            ("role_compatibility", json.dumps(ROLE_COMPATIBILITY), 
             "角色兼容性矩阵"),
            ("personality_fit", json.dumps(PERSONALITY_FIT), 
             "人格适配矩阵")
        ]
        
        for key, value, desc in default_configs:
            cursor.execute("""
                INSERT OR REPLACE INTO match_config (key, value, description, updated_at)
                VALUES (?, ?, ?, ?)
            """, (key, value, desc, datetime.now().isoformat()))
        
        print("  ✓ 配置表创建成功")
        
        # 提交事务
        conn.commit()
        
        print("\n[✓] 数据库迁移完成！")
        print(f"  备份位置: {backup_path}")
        
        # 验证
        print("\n[*] 验证迁移结果...")
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = [row[0] for row in cursor.fetchall()]
        print(f"  表数量: {len(tables)}")
        
        cursor.execute("SELECT COUNT(*) FROM agent_identity")
        identity_count = cursor.fetchone()[0]
        print(f"  agent_identity 记录数: {identity_count}")
        
        cursor.execute("PRAGMA table_info(vectors)")
        vec_columns = [col[1] for col in cursor.fetchall()]
        print(f"  vectors 字段数: {len(vec_columns)}")
        
    except Exception as e:
        conn.rollback()
        print(f"\n[✗] 迁移失败: {e}")
        print(f"  从备份恢复: {backup_path}")
        shutil.copy(backup_path, DB_PATH)
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate_database()
