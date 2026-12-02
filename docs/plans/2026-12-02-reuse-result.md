# agent-pool 复用修复 — 实施结果（2026-12-02）

计划：`docs/superpowers/plans/2026-12-02-agent-pool-reuse-fix.md`
分析依据：`agent_pool.db` 实测 + `src/{generator,matcher,registry,orchestrator,database}.py` 代码路径

---

## 1. 根因（修复前实测）

| 现象 | 数值 |
|---|---|
| agents 总数 / 其中 `Generated:` | 15,402 / 7,256（47%） |
| 单步重复 | `root_电力数据_step_1` 有 **236** 个同名 agent |
| 今日 tasks 策略分布 | 621 条，`generate` 100%，reuse/borrow = 0 |
| 僵尸任务 | tasks 31,437 行中 25,575 行永远 `running`（81%） |
| Generated 的 `source_workflow` | 7,256 / 7,256 全为 NULL |

四条代码级原因：
1. `generator.py` 用 `build_agent_profile()` 的画像串覆盖 description → 同一段步骤文本再次匹配，embedding 相似度只有 0.4217，永远低于 0.60/0.75 阈值。
2. `registry.add_agent()` 的 INSERT 列里没有 `source_workflow` → 带上了也丢，"同工作流优先/专家"机制空转。
3. agent id 每次带时间戳+随机数，无同名去重。
4. `plan`/`match_only` 路径 `_record_task_start` 写死 `running`，从不收口；且 `task_id` 只有秒级精度，而新库 `task_id TEXT PRIMARY KEY`，同秒多次调用直接 `IntegrityError`。

---

## 2. 交付物（12 个提交，94a64e5..3065306）

| 文件 | 改动 | 行数 |
|---|---|---|
| `src/generator.py` | `_task_signature()`（归一化+sha256 前 16 位）、description 恢复任务原文、config 带签名、`generate_and_save` 幂等 | +80 |
| `src/registry.py` | INSERT 落 `source_workflow`/`task_signature`、`find_by_signature()`、`touch_agent()` | +55 |
| `src/matcher.py` | 阶段 0 签名直命中（reuse 1.0，尊重 exclude_ids） | +19 |
| `src/orchestrator.py` | plan 模式记 `planned`；batch 补 `source_workflow`；`task_id` 加随机后缀 | +31/−? |
| `src/database.py` | `ensure_agents_columns()`：`task_signature` 列 + 索引 | +13 |
| `scripts/cleanup_stale_tasks.py` | 僵尸 running 清理（默认 dry-run，`--db/--apply/--json`） | +148 |
| 7 个测试文件 | 新增/更新 60 个用例 | +800 |

---

## 3. 验收（实测）

### 复用闭环（临时库，3 个真实步骤描述）

```
第一轮（初始状态）   3 × create_specialist  → 建 3 个 agent
第二轮（日期换成次日） 3 × reuse              → 全部复用同一批 id
agents 总数 = 3（不是 6） 有签名 = 3  source_workflow = 电力数据 ×3
tasks 状态 = {planned: 6}
```

→ **同一步骤第二次不再新建 agent**；签名归一化让 `20261202` 与 `20261203` 命中同一实体。

### 回归

```
pytest tests --ignore=tests/test_execution_plan.py
→ 212 passed / 1 failed / 4 skipped
```
唯一失败 `test_cleanup.py::TestCleanup::test_cleanup_marks_dead_agents` 是**开工前既有**失败；逐条比对基线，**新增失败 0**。

### 僵尸清理（生产库只读 dry-run）

```
python3 scripts/cleanup_stale_tasks.py --dry-run --json
→ {"scanned": 25582, "would_update": 24930, "updated": 0, "to_status": "abandoned"}
```
未执行 `--apply`（生产写入需人工确认）。

---

## 4. 过程裁决（本次代你做的决定）

| 编号 | 裁决 | 若判错的代价 |
|---|---|---|
| R1 | 在 master 直接实施，不建 worktree（技能目录用 worktree 会让路径失效） | 需按 commit 逐个 revert |
| R2 | 只提交本任务文件，`.codegraph/`、`docs/superpowers/` 不入库 | 仓库多噪声 |
| R3 | `tests/test_execution_plan.py` 不改（模块级 assert 的脚本式测试，开工前即坏；其"任意描述必须 reuse"与签名方案无关） | 少一条强断言，需 P2 embedding 改进才能满足 |
| R4 | 清理脚本用 `--db` 显式路径（`config.DB_PATH` 不读环境变量） | 测试会误写生产库 |
| R5 | 测试一律 `tmp_db` + 替身 `vector_store.vector_store.add_vector` | 触发 ollama embedding，慢且不确定 |
| R6 | 历史 7,256 个无签名 agent 不合并、不删除 | 候选池仍有旧噪声（P2 处理） |
| R7 | T1/T2 测试文件拆分，避免并行写同一文件 | 并行时互相覆盖 |
| R8 | `test_match_only`/`test_batch_contract` 的 `running` 断言按新规格改为 `planned` | 测试与规格背离 |
| R9 | `test_generator_profile` 的旧契约（description 用画像串）改为新契约，保留 ≤4000 防污染上限 | 恢复旧行为 = 复用率回到 0 |
| R10 | T6 新建 `tests/test_match_signature.py`，不与他人共用文件 | 并行覆盖 |
| R11 | `task_id` 秒级碰撞纳入本次修复（它就是"重复调用"的一部分） | 新库上 init 17 步必然崩溃 |

---

## 5. 最终审查后的补修（第二轮）

最终审查（独立审查者）判「需修」，抓到 3 个关键/重要项，已全部修掉：

| 编号 | 问题 | 修法 | 提交 |
|---|---|---|---|
| K1 | hook 把 goal 截到 200 字再匹配，与 CLI 全文算出**不同签名** → 跨入口永不复用 | hook 改传完整 goal；`_task_signature` 归一化时剔掉开头 `## 任务` 头 | `7b426b3`(plugin) + `a6b27bf` |
| K2 | CLI 三个子命令都没有 `--source-workflow` → 生产库 15,415 个 agent 的该字段全 NULL，工作流隔离是死代码 | `execute`/`execute-batch`/`execute-full` 增加 `--source-workflow` 并透传 | `4326ca2` |
| K3 | 复用命中时静默丢弃 model/capabilities 漂移 | 命中且不一致时 `logger.warning` + 写 `preferences['config_drift']`，仍复用旧 id | `a6b27bf` |
| S1 | 索引 `(source_workflow, task_signature)` 用不上（EXPLAIN 全表扫） | 补 `idx_agents_task_signature(task_signature, status)`，EXPLAIN 已走新索引 | `fb52208` |
| S2 | cleanup 用 UTC 与本地时间戳比较，1h 阈值少算约 580 条 | 改 Python 侧算本地 cutoff | `fb52208` |

跨入口一致性实测：
```
CLI 文本 vs hook 文本（带 ## 任务 头）→ 同签名 ✓
跨日期（20261202 / 20261203）        → 同签名 ✓
不同步骤（解析日期 vs 备份旧文件）    → 不同签名 ✓
```

## 6. 最终数字

- agent-pool：15 个提交（94a64e5..a6b27bf），16 文件 +1157/−33
- 插件 agent-pool-router：1 个提交（7b426b3）
- 测试：`pytest tests --ignore=tests/test_execution_plan.py` → **221 passed / 4 skipped / 0 failed**（开工前基线为 184 passed / 1 failed，现连既存失败也已消失）
- 复用闭环：第一轮建 3 个、第二轮 3/3 reuse、agent 总数 3

## 7. 已知遗留（下次再做）

1. **生产库 schema 漂移**：线上 `tasks.task_id` 无主键约束（代码新建库有），已积 4,112 组重复 task_id；迁移需停机窗口。
2. **25,575 条僵尸 running 未清理**：脚本已就绪，等你确认后 `--apply`。
3. **存量 7,256 个无签名 agent 不会复用**：它们没有 `task_signature`，只靠 embedding（仍 <0.60）→ 新旧并存，候选池偏大。合并/回填属 P2。
4. **默认模型 `glm-5`**：`generator.py` 的 `DEFAULT_MODEL` 与新建 agent 的 model 字段仍是 `glm-5`，与当前会话模型不一致（未在本次范围）。
5. **每步仍会 create_specialist**：不同步骤各建 1 个 agent 属预期（17 步 = 17 个），但 `specialization_trigger` 的判定阈值值得复核——它让"首次即专家"，可能不必要。
6. **init 计划缓存 / router 二次 execute-batch**（P1）未做：每步仍会被规划两次（init 一次 + delegate 一次），只是现在第二次是幂等复用、不再新建。
7. **测试曾污染生产库**：某次全量回归（未完全隔离的脚本式测试）向 `~/.local/share/agent-pool/agent_pool.db` 写入 17 个测试 agent（`Borrowed from 代码开发者` ×7、`Generated: 执行终端命令检测敏感凭证` ×5、`Generated: 分析网页内容并提取关键信息` ×5）及对应 tasks/vectors 行。**未删除**——生产库写入需你确认。清理范围可按 `created_at >= '2026-12-02T15:00'` 且 name 属于上述三类的行。
8. **`tests/test_execution_plan.py` 仍未纳入套件**（模块级 assert，开工前即坏）。要恢复它，需要先让"任意新描述也能 reuse"，那属于 embedding/阈值改造（P2）。
9. **`exclude_ids` 未透传到幂等路径**：matcher 排除了某 agent，落到 `generate_and_save` 仍可能返回它。当前无生产调用方，属潜伏项。
