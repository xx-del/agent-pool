#!/usr/bin/env python3
"""
Agent Pool - 测试配置

提供测试数据库初始化和清理。
"""

import sys
import tempfile
import os
from pathlib import Path

# 添加 src 到路径
src_path = str(Path(__file__).parent.parent / "src")
sys.path.insert(0, src_path)


def pytest_configure(config):
    """pytest 配置钩子 - 在测试收集前运行"""
    import database

    # 初始化数据库表
    database.init_db()


# 不使用 fixture 来避免干扰 module-level 代码
# tests/ 中的测试是脚本式测试，在 import 时就会执行数据库操作
