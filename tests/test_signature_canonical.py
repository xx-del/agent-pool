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
    canon = _canonical_task_text(CANON + TAIL)
    assert "准备测试目录" in canon
    assert "mkdir -p /tmp/wf_test" in canon
    assert "角色" not in canon
    assert TAIL.strip() not in canon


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

    monkeypatch.setattr(vector_store.vector_store, "add_vector", lambda **kw: None)
    assert generator.generate_and_save(CANON, source_workflow="复用验证测试流程")

    other = CANON.replace("准备测试目录", "记录执行日志")
    assert registry.find_by_signature(_task_signature(other), "复用验证测试流程") is None


# --- 修复轮：正文水平线不得塌缩 + 无终止符的步骤 goal 也必须忽略尾部 ---

def test_body_horizontal_rule_does_not_collapse():
    """正文里的 --- 不是终止符：其后正文不同的两个文本，签名必须不同。"""
    a = "## 步骤: 甲\n**做什么**: 同一段\n\n---\n\n**执行指令**: 命令 A"
    b = "## 步骤: 甲\n**做什么**: 同一段\n\n---\n\n**执行指令**: 命令 B"
    assert _task_signature(a) != _task_signature(b)


NO_RULE_GOAL = (
    "## 步骤: 归档结果到统一目录 (ID: root_凭证检测_step_9)\n\n"
    "**做什么**: 将报告复制到统一归档目录\n\n"
    "**执行指令**:\n```bash\ncp report.json \"$ARCHIVE_DIR/\"\n```\n\n"
    "**输入**: `batch-login-report.json`\n\n"
    "**输出**: 统一归档目录"
)


def test_no_terminator_goal_ignores_appended_tail():
    """真实语料里 6 成步骤 goal 没有 --- 尾标：追加指令仍必须不改变签名。"""
    assert _task_signature(NO_RULE_GOAL) == _task_signature(NO_RULE_GOAL + TAIL)


def test_tilde_fence_is_tracked():
    """~~~ 围栏与 ``` 同等对待：围栏内的 --- 不终止。"""
    a = "## 步骤: 甲\n~~~\n---\n~~~\n正文 A\n---\n角色: tester"
    b = "## 步骤: 甲\n~~~\n---\n~~~\n正文 B\n---\n角色: tester"
    assert _task_signature(a) != _task_signature(b)
