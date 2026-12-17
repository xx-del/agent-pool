# Embedding 可靠性与匹配超时预算 修复计划

> **面向 AI 代理的工作者：** 必需子技能：使用 subagent-driven-development（推荐）或 executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 消除 agent-pool 匹配链路的两类路由丢失（冷模型加载超时 fail-open、超长描述崩溃 RC=1），使 delegate_task 的 `[agent-pool]` 路由注入在稀疏调用与超长任务场景下接近 100% 成功。

**架构：** 源头治理在 `embedding.get_embedding()`——Ollama 调用带 `keep_alive=-1`（模型常驻，消灭 2.1s 冷加载）+ 发送前截断超长 prompt（消灭 2048 token 上限 500 崩溃）；兜底在 matcher 回退链（异常置空走 generate 而非崩溃）与 router 子进程预算（3s→8s）。四层各自独立可测，任何一层失效仍保留 fail-open 不阻断 delegate。

**技术栈：** Python 3.14、pytest、ollama python lib（`embeddings(model, prompt, options, keep_alive)` 签名已实测确认支持 keep_alive）、SQLite（agents.db 248MB live 库，测试用 tmp_db fixture 隔离）。

**规格：** 无独立规格文档。规格 = 2026-12-16 会话根因分析，全部数据为当日实测：

- 失败模式 A（超时丢路由）：Ollama `nomic-embed-text` 默认 keep_alive 5 分钟，稀疏调用时段模型卸载 → 匹配首个 embedding 触发 2.1s 冷加载（实测 `/api/embeddings` 首调 2.115s、二调 0.047s）→ CLI 总耗时贴线 3s 被击穿 → `pre hook 异常 fail-open` 不注入路由块。当日 9 次超时全在稀疏段（03:14/05:43/09:21–10:42），29 次成功全在密集段（11:04–12:29），占当日 delegate 约 24%。
- 失败模式 B（超长崩溃丢路由）：任务描述 >2048 token（工作流步骤 goal 实测 14KB）→ Ollama 返回 500 `the input length exceeds the context length` → 增强搜索被 catch 但回退描述搜索无 catch → CLI 崩溃 RC=1 无 plan JSON → router fail-open 丢路由。已实测复现（RC=1，traceback 落 `ollama._types.ResponseError`）。
- 失败模式 C（后端不可用）：Ollama 挂/500 时回退描述搜索异常直接炸穿 `matcher.match`（实测 `RAISES RuntimeError`），整条匹配链崩溃而非降级 generate。
- 期望行为：A、B、C 三种输入下 CLI 都在预算内返回合法 plan（策略可为 generate），router 注入 `[agent-pool]` 块成功。

## 全局约束

- `CLI_TIMEOUT_S = 8`（`agent-pool-router/__init__.py:13`；实测冷路径 2.1s+匹配 0.9s+启动 0.11s ≈3s 贴线，8s ≈ 2 倍余量）
- `plugin.yaml` 的 `cli_timeout_s` default 同步改为 8（实测该 yaml default 不参与运行时生效，生效链 = 代码常量 → `_read_cfg` default；改 yaml 纯为文档一致，禁止误以为改 yaml 即生效）
- Ollama 调用必须带 `keep_alive=-1`（模型常驻；Ollama 重启后首调仍冷，由 8s 预算兜底）
- 发送 prompt 截断为 `EMBEDDING_MAX_QUERY_CHARS = 1000` 字符，常量定义在 `config.py`（紧邻 `EMBEDDING_MODEL`）。取值依据：nomic-embed-text 官方上下文 2048 token，中文经 cl100k ≈1.5 token/字 → 1000 字 ≈1500 token < 2048（**禁止用大输入实测探测模型上限**，此为既有规则）
- 缓存语义不变：cache key 仍基于完整原文本（`generate_cache_key(text)` 不动），截断只发生在发送层
- 不得改动 dispatch-only / feedback / complete-task 闭环逻辑；不得做历史 running 数据清理
- 测试命令：agent-pool 侧 `cd /home/kali/.hermes/skills/openclaw-imports/agent-pool && python3 -m pytest tests/<文件> -v`；router 侧 `cd /home/kali/.hermes/plugins/agent-pool-router && python3 -m pytest tests/ -v`
- commit 用中文 conventional commit，沿用两仓库历史风格（`fix(pool):` / `fix(router):` / `test(...)`）
- 任务 1 与任务 2 改同一文件 `embedding.py`，必须串行；任务 3（`matcher.py`）、任务 4（router 仓库）与之无文件冲突，可并行

## 审查重点（Review Focus）

1. **Ollama 完全不可用**（服务挂、连接拒绝、或 500）——正常人期待：匹配降级为 generate、CLI 仍快速返回合法 plan，而不是崩溃 RC=1 丢路由。→ 任务 3 测试 `test_match_returns_generate_when_embedding_backend_down`。
2. **超长任务描述**（工作流步骤 goal，14KB 实测）——正常人期待：截断后正常出 plan，不再 500 崩溃。→ 任务 2 测试 `test_long_prompt_truncated_before_send` + 任务 5 步骤 3 真实 14KB 验证。
3. **稀疏调用时段冷模型加载**（2.1s 实测）——正常人期待：不超预算、路由注入成功。→ 任务 4 测试 `test_slow_cli_within_budget_still_injects` + 任务 5 步骤 1–2 冷启动实测。
4. **截断污染缓存语义**——正常人期待：同一文本的 cache key 与截断前一致、缓存命中不重复调 API。→ 任务 2 测试 `test_cache_key_derived_from_full_text`、任务 1 测试 `test_cache_hit_skips_api_call`。
5. **keep_alive 影响面**——正常人期待：缓存命中路径完全不触网（无 keep_alive 副作用），仅真实 API 调用携带 `keep_alive=-1`。→ 任务 1 两个测试共同覆盖。

## 文件结构

- 修改：`/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/embedding.py` —— get_embedding 发送层（keep_alive + 截断）
- 修改：`/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/config.py` —— 新增 `EMBEDDING_MAX_QUERY_CHARS = 1000`
- 修改：`/home/kali/.hermes/skills/openclaw-imports/agent-pool/src/matcher.py:472-476` —— 回退描述搜索调用点异常兜底
- 修改：`/home/kali/.hermes/plugins/agent-pool-router/__init__.py:13` —— `CLI_TIMEOUT_S` 3→8
- 修改：`/home/kali/.hermes/plugins/agent-pool-router/plugin.yaml` —— `cli_timeout_s` default 10→8
- 创建：`/home/kali/.hermes/skills/openclaw-imports/agent-pool/tests/test_embedding_reliability.py` —— 任务 1、2 的测试
- 创建：`/home/kali/.hermes/skills/openclaw-imports/agent-pool/tests/test_match_fallback_resilience.py` —— 任务 3 的测试
- 创建：`/home/kali/.hermes/plugins/agent-pool-router/tests/test_timeout_budget.py` —— 任务 4 的测试

---

### 任务 1：get_embedding 携带 keep_alive=-1（消灭冷加载）

**文件：**
- 修改：`src/embedding.py`（`get_embedding()` 内 `client.embeddings(...)` 调用处，约 line 122）
- 测试：`tests/test_embedding_reliability.py`（新建）

- [ ] **步骤 1：编写失败的测试**

新建 `tests/test_embedding_reliability.py`：

```python
"""get_embedding 可靠性：keep_alive 常驻 + 超长截断（2026-12-16 计划任务 1/2）。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import embedding as embedding_mod


class FakeOllama:
    def __init__(self):
        self.calls = []

    def embeddings(self, **kwargs):
        self.calls.append(kwargs)
        return {"embedding": [0.1] * 768}


@pytest.fixture()
def fake_ollama(monkeypatch):
    fake = FakeOllama()
    monkeypatch.setattr(embedding_mod, "get_ollama_client", lambda: fake)
    return fake


def test_embedding_call_passes_keep_alive_negative_one(fake_ollama):
    embedding_mod.get_embedding("检测弱口令", use_cache=False)
    assert len(fake_ollama.calls) == 1
    assert fake_ollama.calls[0]["keep_alive"] == -1


def test_cache_hit_skips_api_call(tmp_db, fake_ollama):
    embedding_mod.get_embedding("缓存命中测试文本", use_cache=True)
    calls_after_first = len(fake_ollama.calls)
    embedding_mod.get_embedding("缓存命中测试文本", use_cache=True)
    assert len(fake_ollama.calls) == calls_after_first
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd /home/kali/.hermes/skills/openclaw-imports/agent-pool && python3 -m pytest tests/test_embedding_reliability.py -v`
预期：`test_embedding_call_passes_keep_alive_negative_one` FAIL（`KeyError: 'keep_alive'`），`test_cache_hit_skips_api_call` PASS（防回归基线）

- [ ] **步骤 3：实现 keep_alive**

`src/embedding.py` 的 `get_embedding()`：`client.embeddings(...)` 调用增加关键字参数 `keep_alive=-1`。签名已实测确认：`embeddings(model, prompt, options, keep_alive)`。缓存命中提前 return 的路径不动。

- [ ] **步骤 4：运行测试验证通过**

运行：同步骤 2
预期：2 passed

- [ ] **步骤 5：Commit**

```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool
git add src/embedding.py tests/test_embedding_reliability.py
git commit -m "fix(pool): embedding 调用带 keep_alive=-1 模型常驻，消灭稀疏时段 2.1s 冷加载击穿 3s 预算"
```

---

### 任务 2：超长 prompt 发送前截断（消灭 2048 token 上限 500）

**文件：**
- 修改：`src/config.py`（`EMBEDDING_MODEL` 定义处，约 line 58）
- 修改：`src/embedding.py`（`get_embedding()` 发送层；import config 处补新常量）
- 测试：`tests/test_embedding_reliability.py`（任务 1 已建，追加）

- [ ] **步骤 1：编写失败的测试**

在 `tests/test_embedding_reliability.py` 追加：

```python
def test_long_prompt_truncated_before_send(fake_ollama):
    embedding_mod.get_embedding("分析以下资产并分类。" * 1000, use_cache=False)
    assert len(fake_ollama.calls[0]["prompt"]) == 1000


def test_cache_key_derived_from_full_text(tmp_db, fake_ollama):
    text = "长任务描述" * 800
    embedding_mod.get_embedding(text, use_cache=True)
    assert len(fake_ollama.calls[0]["prompt"]) == 1000
    cached = embedding_mod.get_embedding_from_cache(embedding_mod.generate_cache_key(text))
    assert cached is not None
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd /home/kali/.hermes/skills/openclaw-imports/agent-pool && python3 -m pytest tests/test_embedding_reliability.py -v`
预期：`test_long_prompt_truncated_before_send` FAIL（发送长度 9000 ≠ 1000）；`test_cache_key_derived_from_full_text` FAIL（同一原因，第一条断言即中止——此时 cache key 尚未被污染，第二条断言留待实现后验证）

- [ ] **步骤 3：实现截断**

`src/config.py` 在 `EMBEDDING_MODEL = "nomic-embed-text"` 下一行新增：

```python
EMBEDDING_MAX_QUERY_CHARS = 1000  # 发送前截断；nomic 2048 token 上限，中文≈1.5 token/字
```

`src/embedding.py`：import config 处补 `EMBEDDING_MAX_QUERY_CHARS`；`get_embedding()` 构造 `client.embeddings(...)` 调用时，`prompt` 实参替换为对该文本按常量截断后的字符串。**`generate_cache_key(text)` 与缓存读写仍使用完整 `text`，截断只发生在发送层。**

- [ ] **步骤 4：运行测试验证通过**

运行：同步骤 2
预期：4 passed（任务 1 两条 + 任务 2 两条）

- [ ] **步骤 5：Commit**

```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool
git add src/config.py src/embedding.py tests/test_embedding_reliability.py
git commit -m "fix(pool): embedding 发送层截断 1000 字符，消灭超长任务描述 2048 token 上限 500 崩溃"
```

---

### 任务 3：matcher 回退链异常兜底（后端不可用降级 generate 而非崩溃）

**文件：**
- 修改：`src/matcher.py`（`SmartMatcher.match()` 内回退描述搜索调用点，约 line 472-476）
- 测试：`tests/test_match_fallback_resilience.py`（新建）

- [ ] **步骤 1：编写失败的测试**

新建 `tests/test_match_fallback_resilience.py`（`tmp_db` fixture 来自现有 conftest，会隔离 DB）：

```python
"""回退链韧性：embedding 后端不可用时 match 降级 generate 而非抛异常。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import matcher as matcher_mod


def _kill_both(*args, **kwargs):
    raise RuntimeError("embedding backend down")


def test_match_returns_generate_when_embedding_backend_down(tmp_db, monkeypatch):
    monkeypatch.setattr(matcher_mod.enhanced_search, "search_comprehensive", _kill_both)
    monkeypatch.setattr(matcher_mod.vector_store, "search_by_description", _kill_both)
    result = matcher_mod.matcher.match("测试任务：验证回退链兜底", [])
    assert result.strategy == "generate"
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd /home/kali/.hermes/skills/openclaw-imports/agent-pool && python3 -m pytest tests/test_match_fallback_resilience.py -v`
预期：FAIL，`RuntimeError: embedding backend down`（已实测复现：异常从回退描述搜索调用点直接抛出）

- [ ] **步骤 3：实现兜底**

`src/matcher.py` `SmartMatcher.match()` 中「回退到描述搜索」的 `_fallback_description_search(...)` 调用点：捕获该调用抛出的任意异常，记入 logger.error 并把结果置为空列表，继续走既有「无候选 → 相似度过低 → generate」路径。**只包这一个调用点**，不扩大到 match 整体（增强搜索的既有 catch，line 458-469，保持不动）。

- [ ] **步骤 4：运行测试验证通过**

运行：同步骤 2
预期：PASS，`strategy == generate`（已预验证：兜底后路径输出 `没有找到匹配的 Agent，将生成新 Agent`）

- [ ] **步骤 5：回归确认既有 matcher 测试不破**

运行：`cd /home/kali/.hermes/skills/openclaw-imports/agent-pool && python3 -m pytest tests/test_match_only.py tests/test_match_signature.py -v`
预期：全 PASS

- [ ] **步骤 6：Commit**

```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool
git add src/matcher.py tests/test_match_fallback_resilience.py
git commit -m "fix(pool): 回退描述搜索异常兜底降级 generate，Ollama 不可用不再炸穿 match"
```

---

### 任务 4：router 子进程预算 3s→8s（冷路径不再击穿）

**文件：**
- 修改：`/home/kali/.hermes/plugins/agent-pool-router/__init__.py:13`
- 修改：`/home/kali/.hermes/plugins/agent-pool-router/plugin.yaml`（`config.cli_timeout_s.default`）
- 测试：`tests/test_timeout_budget.py`（新建，位于 router 仓库）

- [ ] **步骤 1：编写失败的测试**

新建 `/home/kali/.hermes/plugins/agent-pool-router/tests/test_timeout_budget.py`：

```python
"""子进程超时预算：8s 内慢 CLI 必须注入路由，超预算 fail-open。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import agent_pool_router as router


@pytest.fixture(autouse=True)
def _clear_match_cache():
    router._match_cache.clear()
    yield
    router._match_cache.clear()


def _write_fake_cli(tmp_path, delay_s):
    fake = tmp_path / "fake_cli.py"
    fake.write_text(
        "import time, json\n"
        f"time.sleep({delay_s})\n"
        "print(json.dumps({'plans': [{'task_id': 'task-slow-0', "
        "'agent_id': 'a1', 'strategy': 'reuse', 'description': 'd'}]}))\n",
        encoding="utf-8",
    )
    return str(fake)


def test_cli_timeout_budget_is_eight_seconds():
    assert router.CLI_TIMEOUT_S == 8


def test_slow_cli_within_budget_still_injects(tmp_path, monkeypatch):
    monkeypatch.setattr(router, "CLI_SCRIPT", _write_fake_cli(tmp_path, 5))
    monkeypatch.setattr(router, "PLAN_DIR", tmp_path)
    result = router.handle_pre_tool_call(tool_name="delegate_task", args={"goal": "慢任务甲"})
    assert result is not None
    assert result["action"] == "modify"
    assert "[agent-pool] task_id=task-slow-0" in result["args"]["context"]


def test_cli_beyond_budget_fails_open(tmp_path, monkeypatch):
    monkeypatch.setattr(router, "CLI_SCRIPT", _write_fake_cli(tmp_path, 3))
    monkeypatch.setattr(router, "CLI_TIMEOUT_S", 1)
    monkeypatch.setattr(router, "PLAN_DIR", tmp_path)
    result = router.handle_pre_tool_call(tool_name="delegate_task", args={"goal": "慢任务乙"})
    assert result is None
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd /home/kali/.hermes/plugins/agent-pool-router && python3 -m pytest tests/test_timeout_budget.py -v`
预期：`test_cli_timeout_budget_is_eight_seconds` FAIL（当前 3）、`test_slow_cli_within_budget_still_injects` FAIL（3s 预算下 5s CLI 超时 fail-open 返回 None）、`test_cli_beyond_budget_fails_open` PASS（防回归）

- [ ] **步骤 3：实现预算调整**

`__init__.py:13`：`CLI_TIMEOUT_S = 3` 改为 `CLI_TIMEOUT_S = 8`，行尾注释更新为实测依据（冷模型加载 2.1s + 匹配 0.9s + 启动 0.11s ≈ 3s 贴线，8s ≈ 2 倍余量）。
`plugin.yaml`：`cli_timeout_s` 的 `default: 10` 改为 `default: 8`（文档一致性；运行时生效链是代码常量，改 yaml 不影响行为——已在全局约束注明）。

- [ ] **步骤 4：运行测试验证通过**

运行：同步骤 2
预期：3 passed

- [ ] **步骤 5：router 全量回归**

运行：`cd /home/kali/.hermes/plugins/agent-pool-router && python3 -m pytest tests/ -v`
预期：原有 27 条 + 新增 3 条全 PASS

- [ ] **步骤 6：Commit**

```bash
cd /home/kali/.hermes/plugins/agent-pool-router
git add __init__.py plugin.yaml tests/test_timeout_budget.py
git commit -m "fix(router): 子进程超时预算 3s→8s，冷模型加载 2.1s 不再击穿 fail-open"
```

---

### 任务 5：端到端验收（真实环境，无代码改动）

**文件：** 无（只跑命令核对输出）

- [ ] **步骤 1：冷启动 match 验证（任务 1+4 联合）**

```bash
curl -s http://localhost:11434/api/generate -d '{"model":"nomic-embed-text","keep_alive":0}' >/dev/null   # 卸载模型制造冷态
time python3 /home/kali/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool execute-batch --match-only \
  --tasks '[{"description":"验收冷启动：检查系统磁盘使用率"}]' --json >/dev/null 2>&1; echo "RC=$?"
curl -s http://localhost:11434/api/ps | grep -c nomic-embed-text
```
预期：RC=0（含一次 ~2.1s 冷加载仍 <8s 预算）；`/api/ps` 计数 ≥1（keep_alive=-1 常驻生效）

- [ ] **步骤 2：热路径复测**

重复步骤 1 中的 match-only 命令（不卸载）。
预期：real < 1.5s，RC=0

- [ ] **步骤 3：超长描述不再崩溃（任务 2 验收）**

```bash
python3 -c "import json;print(json.dumps([{'description':'逐个分析并分类以下资产。'*1000}]))" > /tmp/verify_big.json
python3 /home/kali/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool execute-batch --match-only \
  --tasks "$(cat /tmp/verify_big.json)" --json >/dev/null 2>&1; echo "RC=$?"
```
预期：RC=0（修复前实测 RC=1，traceback 为 `the input length exceeds the context length (status code: 500)`）

- [ ] **步骤 4：真实 delegate 路由注入（任务 4 验收）**

在会话中发起一次 `delegate_task`（单任务、小 goal），随后：
`grep "dispatch-only\|feedback ok" /home/kali/.hermes/logs/agent.log | tail -3`
预期：出现新的 `dispatch-only，保留记录: task-...` 行（证明 pre 注入成功、post 解析到 meta）

- [ ] **步骤 5：全量回归**

```bash
cd /home/kali/.hermes/skills/openclaw-imports/agent-pool && python3 -m pytest tests/test_embedding_reliability.py tests/test_match_fallback_resilience.py tests/test_match_only.py -v
cd /home/kali/.hermes/plugins/agent-pool-router && python3 -m pytest tests/ -v
```
预期：全 PASS，零失败

---

## 不在本计划范围

- dispatch-only / feedback / complete-task 闭环设计（当日实测工作正常，闭环走子代理 complete-task 自报）
- 历史 tasks 表 running=25588 / planned=9670 数据债与 Evolver 统计污染（既有独立问题）
- 遗留死文件 `~/.hermes/agents-pool/agent_pool.db`（全 0xFF）与 skill 目录 0 字节 `agents.db` 清理
- `task_analyzer` task_type 推断缺口（`vector_indexer.py` 注释已记 P2-4，明确排除）
