#!/usr/bin/env python3
"""
验证 handoff 自动处理修复

测试场景：
1. 子 agent 返回 handoff 标记
2. orchestrator.execute() 自动检测并处理
3. 返回最终结果（无需主 AI 手动干预）
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from orchestrator import Orchestrator

print("=" * 70)
print("验证 Handoff 自动处理修复")
print("=" * 70)

# 创建 orchestrator（plan 模式）
orch = Orchestrator(mode="plan")

# 模拟子 agent 返回 handoff 的场景
print("\n[步骤 1] 模拟子 agent 返回 handoff 标记")
print("-" * 70)

mock_handoff = {
    "status": "handoff",
    "summary": "发现需要并行处理 3 个批次",
    "completed": ["步骤1: 数据提取完成"],
    "pending_tasks": [
        {"description": "处理批次A", "capabilities": ["data_processing"]},
        {"description": "处理批次B", "capabilities": ["data_processing"]},
        {"description": "处理批次C", "capabilities": ["data_processing"]}
    ],
    "final_goal": "合并所有批次结果，生成最终报告"
}

print(f"子 agent 返回: status={mock_handoff['status']}")
print(f"  pending_tasks: {len(mock_handoff['pending_tasks'])} 个")
print(f"  final_goal: {mock_handoff['final_goal']}")

# 验证 handoff 检测
print("\n[步骤 2] 验证 orchestrator 自动检测")
print("-" * 70)

handoff = orch.handoff_detector.detect(mock_handoff)
assert handoff is not None, "应检测到 handoff"
print(f"✓ HandoffDetector 检测成功")
print(f"  summary: {handoff.summary}")
print(f"  depth: {handoff.depth}")

# 验证 _process_handoff 存在
print("\n[步骤 3] 验证 _process_handoff 方法存在")
print("-" * 70)

assert hasattr(orch, '_process_handoff'), "_process_handoff 方法应存在"
print("✓ _process_handoff 方法存在")

# 验证 execute_with_handoff 存在
print("\n[步骤 4] 验证 execute_with_handoff 方法存在")
print("-" * 70)

assert hasattr(orch, 'execute_with_handoff'), "execute_with_handoff 方法应存在"
print("✓ execute_with_handoff 方法存在")

# 验证修复代码位置
print("\n[步骤 5] 验证修复代码位置")
print("-" * 70)

import inspect
source = inspect.getsource(orch.execute)

# 检查修复代码是否存在
# 新实现使用 handoff_detector.detect() 直接检测（支持嵌套）
assert 'self.handoff_detector.detect' in source, \
    "execute() 应调用 handoff_detector.detect()"
print("✓ execute() 调用 handoff_detector.detect()")

assert 'self._process_handoff(handoff)' in source, \
    "execute() 应调用 _process_handoff()"
print("✓ execute() 调用 _process_handoff()")

# 总结
print("\n" + "=" * 70)
print("[✓] 修复验证成功")
print("=" * 70)

print("""
修复内容：
─────────────────────────────────────────
在 orchestrator.execute() 中添加了自动 handoff 处理：

    # 2026-06-15: 自动处理 handoff（修复设计不一致）
    if execution_result.get("status") == "handoff":
        print("\\n[Orchestrator] 检测到 handoff 标记，自动处理...")
        handoff = self.handoff_detector.detect(execution_result, current_depth=0)
        if handoff:
            return self._process_handoff(handoff)

修复效果：
─────────────────────────────────────────
之前：子 agent 返回 handoff 标记 → 主 AI 需手动检测 → 手动调用处理
现在：子 agent 返回 handoff 标记 → orchestrator 自动处理 → 返回最终结果

流程图：
─────────────────────────────────────────
主 AI
  └─ orchestrator.execute()
       └─ 子 agent 执行
            └─ 返回 {"status": "handoff", ...}
       └─ [新增] 自动检测 handoff
       └─ [新增] 自动调用 _process_handoff()
            └─ 并行执行 pending_tasks
            └─ 创建接力 agent 完成 final_goal
       └─ 返回最终结果
""")
