#!/usr/bin/env python3
"""
Agent Pool - 数据库连接模块

提供统一的数据库连接管理。
"""

import sqlite3
from typing import Optional
from contextlib import contextmanager

from config import DB_PATH, POOL_DIR


def init_db() -> None:
    """
    初始化数据库，创建所有必要的表

    如果表已存在则跳过。
    """
    POOL_DIR.mkdir(parents=True, exist_ok=True)

    with db_transaction() as conn:
        cursor = conn.cursor()

        # 创建 agents 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS agents (
                id TEXT PRIMARY KEY,
                name TEXT,
                role TEXT,
                personality TEXT,
                personality_desc TEXT,
                style TEXT,
                style_desc TEXT,
                "values" TEXT,
                values_desc TEXT,
                description TEXT,
                model TEXT,
                skills TEXT,
                capabilities TEXT,
                preferences TEXT,
                keywords TEXT,
                field_prompts TEXT,
                created_at TEXT,
                updated_at TEXT,
                last_used TEXT,
                status TEXT DEFAULT 'active',
                total_tasks INTEGER DEFAULT 0,
                success_rate REAL DEFAULT 0.0,
                avg_duration REAL DEFAULT 0.0,
                evolvable INTEGER DEFAULT 1,
                optimized_by_evolver TEXT,
                is_specialist INTEGER DEFAULT 0,
                specialization_domain TEXT,
                source_workflow TEXT
            )
        """)

        # 创建 vectors 表（对齐 scripts/init_db.py 权威结构，vector_store 写入依赖这些列）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vectors (
                agent_id TEXT PRIMARY KEY,
                name TEXT,
                description TEXT,
                description_embedding BLOB,
                capabilities TEXT,
                capabilities_embedding BLOB,
                keywords TEXT,
                stats TEXT,
                history TEXT,
                role TEXT,
                role_embedding BLOB,
                personality TEXT,
                personality_embedding BLOB,
                agent_values TEXT,
                values_embedding BLOB,
                style TEXT,
                task_types TEXT,
                task_types_embedding BLOB,
                expertise_score REAL DEFAULT 0.0,
                identity_embedding BLOB,
                experience_embedding BLOB,
                created_at TEXT,
                updated_at TEXT
            )
        """)

        # 创建 memory 表（列式结构：每个 agent 一行，JSON 列表/对象存列内）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS memory (
                agent_id TEXT PRIMARY KEY,
                version TEXT DEFAULT '1',
                learnings TEXT DEFAULT '[]',
                preferences TEXT DEFAULT '{}',
                optimization_history TEXT DEFAULT '[]',
                created_at TEXT,
                updated_at TEXT
            )
        """)

        # 创建 stats 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stats (
                agent_id TEXT PRIMARY KEY,
                total_tasks INTEGER DEFAULT 0,
                success_count INTEGER DEFAULT 0,
                total_duration REAL DEFAULT 0,
                success_rate REAL DEFAULT 0,
                avg_duration REAL DEFAULT 0,
                last_task_at TEXT
            )
        """)

        # 创建 tasks 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                agent_id TEXT,
                timestamp TEXT,
                status TEXT,
                strategy TEXT,
                duration REAL,
                error TEXT,
                error_message TEXT,
                task_description TEXT DEFAULT '',
                error_category TEXT DEFAULT '',
                candidates TEXT DEFAULT '[]'
            )
        """)

        # 创建 embedding_cache 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS embedding_cache (
                cache_key TEXT PRIMARY KEY,
                embedding BLOB,
                created_at TEXT
            )
        """)

        # 创建 optimization_lineage 表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS optimization_lineage (
                optimization_id TEXT PRIMARY KEY,
                agent_id TEXT,
                source TEXT,
                related_experiences TEXT,
                effect_verified INTEGER DEFAULT 0,
                rollback_available INTEGER DEFAULT 1,
                created_at TEXT
            )
        """)

        # 创建 registry_meta 表（注册表统计）
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS registry_meta (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        # 创建索引
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_agents_status ON agents(status)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_agents_role ON agents(role)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_agents_is_specialist ON agents(is_specialist)")

        # 迁移辅助：补齐新库/旧库缺失的列
        ensure_memory_columns(conn)
        ensure_lineage_columns(conn)
        ensure_tasks_columns(conn)


def get_db_connection() -> sqlite3.Connection:
    """
    获取数据库连接
    
    Returns:
        sqlite3.Connection: 数据库连接对象（已设置 Row factory）
    """
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_transaction():
    """
    数据库事务上下文管理器
    
    用法:
        with db_transaction() as conn:
            cursor = conn.cursor()
            cursor.execute(...)
            # 自动提交，异常时自动回滚
    """
    conn = get_db_connection()
    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


@contextmanager
def db_cursor():
    """
    数据库游标上下文管理器（只读操作）
    
    用法:
        with db_cursor() as cursor:
            cursor.execute(...)
            rows = cursor.fetchall()
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        yield cursor
    finally:
        conn.close()


def execute_query(sql: str, params: tuple | dict = (), fetch: str = "all") -> list:
    """
    执行查询并返回结果
    
    Args:
        sql: SQL 语句
        params: 参数元组
        fetch: 返回方式 ('all', 'one', 'none')
    
    Returns:
        list: 查询结果列表
    """
    with db_cursor() as cursor:
        cursor.execute(sql, params)
        if fetch == "one":
            row = cursor.fetchone()
            return dict(row) if row else None
        elif fetch == "all":
            return [dict(row) for row in cursor.fetchall()]
        else:
            return []


def execute_insert(sql: str, params: tuple | dict = ()) -> int:
    """
    执行插入并返回 lastrowid
    
    Args:
        sql: SQL 语句
        params: 参数元组
    
    Returns:
        int: 最后插入的 rowid
    """
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        return cursor.lastrowid


def execute_update(sql: str, params: tuple | dict = ()) -> int:
    """
    执行更新并返回影响行数

    Args:
        sql: SQL 语句
        params: 参数元组

    Returns:
        int: 影响的行数
    """
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        rowcount = cursor.rowcount

        # memory 表行不存在时自动补行后重试 UPDATE
        # 原因：memory 行本应随 agent 创建，但历史版本无任何 INSERT 路径，
        # 直接 UPDATE 会静默 0 行导致 learnings/preferences/optimization_history 丢写。
        # 仅对 memory 表生效，避免影响 agents/tasks 等其他表的 UPDATE 语义。
        if rowcount == 0 and sql.strip().upper().startswith("UPDATE MEMORY"):
            agent_id = params["agent_id"] if isinstance(params, dict) else (params[-1] if params else None)
            if agent_id is not None:
                cursor.execute(
                    "INSERT INTO memory (agent_id) VALUES (?) ON CONFLICT(agent_id) DO NOTHING",
                    (agent_id,),
                )
                cursor.execute(sql, params)
                rowcount = cursor.rowcount

        return rowcount


def execute_batch(sql: str, params_list: list) -> int:
    """
    批量执行
    
    Args:
        sql: SQL 语句
        params_list: 参数列表
    
    Returns:
        int: 影响的总行数
    """
    with db_transaction() as conn:
        cursor = conn.cursor()
        total = 0
        for params in params_list:
            cursor.execute(sql, params)
            total += cursor.rowcount
        return total


def ensure_memory_columns(conn) -> None:
    """补齐 memory 表列式结构所需的列，并把旧 key-value 行迁移到新列

    旧式 memory 表结构为 (agent_id, key, value, created_at)，复合主键
    PRIMARY KEY (agent_id, key)。仅 ALTER ADD COLUMN 无法消除复合主键，
    execute_update 兜底 INSERT ... ON CONFLICT(agent_id) 会因 agent_id 非唯一
    键而失效，导致 memory 写入永远失败。因此检测到 'key' 列时重建表迁移：
    把 learnings/preferences/optimization_history 三条 key 行写入对应新列。
    列式（无 key 列）的库只需按缺列补 ALTER。
    """
    rows = conn.execute("PRAGMA table_info(memory)").fetchall()
    cols = [r[1] for r in rows]
    if "key" in cols:
        old = conn.execute(
            "SELECT agent_id, key, value FROM memory WHERE key IN "
            "('learnings','preferences','optimization_history')"
        ).fetchall()
        conn.execute("DROP TABLE memory")
        conn.execute("""
            CREATE TABLE memory (
                agent_id TEXT PRIMARY KEY,
                version TEXT DEFAULT '1',
                learnings TEXT DEFAULT '[]',
                preferences TEXT DEFAULT '{}',
                optimization_history TEXT DEFAULT '[]',
                created_at TEXT,
                updated_at TEXT
            )
        """)
        for agent_id, key, value in old:
            conn.execute(
                "INSERT OR IGNORE INTO memory (agent_id) VALUES (?)", (agent_id,))
            conn.execute(
                f"UPDATE memory SET {key} = ? WHERE agent_id = ?", (value, agent_id))
    else:
        for name, default in (("learnings", "'[]'"), ("preferences", "'{}'"),
                              ("optimization_history", "'[]'"), ("updated_at", "''")):
            all_cols = [r[1] for r in conn.execute("PRAGMA table_info(memory)").fetchall()]
            if name not in all_cols:
                conn.execute(f"ALTER TABLE memory ADD COLUMN {name} TEXT DEFAULT {default}")
    conn.commit()


def ensure_lineage_columns(conn) -> None:
    """补齐 optimization_lineage 表用于真回滚与 before_score 验证的列"""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(optimization_lineage)").fetchall()]
    for name, default in (("before_changes", "'{}'"), ("before_score", "0.0")):
        if name not in cols:
            conn.execute(f"ALTER TABLE optimization_lineage ADD COLUMN {name} TEXT DEFAULT {default}")
    conn.commit()


def ensure_tasks_columns(conn) -> None:
    """tasks 表补 ledger 列（task_description/error_category/candidates），幂等。"""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()]
    for name, default in (("task_description", "''"), ("error_category", "''"),
                          ("candidates", "'[]'")):
        if name not in cols:
            conn.execute(f"ALTER TABLE tasks ADD COLUMN {name} TEXT DEFAULT {default}")
    conn.commit()


if __name__ == "__main__":
    # 测试连接
    print("[*] 测试数据库连接...")
    
    with db_cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        print(f"  表列表: {tables}")
    
    print("[✓] 数据库连接正常")
