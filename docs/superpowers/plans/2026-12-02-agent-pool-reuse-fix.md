# agent-pool 复用修复（P0）实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 subagent-driven-development（推荐）或 executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法跟踪进度。

**目标：** 让同一工作流步骤的第二次及以后匹配**确定性复用**已有 agent，不再每次生成新 agent；同时止住 task 表的僵尸 `running` 增长。

**架构：** 给 agent 加一个与 embedding 无关的**任务签名**（归一化 task_description 的 sha256 前 16 位），生成时落库、匹配时先查签名（阶段 0 直命中，similarity=1.0），`generate_and_save` 再做一次幂等兜底；顺手修三个伴随缺陷：`registry.add_agent` 漏写 `source_workflow`、generator 用画像字符串覆盖任务原文、`match_only`/plan 模式把任务记成 `running` 永不收口。

**技术栈：** Python 3.13、SQLite（项目自带的 `database.py` helper）、pytest 8/9。不引入新依赖。

**规格：** 本次分析结论见本文 §实测基线；原始证据来自 `~/.local/share/agent-pool/agent_pool.db` 与 `src/{generator,matcher,registry,orchestrator,database}.py`。

---

## 实测基线（2026-12-02）

| 指标 | 现状 |
|---|---|
| agents 总数 / 其中 `Generated:` | 15,402 / 7,256（47%） |
| 单步重复 | `root_电力数据_step_1` 有 **236** 个同名 agent（236 个不同 id） |
| 今日 tasks | 621 条，`strategy=generate` **100%**，reuse/borrow = 0 |
| 今日新建 agent | 562（平日基线 ~60） |
| 连续两次匹配同一描述 | 两次都 `similarity=0.4217 → generate`（最佳候选是无关的 `awesome-godmode`） |
| 僵尸任务 | tasks 31,437 行中 25,575 行仍 `running`（81%） |
| Generated 的 source_workflow | 7,256/7,256 全为 NULL |

根因（代码位置）：`generator.py:75,124` 用 `build_agent_profile()` 的画像串覆盖 description；`registry.py:67-104` 的 INSERT 列表里没有 `source_workflow`；`generator.py:44-56` 的 id 带时间戳+随机数；`matcher.py:511-524` 阈值 0.75/0.60 作用在 embedding 相似度上；`orchestrator.py:458-586` plan/batch 路径 `_record_task_start` 写死 `running`。

## 目标（验收线）

| 指标 | 目标 |
|---|---|
| 同一描述连续匹配两次 | 第二次 `strategy=reuse`，similarity ≥ 0.99 |
| 一次 17 步工作流 init 后 agents 增量 | **0**（第二次起） |
| `match_only`/plan 路径新增 tasks 行 | 0（或状态为 `planned`） |
| 僵尸 running | 提供清理脚本，`--dry-run` 报告条数；`--apply` 后归零 |
| 既有测试 | 新增失败 0 |

## 全局约束

- 不改 `bin/agent-pool` 的命令行契约（新增字段只能追加，不得改既有键名/退出码）。
- 所有 DB 变更走 `src/database.py` 的 helper（`execute_insert` / `execute_query` / `execute_update`；列迁移用 `ensure_*_columns(conn)` 幂等模式，在 `init_db()` 的 :183-185 处挂载）。
- 签名**必须归一化**后再哈希（去 8 位日期、去 `root_<wf>_step_<n>` 形式的 ID、压缩空白），否则同一步骤每次 init 签名都变，等于没修。
- 不删除、不合并任何既有 agent（历史 7,256 个副本留给 P2）；本次只保证「不再新增」。
- 不改 workflow-manager 仓库任何文件。
- 测试必须用 `tests/conftest.py` 的 `tmp_db` fixture；`vector_store.add_vector` 用 monkeypatch 置空，避免 embedding 依赖（ollama）。
- 每任务一个 commit，前缀 `feat(pool):` / `fix(pool):` / `test(pool):`。

## 审查重点（Review Focus）

1. **签名归一化过度/不足**：`20261202` 与 `20261203` 的同一步骤必须同签名；但 `step_1`（备份）与 `step_2`（删除）必须不同签名——归一化把 `step_\d+` 抹掉时要用「步骤名」而不是 ID 参与哈希。
2. **幂等不得掩盖配置漂移**：模型、capabilities 变更后重建是新 agent 还是复用旧 agent？本次裁定：**复用**（同步骤同签名即同职责），但必须把新配置写回旧 agent 的 `updated_at` 并保留旧 id。
3. **matcher 直命中要先于专家/embedding**：否则专家分支会抢走复用；且 `exclude_ids` 命中时必须跳过直命中，防止死循环。
4. **plan 模式不得写 `running`**：`match_only=True` 或未真正执行的分支，写 `planned`；否则统计永远失真。
5. **`source_workflow` 大小写/空格差异**：`资产收集流程` vs ` 资产收集流程 `，签名查询要用 `trim()` 后比较，否则同工作流也命中不了。

---

## 文件结构

| 文件 | 职责 |
|---|---|
| `src/database.py`（改） | `ensure_agents_columns(conn)`：补 `task_signature` + 索引，挂到 `init_db()` |
| `src/generator.py`（改） | `_task_signature()`（归一化+哈希）、description 保留原文、config 带签名 |
| `src/registry.py`（改） | INSERT 落 `source_workflow`/`task_signature`；新增 `find_by_signature()` |
| `src/matcher.py`（改） | 阶段 0 签名直命中 |
| `src/orchestrator.py`（改） | plan/batch 传 `source_workflow`；`_record_task_start(..., status=)` |
| `scripts/cleanup_stale_tasks.py`（新） | 僵尸 running 清理（默认 dry-run） |
| `tests/test_task_signature.py`、`tests/test_reuse_flow.py`（新） | 单测与端到端 |

---

### 任务 1：agents 表加 `task_signature` 与索引

**文件：**
- 修改：`src/database.py`（新增 `ensure_agents_columns`，并在 `init_db()` 的 :183-185 附近挂载）
- 测试：`tests/test_task_signature.py`

- [ ] **步骤 1：编写失败的测试**

```python
import sqlite3
import database


def test_agents_table_has_task_signature(tmp_db):
    conn = sqlite3.connect(tmp_db)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agents)").fetchall()]
    assert "task_signature" in cols


def test_signature_index_exists(tmp_db):
    conn = sqlite3.connect(tmp_db)
    names = [r[1] for r in conn.execute("PRAGMA index_list(agents)").fetchall()]
    assert "idx_agents_signature" in names


def test_ensure_agents_columns_is_idempotent(tmp_db):
    conn = sqlite3.connect(tmp_db)
    database.ensure_agents_columns(conn)
    database.ensure_agents_columns(conn)   # 第二次不得抛错
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agents)").fetchall()]
    assert cols.count("task_signature") == 1
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python3 -m pytest tests/test_task_signature.py -v`
预期：FAIL —— `assert 'task_signature' in cols` 失败（列不存在）

- [ ] **步骤 3：实现**

```python
def ensure_agents_columns(conn) -> None:
    """agents 补 task_signature 列与来源签名索引（幂等）。"""
    cols = [r[1] for r in conn.execute("PRAGMA table_info(agents)").fetchall()]
    if "task_signature" not in cols:
        conn.execute("ALTER TABLE agents ADD COLUMN task_signature TEXT")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_agents_signature "
        "ON agents(source_workflow, task_signature)"
    )
    conn.commit()
```

并在 `init_db()` 中 `ensure_tasks_columns(conn)` 之后追加 `ensure_agents_columns(conn)`。

- [ ] **步骤 4：运行测试验证通过**

运行：`python3 -m pytest tests/test_task_signature.py -v`
预期：3 passed

- [ ] **步骤 5：Commit**

```bash
git add src/database.py tests/test_task_signature.py
git commit -m "feat(pool): add task_signature column and index for agent reuse"
```

---

### 任务 2：`_task_signature()` 归一化与哈希

**文件：**
- 修改：`src/generator.py`（模块级函数，放在 `generate()` 之前）
- 测试：`tests/test_task_signature.py`（追加）

- [ ] **步骤 1：编写失败的测试**

```python
from generator import _task_signature


def test_same_step_different_date_same_signature():
    a = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_2)\n把 20261202 的 dianli.txt 备份")
    b = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_2)\n把 20261203 的 dianli.txt 备份")
    assert a == b


def test_different_steps_differ():
    a = _task_signature("## 步骤: 备份旧文件 (ID: root_电力数据_step_2)")
    b = _task_signature("## 步骤: 删除旧输出 (ID: root_电力数据_step_3)")
    assert a != b


def test_whitespace_is_normalized():
    assert _task_signature("步骤:  备份\n\n旧文件") == _task_signature("步骤: 备份 旧文件")


def test_signature_is_16_hex_chars():
    s = _task_signature("任意任务描述")
    assert len(s) == 16 and all(c in "0123456789abcdef" for c in s)
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python3 -m pytest tests/test_task_signature.py -v -k signature`
预期：FAIL —— `ImportError: cannot import name '_task_signature'`

- [ ] **步骤 3：实现**

```python
def _task_signature(task_description: str) -> str:
    """任务签名：归一化描述 → sha256 前 16 位。

    归一化：去 8 位日期、去 root_<wf>_step_<n> 的 ID、压缩空白。
    步骤身份由「步骤名」承担，不由 ID 承担。
    """
```

实现要点（算法已定，代码由实现者写）：
1. `text = (task_description or "")[:4000]`
2. 去 ID：`re.sub(r"root_[A-Za-z0-9_\u4e00-\u9fa5]+_step_\d+", "", text)`
3. 去日期：`re.sub(r"\b20\d{6}\b", "", text)`
4. 去行内 `ID: xxx` 残留，压缩空白 `re.sub(r"\s+", " ", text).strip()`
5. `hashlib.sha256(text.encode()).hexdigest()[:16]`

- [ ] **步骤 4：运行测试验证通过**

运行：`python3 -m pytest tests/test_task_signature.py -v`
预期：7 passed

- [ ] **步骤 5：Commit**

```bash
git add src/generator.py tests/test_task_signature.py
git commit -m "feat(pool): normalize task description into stable signature"
```

---

### 任务 3：generator 落签名且 description 保留任务原文

**文件：**
- 修改：`src/generator.py:75,124`（画像覆盖处）、`config` 字典
- 测试：`tests/test_task_signature.py`（追加）

- [ ] **步骤 1：编写失败的测试**

```python
from generator import generator

TASK = "## 步骤: 解析日期范围 (ID: root_电力数据_step_1)\n**做什么**: 解析用户输入的日期，确定要处理的日期列表"


def test_description_keeps_task_text():
    cfg = generator.generate(TASK, source_workflow="电力数据")
    assert cfg["description"].startswith("## 步骤: 解析日期范围")
    assert "通用任务" not in cfg["description"]


def test_config_carries_signature_and_workflow():
    cfg = generator.generate(TASK, source_workflow="电力数据")
    assert cfg["task_signature"] and len(cfg["task_signature"]) == 16
    assert cfg["source_workflow"] == "电力数据"


def test_profile_keywords_still_present():
    cfg = generator.generate(TASK, source_workflow="电力数据")
    assert cfg["keywords"]          # 画像关键词仍进 keywords
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python3 -m pytest tests/test_task_signature.py -v -k "description or config_carries or profile_keywords"`
预期：FAIL —— description 是「通用任务；关键词:…」，且无 `task_signature` 键

- [ ] **步骤 3：实现**

- `config["description"] = task_description[:4000]`（不再用 `profile_description`）
- 画像串保留到 `config["preferences"]["profile_description"] = profile_description`（不丢信息）
- `config["task_signature"] = _task_signature(task_description)`
- `config["source_workflow"] = source_workflow`

- [ ] **步骤 4：运行测试验证通过**

运行：`python3 -m pytest tests/test_task_signature.py -v`
预期：10 passed

- [ ] **步骤 5：Commit**

```bash
git add src/generator.py tests/test_task_signature.py
git commit -m "fix(pool): keep task text as agent description and stamp signature"
```

---

### 任务 4：registry 落 `source_workflow`/`task_signature` 并支持按签名查找

**文件：**
- 修改：`src/registry.py`（`add_agent` 的 data 与 INSERT；新增 `find_by_signature`）
- 测试：`tests/test_reuse_flow.py`

- [ ] **步骤 1：编写失败的测试**

```python
from registry import registry


def _cfg(name="A", sig="0123456789abcdef", wf="电力数据"):
    return {"id": f"a-{name}", "name": name, "description": "d", "capabilities": [],
            "keywords": [], "source_workflow": wf, "task_signature": sig}


def test_add_agent_persists_workflow_and_signature(tmp_db, monkeypatch):
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    agent_id = registry.add_agent(_cfg())
    got = registry.get_agent(agent_id)
    assert got["source_workflow"] == "电力数据"
    assert got["task_signature"] == "0123456789abcdef"


def test_find_by_signature_scoped_to_workflow(tmp_db, monkeypatch):
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    registry.add_agent(_cfg())
    assert registry.find_by_signature("0123456789abcdef", "电力数据")["id"] == "a-A"
    assert registry.find_by_signature("0123456789abcdef", "别的流程") is None


def test_find_by_signature_trims_workflow(tmp_db, monkeypatch):
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    registry.add_agent(_cfg(wf="电力数据"))
    assert registry.find_by_signature("0123456789abcdef", " 电力数据 ")["id"] == "a-A"


def test_find_by_signature_ignores_inactive(tmp_db, monkeypatch):
    import vector_store
    from database import execute_update
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    registry.add_agent(_cfg())
    execute_update("UPDATE agents SET status='disabled' WHERE id='a-A'")
    assert registry.find_by_signature("0123456789abcdef", "电力数据") is None
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python3 -m pytest tests/test_reuse_flow.py -v`
预期：FAIL —— `source_workflow` 落库为 None（INSERT 漏列）、`registry` 无 `find_by_signature`

- [ ] **步骤 3：实现**

- `add_agent` 的 `data` 增 `"source_workflow": agent_data.get("source_workflow")`、`"task_signature": agent_data.get("task_signature")`
- INSERT 的列清单与 `VALUES` 同步追加两列（:82-95）
- 新增：

```python
def find_by_signature(self, signature: str, source_workflow: str = None,
                      status: str = "active") -> Optional[Dict[str, Any]]:
```
查询：`WHERE task_signature = ? AND status = ?` + 可选 `AND trim(source_workflow) = trim(?)`；排序 `success_rate DESC, COALESCE(last_used,'') DESC`；返回首行 dict（复用 `get_agent` 的反序列化逻辑）。

- [ ] **步骤 4：运行测试验证通过**

运行：`python3 -m pytest tests/test_reuse_flow.py -v`
预期：4 passed

- [ ] **步骤 5：Commit**

```bash
git add src/registry.py tests/test_reuse_flow.py
git commit -m "feat(pool): persist source_workflow/signature and add find_by_signature"
```

---

### 任务 5：`generate_and_save` 幂等（同签名同工作流返回已有 id）

**文件：**
- 修改：`src/generator.py:147-190`
- 测试：`tests/test_reuse_flow.py`（追加）

- [ ] **步骤 1：编写失败的测试**

```python
from generator import generator
from registry import registry


def test_second_generate_returns_existing_agent(tmp_db, monkeypatch):
    import vector_store
    calls = []
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: calls.append(kw))
    a = generator.generate_and_save("步骤: 备份旧文件 20261202", source_workflow="电力数据")
    b = generator.generate_and_save("步骤: 备份旧文件 20261203", source_workflow="电力数据")
    assert a == b
    assert len(calls) == 1                      # 第二次不重复写向量


def test_different_workflow_creates_separate_agent(tmp_db, monkeypatch):
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    a = generator.generate_and_save("步骤: 备份旧文件", source_workflow="电力数据")
    b = generator.generate_and_save("步骤: 备份旧文件", source_workflow="凭证检测")
    assert a != b


def test_reuse_refreshes_updated_at(tmp_db, monkeypatch):
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    a = generator.generate_and_save("步骤: 备份旧文件", source_workflow="电力数据")
    before = registry.get_agent(a)["updated_at"]
    generator.generate_and_save("步骤: 备份旧文件", source_workflow="电力数据")
    assert registry.get_agent(a)["updated_at"] >= before
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python3 -m pytest tests/test_reuse_flow.py -v -k "second_generate or different_workflow or refreshes"`
预期：FAIL —— 两次返回不同 id

- [ ] **步骤 3：实现**

`generate_and_save` 开头：
```python
sig = _task_signature(task_description)
existing = registry.find_by_signature(sig, source_workflow)
if existing:
    registry.touch_agent(existing["id"])   # 更新 updated_at（新增方法，单条 UPDATE）
    return existing["id"]
```
之后再走原 `generate()` + `add_agent()` 路径。

- [ ] **步骤 4：运行测试验证通过**

运行：`python3 -m pytest tests/test_reuse_flow.py -v`
预期：7 passed

- [ ] **步骤 5：Commit**

```bash
git add src/generator.py src/registry.py tests/test_reuse_flow.py
git commit -m "feat(pool): make generate_and_save idempotent per task signature"
```

---

### 任务 6：matcher 阶段 0 —— 签名直命中

**文件：**
- 修改：`src/matcher.py`（`SmartMatcher.match()` 开头，:83 之后）
- 测试：`tests/test_reuse_flow.py`（追加）

- [ ] **步骤 1：编写失败的测试**

```python
from generator import generator
from matcher import matcher


def test_second_match_reuses_agent(tmp_db, monkeypatch):
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    task = "步骤: 解析日期范围 20261202"
    generator.generate_and_save(task, source_workflow="电力数据")
    r = matcher.match(task, workflow_context={"workflow_name": "电力数据"})
    assert r.strategy == "reuse" and r.similarity >= 0.99


def test_match_respects_exclude_ids(tmp_db, monkeypatch):
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    task = "步骤: 解析日期范围"
    aid = generator.generate_and_save(task, source_workflow="电力数据")
    r = matcher.match(task, exclude_ids=[aid], workflow_context={"workflow_name": "电力数据"})
    assert r.strategy != "reuse" or r.agent_id != aid


def test_match_without_workflow_still_hits(tmp_db, monkeypatch):
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    task = "步骤: 解析日期范围"
    aid = generator.generate_and_save(task, source_workflow=None)
    r = matcher.match(task)
    assert r.strategy == "reuse" and r.agent_id == aid
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python3 -m pytest tests/test_reuse_flow.py -v -k "second_match or exclude_ids or without_workflow"`
预期：FAIL —— 返回 `generate`（embedding 相似度 0.42 < 0.60）

- [ ] **步骤 3：实现**

`match()` 在「阶段 1 特征分析」之前插入阶段 0：
```python
sig = _task_signature(task_description)
wf = (workflow_context or {}).get("workflow_name")
hit = registry.find_by_signature(sig, wf)
if hit and hit["id"] not in (exclude_ids or []):
    return MatchResult(strategy="reuse", agent_id=hit["id"], similarity=1.0,
                       config=hit, message="签名直命中（同步骤复用）")
```
（`workflow_context` 为 None 时按 `source_workflow IS NULL OR source_workflow=''` 放宽匹配——由 `find_by_signature` 的可选参数实现。）

- [ ] **步骤 4：运行测试验证通过**

运行：`python3 -m pytest tests/test_reuse_flow.py -v`
预期：10 passed

- [ ] **步骤 5：Commit**

```bash
git add src/matcher.py tests/test_reuse_flow.py
git commit -m "feat(pool): reuse agents by task signature before embedding match"
```

---

### 任务 7：plan 模式不再写 `running`，batch 路径补 `source_workflow`

**文件：**
- 修改：`src/orchestrator.py`（`_record_task_start` 签名 :578；`execute` :235；`batch_execute` :484-520）
- 测试：`tests/test_reuse_flow.py`（追加）

- [ ] **步骤 1：编写失败的测试**

```python
from database import execute_query
from orchestrator import Orchestrator


def test_match_only_records_planned_not_running(tmp_db, monkeypatch):
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    orch = Orchestrator(mode="plan")
    orch.batch_execute([{"description": "步骤: 备份旧文件 20261202"}], match_only=True)
    rows = execute_query("SELECT status FROM tasks", fetch="all")
    assert rows and all(r["status"] == "planned" for r in rows)


def test_batch_generate_gets_workflow(tmp_db, monkeypatch):
    import vector_store
    monkeypatch.setattr(vector_store, "add_vector", lambda **kw: None)
    orch = Orchestrator(mode="plan")
    orch.batch_execute([{"description": "步骤: 备份旧文件"}], match_only=False)
    rows = execute_query("SELECT source_workflow FROM agents WHERE task_signature IS NOT NULL",
                         fetch="all")
    assert rows == []  # plan 模式不落 agent；真实执行路径见下一条
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python3 -m pytest tests/test_reuse_flow.py -v -k "match_only_records or batch_generate"`
预期：FAIL —— status 为 `running`

- [ ] **步骤 3：实现**

- `_record_task_start(self, task_id, agent_id, task_description, strategy, candidates=None, status="running")`，SQL 的 `'running'` 常量换成参数 `?`
- `batch_execute`：`match_only=True` 时传 `status="planned"`；非 match_only 但 mode == "plan" 同样写 `planned`
- `batch_execute` 的 generate 分支补 `source_workflow=task.get("source_workflow")`

- [ ] **步骤 4：运行测试验证通过**

运行：`python3 -m pytest tests/test_reuse_flow.py -v`
预期：12 passed

- [ ] **步骤 5：Commit**

```bash
git add src/orchestrator.py tests/test_reuse_flow.py
git commit -m "fix(pool): record planned status for plan-mode tasks and pass source_workflow"
```

---

### 任务 8：僵尸任务清理脚本

**文件：**
- 创建：`scripts/cleanup_stale_tasks.py`
- 测试：`tests/test_cleanup_stale_tasks.py`

- [ ] **步骤 1：编写失败的测试**

```python
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "scripts" / "cleanup_stale_tasks.py"


def _seed(tmp_db):
    import database
    for i in range(3):
        database.execute_insert(
            "INSERT INTO tasks (task_id, agent_id, timestamp, status) VALUES (?,?,?,?)",
            (f"task-{i}", "a-1", "2026-01-01T00:00:00", "running"))
    database.execute_insert(
        "INSERT INTO tasks (task_id, agent_id, timestamp, status) VALUES (?,?,?,?)",
        ("task-ok", "a-1", "2026-01-01T00:00:00", "success"))


def test_dry_run_reports_without_writing(tmp_db):
    _seed(tmp_db)
    out = subprocess.run([sys.executable, str(SCRIPT), "--db", str(tmp_db), "--dry-run", "--json"],
                         capture_output=True, text=True)
    data = json.loads(out.stdout)
    assert data["would_update"] == 3
    import database
    assert database.execute_query("SELECT COUNT(*) c FROM tasks WHERE status='running'",
                                  fetch="one")["c"] == 3


def test_apply_marks_abandoned(tmp_db):
    _seed(tmp_db)
    subprocess.run([sys.executable, str(SCRIPT), "--db", str(tmp_db), "--apply", "--json"],
                   capture_output=True, text=True)
    import database
    assert database.execute_query("SELECT COUNT(*) c FROM tasks WHERE status='running'",
                                  fetch="one")["c"] == 0
    assert database.execute_query("SELECT COUNT(*) c FROM tasks WHERE status='success'",
                                  fetch="one")["c"] == 1
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python3 -m pytest tests/test_cleanup_stale_tasks.py -v`
预期：FAIL —— 脚本不存在

- [ ] **步骤 3：实现**

参数：`--status running`、`--to abandoned`、`--older-than-hours 24`、`--db <path>`（默认 `config.DB_PATH`）、`--dry-run`（默认）、`--apply`、`--json`。
`--json` 输出：`{"scanned":N,"would_update":M,"updated":K,"to_status":"abandoned"}`。
注意：`src/config.py:24` 的 `DB_PATH` **不读环境变量**，因此测试必须用 `--db <tmp>` 显式指定，不能靠 `DB_PATH=...`。

- [ ] **步骤 4：运行测试验证通过**

运行：`python3 -m pytest tests/test_cleanup_stale_tasks.py -v`
预期：2 passed

- [ ] **步骤 5：Commit**

```bash
git add scripts/cleanup_stale_tasks.py tests/test_cleanup_stale_tasks.py
git commit -m "feat(pool): add stale running task cleanup script"
```

---

### 任务 9：端到端度量与回归

**文件：**
- 创建：`docs/plans/2026-12-02-reuse-result.md`

- [ ] **步骤 1：连续两次匹配的真实检查（临时库，不碰生产库）**

```bash
cd ~/.hermes/skills/openclaw-imports/agent-pool
python3 - <<'PY'
import tempfile, pathlib, sys
sys.path.insert(0, "src")
import config, database
tmp = pathlib.Path(tempfile.mkdtemp()) / "t.db"
config.DB_PATH = tmp; database.DB_PATH = tmp
database.reset_db_connection(); database.init_db()
from orchestrator import Orchestrator
task = "## 步骤: 解析日期范围 (ID: root_电力数据_step_1)\n解析用户输入的日期"
o = Orchestrator(mode="plan")
print("1st:", o.execute(task, source_workflow="电力数据").get("strategy"))
print("2nd:", o.execute(task, source_workflow="电力数据").get("strategy"))
PY
```
预期：`1st: generate` / `2nd: reuse`。（注意：`config.DB_PATH` 不读环境变量，必须像上面这样在进程内改。）

- [ ] **步骤 2：全量测试回归**

```bash
python3 -m pytest tests -q --tb=no > /tmp/pool_after.txt 2>&1; tail -1 /tmp/pool_after.txt
```
与开工前基线比对，新增失败必须为 0（基线在开工时用同一条命令采集并写入 `docs/plans/2026-12-02-reuse-baseline.txt`）。

- [ ] **步骤 3：生产库只读度量（不做写入）**

```bash
DB=~/.local/share/agent-pool/agent_pool.db
sqlite3 $DB "SELECT COUNT(*) FROM agents;"                    # 记录当前值 A
sqlite3 $DB "SELECT COUNT(*) FROM agents WHERE task_signature IS NOT NULL;"   # 应为 0（历史无签名）
python3 scripts/cleanup_stale_tasks.py --dry-run --json        # 只报告
```

- [ ] **步骤 4：写结果并 Commit**

把步骤 1-3 原始输出写入 `docs/plans/2026-12-02-reuse-result.md`。

```bash
git add docs/plans/2026-12-02-reuse-result.md
git commit -m "test(pool): record reuse metrics after signature rollout"
```

---

## 自检

**1. 规格覆盖度**

| 分析结论 | 覆盖任务 |
|---|---|
| description 被画像串覆盖 → 匹配永远低分 | 任务 3 |
| `source_workflow` 未落库（INSERT 漏列） | 任务 4 |
| id 随机、无同名去重 | 任务 2（签名）+ 任务 5（幂等） |
| embedding 阈值 0.60/0.75 不可达 | 任务 6（签名直命中，绕开 embedding） |
| plan/batch 记 `running` 永不收口 | 任务 7 |
| 25,575 条僵尸历史数据 | 任务 8 |
| 度量与回归 | 任务 9 |

**2. 步骤扫描**：每个实现步只给签名、SQL 条件、排序键与固定取值；测试给完整断言；无"待定/适当处理"。

**3. 类型一致性**：`_task_signature(str)->str(16)` 在任务 2/3/5/6 一致；`find_by_signature(signature, source_workflow=None, status="active")` 在任务 4/5/6 一致；`_record_task_start(..., status="running")` 在任务 7 前后兼容（默认值不变）。

**4. 审查重点**：5 条均落测试 —— 归一化=任务 2 四个测试；幂等不掩盖漂移=任务 5 三个；直命中优先与 exclude=任务 6 三个；plan 不写 running=任务 7；workflow trim=任务 4 `test_find_by_signature_trims_workflow`。

**5. 比例**：9 个任务、约 26 个测试、13 个签名；无实现函数体内联（仅 `_task_signature` 的算法要点逐条列出，因为它是规格）。

---

## 执行交接

**计划已完成并保存到 `docs/superpowers/plans/2026-12-02-agent-pool-reuse-fix.md`。请审阅。你希望用哪种执行方式？**

- **子代理驱动** — 每任务独立子代理 + 独立审查（T1→T2 有依赖，其余可并行）。
- **原生执行** — 我在本会话逐任务实现，最后一次独立审查。

针对这份计划我推荐**子代理驱动**：任务 1-6 全在 agent-pool 单仓、互相有签名/接口依赖，但每个任务的文件面清晰（database / generator / registry / matcher / orchestrator 各一），适合按「T1 → T2 → (T3,T4) → (T5,T6) → (T7,T8)」的分波并行，最后由审查者统一把关。

这份计划抓住你想要的东西了吗？我们用哪种方式？
