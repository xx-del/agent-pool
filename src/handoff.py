#!/usr/bin/env python3
"""
Agent Pool - Handoff 模块

实现接力传递机制：
- 子 agent 发现需要并行任务时返回 handoff 标记
- agent-pool 检测后自动并行执行
- 创建接力子 agent 完成最终目标

流程：
子 agent → handoff → agent-pool 检测 → batch_execute(并行) → execute(接力)
"""

import json
import re
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field


# ============================================================
# Handoff 格式定义
# ============================================================

HANDOFF_STATUS = "handoff"
HANDOFF_MARKER = "HANDOFF:"  # 文本标记，用于子 agent 输出
MAX_HANDOFF_DEPTH = 3        # 最大接力深度，防止无限递归


@dataclass
class HandoffRequest:
    """接力请求"""
    status: str = HANDOFF_STATUS
    summary: str = ""
    completed: List[Any] = field(default_factory=list)
    pending_tasks: List[Dict] = field(default_factory=list)
    final_goal: str = ""
    context: Dict = field(default_factory=dict)
    depth: int = 0  # 当前接力深度
    # 新增：原始调用者信息（用于结果回传）
    caller_agent_id: Optional[str] = None
    caller_task_id: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "status": self.status,
            "summary": self.summary,
            "completed": self.completed,
            "pending_tasks": self.pending_tasks,
            "final_goal": self.final_goal,
            "context": self.context,
            "depth": self.depth,
            "caller_agent_id": self.caller_agent_id,
            "caller_task_id": self.caller_task_id
        }

    @classmethod
    def from_dict(cls, data: Dict) -> 'HandoffRequest':
        return cls(
            status=data.get("status", HANDOFF_STATUS),
            summary=data.get("summary", ""),
            completed=data.get("completed", []),
            pending_tasks=data.get("pending_tasks", []),
            final_goal=data.get("final_goal", ""),
            context=data.get("context", {}),
            depth=data.get("depth", 0),
            caller_agent_id=data.get("caller_agent_id") or data.get("_metadata", {}).get("original_agent_id"),
            caller_task_id=data.get("caller_task_id") or data.get("_metadata", {}).get("original_task_id")
        )


# ============================================================
# Handoff 检测器
# ============================================================

class HandoffDetector:
    """接力请求检测器"""
    
    def __init__(self, max_depth: int = MAX_HANDOFF_DEPTH):
        self.max_depth = max_depth
    
    def detect(self, result: Any, current_depth: int = 0) -> Optional[HandoffRequest]:
        """
        检测结果中是否包含接力请求
        
        Args:
            result: delegate_task 返回的结果
            current_depth: 当前接力深度
        
        Returns:
            HandoffRequest 或 None
        """
        # 检查深度限制
        if current_depth >= self.max_depth:
            return None
        
        # 方式 1: 检测 JSON 格式
        if isinstance(result, dict):
            if result.get("status") == HANDOFF_STATUS:
                handoff = HandoffRequest.from_dict(result)
                handoff.depth = current_depth + 1
                return handoff
            
            # 检测 results 列表中的 handoff
            if "results" in result:
                for r in result["results"]:
                    if isinstance(r, dict) and r.get("status") == HANDOFF_STATUS:
                        handoff = HandoffRequest.from_dict(r)
                        handoff.depth = current_depth + 1
                        return handoff
        
        # 方式 2: 检测文本标记
        text = self._extract_text(result)
        if text and HANDOFF_MARKER in text:
            handoff = self._parse_text_handoff(text)
            if handoff:
                handoff.depth = current_depth + 1
                return handoff
        
        return None
    
    def _extract_text(self, result: Any) -> Optional[str]:
        """从结果中提取文本"""
        if isinstance(result, str):
            return result
        elif isinstance(result, dict):
            # 尝试多个可能的字段
            for field in ["summary", "result", "output", "message"]:
                if field in result:
                    value = result[field]
                    if isinstance(value, str):
                        return value
                    elif isinstance(value, dict):
                        return json.dumps(value, ensure_ascii=False)
        elif isinstance(result, list):
            # 汇总列表中的文本
            texts = []
            for item in result:
                if isinstance(item, dict) and "summary" in item:
                    texts.append(item["summary"])
            return "\n".join(texts)
        
        return None
    
    def _parse_text_handoff(self, text: str) -> Optional[HandoffRequest]:
        """解析文本中的 handoff 标记"""
        # 查找 HANDOFF: 后面的 JSON
        # 使用更智能的方式：找到 HANDOFF: 后，提取到合理的 JSON 结束位置
        marker_pos = text.find(HANDOFF_MARKER)
        if marker_pos == -1:
            return None
        
        # 从标记后开始
        json_start = marker_pos + len(HANDOFF_MARKER)
        json_text = text[json_start:].strip()
        
        # 尝试解析 JSON（找到完整的 JSON 对象）
        brace_count = 0
        json_end = -1
        for i, char in enumerate(json_text):
            if char == '{':
                brace_count += 1
            elif char == '}':
                brace_count -= 1
                if brace_count == 0:
                    json_end = i + 1
                    break
        
        if json_end > 0:
            try:
                json_str = json_text[:json_end]
                data = json.loads(json_str)
                return HandoffRequest.from_dict(data)
            except json.JSONDecodeError:
                pass
        
        # 查找 HANDOFF: 后面的任务描述（简单格式）
        match = re.search(rf'{HANDOFF_MARKER}\s*(.+?)(?:\n|$)', text)
        if match:
            task_description = match.group(1).strip()
            return HandoffRequest(
                summary=f"文本标记接力: {task_description}",
                pending_tasks=[{"description": task_description}],
                final_goal="完成接力任务"
            )
        
        return None


# ============================================================
# Handoff 处理器
# ============================================================

class HandoffHandler:
    """接力请求处理器"""
    
    def __init__(self, orchestrator, detector: HandoffDetector = None):
        """
        Args:
            orchestrator: Orchestrator 实例，用于执行任务
            detector: HandoffDetector 实例
        """
        self.orchestrator = orchestrator
        self.detector = detector or HandoffDetector()
    
    def handle_if_needed(self, result: Any, current_depth: int = 0) -> Any:
        """
        如果检测到 handoff，自动处理
        
        Args:
            result: 子 agent 返回结果
            current_depth: 当前接力深度
        
        Returns:
            处理后的最终结果
        """
        handoff = self.detector.detect(result, current_depth)
        
        if handoff:
            return self._process_handoff(handoff)
        
        return result
    
    def _process_handoff(self, handoff: HandoffRequest) -> Dict:
        """
        处理接力请求

        Args:
            handoff: 接力请求

        Returns:
            最终结果（包含原始调用者信息）
        """
        print(f"\n[Handoff] 检测到接力请求 (depth={handoff.depth})")
        print(f"  Summary: {handoff.summary}")
        print(f"  Pending tasks: {len(handoff.pending_tasks)}")
        print(f"  Final goal: {handoff.final_goal[:50]}...")
        if handoff.caller_agent_id:
            print(f"  Caller Agent: {handoff.caller_agent_id}")

        # 1. 并行执行 pending_tasks
        parallel_results = []
        if handoff.pending_tasks:
            print(f"\n[Handoff] 并行执行 {len(handoff.pending_tasks)} 个任务...")

            # 构建 batch_execute 格式
            tasks = []
            for pt in handoff.pending_tasks:
                tasks.append({
                    "description": pt.get("description", ""),
                    "capabilities": pt.get("capabilities"),
                    "context": pt.get("context")
                })

            parallel_results = self.orchestrator.batch_execute(
                tasks,
                parallel=True
            )

        # 2. 创建接力 agent 完成最终目标
        if handoff.final_goal:
            print(f"\n[Handoff] 创建接力 agent 完成最终目标...")

            # 构建接力上下文
            relay_context = {
                "handoff_summary": handoff.summary,
                "completed_steps": handoff.completed,
                "parallel_results": self._extract_summaries(parallel_results),
                "original_context": handoff.context
            }

            relay_result = self.orchestrator.execute(
                task_description=handoff.final_goal,
                context=relay_context,
                _handoff_depth=handoff.depth  # 传递深度
            )

            # 递归检测接力 agent 是否也需要接力
            final_result = self.handle_if_needed(relay_result, handoff.depth)

            # 构建返回结果（包含原始调用者信息）
            result = {
                "status": "completed",
                "summary": f"接力完成 (depth={handoff.depth})",
                "handoff_summary": handoff.summary,
                "parallel_tasks_count": len(handoff.pending_tasks),
                "final_result": final_result
            }

            # 添加原始调用者信息（用于结果回传）
            if handoff.caller_agent_id:
                result["caller_agent_id"] = handoff.caller_agent_id
            if handoff.caller_task_id:
                result["caller_task_id"] = handoff.caller_task_id

            return result
        else:
            # 没有最终目标，直接汇总结果
            result = {
                "status": "completed",
                "summary": f"并行任务完成 (depth={handoff.depth})",
                "handoff_summary": handoff.summary,
                "completed_steps": handoff.completed,
                "parallel_results": parallel_results
            }

            # 添加原始调用者信息
            if handoff.caller_agent_id:
                result["caller_agent_id"] = handoff.caller_agent_id
            if handoff.caller_task_id:
                result["caller_task_id"] = handoff.caller_task_id

            return result
    
    def _extract_summaries(self, results: Any) -> List[str]:
        """从结果中提取摘要"""
        summaries = []
        
        if isinstance(results, list):
            for r in results:
                if isinstance(r, dict):
                    summaries.append(r.get("summary", str(r)[:100]))
                else:
                    summaries.append(str(r)[:100])
        elif isinstance(results, dict):
            if "results" in results:
                for r in results["results"]:
                    if isinstance(r, dict):
                        summaries.append(r.get("summary", str(r)[:100]))
            else:
                summaries.append(results.get("summary", str(results)[:100]))
        
        return summaries


# ============================================================
# 子 agent 输出辅助
# ============================================================

def create_handoff_response(
    summary: str,
    pending_tasks: List[Dict],
    final_goal: str,
    completed: List[Any] = None,
    context: Dict = None
) -> Dict:
    """
    创建标准的 handoff 响应格式
    
    子 agent 可以使用此函数生成标准格式的接力请求。
    
    Args:
        summary: 接力说明
        pending_tasks: 需要并行执行的任务列表
        final_goal: 接力 agent 需要完成的目标
        completed: 已完成的中间结果
        context: 传递给接力 agent 的上下文
    
    Returns:
        Dict: 标准 handoff 格式
    
    示例:
        return create_handoff_response(
            summary="发现需要并行分析3个数据集",
            pending_tasks=[
                {"description": "分析数据集A", "capabilities": ["data_analysis"]},
                {"description": "分析数据集B", "capabilities": ["data_analysis"]},
                {"description": "分析数据集C", "capabilities": ["data_analysis"]}
            ],
            final_goal="汇总所有分析结果，生成最终报告",
            completed=["步骤1: 已提取数据", "步骤2: 已清洗数据"]
        )
    """
    return {
        "status": HANDOFF_STATUS,
        "summary": summary,
        "completed": completed or [],
        "pending_tasks": pending_tasks,
        "final_goal": final_goal,
        "context": context or {}
    }


def create_handoff_text(
    summary: str,
    pending_tasks: List[str],
    final_goal: str = ""
) -> str:
    """
    创建文本格式的 handoff 标记
    
    适用于子 agent 只能输出文本的场景。
    
    Args:
        summary: 接力说明
        pending_tasks: 需要执行的任务描述列表
        final_goal: 最终目标
    
    Returns:
        str: 包含 HANDOFF: 标记的文本
    
    示例:
        print(create_handoff_text(
            summary="需要并行处理",
            pending_tasks=["分析数据A", "分析数据B"],
            final_goal="汇总结果"
        ))
    """
    handoff_data = {
        "summary": summary,
        "pending_tasks": [{"description": t} for t in pending_tasks],
        "final_goal": final_goal
    }
    
    return f"\n{HANDOFF_MARKER} {json.dumps(handoff_data, ensure_ascii=False)}\n"


# ============================================================
# 测试
# ============================================================

if __name__ == "__main__":
    print("=" * 70)
    print("Handoff 模块测试")
    print("=" * 70)
    
    detector = HandoffDetector()
    
    # 测试 1: JSON 格式检测
    print("\n[测试 1] JSON 格式检测")
    test_json = {
        "status": "handoff",
        "summary": "需要并行处理",
        "pending_tasks": [
            {"description": "任务A"},
            {"description": "任务B"}
        ],
        "final_goal": "汇总结果"
    }
    
    handoff = detector.detect(test_json)
    assert handoff is not None
    assert handoff.summary == "需要并行处理"
    print(f"  ✓ 检测成功: {handoff.summary}")
    
    # 测试 2: 文本标记检测
    print("\n[测试 2] 文本标记检测")
    test_text = """
    我已完成数据分析。
    
    HANDOFF: {"summary": "需要进一步处理", "pending_tasks": [{"description": "详细分析"}], "final_goal": "生成报告"}
    
    请继续。
    """
    
    handoff = detector.detect(test_text)
    assert handoff is not None
    assert handoff.summary == "需要进一步处理"
    print(f"  ✓ 检测成功: {handoff.summary}")
    
    # 测试 3: 辅助函数
    print("\n[测试 3] 辅助函数")
    response = create_handoff_response(
        summary="测试接力",
        pending_tasks=[{"description": "任务1"}],
        final_goal="完成"
    )
    print(f"  ✓ JSON 格式: {response['status']}")
    
    text = create_handoff_text(
        summary="测试",
        pending_tasks=["任务1"],
        final_goal="完成"
    )
    print(f"  ✓ 文本格式: {HANDOFF_MARKER in text}")
    
    # 测试 4: 深度限制
    print("\n[测试 4] 深度限制")
    detector_limited = HandoffDetector(max_depth=2)
    handoff = detector_limited.detect(test_json, current_depth=2)
    assert handoff is None
    print(f"  ✓ 深度限制生效")
    
    print("\n" + "=" * 70)
    print("[✓] 所有测试通过")
    print("=" * 70)