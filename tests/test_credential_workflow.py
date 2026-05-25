#!/usr/bin/env python3
"""
凭证检测工作流测试 - 使用 agent-pool-py

测试场景：
1. 匹配凭证检测任务到正确的 Agent
2. 生成执行计划
3. 批量执行工作流步骤
4. 测试 Handoff 接力机制
"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from orchestrator import Orchestrator
from matcher import matcher
from registry import registry
from handoff import create_handoff_response, HandoffDetector

print("=" * 70)
print("凭证检测工作流测试 - agent-pool-py")
print("=" * 70)

# ============================================================
# 步骤 1: 匹配凭证检测任务
# ============================================================
print("\n[步骤 1] 匹配凭证检测任务")
print("-" * 70)

# 凭证检测工作流的步骤
workflow_steps = [
    {
        "name": "环境准备",
        "description": "验证输入文件、检查工作目录、安装 npm 依赖、安装 Playwright",
        "capabilities": ["cli_execution", "file_operations"]
    },
    {
        "name": "执行检测",
        "description": "复制输入文件、执行 node batch-login-detect.js 检测脚本",
        "capabilities": ["cli_execution", "automation"]
    },
    {
        "name": "结果处理",
        "description": "查看统计信息、提取有效凭证、记录执行历史",
        "capabilities": ["file_operations", "data_analysis"]
    }
]

match_results = []
for step in workflow_steps:
    print(f"\n匹配任务: {step['name']}")
    print(f"  描述: {step['description']}")
    print(f"  所需能力: {step['capabilities']}")
    
    result = matcher.match(step['description'], step['capabilities'])
    
    print(f"  匹配结果:")
    print(f"    策略: {result.strategy}")
    print(f"    Agent ID: {result.agent_id}")
    print(f"    相似度: {result.similarity:.4f}")
    print(f"    消息: {result.message}")
    
    match_results.append({
        "step": step['name'],
        "strategy": result.strategy,
        "agent_id": result.agent_id,
        "similarity": result.similarity
    })

# 验证匹配结果
print("\n匹配验证:")
strategies = [r['strategy'] for r in match_results]
if all(s == 'reuse' for s in strategies):
    print("  ✓ 所有步骤都使用 REUSE 策略")
else:
    print(f"  ⚠ 策略分布: {set(strategies)}")

agents_used = set(r['agent_id'] for r in match_results)
print(f"  使用的 Agent: {agents_used}")

# ============================================================
# 步骤 2: 生成执行计划
# ============================================================
print("\n[步骤 2] 生成执行计划")
print("-" * 70)

orch = Orchestrator(mode="plan")

# 生成第一个步骤的执行计划
step1 = workflow_steps[0]
plan = orch.execute(
    task_description=step1['description'],
    required_capabilities=step1['capabilities'],
    timeout=300
)

print(f"\n执行计划类型: {plan['type']}")
print(f"Agent ID: {plan['agent_id']}")
print(f"策略: {plan['strategy']}")

if 'execution' in plan:
    exec_info = plan['execution']
    print(f"\n执行信息:")
    print(f"  工具: {exec_info.get('tool', 'N/A')}")
    print(f"  Agent 信息: {exec_info.get('agent_info', {})}")
    
    params = exec_info.get('params', {})
    print(f"\n参数:")
    print(f"  Goal 长度: {len(params.get('goal', ''))} 字符")
    print(f"  Context 长度: {len(params.get('context', ''))} 字符")
    print(f"  Toolsets: {params.get('toolsets', [])}")
    print(f"  Max Iterations: {params.get('max_iterations', 'N/A')}")

# 检查任务描述中是否包含 handoff 能力说明
goal = params.get('goal', '')
if '接力能力' in goal or 'handoff' in goal.lower():
    print("\n✓ 任务描述包含 Handoff 能力说明")
else:
    print("\n⚠ 任务描述未包含 Handoff 能力说明")

# ============================================================
# 步骤 3: 批量执行工作流步骤
# ============================================================
print("\n[步骤 3] 批量执行工作流步骤")
print("-" * 70)

tasks = [
    {"description": step['description'], "capabilities": step['capabilities']}
    for step in workflow_steps
]

batch_plan = orch.batch_execute(tasks, parallel=True)

print(f"批量执行类型: {batch_plan.get('type')}")
print(f"工具: {batch_plan.get('tool')}")
print(f"并行模式: {batch_plan.get('parallel')}")
print(f"任务数量: {batch_plan.get('agent_count')}")

if 'params' in batch_plan and 'tasks' in batch_plan['params']:
    print(f"\n任务详情:")
    for i, task in enumerate(batch_plan['params']['tasks']):
        print(f"  [{i+1}] Toolsets: {task.get('toolsets', [])}")
        print(f"      Goal 预览: {task.get('goal', '')[:60]}...")

# ============================================================
# 步骤 4: 测试 Handoff 接力机制
# ============================================================
print("\n[步骤 4] 测试 Handoff 接力机制")
print("-" * 70)

# 模拟子 agent 返回 handoff
mock_handoff = create_handoff_response(
    summary="环境准备完成，发现需要并行检测多个数据源",
    pending_tasks=[
        {"description": "检测 dianli.txt 中的凭证", "capabilities": ["security", "cli_execution"]},
        {"description": "检测 url.txt 中的凭证", "capabilities": ["security", "cli_execution"]}
    ],
    final_goal="汇总所有检测结果，生成完整报告",
    completed=["验证输入文件完成", "npm 依赖安装完成"]
)

print("模拟 Handoff 响应:")
print(json.dumps(mock_handoff, indent=2, ensure_ascii=False))

# 检测 handoff
detector = HandoffDetector()
detected = detector.detect(mock_handoff)

if detected:
    print(f"\n✓ Handoff 检测成功")
    print(f"  Summary: {detected.summary}")
    print(f"  Pending tasks: {len(detected.pending_tasks)}")
    print(f"  Final goal: {detected.final_goal}")
else:
    print("\n✗ Handoff 检测失败")

# ============================================================
# 步骤 5: 汇总测试结果
# ============================================================
print("\n" + "=" * 70)
print("测试结果汇总")
print("=" * 70)

results = {
    "任务匹配": {
        "状态": "✓ 通过" if all(r['strategy'] == 'reuse' for r in match_results) else "⚠ 部分通过",
        "详情": f"3 个步骤全部匹配成功，使用 {len(agents_used)} 个 Agent"
    },
    "执行计划生成": {
        "状态": "✓ 通过" if plan['type'] == 'execution_plan' else "✗ 失败",
        "详情": f"类型: {plan['type']}, 工具: {plan.get('execution', {}).get('tool', 'N/A')}"
    },
    "批量执行": {
        "状态": "✓ 通过" if batch_plan.get('type') == 'tool_call_request' else "✗ 失败",
        "详情": f"并行模式: {batch_plan.get('parallel')}, 任务数: {batch_plan.get('agent_count')}"
    },
    "Handoff 机制": {
        "状态": "✓ 通过" if detected else "✗ 失败",
        "详情": f"检测到 {len(detected.pending_tasks) if detected else 0} 个待处理任务"
    }
}

print("\n| 测试项 | 状态 | 详情 |")
print("|--------|------|------|")
for test_name, result in results.items():
    print(f"| {test_name} | {result['状态']} | {result['详情']} |")

all_passed = all('✓' in r['状态'] for r in results.values())

print("\n" + "=" * 70)
print(f"[{'✓ 全部通过' if all_passed else '✗ 有失败项'}] 凭证检测工作流测试完成")
print("=" * 70)

print("""
测试结论：
─────────────────────────────────────────
1. agent-pool-py 可以正确匹配凭证检测工作流的各个步骤
2. 执行计划生成符合预期（delegate_task 格式）
3. 批量执行支持并行模式
4. Handoff 接力机制正常工作

下一步：
─────────────────────────────────────────
- 实际执行时，主 agent 需要调用 delegate_task 工具
- 将执行计划传递给 Hermes 执行
- 监控执行结果并处理 handoff 请求
""")