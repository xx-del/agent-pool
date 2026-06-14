#!/usr/bin/env python3
"""测试专家匹配修复效果"""

import sys
import os
sys.path.insert(0, "/home/kali/.hermes/skills/openclaw-imports/agent-pool/src")

from matcher import matcher

def test_specialist_matching():
    """测试三个案例"""
    
    test_cases = [
        {
            "task": "分析URL数据，提取域名信息",
            "expected_domain": "url_analysis",
            "expected_strategy": "reuse_specialist"
        },
        {
            "task": "执行端口扫描任务",
            "expected_domain": "port_scanning",
            "expected_strategy": "reuse_specialist"
        },
        {
            "task": "检测并提取凭证信息",
            "expected_domain": "credential_detection",
            "expected_strategy": "reuse_specialist"
        }
    ]
    
    results = []
    for i, case in enumerate(test_cases, 1):
        print(f"\n{'='*60}")
        print(f"测试案例 {i}: {case['task']}")
        print('='*60)
        
        result = matcher.match(case['task'])
        
        success = (
            result.strategy == case['expected_strategy'] and
            result.task_features.detected_domains and
            case['expected_domain'] in result.task_features.detected_domains
        )
        
        results.append({
            "case": i,
            "task": case['task'],
            "success": success,
            "strategy": result.strategy,
            "similarity": result.similarity,
            "domains": result.task_features.detected_domains
        })
        
        print(f"✓ 策略: {result.strategy}")
        print(f"✓ 相似度: {result.similarity:.4f}")
        print(f"✓ 领域: {result.task_features.detected_domains}")
        print(f"{'✅ 通过' if success else '❌ 失败'}")
    
    # 统计结果
    print(f"\n{'='*60}")
    print("测试结果汇总")
    print('='*60)
    success_count = sum(1 for r in results if r['success'])
    print(f"通过: {success_count}/{len(results)}")
    
    if success_count == len(results):
        print("\n🎉 所有测试通过！专家匹配修复成功！")
        return 0
    else:
        print("\n⚠️ 部分测试失败，请检查修复代码")
        return 1

if __name__ == "__main__":
    exit(test_specialist_matching())