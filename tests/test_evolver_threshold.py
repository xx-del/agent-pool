#!/usr/bin/env python3
"""测试 - Evolver 阈值修复：降低触发条件"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import pytest
from unittest.mock import patch, MagicMock


class TestEvolverThreshold:
    """Evolver 阈值修复测试"""

    def test_should_optimize_with_3_consecutive_failures(self):
        """total_tasks=3 且全部失败时应触发优化（条件4）"""
        from evolver import Evolver
        evolver = Evolver()

        mock_stats = {"total_tasks": 3, "success_rate": 0.0}
        mock_tasks = [
            {"status": "failed", "agent_id": "test"},
            {"status": "failed", "agent_id": "test"},
            {"status": "failed", "agent_id": "test"},
        ]

        with patch.object(evolver, '_get_stats', return_value=mock_stats):
            with patch.object(evolver, '_get_recent_tasks', return_value=mock_tasks):
                result = evolver.should_optimize("test-agent")

        assert result is True, f"3 次连续失败时应触发优化, 但返回 {result}"

    def test_should_not_optimize_with_0_tasks(self):
        """total_tasks=0 时不触发优化"""
        from evolver import Evolver
        evolver = Evolver()

        mock_stats = {"total_tasks": 0, "success_rate": 0}
        with patch.object(evolver, '_get_stats', return_value=mock_stats):
            with patch.object(evolver, '_get_recent_tasks', return_value=[]):
                result = evolver.should_optimize("test-agent")

        assert result is False, "total_tasks=0 时不触发优化"

    def test_should_not_optimize_with_2_tasks(self):
        """total_tasks=2（低于阈值）时不触发优化"""
        from evolver import Evolver
        evolver = Evolver()

        mock_stats = {"total_tasks": 2, "success_rate": 0.0}
        mock_tasks = [
            {"status": "failed", "agent_id": "test"},
            {"status": "failed", "agent_id": "test"},
        ]

        with patch.object(evolver, '_get_stats', return_value=mock_stats):
            with patch.object(evolver, '_get_recent_tasks', return_value=mock_tasks):
                result = evolver.should_optimize("test-agent")

        assert result is False, "total_tasks=2（低于阈值 3）时不触发优化"

    def test_should_optimize_with_5_not_modulo(self):
        """total_tasks=5（非整数倍）且有 3 次连续失败时触发优化"""
        from evolver import Evolver
        evolver = Evolver()

        mock_stats = {"total_tasks": 5, "success_rate": 0.4}
        mock_tasks = [
            {"status": "failed", "agent_id": "test"},
            {"status": "failed", "agent_id": "test"},
            {"status": "failed", "agent_id": "test"},
            {"status": "success", "agent_id": "test"},
            {"status": "success", "agent_id": "test"},
        ]

        with patch.object(evolver, '_get_stats', return_value=mock_stats):
            with patch.object(evolver, '_get_recent_tasks', return_value=mock_tasks):
                result = evolver.should_optimize("test-agent")

        assert result is True, "total_tasks=5（非整数倍）有连续失败也应触发优化"
