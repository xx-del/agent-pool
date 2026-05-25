# 项目隔离场景

## 触发条件

工作流运行在独立项目目录下，使用项目专属资源（如 `.project/agents/`）

## 规则

项目隔离场景下**不使用 agent-pool 技能**

## 原因

- agent-pool 路径硬编码为全局目录（`~/.hermes/agents/`）
- 项目隔离需要使用项目内的 Agent 定义（`.project/agents/definitions/`）
- 避免污染全局 Agent 池

## 替代方案

- AI 直接读取项目 Agent 定义：`.project/agents/definitions/*.yaml`
- AI 根据 capabilities 字段匹配
- AI 使用 delegate_task 执行

## 示例

```yaml
# 项目隔离工作流执行
工作流目录: /x/AI/vuln-exploit-system/.project/workflows/
Agent定义: /x/AI/vuln-exploit-system/.project/agents/definitions/

# AI 执行流程
1. 读取 .project/agents/definitions/*.yaml
2. 根据 capabilities 匹配 Agent
3. 使用 delegate_task 执行
```
