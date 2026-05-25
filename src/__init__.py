"""
Agent Pool - Python 版本

智能 Agent 池管理系统，支持动态编排、持久化记忆、智能匹配。
"""

from .logger import logger, setup_logging
from .config import *
from .database import *
from .embedding import *
from .registry import registry, Registry
from .vector_store import vector_store, VectorStore
from .matcher import matcher, Matcher, MatchResult
from .generator import generator, Generator
from .orchestrator import orchestrator, Orchestrator

__version__ = "1.0.0"
__all__ = [
    # 日志
    "logger",
    "setup_logging",

    # 配置
    "POOL_DIR",
    "DB_PATH",
    "EMBEDDING_MODEL",
    "EMBEDDING_DIM",
    "REUSE_THRESHOLD",
    "BORROW_THRESHOLD",
    "CAPABILITIES",

    # 数据库
    "get_db_connection",
    "db_transaction",
    "db_cursor",

    # Embedding
    "get_embedding",
    "cosine_similarity",

    # 核心组件
    "registry",
    "Registry",
    "vector_store",
    "VectorStore",
    "matcher",
    "Matcher",
    "MatchResult",
    "generator",
    "Generator",
    "orchestrator",
    "Orchestrator",
]

logger.info(f"v{__version__} 已加载")
