# 任务签名取样范围收敛（K5）改动说明

时间：2026-12-02
计划：`docs/superpowers/plans/2026-12-02-signature-canonical-fix.md`
规格：`docs/superpowers/plans/2026-12-02-e2e-verify-report.md` §3

## 问题

端到端验证（K5）实测：主 AI 在步骤 goal 末尾追加一句「完成后只回复…」，签名就从
`4932e32bb2f68e0d` 变成 `2391f67f5d862d05`。于是 hook 入口算出的是另一个任务，
`strategy` 记成 `generate`（hook 走 `--match-only`，只匹配不建号，所以 agent 数量没被污染，
但统计口径失真，且一旦将来 hook 走创建路径就会重复建号）。

## 改动

`src/generator.py`：

1. 新增 `_canonical_task_text(text) -> str`：从第一个 `步骤:` 标题行起逐行收集，跟踪 ``` 围栏，
   遇围栏外的 `---` 行或 `角色:` 行终止；无 `步骤:` 标题时原样返回。
2. `_task_signature()` 的取样首行改为 `_canonical_task_text(task_description)[:4000]`，其余归一化
   （去 `## 任务` 头、去日期、去 step ID、压缩空白）与存储不变。

净增 34 行实现 + 1 行接线。

## 实测

| 项 | 改造前 | 改造后 |
|---|---|---|
| `s(canonical)` | `4932e32b…` | `a464a9167133091e` |
| `s(canonical + 追加指令)` | `2391f67f…`（不同） | `a464a9167133091e`（相同） |
| `equal` | `False` | **`True`** |

## 行为边界

- **无 `步骤:` 标题的文本**：沿用旧的整文取样，追加指令仍会改变签名（ad-hoc 子代理任务不受影响，也不会被误合并）。
- **围栏内的 `---`**：不作终止符（测试 `test_dashes_inside_code_fence_do_not_truncate` 钉死）。
- **历史签名不回填**：升级前入库的签名不重算，旧签名的步骤型 agent 一次性不复用，之后重建一次即稳定。
- 签名算法、长度（16 hex）、存储字段、索引均未改动。

## 测试

- 新增 `tests/test_signature_canonical.py`：10 个用例（8 单元 + 2 集成）。
- RED 证据：临时撤销接线后 `test_matcher_stage0_hits_with_appended_tail` FAILED（走阶段 1 规划）；
  恢复接线后 10 passed。
- 全量回归：`pytest tests --ignore=tests/test_execution_plan.py` → **231 passed / 4 skipped / 0 failed**
  （基线 221 passed，新增 10 条）。
