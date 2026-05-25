# Agent-Pool Codebase Cleanup Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 清理 agent-pool 代码库，删除备份文件，添加 .gitignore，修复 Python 3.14 兼容性警告，提升代码质量。

**Architecture:** 分三个阶段执行：(1) 文件清理 - 删除备份和缓存文件；(2) 配置完善 - 添加 .gitignore 和修复数据库参数；(3) 代码改进 - 替换 print 为 logging。

**Tech Stack:** Python 3.10+, SQLite, pytest

---

## Phase 1: 文件清理（立即执行）

### Task 1: 创建 .gitignore 文件

**Files:**
- Create: `.gitignore`

**Step 1: 创建 .gitignore 文件**

```gitignore
# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
build/
develop-eggs/
dist/
downloads/
eggs/
.eggs/
lib/
lib64/
parts/
sdist/
var/
wheels/
*.egg-info/
.installed.cfg
*.egg

# Testing
.pytest_cache/
.coverage
htmlcov/
.tox/
.nox/

# 备份文件
*.bak
*.bak_*
*.backup*
*.backup-*

# 数据库
*.db
*.sqlite
*.sqlite3

# IDE
.vscode/
.idea/
*.swp
*.swo
*~

# 日志
*.log
logs/

# 环境变量
.env
.env.local

# 临时文件
*.tmp
*.temp
.DS_Store
Thumbs.db
```

**Step 2: 验证文件创建**

Run: `cat .gitignore | head -20`
Expected: 显示 gitignore 内容

**Step 3: 提交**

```bash
git add .gitignore
git commit -m "chore: add .gitignore to exclude backups and cache files"
```

---

### Task 2: 删除根目录备份文件

**Files:**
- Delete: `SKILL.md.bak_20260419`
- Delete: `SKILL.md.bak_20260514`
- Delete: `SKILL.md.bak_20260519`

**Step 1: 列出待删除文件**

Run: `ls -la SKILL.md.bak_*`
Expected: 显示 3 个备份文件

**Step 2: 删除备份文件**

```bash
rm -f SKILL.md.bak_20260419
rm -f SKILL.md.bak_20260514
rm -f SKILL.md.bak_20260519
```

**Step 3: 验证删除**

Run: `ls SKILL.md.bak_* 2>/dev/null || echo "已清理"`
Expected: "已清理"

**Step 4: 提交**

```bash
git add -A
git commit -m "chore: remove SKILL.md backup files"
```

---

### Task 3: 删除 src 目录备份文件

**Files:**
- Delete: `src/hermes_client.py.bak`
- Delete: `src/orchestrator.py.bak`
- Delete: `src/orchestrator.py.bak_20260418`
- Delete: `src/orchestrator.py.bak_field_completion_20260419`
- Delete: `src/orchestrator.py.bak_workflow_fix`
- Delete: `src/generator.py.bak_20260419_150252`
- Delete: `src/generator.py.bak_workflow_fix`
- Delete: `src/matcher.py.bak_workflow_fix`
- Delete: `src/registry.py.bak_field_completion_20260419`
- Delete: `src/vector_store.py.bak_20260507`
- Delete: `src/vector_store.py.bak_bonus`
- Delete: `src/vector_store.py.bak_capability_filter`

**Step 1: 列出所有备份文件**

Run: `find src -name "*.bak*" -type f`
Expected: 显示 12 个备份文件

**Step 2: 批量删除备份文件**

```bash
find src -name "*.bak*" -type f -delete
```

**Step 3: 验证删除**

Run: `find src -name "*.bak*" -type f | wc -l`
Expected: 0

**Step 4: 提交**

```bash
git add -A
git commit -m "chore: remove src backup files"
```

---

### Task 4: 删除备份目录

**Files:**
- Delete: `src/.backup/`
- Delete: `src/.backup_enhanced/`

**Step 1: 列出备份目录内容**

Run: `ls -la src/.backup src/.backup_enhanced 2>/dev/null || echo "目录存在"`
Expected: 显示目录内容

**Step 2: 删除备份目录**

```bash
rm -rf src/.backup
rm -rf src/.backup_enhanced
```

**Step 3: 验证删除**

Run: `ls -d src/.backup* 2>/dev/null || echo "已清理"`
Expected: "已清理"

**Step 4: 提交**

```bash
git add -A
git commit -m "chore: remove backup directories"
```

---

### Task 5: 清理 Python 缓存文件

**Files:**
- Delete: 所有 `__pycache__/` 目录
- Delete: `.pytest_cache/` 目录

**Step 1: 列出缓存目录**

Run: `find . -type d -name "__pycache__" -o -name ".pytest_cache"`
Expected: 显示 6 个缓存目录

**Step 2: 删除缓存目录**

```bash
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
```

**Step 3: 验证删除**

Run: `find . -type d -name "__pycache__" -o -name ".pytest_cache" | wc -l`
Expected: 0

**Step 4: 提交**

```bash
git add -A
git commit -m "chore: remove Python cache files"
```

---

### Task 6: 清理 references 目录备份

**Files:**
- Delete: `references/SKILL.md.backup-20260521`

**Step 1: 检查文件是否存在**

Run: `ls -la references/SKILL.md.backup-20260521 2>/dev/null || echo "不存在"`
Expected: 显示文件信息或"不存在"

**Step 2: 删除备份文件（如果存在）**

```bash
rm -f references/SKILL.md.backup-20260521
```

**Step 3: 提交**

```bash
git add -A
git commit -m "chore: remove references backup file"
```

---

## Phase 2: 配置完善

### Task 7: 修复 SQLite 参数绑定警告

**Files:**
- Modify: `src/database.py:100-115`

**Step 1: 定位问题代码**

Run: `grep -n "cursor.execute(sql, params)" src/database.py`
Expected: 显示行号 108

**Step 2: 阅读相关代码**

Run: `sed -n '95,120p' src/database.py`
Expected: 显示 add_agent 函数

**Step 3: 修复参数绑定**

将 `src/database.py` 中的参数绑定方式从命名参数改为字典参数：

```python
# 找到 add_agent 函数中的 execute 调用
# 将 params = [...] 改为 params = {...}
# 将 cursor.execute(sql, params) 保持不变（字典参数是正确的）

# 需要修改的具体位置：
# 行 108 附近，确保 params 是 dict 而非 list
```

**Step 4: 运行测试验证**

Run: `python -c "import sys; sys.path.insert(0, 'src'); from database import init_database; init_database(); print('OK')"`
Expected: OK（无警告）

**Step 5: 提交**

```bash
git add src/database.py
git commit -m "fix: resolve SQLite parameter binding deprecation warning"
```

---

### Task 8: 移动数据库文件到数据目录

**Files:**
- Move: `agent_pool.db` -> `~/.local/share/agent-pool/agent_pool.db`
- Modify: `src/config.py` (更新数据库路径)

**Step 1: 创建数据目录**

```bash
mkdir -p ~/.local/share/agent-pool
```

**Step 2: 检查当前数据库配置**

Run: `grep -n "agent_pool.db" src/config.py src/database.py`
Expected: 显示数据库路径配置

**Step 3: 更新配置文件**

在 `src/config.py` 中更新数据库路径：

```python
# 找到 DB_PATH 定义，修改为：
from pathlib import Path
DATA_DIR = Path.home() / ".local" / "share" / "agent-pool"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "agent_pool.db"
```

**Step 4: 移动现有数据库**

```bash
mv agent_pool.db ~/.local/share/agent-pool/ 2>/dev/null || echo "数据库不存在或已移动"
```

**Step 5: 验证配置**

Run: `python -c "import sys; sys.path.insert(0, 'src'); from config import DB_PATH; print(DB_PATH)"`
Expected: 显示新路径 /home/kali/.local/share/agent-pool/agent_pool.db

**Step 6: 提交**

```bash
git add src/config.py
git commit -m "refactor: move database to user data directory"
```

---

## Phase 3: 代码改进

### Task 9: 添加 logging 配置

**Files:**
- Create: `src/logger.py`
- Modify: `src/__init__.py`

**Step 1: 创建 logger 模块**

```python
#!/usr/bin/env python3
"""
Agent Pool - Logger 模块

统一日志管理，替代 print() 调用。
"""

import logging
import sys
from pathlib import Path

# 创建 logger
logger = logging.getLogger("agent_pool")

# 配置 handler
def setup_logging(level: int = logging.INFO, log_file: str = None):
    """
    配置日志
    
    Args:
        level: 日志级别
        log_file: 日志文件路径（可选）
    """
    logger.setLevel(level)
    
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
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(level)
        file_format = logging.Formatter(
            '%(asctime)s [%(name)s] %(levelname)s: %(message)s'
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)
    
    return logger

# 默认配置
setup_logging()
```

**Step 2: 更新 __init__.py**

```python
"""
Agent Pool - 智能 Agent 池管理
"""

from .logger import logger, setup_logging

__all__ = ["logger", "setup_logging"]
```

**Step 3: 验证导入**

Run: `python -c "import sys; sys.path.insert(0, 'src'); from logger import logger; logger.info('测试'); print('OK')"`
Expected: 显示日志消息和 OK

**Step 4: 提交**

```bash
git add src/logger.py src/__init__.py
git commit -m "feat: add logging module to replace print statements"
```

---

### Task 10: 示例 - 替换 matcher.py 中的 print

**Files:**
- Modify: `src/matcher.py`

**Step 1: 统计 print 调用数量**

Run: `grep -c "print(" src/matcher.py`
Expected: 显示数量（约 20-30）

**Step 2: 添加 logger 导入**

在 `src/matcher.py` 开头添加：

```python
from logger import logger
```

**Step 3: 批量替换 print 语句**

```bash
# 使用 sed 批量替换（需要人工审核）
# print("[Matcher]...") -> logger.info("[Matcher]...")
# print("[Matcher] 错误:...") -> logger.error("[Matcher] 错误:...")
```

**Step 4: 验证替换**

Run: `python -c "import sys; sys.path.insert(0, 'src'); from matcher import matcher; print('OK')"`
Expected: OK

**Step 5: 提交**

```bash
git add src/matcher.py
git commit -m "refactor: replace print with logger in matcher.py"
```

---

### Task 11: 运行完整测试套件

**Files:**
- Test: `tests/`

**Step 1: 运行所有测试**

Run: `python -m pytest tests/ -v --tb=short`
Expected: 大部分测试通过，记录失败项

**Step 2: 分析失败测试**

Run: `python -m pytest tests/test_execution_plan.py -v`
Expected: 显示具体失败原因

**Step 3: 修复测试（如果需要）**

根据失败原因修复测试或代码。

**Step 4: 提交修复**

```bash
git add tests/
git commit -m "fix: resolve test failures after cleanup"
```

---

### Task 12: 最终验证和文档更新

**Files:**
- Modify: `SKILL.md`

**Step 1: 验证清理结果**

Run: `find . -name "*.bak*" -o -name "__pycache__" | wc -l`
Expected: 0

**Step 2: 验证测试通过**

Run: `python -m pytest tests/ -q`
Expected: 显示测试摘要

**Step 3: 更新 SKILL.md**

在 SKILL.md 末尾添加清理记录：

```markdown
---

## 维护记录

### 2026-05-25 代码库清理

- ✅ 添加 .gitignore 文件
- ✅ 删除 19 个备份文件
- ✅ 清理 __pycache__ 和 .pytest_cache
- ✅ 修复 SQLite 参数绑定警告
- ✅ 添加 logging 模块
- ✅ 数据库路径迁移到 ~/.local/share/agent-pool/
```

**Step 4: 最终提交**

```bash
git add SKILL.md
git commit -m "docs: update maintenance log"

git log --oneline -10
```

---

## 执行摘要

| Phase | Tasks | 预计时间 |
|-------|-------|----------|
| Phase 1: 文件清理 | Task 1-6 | 15 分钟 |
| Phase 2: 配置完善 | Task 7-8 | 20 分钟 |
| Phase 3: 代码改进 | Task 9-12 | 30 分钟 |

**总计**: 约 65 分钟

---

## 风险评估

| 风险 | 影响 | 缓解措施 |
|------|------|----------|
| 删除有用备份 | 中 | Git 历史可恢复 |
| 数据库路径变更 | 低 | 自动迁移数据 |
| 测试失败 | 中 | 逐个修复 |
| logging 替换不完整 | 低 | 渐进式替换 |

---

## 回滚方案

如果出现问题，可通过 Git 回滚：

```bash
# 查看清理前的提交
git log --oneline | grep "before cleanup"

# 回滚到指定提交
git reset --hard <commit-hash>
```
