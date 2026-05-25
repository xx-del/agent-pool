# Agent Pool 功能测试方法论

## 测试框架

### 测试阶段划分

| 阶段 | 范围 | 耗时 | 优先级 |
|------|------|------|--------|
| Phase 1 | 基础功能验证 | 2分钟 | 高 |
| Phase 2 | 核心功能测试 | 5分钟 | 高 |
| Phase 3 | 新增功能验证 | 5分钟 | 高 |
| Phase 4 | 高级功能测试 | 5分钟 | 中 |

### Phase 1: 基础功能验证

**测试项**：
1. 统计功能：`agent-pool stats`
2. 列表功能：`agent-pool list --status active`
3. 帮助功能：`agent-pool --help`

**验证标准**：
- 命令执行无错误
- 返回格式正确
- 数据准确性

### Phase 2: 核心功能测试

**测试项**：
1. 匹配功能（简单任务）
   - 任务："搜索网络信息"
   - 验证：返回匹配策略、相似度、Agent ID
   
2. 匹配功能（能力要求）
   - 任务："检测敏感凭证"
   - 能力：`cli_execution,security`
   - 验证：匹配到专家 Agent
   
3. 执行功能
   - 任务："分析数据"
   - 验证：返回 execution_plan 格式
   
4. 生成功能
   - 任务："自定义任务：测试生成"
   - 验证：创建新 Agent 并返回 ID

### Phase 3: 新增功能验证

**测试项**：
1. 四维度相似度计算
   - 调用 `SimilarityCalculator.calc_total_similarity()`
   - 验证：返回角色、经验、人格、能力四个维度分数
   - 验证：权重总和为 1.0
   
2. 自适应阈值
   - 测试低/中/高复杂度任务
   - 验证：阈值动态调整（low: 0.70/0.50, medium: 0.75/0.55, high: 0.80/0.60）
   
3. 谱系追踪
   - 检查 `_record_lineage()`, `get_lineage()` 方法存在
   - 验证数据库表 `agent_lineage`, `agent_experience_index` 存在

### Phase 4: 高级功能测试

**测试项**：
1. Handoff 检测
   - 命令：`agent-pool detect-handoff`
   - 验证：正确识别 handoff 标记
   
2. Evolver 分析
   - 调用 `evolver.analyze_agent()`
   - 验证：返回性能分析结果

## 测试执行方式

**手动执行**（推荐）：
- 逐个执行 CLI 命令
- 记录每个测试结果
- 汇总测试报告

**脚本执行**：
- 编写 Python 测试脚本
- 自动执行所有测试
- 生成 JSON 格式报告

## 成功标准

| 指标 | 标准 |
|------|------|
| Phase 1-3 | 100% 通过 |
| Phase 4 | 可选，不影响整体评估 |
| 无功能异常 | ✅ |
| 输出格式正确 | ✅ |

## 测试报告格式

```markdown
# Agent Pool 功能测试报告

## 测试时间：YYYY-MM-DD HH:MM

## 测试结果总览
| 阶段 | 通过/总数 | 通过率 |
|------|----------|--------|

## 详细结果
[每个测试的具体结果]

## 问题记录
[发现的问题]

## 结论
[整体评估]
```

## 参考

- 测试执行示例：`~/.hermes/plans/2026-05-11-agent-pool-functional-test/progress.md`
- 任务计划示例：`~/.hermes/plans/2026-05-11-agent-pool-functional-test/task_plan.md`