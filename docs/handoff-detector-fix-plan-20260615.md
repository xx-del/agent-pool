# HandoffDetector 修复方案

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** 修复 HandoffDetector 使其能够正确检测 delegate_task 包装结构中的 handoff 标记

**Architecture:** 在 HandoffDetector.detect() 方法中添加对 Hermes delegate_task 返回结构的检测逻辑：
1. 检测 `results` 数组中每个 entry 的 status
2. 在 `results[i].summary` 字段中解析嵌套的 handoff JSON
3. 支持多种格式：纯文本 JSON、带有 HANDOFF: 标记的文本

**Tech Stack:** Python 3, agent-pool 技能, HandoffDetector 类

---

## 问题分析

### 当前 delegate_task 返回结构

```python
# delegate_tool.py 第 2364-2370 行
return json.dumps(
    {
        "results": results,  # 每个子agent的执行结果列表
        "total_duration_seconds": total_duration,
    },
    ensure_ascii=False,
)
```

其中每个 entry 的结构（第 1736-1770 行）：
```python
entry = {
    "task_index": task_index,
    "status": status,        # "completed" | "failed" | "interrupted" - 框架自动设置
    "summary": summary,      # 子 agent 的最终输出文本 - handoff JSON 可能埋在这里
    "api_calls": api_calls,
    "duration_seconds": duration,
    ...
}
```

### 当前 HandoffDetector 检测逻辑

```python
# handoff.py 第 89-102 行
def detect(self, result: Any, current_depth: int = 0) -> Optional[HandoffRequest]:
    if isinstance(result, dict):
        if result.get("status") == HANDOFF_STATUS:  # ❌ 永远检测不到！
            return HandoffRequest.from_dict(result)
        
        # 只检测 results 列表中的 handoff
        if "results" in result:
            for r in result["results"]:
                if isinstance(r, dict) and r.get("status") == HANDOFF_STATUS:
                    return HandoffRequest.from_dict(r)
```

**问题**：
1. 顶层 `result["status"]` 被框架设置为 `"completed"`，不是 `"handoff"`
2. `results[i]["status"]` 也被框架设置为 `"completed"`
3. 子 agent 返回的 handoff JSON 实际上在 `results[i]["summary"]` 字段中

---

## Task 1: 添加 results 数组中 summary 字段解析

**Objective:** 修改 HandoffDetector.detect() 方法，添加对 results 数组中 summary 字段的检测

**Files:**
- Modify: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/handoff.py:74-112`

**Step 1: 读取当前代码**

```bash
# 确认当前 detect 方法的实现
head -120 /home/kali/.hermes/skills/openclaw-imports/agent-pool/src/handoff.py
```

**Step 2: 修改 detect 方法**

在第 102 行后添加新的检测逻辑：

```python
# 方式 3: 检测 delegate_task 包装结构中的 handoff
# 当子 agent 返回 handoff 时，框架将结果包装在 {"results": [...]} 中
# handoff JSON 实际埋藏在 results[i]["summary"] 字段中
if isinstance(result, dict) and "results" in result:
    results_list = result.get("results", [])
    for r in results_list:
        if isinstance(r, dict):
            # 方案 3a: 检查 summary 字段是否包含完整的 handoff JSON
            summary = r.get("summary", "")
            if summary and isinstance(summary, str):
                # 尝试解析 summary 中的 JSON
                try:
                    summary_data = json.loads(summary)
                    if isinstance(summary_data, dict) and summary_data.get("status") == HANDOFF_STATUS:
                        handoff = HandoffRequest.from_dict(summary_data)
                        handoff.depth = current_depth + 1
                        return handoff
                except json.JSONDecodeError:
                    pass
                
                # 方案 3b: 检查 summary 中是否包含 HANDOFF: 标记
                if HANDOFF_MARKER in summary:
                    text_handoff = self._parse_text_handoff(summary)
                    if text_handoff:
                        text_handoff.depth = current_depth + 1
                        return text_handoff
```

**Step 3: 运行测试验证**

```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool
python -c "
from src.handoff import HandoffDetector
detector = HandoffDetector()

# 模拟 delegate_task 包装结构
test_result = {
    'results': [{
        'task_index': 0,
        'status': 'completed',  # 框架自动设置
        'summary': '{\"status\": \"handoff\", \"summary\": \"需要并行处理\", \"pending_tasks\": [{\"description\": \"任务A\"}], \"final_goal\": \"汇总结果\"}'
    }],
    'total_duration_seconds': 10.5
}

handoff = detector.detect(test_result)
print(f'检测结果: {handoff}')
print(f'summary: {handoff.summary if handoff else None}')
print(f'pending_tasks: {len(handoff.pending_tasks) if handoff else 0}')
"
```

Expected:
```
检测结果: HandoffRequest(status='handoff', summary='需要并行处理', ...)
summary: 需要并行处理
pending_tasks: 1
```

**Step 4: 提交代码**

```bash
git add src/handoff.py
git commit -m "fix: HandoffDetector 检测 delegate_task 包装结构中的 handoff"
```

---

## Task 2: 添加对嵌套 JSON 的深度检测

**Objective:** 处理更复杂的嵌套场景，如 handoff 嵌套在多层 JSON 中

**Files:**
- Modify: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/handoff.py:112-130`

**Step 1: 添加递归检测函数**

在 detect 方法后添加：

```python
def _detect_in_text(self, text: str, current_depth: int) -> Optional[HandoffRequest]:
    """
    在文本内容中深度检测 handoff 标记
    
    支持格式：
    1. 纯 JSON: {"status": "handoff", ...}
    2. 文本标记: "HANDOFF: {...}"
    3. 嵌套在描述中: "...HANDOFF:{...}..."
    """
    if not text:
        return None
    
    # 方式 1: 尝试直接解析为 JSON
    if isinstance(text, str):
        text = text.strip()
        if text.startswith('{') and text.endswith('}'):
            try:
                data = json.loads(text)
                if isinstance(data, dict) and data.get("status") == HANDOFF_STATUS:
                    handoff = HandoffRequest.from_dict(data)
                    handoff.depth = current_depth + 1
                    return handoff
            except json.JSONDecodeError:
                pass
    
    # 方式 2: 查找 HANDOFF: 标记
    if HANDOFF_MARKER in text:
        return self._parse_text_handoff(text)
    
    return None
```

**Step 2: 在 detect 方法中调用新函数**

在 Task 1 的修改基础上，将 summary 检测改为调用 `_detect_in_text`：

```python
# 替换 Task 1 的方案 3a/3b 为统一调用
detected = self._detect_in_text(summary, current_depth)
if detected:
    detected.depth = current_depth + 1
    return detected
```

**Step 3: 运行测试验证**

```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool
python -c "
from src.handoff import HandoffDetector
detector = HandoffDetector()

# 测试多种格式
test_cases = [
    # 格式 1: 纯 JSON 在 summary 中
    {
        'results': [{
            'status': 'completed',
            'summary': '{\"status\": \"handoff\", \"pending_tasks\": [{\"description\": \"A\"}]}'
        }]
    },
    # 格式 2: HANDOFF: 标记在文本中
    {
        'results': [{
            'status': 'completed',
            'summary': '分析完成，需要并行处理。HANDOFF: {\"summary\": \"并行\", \"pending_tasks\": []}'
        }]
    },
    # 格式 3: 嵌套在描述中
    {
        'results': [{
            'status': 'completed',
            'summary': '已完成步骤1，现在需要：HANDOFF: {\"status\": \"handoff\", \"final_goal\": \"完成\"}'
        }]
    }
]

for i, tc in enumerate(test_cases, 1):
    handoff = detector.detect(tc)
    print(f'测试 {i}: {\"✓ 检测到\" if handoff else \"✗ 未检测到\"}')
    if handoff:
        print(f'  summary: {handoff.summary[:30]}...')
"
```

Expected:
```
测试 1: ✓ 检测到
  summary: ...
测试 2: ✓ 检测到
  summary: 并行...
测试 3: ✓ 检测到
  summary: ...
```

**Step 4: 提交代码**

```bash
git add src/handoff.py
git commit -m "fix: 添加深度文本检测支持多种 handoff 格式"
```

---

## Task 3: 更新文档和 SKILL.md

**Objective:** 更新 agent-pool 技能文档，说明新的 handoff 检测行为

**Files:**
- Modify: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/SKILL.md`

**Step 1: 添加检测说明**

在 SKILL.md 的 "Handoff 机制" 部分添加：

```markdown
### delegate_task 包装结构兼容

当通过 delegate_task 工具执行子 agent 时，Hermes 框架会自动将结果包装为：

```json
{
  "results": [
    {
      "task_index": 0,
      "status": "completed",  // 框架自动设置
      "summary": "子agent输出，包含handoff JSON"  // 实际handoff位置
    }
  ]
}
```

HandoffDetector 现在支持自动检测这种包装结构：
1. 检测 `results[i].status` 字段
2. 解析 `results[i].summary` 中的 JSON
3. 支持 `HANDOFF:` 文本标记

**示例：**

```python
# 子agent返回handoff
result = delegate_task(goal="分析数据，需要并行处理")

# 主agent自动检测
detector = HandoffDetector()
handoff = detector.detect(result)  # 现在可以正确检测到
```

**Step 2: 提交更新**

```bash
git add SKILL.md
git commit -m "docs: 更新 HandoffDetector delegate_task 包装结构兼容说明"
```

---

## Task 4: 端到端测试验证

**Objective:** 创建完整的测试用例，验证整个 handoff 流程

**Files:**
- Create: `/home/kali/.hermes/skills/openclaw-imports/agent-pool/tests/test_handoff_delegate_task.py`

**Step 1: 创建测试文件**

```python
#!/usr/bin/env python3
"""HandoffDetector delegate_task 包装结构测试"""

import json
import sys
sys.path.insert(0, str(__file__).parent.parent / "src"))

from handoff import HandoffDetector, HANDOFF_MARKER, HANDOFF_STATUS


def test_detector_with_delegate_task_wrapper():
    """测试 delegate_task 包装结构下的检测"""
    detector = HandoffDetector()
    
    # 模拟 delegate_task 返回的完整结构
    delegate_task_result = {
        "results": [
            {
                "task_index": 0,
                "status": "completed",  # Hermes 框架自动设置
                "summary": json.dumps({
                    "status": HANDOFF_STATUS,
                    "summary": "发现需要并行处理3个批次",
                    "pending_tasks": [
                        {"description": "分析batch_1.json", "capabilities": ["data_analysis"]},
                        {"description": "分析batch_2.json", "capabilities": ["data_analysis"]},
                        {"description": "分析batch_3.json", "capabilities": ["data_analysis"]}
                    ],
                    "final_goal": "合并所有批次结果，生成最终报告",
                    "completed": ["数据收集", "数据清洗"]
                }),
                "api_calls": 15,
                "duration_seconds": 45.2,
                "exit_reason": "completed"
            }
        ],
        "total_duration_seconds": 45.2
    }
    
    handoff = detector.detect(delegate_task_result)
    
    assert handoff is not None, "应该检测到 handoff"
    assert handoff.status == HANDOFF_STATUS
    assert "并行处理" in handoff.summary
    assert len(handoff.pending_tasks) == 3
    assert "合并所有批次结果" in handoff.final_goal
    assert len(handoff.completed) == 2
    
    print("✓ 测试通过: delegate_task 包装结构检测")


def test_detector_with_text_marker():
    """测试文本标记格式"""
    detector = HandoffDetector()
    
    delegate_task_result = {
        "results": [
            {
                "task_index": 0,
                "status": "completed",
                "summary": f"""
已完成数据收集阶段。

发现需要并行处理多个子任务：
- 任务A: 分析用户行为
- 任务B: 分析交易记录
- 任务C: 分析风险指标

{HANDOFF_MARKER} {{
    "summary": "需要并行分析3个数据集",
    "pending_tasks": [
        {{"description": "分析用户行为数据"}},
        {{"description": "分析交易记录"}},
        {{"description": "分析风险指标"}}
    ],
    "final_goal": "生成综合分析报告"
}}

请主agent创建孙agent并行执行。
"""
            }
        ]
    }
    
    handoff = detector.detect(delegate_task_result)
    
    assert handoff is not None, "应该检测到文本标记 handoff"
    assert "并行分析" in handoff.summary
    assert len(handoff.pending_tasks) == 3
    
    print("✓ 测试通过: 文本标记格式检测")


def test_detector_no_handoff():
    """测试无 handoff 场景"""
    detector = HandoffDetector()
    
    # 正常完成，无 handoff
    normal_result = {
        "results": [
            {
                "task_index": 0,
                "status": "completed",
                "summary": "任务已完成，分析结果：xxx",
                "api_calls": 10,
                "duration_seconds": 30.0
            }
        ]
    }
    
    handoff = detector.detect(normal_result)
    assert handoff is None, "不应该检测到 handoff"
    
    print("✓ 测试通过: 无 handoff 场景")


if __name__ == "__main__":
    test_detector_with_delegate_task_wrapper()
    test_detector_with_text_marker()
    test_detector_no_handoff()
    print("\n所有测试通过！")
```

**Step 2: 运行测试**

```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool
python tests/test_handoff_delegate_task.py
```

Expected:
```
✓ 测试通过: delegate_task 包装结构检测
✓ 测试通过: 文本标记格式检测
✓ 测试通过: 无 handoff 场景

所有测试通过！
```

**Step 3: 提交测试**

```bash
git add tests/test_handoff_delegate_task.py
git commit -m "test: 添加 HandoffDetector delegate_task 包装结构测试"
```

---

## 验证清单

- [ ] Task 1: HandoffDetector 能够检测 results 数组中的 handoff JSON
- [ ] Task 2: 支持多种 handoff 格式（JSON、文本标记）
- [ ] Task 3: 文档已更新
- [ ] Task 4: 端到端测试通过
- [ ] 整体: 现有测试仍然通过（回归测试）

---

## 总结

**修复范围：**
- 修改文件：`handoff.py`（3处修改）
- 新增文件：`tests/test_handoff_delegate_task.py`
- 更新文档：`SKILL.md`

**影响：**
- HandoffDetector.detect() 现在可以正确检测 delegate_task 包装结构中的 handoff
- 兼容多种返回格式：纯 JSON、文本标记、嵌套描述
- 向后兼容：原有检测逻辑保持不变

**后续：**
- 在实际工作流中验证修复效果
- 如有需要，可优化性能（当前每次检测都会遍历所有 results）