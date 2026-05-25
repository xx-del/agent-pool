# Agent-Pool Match 命令 Bug

## 错误信息

```
[Matcher] 阶段3: 检查专业化条件...
  满足专业化条件: 工作流任务，建议创建专用 Agent
Traceback (most recent call last):
  File "/home/kali/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool", line 397, in <module>
    main()
  ...
  File "/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/vector_store.py", line 197, in search_by_description
    role_bytes = row.get("role_embedding")
                 ^^^^^^^^^^^^^
AttributeError: 'sqlite3.Row' object has no attribute 'get'
```

## 原因

`sqlite3.Row` 对象不支持 `.get()` 方法，需要使用索引访问或转换。

## 影响命令

- `agent-pool match` - 匹配 Agent 时崩溃

## 临时解决方案

直接使用 `delegate_task` 工具绕过 agent-pool match：

```python
# 不使用 agent-pool match，直接调用
delegate_task(
    goal="任务描述",
    context="上下文信息",
    toolsets=["terminal", "file"]
)
```

## 修复位置

文件：`~/.hermes/skills/openclaw-imports/agent-pool/src/vector_store.py`
行：197

修复方式：
```python
# 错误
role_bytes = row.get("role_embedding")

# 正确方式1：使用索引
role_bytes = row["role_embedding"] if "role_embedding" in row.keys() else None

# 正确方式2：转换为字典
row_dict = dict(row)
role_bytes = row_dict.get("role_embedding")
```

## 发现历史

- 2026-04-13: 首次发现
- 2026-05-06: 再次触发，仍未修复

## 状态

✅ **已修复** - 2026-05-07
