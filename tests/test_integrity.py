#!/usr/bin/env python3
"""
Agent Pool Python - 完整性测试

测试维度：
1. 完整性：模块、依赖、配置
2. 可用性：导入、连接、执行
3. 一致性：接口、数据结构
"""

import sys
import os
from pathlib import Path

# 添加 src 到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

print("=" * 70)
print("Agent Pool Python - 完整性测试")
print("=" * 70)

test_results = {
    "完整性": {"passed": 0, "failed": 0, "tests": []},
    "可用性": {"passed": 0, "failed": 0, "tests": []},
    "一致性": {"passed": 0, "failed": 0, "tests": []}
}

def record_result(category, name, passed, detail=""):
    """记录测试结果"""
    if passed:
        test_results[category]["passed"] += 1
        status = "✓"
    else:
        test_results[category]["failed"] += 1
        status = "✗"
    
    test_results[category]["tests"].append({
        "name": name,
        "passed": passed,
        "detail": detail
    })
    print(f"  {status} {name}: {detail}" if detail else f"  {status} {name}")

# ============================================================
# 1. 完整性测试
# ============================================================
print("\n[1] 完整性测试")
print("-" * 70)

# 1.1 文件完整性
print("\n[1.1] 文件完整性")
required_files = [
    "src/__init__.py",
    "src/config.py",
    "src/database.py",
    "src/registry.py",
    "src/vector_store.py",
    "src/matcher.py",
    "src/generator.py",
    "src/orchestrator.py",
    "src/evolver.py",
    "src/hermes_client.py",
    "src/handoff.py",
    "src/embedding.py",
    "scripts/init_db.py",
    "SKILL.md"
]

base_path = Path(__file__).parent.parent
for f in required_files:
    file_path = base_path / f
    exists = file_path.exists()
    record_result("完整性", f"文件 {f}", exists, "存在" if exists else "缺失")

# 1.2 依赖完整性
print("\n[1.2] 依赖完整性")
required_modules = [
    ("sqlite3", "SQLite3"),
    ("json", "JSON"),
    ("datetime", "Datetime"),
    ("typing", "Typing"),
    ("dataclasses", "Dataclasses"),
    ("hashlib", "Hashlib"),
    ("numpy", "NumPy"),
    ("ollama", "Ollama")
]

for module_name, display_name in required_modules:
    try:
        __import__(module_name)
        record_result("完整性", f"依赖 {display_name}", True, "已安装")
    except ImportError:
        record_result("完整性", f"依赖 {display_name}", False, "未安装")

# 1.3 配置完整性
print("\n[1.3] 配置完整性")
try:
    from config import (
        DB_PATH, POOL_DIR, AGENTS_DIR, LOGS_DIR,
        EMBEDDING_MODEL, EMBEDDING_DIM,
        REUSE_THRESHOLD, BORROW_THRESHOLD,
        DEFAULT_MODEL, DEFAULT_PROVIDER,
        MAX_CONCURRENT_AGENTS, DEFAULT_TIMEOUT,
        CAPABILITY_TO_TOOLSETS
    )
    record_result("完整性", "核心配置", True, "所有配置项存在")
except ImportError as e:
    record_result("完整性", "核心配置", False, str(e))

# ============================================================
# 2. 可用性测试
# ============================================================
print("\n[2] 可用性测试")
print("-" * 70)

# 2.1 模块导入
print("\n[2.1] 模块导入测试")
modules_to_test = [
    ("config", "配置模块"),
    ("database", "数据库模块"),
    ("registry", "注册表模块"),
    ("vector_store", "向量存储模块"),
    ("matcher", "匹配器模块"),
    ("generator", "生成器模块"),
    ("orchestrator", "编排器模块"),
    ("evolver", "Evolver模块"),
    ("hermes_client", "Hermes客户端"),
    ("handoff", "Handoff模块"),
    ("embedding", "Embedding模块")
]

for module_name, display_name in modules_to_test:
    try:
        __import__(module_name)
        record_result("可用性", f"导入 {display_name}", True)
    except Exception as e:
        record_result("可用性", f"导入 {display_name}", False, str(e)[:50])

# 2.2 数据库连接
print("\n[2.2] 数据库连接测试")
try:
    from database import execute_query, get_db_connection
    
    # 测试连接
    conn = get_db_connection()
    if conn:
        record_result("可用性", "数据库连接", True)
        
        # 测试表结构
        tables = ["agents", "vectors", "memory", "stats", "tasks", "embedding_cache"]
        for table in tables:
            try:
                result = execute_query(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table}'")
                if result:
                    record_result("可用性", f"表 {table}", True, "存在")
                else:
                    record_result("可用性", f"表 {table}", False, "不存在")
            except Exception as e:
                record_result("可用性", f"表 {table}", False, str(e)[:30])
        
        conn.close()
    else:
        record_result("可用性", "数据库连接", False, "无法连接")
except Exception as e:
    record_result("可用性", "数据库连接", False, str(e)[:50])

# 2.3 核心功能
print("\n[2.3] 核心功能测试")

# Registry
try:
    from registry import registry
    agents = registry.list_agents()
    record_result("可用性", "Registry.list_agents()", True, f"返回 {len(agents)} 个 Agent")
except Exception as e:
    record_result("可用性", "Registry.list_agents()", False, str(e)[:50])

# Matcher
try:
    from matcher import matcher
    result = matcher.match("测试任务", ["cli_execution"])
    record_result("可用性", "Matcher.match()", True, f"策略: {result.strategy}")
except Exception as e:
    record_result("可用性", "Matcher.match()", False, str(e)[:50])

# Generator
try:
    from generator import generator
    record_result("可用性", "Generator 实例化", True)
except Exception as e:
    record_result("可用性", "Generator 实例化", False, str(e)[:50])

# Orchestrator
try:
    from orchestrator import orchestrator
    status = orchestrator.get_status()
    record_result("可用性", "Orchestrator.get_status()", True)
except Exception as e:
    record_result("可用性", "Orchestrator.get_status()", False, str(e)[:50])

# Evolver
try:
    from evolver import evolver
    record_result("可用性", "Evolver 实例化", True)
except Exception as e:
    record_result("可用性", "Evolver 实例化", False, str(e)[:50])

# Handoff
try:
    from handoff import HandoffDetector, create_handoff_response
    detector = HandoffDetector()
    record_result("可用性", "HandoffDetector 实例化", True)
except Exception as e:
    record_result("可用性", "HandoffDetector 实例化", False, str(e)[:50])

# HermesClient
try:
    from hermes_client import HermesClient
    client = HermesClient(mode="plan")
    record_result("可用性", "HermesClient 实例化", True)
except Exception as e:
    record_result("可用性", "HermesClient 实例化", False, str(e)[:50])

# 2.4 Embedding 测试
print("\n[2.4] Embedding 测试")
try:
    from embedding import get_embedding
    
    # 测试缓存版本（更快）
    embedding = get_embedding("测试文本", use_cache=True)
    if embedding is not None and len(embedding) > 0:
        record_result("可用性", "Embedding 生成", True, f"维度: {len(embedding)}")
    else:
        record_result("可用性", "Embedding 生成", False, "返回空")
except Exception as e:
    record_result("可用性", "Embedding 生成", False, str(e)[:50])

# ============================================================
# 3. 一致性测试
# ============================================================
print("\n[3] 一致性测试")
print("-" * 70)

# 3.1 数据结构一致性
print("\n[3.1] 数据结构一致性")

# Agent 配置字段
try:
    from registry import registry
    agents = registry.list_agents()
    if agents:
        required_fields = ["id", "name", "role", "description", "model", "capabilities", "skills"]
        agent = agents[0]
        missing = [f for f in required_fields if f not in agent]
        if missing:
            record_result("一致性", "Agent 字段一致性", False, f"缺失: {missing}")
        else:
            record_result("一致性", "Agent 字段一致性", True, "所有字段存在")
    else:
        record_result("一致性", "Agent 字段一致性", True, "无 Agent 数据")
except Exception as e:
    record_result("一致性", "Agent 字段一致性", False, str(e)[:50])

# 3.2 接口一致性
print("\n[3.2] 接口一致性")

# Matcher 返回结构
try:
    from matcher import matcher
    result = matcher.match("测试", None)
    required_attrs = ["strategy", "agent_id", "similarity", "message"]
    missing = [a for a in required_attrs if not hasattr(result, a)]
    if missing:
        record_result("一致性", "Matcher 结果结构", False, f"缺失属性: {missing}")
    else:
        record_result("一致性", "Matcher 结果结构", True)
except Exception as e:
    record_result("一致性", "Matcher 结果结构", False, str(e)[:50])

# Handoff 结构
try:
    from handoff import create_handoff_response
    handoff = create_handoff_response(
        summary="测试",
        pending_tasks=[{"description": "test"}],
        final_goal="完成"
    )
    required_keys = ["status", "summary", "pending_tasks", "final_goal"]
    missing = [k for k in required_keys if k not in handoff]
    if missing:
        record_result("一致性", "Handoff 结构", False, f"缺失键: {missing}")
    else:
        record_result("一致性", "Handoff 结构", True)
except Exception as e:
    record_result("一致性", "Handoff 结构", False, str(e)[:50])

# 3.3 配置一致性
print("\n[3.3] 配置一致性")
try:
    from config import CAPABILITY_TO_TOOLSETS
    
    # 检查能力映射完整性
    expected_caps = [
        "web_research", "data_analysis", "code_generation",
        "cli_execution", "security", "automation"
    ]
    
    missing_caps = [c for c in expected_caps if c not in CAPABILITY_TO_TOOLSETS]
    if missing_caps:
        record_result("一致性", "能力映射完整性", False, f"缺失: {missing_caps}")
    else:
        record_result("一致性", "能力映射完整性", True, "所有能力已映射")
except Exception as e:
    record_result("一致性", "能力映射完整性", False, str(e)[:50])

# ============================================================
# 测试总结
# ============================================================
print("\n" + "=" * 70)
print("测试总结")
print("=" * 70)

total_passed = 0
total_failed = 0

for category, results in test_results.items():
    passed = results["passed"]
    failed = results["failed"]
    total_passed += passed
    total_failed += failed
    
    print(f"\n{category}:")
    print(f"  通过: {passed}")
    print(f"  失败: {failed}")
    print(f"  通过率: {passed / (passed + failed) * 100:.1f}%" if (passed + failed) > 0 else "  N/A")

print(f"\n总计:")
print(f"  通过: {total_passed}")
print(f"  失败: {total_failed}")
print(f"  通过率: {total_passed / (total_passed + total_failed) * 100:.1f}%" if (total_passed + total_failed) > 0 else "  N/A")

# 失败项汇总
if total_failed > 0:
    print("\n失败项汇总:")
    for category, results in test_results.items():
        failed_tests = [t for t in results["tests"] if not t["passed"]]
        if failed_tests:
            print(f"\n  [{category}]")
            for t in failed_tests:
                print(f"    - {t['name']}: {t['detail']}")

print("\n" + "=" * 70)
print(f"[{'✓ 通过' if total_failed == 0 else '✗ 有失败'}] 测试完成")
print("=" * 70)