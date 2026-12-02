# 任务签名取样范围收敛（K5）实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 subagent-driven-development（推荐）或 executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 让 `_task_signature()` 只对「步骤规范段」取样，忽略主 AI 在 goal 尾部追加的补充指令与前置包装头，使 hook 与 CLI 两条入口对同一步骤得到同一签名。

**架构：** 在 `src/generator.py` 新增纯函数 `_canonical_task_text(text) -> str`：从 `步骤:` 标题行起截取，按行扫描并跟踪 ``` 围栏，遇围栏外的 `---` 行或 `角色:` 行终止；无 `步骤:` 头时原样返回（保持旧行为）。`_task_signature()` 先取规范段再做原有归一化（去日期/ID/`## 任务` 头/压缩空白）。签名算法与存储不变（sha256 前 16 hex），不做历史回填。

**技术栈：** Python 3.13、pytest、sqlite3（现有 `tests/conftest.py::tmp_db` 夹具）

**规格：** `docs/superpowers/plans/2026-12-02-e2e-verify-report.md` §3「验证中发现的新问题（K5）」

## 全局约束

- 签名函数保持纯函数、不读库、不联网；返回值恒为 16 位小写 hex。
- 只改 `src/generator.py` 与新增测试文件；**不改** `src/matcher.py`、`src/registry.py`、`src/orchestrator.py`（它们已调用 `_task_signature`）。
- 不做历史签名回填：升级前入库的签名不重算，一次性不复用属预期。
- 保留 `[:4000]` 上限，但先取规范段再截断。
- 不新增第三方依赖。

## 审查重点（Review Focus）

1. **步骤正文里出现 `---` 水平线** —— 若被当成终止符，会把同一步骤的后半段丢掉，导致两个不同步骤塌缩成同一签名而错误复用；围栏内（``` 之间）的 `---` 必须不算。
2. **文本没有 `步骤:` 头**（ad-hoc 子代理任务）—— 必须退回旧行为：追加指令仍应改变签名，不能被静默合并到别的任务上。
3. **文本前面有包装头**（`## 任务`、主 AI 的前置说明）—— 必须与 CLI 原文同签名。
4. **空串 / None / 纯空白输入** —— 必须返回稳定 16 hex，不抛异常。
5. **两个步骤仅步骤名不同、正文相同** —— 签名必须不同（身份由步骤名承担，不得被正文吞掉）。

---

## 文件结构

| 文件 | 职责 | 动作 |
|---|---|---|
| `src/generator.py` | 任务签名与 agent 生成；新增规范段提取，改造签名取样 | 修改（约 41–58 行区域） |
| `tests/test_signature_canonical.py` | 规范段提取的单元测试 + matcher 阶段 0 的两入口一致性集成测试 | 创建 |
| `docs/plans/2026-12-02-signature-canonical.md` | 改动说明、实测签名对比、遗留 | 创建（任务 2） |

---

### 任务 1：规范段提取并接入 `_task_signature`

**文件：**
- 修改：`src/generator.py:33-58`（正则块之后、`_task_signature` 之前插入新函数；改写 `_task_signature` 取样首行）
- 测试：`tests/test_signature_canonical.py`（创建）

- [ ] **步骤 1：编写失败的测试**

创建 `tests/test_signature_canonical.py`，内容如下（7 个用例，覆盖「审查重点」全部 5 条 + 2 条正向）：

```python
"""签名只对步骤规范段取样：尾部追加指令、前置包装头不影响身份。"""

from generator import _canonical_task_text, _task_signature
from registry import registry

# 与真实 WORKFLOW.md 步骤一致的规范段（step.py 生成 goal 的前半部分）
CANON = (
    "## 步骤: 准备测试目录 (ID: root_复用验证_test_step_1)\n\n"
    "**做什么**: 创建测试目录并写入固定内容文件\n\n"
    "**执行指令**:\n```bash\nmkdir -p /tmp/wf_test\necho \"hello\" > /tmp/wf_test/t.txt\n```\n\n"
    "**预期输出**: `t.txt` 存在且内容为 `hello`\n\n"
    "---\n\n"
    "角色: tester"
)

# 主 AI 实际委派时在 goal 末尾追加的补充指令（K5 现场）
TAIL = "\n\n完成后只回复：状态 + ls -l t.txt 与 cat t.txt 真实输出（不超过 8 行）。"


def test_appended_instruction_does_not_change_signature():
    """K5 回归：尾部追加补充指令，签名必须不变。"""
    assert _task_signature(CANON) == _task_signature(CANON + TAIL)


def test_prefix_wrapper_does_not_change_signature():
    """前置包装头（## 任务 + 寒暄）不影响签名。"""
    wrapped = "## 任务\n先读一下工作流状态再动手。\n\n" + CANON
    assert _task_signature(wrapped) == _task_signature(CANON)


def test_dashes_inside_code_fence_do_not_truncate():
    """围栏内的 --- 不是终止符：围栏后正文不同的两个文本，签名必须不同。"""
    a = "## 步骤: 甲\n```\n---\n```\n正文 A\n---\n角色: tester"
    b = "## 步骤: 甲\n```\n---\n```\n正文 B\n---\n角色: tester"
    assert _task_signature(a) != _task_signature(b)


def test_legacy_text_without_step_header_keeps_old_behavior():
    """无步骤头 → 退回旧行为：追加指令仍改变签名（不静默合并）。"""
    base = "分析这个页面的指纹"
    assert _task_signature(base) != _task_signature(base + TAIL)


def test_different_step_names_differ_with_identical_body():
    """仅步骤名不同、正文相同 → 签名不同。"""
    a = "## 步骤: 准备测试目录\n**做什么**: 同一段正文\n---\n角色: tester"
    b = "## 步骤: 记录执行日志\n**做什么**: 同一段正文\n---\n角色: tester"
    assert _task_signature(a) != _task_signature(b)


def test_role_line_terminates_when_no_rule():
    """没有 --- 时，角色: 行同样终止规范段。"""
    a = "## 步骤: 甲\n正文\n角色: tester\n附言一"
    b = "## 步骤: 甲\n正文\n角色: tester\n附言二"
    assert _task_signature(a) == _task_signature(b)


def test_empty_input_stable():
    """空/None 输入返回稳定 16 hex，不抛异常。"""
    for value in ("", None, "   \n\t "):
        sig = _task_signature(value)
        assert len(sig) == 16 and all(c in "0123456789abcdef" for c in sig)
    assert _task_signature("") == _task_signature(None) == _task_signature("   \n\t ")


def test_canonical_text_keeps_step_body():
    """规范段必须保留步骤名与执行指令（防止过度裁剪把步骤剪成空串）。"""
    canon = _canonical_task_text(CANON)
    assert "准备测试目录" in canon
    assert "mkdir -p /tmp/wf_test" in canon
    assert "角色" not in canon
    assert TAIL.strip() not in canon
```

> 说明：具体 hash 值不作断言（跨实现会漂移）；真正的锚定是步骤 5 的实测 `equal = True`。

- [ ] **步骤 2：运行测试验证失败**

运行：`cd ~/.hermes/skills/openclaw-imports/agent-pool && python3 -m pytest tests/test_signature_canonical.py -v`
预期：`ImportError: cannot import name '_canonical_task_text'`（收集期失败，0 passed）

- [ ] **步骤 3：在 `src/generator.py` 实现 `_canonical_task_text(text: str) -> str` 并接入 `_task_signature`**

- 位置：`_BARE_ID_RE` 之后、`def _task_signature` 之前。
- 新函数签名：`def _canonical_task_text(text: str) -> str:`，返回规范段字符串（可能为空）。
- 做法（算法已在规格里定死，按此实现）：
  1. 空/None → 返回 `""`。
  2. 用 `_STEP_HEADING_RE = re.compile(r"^[ \t]*#{0,6}[ \t]*步骤[ \t]*[:：]", re.MULTILINE)` 找**第一个**匹配；找不到 → 返回原文本（退回旧行为）。
  3. 从该匹配处开始逐行扫描，维护 `in_fence`（行 `strip()` 以 ``` 开头则翻转）。
  4. 围栏外遇到 `line.strip() == "---"` 或 `re.match(r"^[ \t]*角色[ \t]*[:：]", line)` → 在该行之前终止。
  5. 返回 `"\n".join(收集到的行)`（strip 首尾）。
- 改 `_task_signature`：把 `text = (task_description or "")[:4000]` 改为
  `text = _canonical_task_text(task_description)[:4000]`，其余 5 行归一化原样保留。

- [ ] **步骤 4：运行测试验证通过**

运行：`python3 -m pytest tests/test_signature_canonical.py -v`
预期：`8 passed`

再跑既有签名相关测试确认无回归：
运行：`python3 -m pytest tests/test_task_signature.py tests/test_reuse_flow.py -v`
预期：全部 PASS（`test_task_heading_prefix_is_stripped`、`test_whitespace_is_normalized` 均保持通过）

- [ ] **步骤 5：记录实测签名对比**

运行：

```bash
cd ~/.hermes/skills/openclaw-imports/agent-pool && python3 -c "
import sys; sys.path.insert(0,'src')
from generator import _task_signature as s
canon = open('/dev/stdin').read() if False else '## 步骤: 准备测试目录 (ID: root_x_step_1)\n\n**做什么**: 创建目录\n\n**执行指令**:\n\`\`\`bash\nmkdir -p /tmp/t\n\`\`\`\n\n**预期输出**: 存在\n\n---\n\n角色: tester'
tail = '\n\n完成后只回复：状态。'
print('canonical =', s(canon))
print('with-tail =', s(canon+tail))
print('equal =', s(canon)==s(canon+tail))
"
```

预期输出：`equal = True`（改造前为 `False`，现场记录见规格 §3：`4932e32b…` vs `2391f67f…`）。

- [ ] **步骤 6：Commit**

```bash
git add src/generator.py tests/test_signature_canonical.py
git commit -m "fix(pool): 签名只对步骤规范段取样，忽略尾部追加指令"
```

---

### 任务 2：两入口一致性集成测试 + 收尾

**文件：**
- 测试：`tests/test_signature_canonical.py`（追加 2 个集成用例）
- 修改：`src/generator.py:43-50`（`_task_signature` docstring 补一句取样范围）
- 创建：`docs/plans/2026-12-02-signature-canonical.md`

- [ ] **步骤 1：编写失败的集成测试**

在 `tests/test_signature_canonical.py` 追加：

```python
def test_matcher_stage0_hits_with_appended_tail(tmp_db, monkeypatch):
    """CLI 建的 agent，hook 带追加指令来匹配 → 阶段 0 直接 reuse 同一 id。"""
    import vector_store
    from generator import generator
    from matcher import matcher

    monkeypatch.setattr(vector_store.vector_store, "add_vector", lambda **kw: None)
    agent_id = generator.generate_and_save(CANON, source_workflow="复用验证测试流程")
    assert agent_id

    result = matcher.match(CANON + TAIL, workflow_context={"workflow_name": "复用验证测试流程"})
    assert result.strategy == "reuse"
    assert result.agent_id == agent_id
    assert result.similarity == 1.0


def test_stage0_signature_lookup_misses_for_different_step(tmp_db, monkeypatch):
    """不同步骤名不得命中同一 agent（防过度归一化）。只查阶段 0 索引，不触发 embedding。"""
    import vector_store
    from generator import generator
    from registry import registry

    monkeypatch.setattr(vector_store.vector_store, "add_vector", lambda **kw: None)
    assert generator.generate_and_save(CANON, source_workflow="复用验证测试流程")

    other = CANON.replace("准备测试目录", "记录执行日志")
    assert registry.find_by_signature(_task_signature(other), "复用验证测试流程") is None
```

并在文件顶部 import 补 `from registry import registry`（步骤 2 运行前补）。

> 说明：命中用例在 `match()` 阶段 0 即返回，不触发 embedding；未命中用例只查 `registry.find_by_signature`，避开阶段 1 的模型调用。两例在任务 1 完成后即应通过；不通过则回退修任务 1，不改测试。

- [ ] **步骤 2：运行验证**

运行：`python3 -m pytest tests/test_signature_canonical.py -v`
预期：`10 passed`

- [ ] **步骤 3：更新 docstring**

把 `src/generator.py` 中 `_task_signature` 的 docstring 首行改为：

```
任务签名：取规范段 → 归一化 → sha256 前 16 位。
```

并在现有归一化说明后补一行：

```
取样范围：从 `步骤:` 标题行起，到围栏外第一个 `---` / `角色:` 行止；
尾部追加的补充指令与前置包装头不参与签名。
```

- [ ] **步骤 4：全量回归**

运行：`cd ~/.hermes/skills/openclaw-imports/agent-pool && python3 -m pytest tests --ignore=tests/test_execution_plan.py -q`
预期：`>= 221 passed, 4 skipped, 0 failed`（签名用例从 10 增至 12 条，总数相应增加）

- [ ] **步骤 5：写改动文档**

创建 `docs/plans/2026-12-02-signature-canonical.md`，包含：改动点（1 个函数 + 1 处取样）、实测签名对比（改造前后 hash 与 `equal` 结果）、行为边界（无步骤头退回旧行为、不做历史回填）、回归数字。

- [ ] **步骤 6：Commit**

```bash
git add tests/test_signature_canonical.py src/generator.py docs/plans/2026-12-02-signature-canonical.md
git commit -m "test(pool): 两入口签名一致性集成测试 + 取样范围文档"
```

---

## 验收

| 项 | 标准 |
|---|---|
| 单元 | `tests/test_signature_canonical.py` 10 passed |
| 回归 | 全量 `>= 221 passed / 4 skipped / 0 failed`（`test_execution_plan.py` 仍排除） |
| K5 现场 | `s(canonical) == s(canonical+追加指令)` 为 True |
| 边界 | 无步骤头文本仍按旧行为（追加指令改变签名） |
| 范围 | 仅 `src/generator.py` + 1 个新测试文件 + 1 个文档 |
