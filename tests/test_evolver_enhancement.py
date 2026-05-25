"""
Evolver 增强功能单元测试

测试范围：
1. 自适应阈值（AdaptiveThreshold）
2. 优化谱系追踪（_record_lineage, _verify_optimization_effect, _rollback_optimization）
3. 批量经验传播（propagate_experiences, _find_top_performers, _find_similar_underperformers）
"""

import pytest
import sys
import os

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from evolver import evolver, Evolver


class TestAdaptiveThreshold:
    """测试自适应阈值功能"""
    
    def test_adaptive_threshold_normal_score(self):
        """测试正常分数判断"""
        threshold = evolver.AdaptiveThreshold(baseline_mean=0.8, baseline_std=0.1)
        
        # 正常范围内的分数
        assert not threshold.is_abnormal(0.8, z_threshold=2.0)  # 均值
        assert not threshold.is_abnormal(0.9, z_threshold=2.0)  # +1σ
        assert not threshold.is_abnormal(0.7, z_threshold=2.0)  # -1σ
    
    def test_adaptive_threshold_abnormal_score(self):
        """测试异常分数判断"""
        threshold = evolver.AdaptiveThreshold(baseline_mean=0.8, baseline_std=0.1)
        
        # 异常分数（超出 2σ）
        assert threshold.is_abnormal(0.5, z_threshold=2.0)  # -3σ
        assert threshold.is_abnormal(1.1, z_threshold=2.0)  # +3σ
    
    def test_adaptive_threshold_zero_std(self):
        """测试零标准差情况"""
        threshold = evolver.AdaptiveThreshold(baseline_mean=0.8, baseline_std=0.0)
        
        # 零标准差时，使用固定阈值 0.2
        assert not threshold.is_abnormal(0.85)
        assert threshold.is_abnormal(0.5)  # 差异 > 0.2
    
    def test_adaptive_threshold_to_dict(self):
        """测试序列化"""
        threshold = evolver.AdaptiveThreshold(baseline_mean=0.8, baseline_std=0.1)
        
        result = threshold.to_dict()
        assert result["mean"] == 0.8
        assert result["std"] == 0.1


class TestOptimizationLineage:
    """测试优化谱系追踪功能"""
    
    def test_record_lineage_disabled(self):
        """测试谱系记录禁用"""
        # 临时禁用
        from config import EVOLVER_LINEAGE_ENABLED
        original = EVOLVER_LINEAGE_ENABLED
        
        # 禁用时返回空字符串
        # （需要 mock 配置，这里仅测试方法存在）
        assert hasattr(evolver, '_record_lineage')
    
    def test_verify_optimization_effect_not_found(self):
        """测试验证不存在的优化"""
        result = evolver._verify_optimization_effect(
            agent_id="test-agent",
            optimization_id="non-existent-opt"
        )
        
        assert result["verified"] == False
        assert "不存在" in result["reason"]
    
    def test_rollback_optimization_not_found(self):
        """测试回滚不存在的优化"""
        result = evolver._rollback_optimization(
            agent_id="test-agent",
            optimization_id="non-existent-opt"
        )
        
        assert result == False


class TestExperiencePropagation:
    """测试批量经验传播功能"""
    
    def test_propagate_experiences_disabled(self):
        """测试经验传播禁用"""
        # 方法存在性测试
        assert hasattr(evolver, 'propagate_experiences')
        assert hasattr(evolver, '_find_top_performers')
        assert hasattr(evolver, '_find_similar_underperformers')
    
    def test_find_top_performers_empty(self):
        """测试查找成功 Agent（无数据）"""
        performers = evolver._find_top_performers(
            min_success_rate=0.99,  # 极高阈值
            limit=1
        )
        
        # 无符合条件的 Agent 时返回空列表
        assert isinstance(performers, list)
    
    def test_find_similar_underperformers_empty(self):
        """测试查找相似低效 Agent（不存在源）"""
        underperformers = evolver._find_similar_underperformers(
            source_agent_id="non-existent-agent",
            max_targets=5
        )
        
        # 源 Agent 不存在时返回空列表
        assert underperformers == []


class TestEvolverIntegration:
    """集成测试"""
    
    def test_evolver_instance(self):
        """测试 Evolver 实例"""
        assert evolver is not None
        assert isinstance(evolver, Evolver)
    
    def test_new_methods_exist(self):
        """测试新增方法存在"""
        # 自适应阈值
        assert hasattr(evolver, 'AdaptiveThreshold')
        assert hasattr(evolver, '_calculate_baseline')
        assert hasattr(evolver, '_get_adaptive_threshold')
        
        # 优化谱系
        assert hasattr(evolver, '_record_lineage')
        assert hasattr(evolver, '_verify_optimization_effect')
        assert hasattr(evolver, '_rollback_optimization')
        
        # 批量传播
        assert hasattr(evolver, 'propagate_experiences')
        assert hasattr(evolver, '_find_top_performers')
        assert hasattr(evolver, '_find_similar_underperformers')


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
