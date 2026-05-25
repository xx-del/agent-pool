#!/usr/bin/env python3
"""
Agent Pool - Logger 模块

统一日志管理，替代 print() 调用。
"""

import logging
import sys

# 创建 logger
logger = logging.getLogger("agent_pool")

# 配置 handler
def setup_logging(level: int = logging.INFO, log_file: str | None = None):
    """
    配置日志

    Args:
        level: 日志级别
        log_file: 日志文件路径（可选）
    """
    logger.setLevel(level)
    logger.propagate = False  # Prevent propagation to root logger

    # Clear existing handlers to prevent duplicates
    logger.handlers.clear()

    # 控制台 handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_format = logging.Formatter(
        '[%(name)s] %(levelname)s: %(message)s'
    )
    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # 文件 handler（可选）
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(level)
        file_format = logging.Formatter(
            '%(asctime)s [%(name)s] %(levelname)s: %(message)s'
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)

    return logger

# 默认配置
setup_logging()
