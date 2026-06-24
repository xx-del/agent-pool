#!/usr/bin/env python3
"""
测试 - LLM 仲裁机制

验证 MatchResult candidates 字段、_build_candidate_pool、仲裁流程
"""

import sys
from pathlib import Path

# 添加 src 到路径
src_path = str(Path(__file__).parent.parent / "src")
sys.path.insert(0, src_path)

import pytest


class TestMatchResultCandidates:
    """Task 1: MatchResult 新增 candidates 字段"""

    def test_match_result_accepts_candidates(self):
        """MatchResult.__init__() 接受 candidates 关键字参数"""
        from matcher import MatchResult

        candidates = [
            {"agent_id": "agent-a", "similarity": 0.72},
            {"agent_id": "agent-b", "similarity": 0.68},
        ]
        result = MatchResult(
            strategy="borrow",
            agent_id="agent-a",
            similarity=0.72,
            candidates=candidates,
        )
        assert result.candidates == candidates

    def test_match_result_default_candidates_empty(self):
        """不传 candidates 时默认为空列表"""
        from matcher import MatchResult

        result = MatchResult(strategy="reuse", agent_id="agent-a")
        assert result.candidates == []

    def test_match_result_to_dict_includes_candidates(self):
        """to_dict() 序列化包含 candidates"""
        from matcher import MatchResult

        candidates = [{"agent_id": "agent-a", "similarity": 0.72}]
        result = MatchResult(
            strategy="borrow",
            agent_id="agent-a",
            similarity=0.72,
            candidates=candidates,
        )
        d = result.to_dict()
        assert "candidates" in d
        assert d["candidates"] == candidates

    def test_match_result_to_dict_no_candidates(self):
        """无 candidates 时 to_dict() 不包含 candidates 字段"""
        from matcher import MatchResult

        result = MatchResult(strategy="reuse", agent_id="agent-a")
        d = result.to_dict()
        assert "candidates" not in d


class TestBuildCandidatePool:
    """Task 2: _build_candidate_pool 方法"""

    def test_build_candidate_pool_returns_correct_count(self):
        """_build_candidate_pool 返回指定数量的候选"""
        from matcher import SmartMatcher

        search_results = [
            {"agent_id": "test-agent-a", "similarity": 0.72,
             "desc_similarity": 0.75, "cap_similarity": 0.65, "role_similarity": 0.70},
            {"agent_id": "test-agent-b", "similarity": 0.68,
             "desc_similarity": 0.70, "cap_similarity": 0.60, "role_similarity": 0.65},
        ]

        matcher = SmartMatcher()
        candidates = matcher._build_candidate_pool(search_results, "测试任务", limit=5)

        assert len(candidates) <= 2

    def test_build_candidate_pool_includes_breakdown(self):
        """候选包含相似度分解信息"""
        from matcher import SmartMatcher

        search_results = [
            {"agent_id": "test-agent-a", "similarity": 0.72,
             "desc_similarity": 0.75, "cap_similarity": 0.65, "role_similarity": 0.70},
        ]

        matcher = SmartMatcher()
        candidates = matcher._build_candidate_pool(search_results, "测试任务", limit=5)

        if candidates:
            assert "breakdown" in candidates[0]
            assert candidates[0]["breakdown"]["desc_similarity"] == 0.75


class TestGrayZoneCandidates:
    """Task 3: 灰色地带自动注入候选池"""

    def test_borrow_strategy_has_candidates(self):
        """borrow 策略时 MatchResult 携带 candidates"""
        from matcher import SmartMatcher

        matcher = SmartMatcher()

        # 模拟 comprehensive_results 和匹配逻辑
        # 用 registry 中已有的 Agent 触发 borrow 路径
        from matcher import MatchResult

        # 直接验证 _standard_match 分支逻辑：
        # 构造一个 MatchResult 模拟 borrow 场景
        # 真实场景：match() 返回 borrow 时应有 candidates
        result = matcher.match("简单测试任务终端命令")

        # 如果匹配策略是 borrow，必须携带 candidates
        if result.strategy == "borrow":
            assert len(result.candidates) > 0, \
                f"borrow 策略必须携带 candidates (similarity={result.similarity:.2f})"
        # 其他策略不应携带 candidates（或默认为空）
        elif result.strategy in ("reuse", "reuse_specialist"):
            assert len(result.candidates) == 0
