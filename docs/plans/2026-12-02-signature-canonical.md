# 任务签名取样范围收敛（K5）改动说明

时间：2026-12-02
计划：`docs/superpowers/plans/2026-12-02-signature-canonical-fix.md`
规格：`/home/kali/.hermes/skills/openclaw-imports/workflow-manager/docs/superpowers/plans/2026-12-02-e2e-verify-report.md` §3（跨仓库，绝对路径）

## 问题

端到端验证（K5）实测：主 AI 在步骤 goal 末尾追加一句「完成后只回复…」，签名就从
`4932e32bb2f68e0d` 变成 `2391f67f5d862d05`。于是 hook 入口算出的是另一个任务，
`strategy` 记成 `generate`（hook 走 `--match-only`，只匹配不建号，所以 agent 数量没被污染，
但统计口径失真，且一旦将来 hook 走创建路径就会重复建号）。

## 改动

`src/generator.py`：

1. 新增 `_split_blocks(lines)`：按空行切块，围栏（``` / ~~~）内部不切。
2. 新增 `_canonical_task_text(text) -> str`：
   1. 从第一个 `步骤:` 标题行起取样（丢弃 `## 任务` 之类前置包装头）；
   2. 围栏外的 `角色:` 行终止；
   3. 按空行切块，只保留到**最后一个** `**字段**:` 块为止——其后追加的补充指令一律丢弃；
   4. 无 `步骤:` 标题时原样返回（ad-hoc 任务沿用旧行为）。
3. `_task_signature(task_description: Optional[str])` 的取样首行改为
   `_canonical_task_text(task_description)[:4000]`，其余归一化（去 `## 任务` 头、去日期、
   去 step ID、压缩空白）与存储不变。

> 为什么不采用「遇 `---` 即终止」：真实语料里 6 成步骤 goal 根本没有 `---` 尾标
> （`workflow-manager` 的 `_build_task_description` 不追加），只靠 `---` 只能覆盖 43%。
> 改为「保留到最后一个字段块」后，有没有 `---` 都成立；同时正文里的水平线不再把步骤后半段吃掉。

## 实测（真实库 500 条步骤型 goal）

| 形态 | 条数 | 追加尾部后签名不变（修好） |
|---|---|---|
| 有独立 `---` 行 | 192 | 192 |
| 无独立 `---` 行 | 308 | 307 |
| **合计** | 500 | **499 = 99.8%** |

唯一未覆盖样本是被存储截断到 200 字符、围栏未闭合的历史行（形态不合法）。

塌缩检查：新签名把「旧签名不同的文本」合并成同组的组数 = **0**（500 条内）。

单样本对比：

| 项 | 改造前 | 改造后 |
|---|---|---|
| `s(canonical)` | `4932e32b…` | `a464a9167133091e` |
| `s(canonical + 追加指令)` | `2391f67f…`（不同） | `a464a9167133091e`（相同） |
| 无 `---` 的真实 goal + 追加指令 | 一变一签 | 同签名 |

## 行为边界

- **无 `步骤:` 标题的文本**：沿用旧的整文取样，追加指令仍会改变签名（ad-hoc 任务不受影响，也不会被误合并）。
- **最后一个字段块之后的内容不参与签名**：步骤正文若把关键信息写在所有 `**字段**:` 块之后，身份由「步骤名 + 前部正文」承担。
- **围栏内与正文级的水平线**都不再终止取样（`test_dashes_inside_code_fence_do_not_truncate`、`test_body_horizontal_rule_does_not_collapse` 钉死）。
- **历史签名不回填**：升级前入库的签名不重算，旧签名的步骤型 agent 一次性不复用，之后重建一次即稳定。
- 签名算法、长度（16 hex）、存储字段、索引均未改动。

## 测试

`tests/test_signature_canonical.py` 共 13 个用例：

- 8 个单元：尾部追加 / 前置包装 / 围栏内 `---` / 无头退回 / 仅名不同 / 角色行终止 / 空输入 / 规范段保留正文
- 2 个集成：matcher 阶段 0 带追加指令命中同一 id；不同步骤名不命中
- 3 个修复轮用例：正文水平线不塌缩 / 无终止符 goal 忽略尾部 / `~~~` 围栏同等对待

RED 证据：3 个修复轮用例在修复前全部 FAIL（正文水平线塌缩、无尾标 goal 一变一签、`~~~` 未识别），
修复后 13 passed。全量 `pytest tests --ignore=tests/test_execution_plan.py` →
**234 passed / 4 skipped / 0 failed**（基线 221，新增 13）。
