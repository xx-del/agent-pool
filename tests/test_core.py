#!/usr/bin/env python3
"""
测试脚本 - 测试 Agent Pool 核心模块
"""

import sys
from pathlib import Path

# 添加 src 到路径
src_path = str(Path(__file__).parent.parent / "src")
sys.path.insert(0, src_path)

# 使用包内导入
import database
import config
import registry as registry_mod

print("=" * 60)
print("Agent Pool Python - 核心模块测试")
print("=" * 60)

# 1. 测试数据库
print("\n[1] 测试数据库连接...")
with database.db_cursor() as cursor:
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cursor.fetchall()]
    print(f"    表数量: {len(tables)}")
    print(f"    表列表: {tables}")

# 2. 测试 Registry
print("\n[2] 测试 Registry...")
reg = registry_mod.Registry()
agents = reg.list_agents()
print(f"    Agent 数量: {len(agents)}")

stats = reg.get_stats()
print(f"    统计: {stats}")

# 3. 测试添加 Agent
print("\n[3] 测试添加 Agent...")
test_agent = {
    "id": "test-agent-001",
    "name": "测试Agent",
    "role": "tester",
    "description": "这是一个测试用的 Agent",
    "capabilities": ["testing", "cli_execution"],
    "skills": ["test-driven-development"],
    "keywords": ["test", "verify", "check"]
}

try:
    agent_id = reg.add_agent(test_agent)
    print(f"    添加成功: {agent_id}")
except Exception as e:
    if "UNIQUE constraint" in str(e):
        print(f"    Agent 已存在，跳过")
    else:
        raise

# 4. 测试查询
print("\n[4] 测试查询...")
agent = reg.get_agent("test-agent-001")
if agent:
    print(f"    找到 Agent: {agent['name']}")
    print(f"    能力: {agent.get('capabilities', [])}")
else:
    print(f"    未找到 Agent")

# 5. 测试统计更新
print("\n[5] 测试统计更新...")
reg.update_agent_stats("test-agent-001", success=True, duration=5.5)
agent = reg.get_agent("test-agent-001")
print(f"    任务数: {agent['total_tasks']}")
print(f"    成功率: {agent['success_rate']:.2f}")

print("\n" + "=" * 60)
print("[✓] 核心模块测试完成")
print("=" * 60)
