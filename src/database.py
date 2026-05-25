#!/usr/bin/env python3
"""
Agent Pool - 数据库连接模块

提供统一的数据库连接管理。
"""

import sqlite3
from pathlib import Path
from typing import Optional
from contextlib import contextmanager


# 数据库路径：XDG-compliant user data directory
DATA_DIR = Path.home() / ".local" / "share" / "agent-pool"
DATA_DIR.mkdir(parents=True, exist_ok=True)

POOL_DIR = DATA_DIR  # Keep for backward compatibility
DB_PATH = DATA_DIR / "agent_pool.db"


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
        return cursor.rowcount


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


if __name__ == "__main__":
    # 测试连接
    print("[*] 测试数据库连接...")
    
    with db_cursor() as cursor:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        print(f"  表列表: {tables}")
    
    print("[✓] 数据库连接正常")
