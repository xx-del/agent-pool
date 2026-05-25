#!/usr/bin/env python3
"""
初始化测试 Agent - 创建常用的 Agent 配置
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from registry import registry
from vector_store import vector_store

print("=" * 60)
print("初始化测试 Agent")
print("=" * 60)

# 定义常用 Agent
test_agents = [
    {
        "id": "cli-executor",
        "name": "CLI 执行器",
        "role": "executor",
        "description": "执行终端命令、shell脚本、系统操作。支持Linux命令、脚本执行、进程管理。",
        "model": "glm-5",
        "capabilities": ["cli_execution", "file_operations", "automation"],
        "skills": ["terminal", "shell-script", "filesystem"],
        "keywords": ["cli", "terminal", "execute", "run", "command", "shell", "script"],
        "evolvable": True
    },
    {
        "id": "web-researcher",
        "name": "网络研究员",
        "role": "researcher",
        "description": "网络搜索、网页内容分析、信息提取。支持搜索引擎、网页抓取、内容解析。",
        "model": "glm-5",
        "capabilities": ["web_research", "api_integration", "document_processing"],
        "skills": ["web-search", "brave-search", "http-client"],
        "keywords": ["web", "search", "browse", "find", "research", "internet", "fetch"],
        "evolvable": True
    },
    {
        "id": "security-scanner",
        "name": "安全扫描器",
        "role": "scanner",
        "description": "安全检测、漏洞扫描、凭证泄露检测。支持代码审计、敏感信息检测、安全报告。",
        "model": "glm-5",
        "capabilities": ["security", "cli_execution", "code_generation"],
        "skills": ["security", "credential-detection-manual", "code-generation"],
        "keywords": ["security", "scan", "detect", "vulnerability", "credential", "secret", "leak"],
        "evolvable": True
    },
    {
        "id": "data-analyst",
        "name": "数据分析师",
        "role": "analyst",
        "description": "数据分析、处理、可视化。支持数据清洗、统计分析、图表生成。",
        "model": "glm-5",
        "capabilities": ["data_analysis", "file_operations", "document_processing"],
        "skills": ["data-science", "jupyter-live-kernel"],
        "keywords": ["analyze", "data", "statistics", "process", "transform", "chart"],
        "evolvable": True
    },
    {
        "id": "code-developer",
        "name": "代码开发者",
        "role": "developer",
        "description": "代码编写、重构、调试。支持多种编程语言、代码审查、单元测试。",
        "model": "glm-5",
        "capabilities": ["code_generation", "testing", "file_operations"],
        "skills": ["code-generation", "test-driven-development"],
        "keywords": ["code", "write", "implement", "develop", "program", "script"],
        "evolvable": True
    }
]

print("\n创建 Agent...")
created = 0
for agent in test_agents:
    try:
        agent_id = registry.add_agent(agent)
        print(f"  [✓] {agent_id} - {agent['name']}")
        created += 1
    except Exception as e:
        if "UNIQUE constraint" in str(e):
            print(f"  [跳过] {agent['id']} - 已存在")
        else:
            print(f"  [!] {agent['id']} - {e}")

print(f"\n添加向量...")
for agent in test_agents:
    try:
        vector_store.add_vector(
            agent_id=agent["id"],
            name=agent["name"],
            description=agent["description"],
            capabilities=agent["capabilities"],
            keywords=agent["keywords"]
        )
        print(f"  [✓] {agent['id']}")
    except Exception as e:
        print(f"  [!] {agent['id']} - {e}")

# 统计
stats = registry.get_stats()
print(f"\n统计:")
print(f"  总 Agent 数: {stats.get('total_agents', 0)}")
print(f"  活跃 Agent 数: {stats.get('active_agents', 0)}")

print("\n" + "=" * 60)
print(f"[✓] 完成，创建 {created} 个 Agent")
print("=" * 60)