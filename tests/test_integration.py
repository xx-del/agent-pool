#!/usr/bin/env python3
"""
Agent Pool - 集成测试套件

测试：
- 相似度计算
- 多阶段匹配
- 模板推荐
- 配置管理
- Evolver 优化
- 端到端流程
"""

import sys
import time
from pathlib import Path

# 添加源目录到路径
sys.path.insert(0, str(Path(__file__).parent))


def test_similarity():
    """测试相似度计算"""
    print("\n" + "="*60)
    print("[测试] 相似度计算")
    print("="*60)
    
    from similarity import similarity_calculator
    
    # 测试角色相似度
    print("\n1. 角色相似度:")
    tests = [
        ("researcher", "researcher"),
        ("researcher", "analyst"),
        ("developer", "tester"),
        ("executor", "researcher")
    ]
    
    for role1, role2 in tests:
        sim = similarity_calculator.calc_role_similarity(role1, role2)
        print(f"   {role1} ↔ {role2}: {sim:.2f}")
    
    # 测试人格相似度
    print("\n2. 人格相似度:")
    tests = [
        ("detailed", "detailed"),
        ("detailed", "rigorous"),
        ("creative", "concise"),
        ("balanced", "balanced")
    ]
    
    for p1, p2 in tests:
        sim = similarity_calculator.calc_personality_similarity(p1, p2)
        print(f"   {p1} ↔ {p2}: {sim:.2f}")
    
    # 测试综合相似度
    print("\n3. 综合相似度:")
    task = {
        "role": "analyst",
        "type": "data_analysis",
        "style": "detailed",
        "required_capabilities": ["data_analysis", "report_writing"]
    }
    
    agent = {
        "identity": {
            "role": "analyst",
            "personality": "rigorous"
        },
        "capabilities": ["data_analysis", "visualization"],
        "experience": {
            "successful_task_types": ["data_analysis"],
            "task_type_counts": {"data_analysis": 5}
        }
    }
    
    weights = {"role": 0.35, "experience": 0.30, "personality": 0.15, "capability": 0.20}
    result = similarity_calculator.calc_total_similarity(task, agent, weights)
    
    print(f"   总相似度: {result['total']:.4f}")
    print(f"   角色: {result['role']:.2f}")
    print(f"   经验: {result['experience']:.2f}")
    print(f"   人格: {result['personality']:.2f}")
    print(f"   能力: {result['capability']:.2f}")
    
    return True


def test_enhanced_matcher():
    """测试增强匹配器"""
    print("\n" + "="*60)
    print("[测试] 增强匹配器")
    print("="*60)
    
    from enhanced_matcher import enhanced_matcher
    
    test_cases = [
        {
            "task": "研究 AI 发展趋势",
            "capabilities": ["web_search", "content_extraction"]
        },
        {
            "task": "分析销售数据并生成报告",
            "capabilities": ["data_analysis", "report_writing"]
        },
        {
            "task": "开发一个 CLI 工具",
            "capabilities": ["code_generation", "cli_operations"]
        },
        {
            "task": "测试登录功能",
            "capabilities": ["testing", "validation"]
        }
    ]
    
    for i, case in enumerate(test_cases, 1):
        print(f"\n{i}. 任务: {case['task']}")
        result = enhanced_matcher.match(case['task'], case['capabilities'])
        print(f"   策略: {result.strategy}")
        print(f"   相似度: {result.similarity:.4f}")
        print(f"   消息: {result.message}")
    
    return True


def test_templates():
    """测试模板系统"""
    print("\n" + "="*60)
    print("[测试] 模板系统")
    print("="*60)
    
    from templates import template_manager
    
    # 测试推荐
    print("\n1. 模板推荐:")
    tasks = [
        "研究 AI 发展趋势",
        "分析销售数据",
        "开发一个 CLI 工具",
        "测试登录功能"
    ]
    
    for task in tasks:
        rec = template_manager.recommend_template(task)
        print(f"\n   任务: {task}")
        print(f"   → 角色: {rec['role']}")
        print(f"   → 人格: {rec['personality']}")
        print(f"   → 置信度: {rec['confidence']:.2f}")
    
    # 测试兼容性
    print("\n2. 角色兼容性:")
    pairs = [
        ("researcher", "analyst"),
        ("developer", "tester"),
        ("executor", "researcher")
    ]
    
    for r1, r2 in pairs:
        comp = template_manager.get_role_compatibility(r1, r2)
        print(f"   {r1} ↔ {r2}: {comp:.2f}")
    
    return True


def test_config():
    """测试配置管理"""
    print("\n" + "="*60)
    print("[测试] 配置管理")
    print("="*60)
    
    from config_manager import config_manager
    
    # 读取配置
    print("\n1. 读取配置:")
    weights = config_manager.get_match_weights()
    print(f"   权重: {weights}")
    
    thresholds = config_manager.get_match_thresholds("medium")
    print(f"   阈值(medium): {thresholds}")
    
    # 验证权重
    print("\n2. 验证权重:")
    test_weights = [
        {"role": 0.40, "experience": 0.30, "personality": 0.15, "capability": 0.15},  # 正确
        {"role": 0.50, "experience": 0.30, "personality": 0.15, "capability": 0.10},  # 总和不是1
        {"role": 0.40, "experience": 0.30, "personality": 0.15}  # 缺少capability
    ]
    
    for w in test_weights:
        errors = config_manager.validate_weights(w)
        total = sum(w.values())
        status = "✓" if not errors else "✗"
        print(f"   {status} 总和={total:.2f}: {errors if errors else '通过'}")
    
    # 验证阈值
    print("\n3. 验证阈值:")
    test_thresholds = [
        {"reuse": 0.75, "borrow": 0.55},  # 正确
        {"reuse": 0.55, "borrow": 0.75},  # reuse < borrow
        {"reuse": 1.5, "borrow": 0.55}    # 超出范围
    ]
    
    for t in test_thresholds:
        errors = config_manager.validate_thresholds(t)
        status = "✓" if not errors else "✗"
        print(f"   {status} reuse={t.get('reuse')}, borrow={t.get('borrow')}: {errors if errors else '通过'}")
    
    return True


def test_evolver():
    """测试 Evolver"""
    print("\n" + "="*60)
    print("[测试] Evolver")
    print("="*60)
    
    from enhanced_evolver import enhanced_evolver
    
    # 测试优化检查（使用现有 Agent）
    print("\n1. 优化检查:")
    
    test_agents = ["data-analyst", "web-researcher"]
    
    for agent_id in test_agents:
        result = enhanced_evolver.check_and_optimize(agent_id)
        if result:
            print(f"\n   {agent_id}:")
            print(f"   触发器: {len(result['triggers'])}")
            print(f"   行动: {len(result['actions'])}")
        else:
            print(f"\n   {agent_id}: 无需优化")
    
    return True


def test_end_to_end():
    """端到端测试"""
    print("\n" + "="*60)
    print("[测试] 端到端流程")
    print("="*60)
    
    from enhanced_orchestrator import enhanced_orchestrator
    
    # 测试执行
    print("\n1. 执行任务:")
    result = enhanced_orchestrator.execute(
        task_description="分析数据并生成报告",
        required_capabilities=["data_analysis", "report_writing"]
    )
    
    print(f"   状态: {result.get('status')}")
    print(f"   策略: {result.get('plan', {}).get('strategy')}")
    print(f"   Agent ID: {result.get('plan', {}).get('agent_id', 'N/A')[:30]}")
    
    return True


def run_all_tests():
    """运行所有测试"""
    print("\n" + "="*60)
    print("Agent Pool 集成测试套件")
    print("="*60)
    
    tests = [
        ("相似度计算", test_similarity),
        ("增强匹配器", test_enhanced_matcher),
        ("模板系统", test_templates),
        ("配置管理", test_config),
        ("Evolver", test_evolver),
        ("端到端流程", test_end_to_end)
    ]
    
    results = []
    
    for name, test_func in tests:
        try:
            start = time.time()
            success = test_func()
            elapsed = time.time() - start
            results.append((name, "✓", elapsed))
        except Exception as e:
            elapsed = time.time() - start
            results.append((name, f"✗ {str(e)[:30]}", elapsed))
    
    # 汇总
    print("\n" + "="*60)
    print("测试汇总")
    print("="*60)
    
    passed = sum(1 for _, status, _ in results if status == "✓")
    total = len(results)
    
    for name, status, elapsed in results:
        print(f"  {status} {name} ({elapsed:.2f}s)")
    
    print(f"\n总计: {passed}/{total} 通过")
    
    return passed == total


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
