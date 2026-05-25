#!/usr/bin/env python3
"""
Agent Pool 数据库初始化脚本

创建 SQLite 数据库和所有必要的表结构。
"""

import sqlite3
import json
from pathlib import Path
from datetime import datetime


# 数据库路径
POOL_DIR = Path.home() / ".hermes" / "agents-pool"
DB_PATH = POOL_DIR / "agent_pool.db"


def get_db_connection() -> sqlite3.Connection:
    """获取数据库连接"""
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    """初始化数据库表结构"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("[*] 初始化 Agent Pool 数据库...")
    
    # ============================================================
    # 1. Agents 表（替代 config.json）
    # ============================================================
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS agents (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        role TEXT NOT NULL,
        description TEXT,
        model TEXT DEFAULT 'glm-5',
        skills TEXT,               -- JSON array
        capabilities TEXT,         -- JSON array
        preferences TEXT,          -- JSON object
        keywords TEXT,             -- JSON array
        personality TEXT DEFAULT 'balanced',  -- 人格类型
        agent_values TEXT,         -- JSON array，价值观优先级（避免与 VALUES 关键字冲突）
        style TEXT DEFAULT 'detailed',        -- 输出风格
        task_types TEXT,           -- JSON array，任务类型历史
        created_at TEXT,
        updated_at TEXT,
        last_used TEXT,
        status TEXT DEFAULT 'active',
        total_tasks INTEGER DEFAULT 0,
        success_rate REAL DEFAULT 0.0,
        avg_duration REAL DEFAULT 0.0,
        evolvable INTEGER DEFAULT 1,
        optimized_by_evolver TEXT,  -- JSON array
        is_specialist INTEGER DEFAULT 0,
        specialization_domain TEXT,
        source_workflow TEXT
    )
    """)
    print("  [✓] agents 表创建成功")
    
    # ============================================================
    # 2. Vectors 表（替代 vectors.json）
    # ============================================================
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS vectors (
        agent_id TEXT PRIMARY KEY,
        name TEXT,
        description TEXT,
        description_embedding BLOB,  -- 768 维向量（numpy array）
        capabilities TEXT,          -- JSON array
        capabilities_embedding BLOB,
        keywords TEXT,              -- JSON array
        stats TEXT,                 -- JSON object
        history TEXT,               -- JSON array
        -- 增强向量字段
        role TEXT,
        role_embedding BLOB,
        personality TEXT,
        personality_embedding BLOB,
        agent_values TEXT,          -- JSON array（避免与 VALUES 关键字冲突）
        values_embedding BLOB,
        style TEXT,
        task_types TEXT,            -- JSON array
        task_types_embedding BLOB,
        expertise_score REAL DEFAULT 0.0,
        identity_embedding BLOB,    -- 身份综合向量（role+personality+values）
        experience_embedding BLOB,  -- 经验综合向量（task_types+description）
        created_at TEXT,
        updated_at TEXT,
        FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
    )
    """)
    print("  [✓] vectors 表创建成功")
    
    # ============================================================
    # 3. Memory 表（替代 memory.json）
    # ============================================================
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS memory (
        agent_id TEXT PRIMARY KEY,
        version TEXT DEFAULT '1.0.0',
        learnings TEXT,              -- JSON array
        preferences TEXT,            -- JSON object
        optimization_history TEXT,   -- JSON array
        created_at TEXT,
        updated_at TEXT,
        FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
    )
    """)
    print("  [✓] memory 表创建成功")
    
    # ============================================================
    # 4. Stats 表（替代 stats.json）
    # ============================================================
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS stats (
        agent_id TEXT PRIMARY KEY,
        total_tasks INTEGER DEFAULT 0,
        success_tasks INTEGER DEFAULT 0,
        failed_tasks INTEGER DEFAULT 0,
        success_rate REAL DEFAULT 0.0,
        total_duration_seconds REAL DEFAULT 0.0,
        avg_duration_seconds REAL DEFAULT 0.0,
        capability_scores TEXT,      -- JSON object
        recent_tasks TEXT,           -- JSON array
        created_at TEXT,
        updated_at TEXT,
        FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
    )
    """)
    print("  [✓] stats 表创建成功")
    
    # ============================================================
    # 5. Tasks 表（任务历史，替代 history.jsonl）
    # ============================================================
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agent_id TEXT NOT NULL,
        task_id TEXT NOT NULL,
        timestamp TEXT,
        status TEXT,                 -- success/failed/running
        duration REAL,
        capabilities TEXT,           -- JSON array
        error TEXT,
        error_message TEXT,
        strategy TEXT,               -- reuse/borrow/generate
        failure_type TEXT,
        FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
    )
    """)
    print("  [✓] tasks 表创建成功")
    
    # ============================================================
    # 6. Embedding Cache 表（缓存）
    # ============================================================
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS embedding_cache (
        cache_key TEXT PRIMARY KEY,
        embedding BLOB,
        created_at TEXT
    )
    """)
    print("  [✓] embedding_cache 表创建成功")
    
    # ============================================================
    # 7. Registry 元数据表
    # ============================================================
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS registry_meta (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)
    print("  [✓] registry_meta 表创建成功")
    
    # ============================================================
    # 8. Experience Vectors 表（经验向量索引）
    # ============================================================
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS experience_vectors (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agent_id TEXT NOT NULL,
        learning_id TEXT NOT NULL,
        vector TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
    )
    """)
    print("  [✓] experience_vectors 表创建成功")
    
    # ============================================================
    # 9. Optimization Lineage 表（优化谱系追踪）
    # ============================================================
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS optimization_lineage (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        agent_id TEXT NOT NULL,
        optimization_id TEXT NOT NULL,
        source TEXT NOT NULL,
        related_experiences TEXT,
        effect_verified INTEGER DEFAULT 0,
        rollback_available INTEGER DEFAULT 1,
        created_at TEXT NOT NULL,
        FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
    )
    """)
    print("  [✓] optimization_lineage 表创建成功")
    
    # ============================================================
    # 10. Adaptive Thresholds 表（自适应阈值）
    # ============================================================
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS adaptive_thresholds (
        agent_id TEXT PRIMARY KEY,
        baseline_mean REAL NOT NULL,
        baseline_std REAL NOT NULL,
        last_updated TEXT NOT NULL,
        FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE
    )
    """)
    print("  [✓] adaptive_thresholds 表创建成功")
    
    # ============================================================
    # 创建索引
    # ============================================================
    indexes = [
        ("idx_agents_status", "agents(status)"),
        ("idx_agents_capabilities", "agents(capabilities)"),
        ("idx_tasks_agent_id", "tasks(agent_id)"),
        ("idx_tasks_timestamp", "tasks(timestamp)"),
        ("idx_tasks_status", "tasks(status)"),
        ("idx_embedding_cache_key", "embedding_cache(cache_key)"),
    ]
    
    for idx_name, idx_on in indexes:
        try:
            cursor.execute(f"CREATE INDEX IF NOT EXISTS {idx_name} ON {idx_on}")
        except sqlite3.OperationalError:
            pass  # 索引已存在
    
    print("  [✓] 索引创建成功")
    
    # ============================================================
    # 插入初始元数据
    # ============================================================
    cursor.execute("""
    INSERT OR REPLACE INTO registry_meta (key, value) VALUES (?, ?)
    """, ("version", "1.0.0"))
    
    cursor.execute("""
    INSERT OR REPLACE INTO registry_meta (key, value) VALUES (?, ?)
    """, ("created_at", datetime.now().isoformat()))
    
    cursor.execute("""
    INSERT OR REPLACE INTO registry_meta (key, value) VALUES (?, ?)
    """, ("updated_at", datetime.now().isoformat()))
    
    # 统计元数据
    cursor.execute("""
    INSERT OR REPLACE INTO registry_meta (key, value) VALUES (?, ?)
    """, ("total_agents", "0"))
    
    cursor.execute("""
    INSERT OR REPLACE INTO registry_meta (key, value) VALUES (?, ?)
    """, ("active_agents", "0"))
    
    conn.commit()
    conn.close()
    
    print(f"\n[✓] 数据库初始化完成: {DB_PATH}")


def verify_database():
    """验证数据库结构"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("\n[*] 验证数据库结构...")
    
    # 检查表
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cursor.fetchall()]
    
    expected_tables = ["agents", "vectors", "memory", "stats", "tasks", "embedding_cache", "registry_meta", "experience_vectors", "optimization_lineage", "adaptive_thresholds"]
    
    for table in expected_tables:
        if table in tables:
            print(f"  [✓] {table} 表存在")
        else:
            print(f"  [✗] {table} 表缺失")
    
    # 检查索引
    cursor.execute("SELECT name FROM sqlite_master WHERE type='index'")
    indexes = [row[0] for row in cursor.fetchall()]
    print(f"\n  索引数量: {len(indexes)}")
    
    conn.close()
    print("\n[✓] 验证完成")


if __name__ == "__main__":
    init_database()
    verify_database()
