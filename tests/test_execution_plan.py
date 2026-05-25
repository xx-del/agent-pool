#!/usr/bin/env python3
"""
集成测试 - 验证 agent-pool-py 执行计划生成

测试目标：
1. 单任务执行计划生成
2. 批量并行执行计划生成
3. delegate_task 参数完整性
"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import orchestrator as orch_mod

print("=" * 70)
print("Agent Pool Python - 执行计划集成测试")
print("=" * 70)

# ============================================================
# 测试 1: 单任务执行计划
# ============================================================
print("\n[测试 1] 单任务执行计划生成")
print("-" * 70)

orch = orch_mod.Orchestrator(mode="plan")

plan = orch.execute(
    task_description="检测代码中的敏感凭证泄露",
    required_capabilities=["security", "cli_execution"],
    timeout=300
)

# 验证结构
assert plan["type"] == "execution_plan", f"类型错误: {plan['type']}"
# reuse 或 reuse_specialist 都表示复用策略
assert plan["strategy"] in ["reuse", "reuse_specialist"], f"策略错误: {plan['strategy']}"
assert "agent_id" in plan, "缺少 agent_id"
assert plan["execution"]["tool"] == "delegate_task", f"工具错误: {plan['execution']['tool']}"

# 验证 delegate_task 参数
params = plan["execution"]["params"]
assert "goal" in params, "缺少 goal"
assert "context" in params, "缺少 context"
assert "toolsets" in params, "缺少 toolsets"
assert "max_iterations" in params, "缺少 max_iterations"

print(f"✓ 执行计划类型: {plan['type']}")
print(f"✓ Agent ID: {plan['agent_id']}")
print(f"✓ 策略: {plan['strategy']}")
print(f"✓ 工具: {plan['execution']['tool']}")
print(f"✓ Goal 长度: {len(params['goal'])} 字符")
print(f"✓ Toolsets: {params['toolsets']}")

# ============================================================
# 测试 2: 批量并行执行计划
# ============================================================
print("\n[测试 2] 批量并行执行计划生成")
print("-" * 70)

tasks = [
    {"description": "执行终端命令检测敏感凭证", "capabilities": ["cli_execution", "security"]},
    {"description": "分析网页内容并提取关键信息", "capabilities": ["web_research"]},
    {"description": "编写单元测试代码", "capabilities": ["code_generation", "testing"]}
]

plan = orch.batch_execute(tasks, parallel=True)

assert plan["type"] == "tool_call_request", f"类型错误: {plan['type']}"
assert plan["tool"] == "delegate_task", f"工具错误: {plan['tool']}"
assert "tasks" in plan["params"], "缺少 tasks 参数"
assert len(plan["params"]["tasks"]) == 3, f"任务数错误: {len(plan['params']['tasks'])}"
assert plan["parallel"] == True, "parallel 应为 True"

print(f"✓ 执行计划类型: {plan['type']}")
print(f"✓ 工具: {plan['tool']}")
print(f"✓ 并行模式: {plan['parallel']}")
print(f"✓ 任务数量: {plan['agent_count']}")

for i, task_param in enumerate(plan["params"]["tasks"]):
    print(f"\n  任务 {i+1}:")
    print(f"    Goal 前50字符: {task_param['goal'][:50]}...")
    print(f"    Toolsets: {task_param['toolsets']}")

# ============================================================
# 测试 3: 能力到工具集映射
# ============================================================
print("\n[测试 3] 能力到工具集映射")
print("-" * 70)

from config import CAPABILITY_TO_TOOLSETS

expected_mappings = {
    "security": ["terminal", "file"],
    "cli_execution": ["terminal"],
    "web_research": ["web", "browser"]
}

for cap, expected_tools in expected_mappings.items():
    actual_tools = CAPABILITY_TO_TOOLSETS.get(cap, [])
    for tool in expected_tools:
        assert tool in actual_tools, f"{cap} 缺少工具 {tool}"
    print(f"✓ {cap}: {actual_tools}")

# ============================================================
# 测试 4: 串行执行模式
# ============================================================
print("\n[测试 4] 串行执行模式")
print("-" * 70)

plan = orch.batch_execute(tasks[:2], parallel=False)

assert plan["parallel"] == False, "parallel 应为 False"
assert "plans" in plan, "缺少 plans"

print(f"✓ 并行模式: {plan['parallel']}")
print(f"✓ 计划数量: {len(plan['plans'])}")

# ============================================================
# 总结
# ============================================================
print("\n" + "=" * 70)
print("[✓] 所有测试通过")
print("=" * 70)

print("""
测试总结：
✓ 单任务执行计划生成
✓ 批量并行执行计划生成
✓ 能力到工具集映射
✓ 串行执行模式

Agent Pool Python 已支持 delegate_task 执行计划生成！
""")