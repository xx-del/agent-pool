import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import config
import database


@pytest.fixture(autouse=True)
def _reset_db_cache():
    """每个测试前清除线程本地连接缓存，确保 monkeypatch 的 DB_PATH 生效"""
    database.reset_db_connection()
    yield
    database.reset_db_connection()


def pytest_configure(config):
    # 会话级初始化：收集期即建库（旧 conftest 行为），保证脚本式测试有库可写。
    # init_db 幂等，且 ensure_memory_columns/ensure_lineage_columns 对列式 live 库只补缺列。
    database._thread_local.conn = None
    database.init_db()


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(config, "DB_PATH", db_path)
    monkeypatch.setattr(database, "DB_PATH", db_path)
    monkeypatch.setattr(config, "POOL_DIR", tmp_path)
    monkeypatch.setattr(database, "POOL_DIR", tmp_path)
    database.reset_db_connection()  # 清除线程本地缓存，确保使用新路径
    database._thread_local.conn = None
    database.init_db()
    return db_path