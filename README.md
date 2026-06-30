# Agent Pool — 智能 Agent 池管理系统

智能 Agent 池是 Hermes Agent 生态中的核心组件，负责 Agent 的自动匹配、生成、执行与优化。适用于需要批量并行执行任务的工作流场景。

## 核心功能

| 功能 | 说明 |
|------|------|
| **智能匹配** | 基于向量相似度 + 关键词匹配，自动为任务匹配合适 Agent |
| **四层策略** | REUSE（复用 ≥0.75）/ BORROW（借用 0.60-0.75）/ GENERATE（生成 <0.60）/ ARBITRATE（仲裁） |
| **任务完成追踪** | 子 Agent 自动记录执行状态（成功/失败/时长），数据驱动优化 |
| **Evolver 优化器** | 连续 3 次失败自动触发分析，阈值降至 3 次任务即启用 |
| **Handoff 并行** | 孙 Agent 自动创建，支持批量并行执行（最多 3 个） |
| **约束注入** | 强制约束前置到 Goal 开头（0-5% 位置），Token 成本降低 80%+ |

## 快速开始

### 命令行调用

```bash
# 入口路径（完整路径，无需依赖 PATH）
AGENT_POOL="python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool"

# 列出所有 Agent
$AGENT_POOL list

# 匹配 Agent
$AGENT_POOL match "分析网络流量数据"

# 单任务执行计划
$AGENT_POOL execute "任务描述" --capabilities cli_execution --json

# 批量并行任务
$AGENT_POOL execute-batch --tasks '[{"description":"任务1"},{"description":"任务2"}]' --parallel --json

# 统计
$AGENT_POOL stats

# 标记任务完成
$AGENT_POOL complete-task --task-id <id> --status success --duration 120

# 清理死 Agent
$AGENT_POOL cleanup --mode report   # 仅报告
$AGENT_POOL cleanup --mode mark     # 标记为 stale
$AGENT_POOL cleanup --mode purge    # 物理删除
```

### 单任务执行

```python
result = terminal("python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool execute '分析数据' --json")
params = json.loads(result['output'])['execution']['params']
delegate_task(**params)
```

### 批量并行执行

```python
result = terminal("python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool execute-batch --tasks '[...]' --parallel --json")
plan = json.loads(result['output'])
# 返回 handoff 格式，由主 Agent 创建孙 Agent
```

## 匹配策略

| 策略 | 相似度 | 行为 |
|------|--------|------|
| REUSE | ≥0.75 | 直接复用已有 Agent |
| BORROW | 0.60-0.75 | 借用相似 Agent + 调整 |
| GENERATE | <0.60 | 根据任务生成新 Agent |
| ARBITRATE | 灰色地带 | 提供候选列表供选择 |

**同工作流优先**：`_standard_match` 优先返回同一工作流的 Agent，确保上下文连贯。

## 智能注入优化

### 四层注入机制

| 等级 | 触发条件 | 注入内容 |
|------|----------|----------|
| 核心 | 所有任务 | Goal（精简至 ~85 字符） |
| 增强 | 中等复杂度 | 约束 + 关键指令 |
| 专家 | 高复杂度 | Handoff 说明 + 详细指导 |
| 协作 | 并行任务 | 任务分割 + 合并策略 |

### 优化效果

- **Goal 注入量减少 97%**（3,000 → 85 字符）
- **约束位置前移至 3%**（原 15%）
- **Token 成本降低 80%+**
- **Handoff 按需注入**（默认关闭）

## 架构

```
agent-pool/
├── bin/agent-pool          # CLI 入口
├── src/
│   ├── orchestrator.py     # 核心编排器
│   ├── matcher.py          # 智能匹配引擎
│   ├── generator.py        # Agent 生成器
│   ├── evolver.py          # 性能优化器
│   ├── registry.py         # Agent 注册表
│   ├── database.py         # SQLite 数据库
│   ├── embedding.py        # 向量嵌入
│   ├── hermes_client.py    # Hermes 客户端封装
│   ├── field_completer.py  # 字段补全
│   ├── task_completion.py  # 任务完成管理
│   ├── performance_monitor.py # 性能监控
│   └── handoff.py          # Handoff 并行处理
├── actions/                # 标准操作脚本
├── tests/                  # 测试
├── docs/                   # 设计文档
│   ├── AI_DECISION_INTERFACE.md
│   └── plans/
└── SKILL.md                # Hermes 技能定义
```

## 配置

agent-pool 读取 `~/.hermes/config.yaml` 中的 `delegation.default_toolsets`：

```yaml
delegation:
  default_toolsets:
    - terminal
    - file
    - web
    - delegation
    - skills
    - browser
    - memory
    - session_search
```

**注意**：`delegation` 工具集是必需的，否则子 Agent 无法再次委托任务。

## 环境依赖

```bash
uv pip install ollama    # 向量嵌入必需
```

## 设计哲学

- **AI 是 Agent 编写工程师**，非代码映射器
- 6 个 field_prompts 均为纯自然语言指导文本（字段定义 + 推理方法 + 场景示例 + 字节限制 < 5000）
- Goal 只描述「做什么」，不描述「怎么做」
- 工具集全开放，不限制
- 字段补全由主 Agent 完成，不注入子 Agent context（GENERATE 策略）

## 维护记录

| 日期 | 变更 |
|------|------|
| 2026-06-26 | Evolver 阈值修复：10→3，移除取模限制 |
| 2026-06-25 | 所有字段改为纯自然语言指导（6 个 field_prompts） |
| 2026-06-23 | Handoff 回滚恢复 tool_call_request 格式 |
| 2026-06-14 | 智能注入优化 Phase 1 & 2 完成 |
| 2026-05-25 | 代码库清理，添加 logging 模块，数据库路径迁移 |
