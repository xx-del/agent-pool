#!/usr/bin/env python3
"""
测试脚本 - 测试 Embedding 和 Matcher
"""

import sys
from pathlib import Path

# 添加 src 到路径
src_path = str(Path(__file__).parent.parent / "src")
sys.path.insert(0, src_path)

import database
import config
import registry as registry_mod
import embedding as embedding_mod
import matcher as matcher_mod

print("=" * 60)
print("Agent Pool Python - Embedding & Matcher 测试")
print("=" * 60)

# 1. 测试 Embedding
print("\n[1] 测试 Embedding...")
try:
    test_text = "执行终端命令检测敏感凭证"
    emb = embedding_mod.get_embedding(test_text)
    print(f"    文本: {test_text}")
    print(f"    向量维度: {len(emb)}")
    print(f"    向量范围: [{emb.min():.4f}, {emb.max():.4f}]")
except Exception as e:
    print(f"    [!] Embedding 测试失败: {e}")
    print("    请确保 Ollama 服务运行中且已安装 nomic-embed-text 模型")

# 2. 测试相似度计算
print("\n[2] 测试相似度计算...")
text1 = "执行终端命令"
text2 = "运行shell脚本"
text3 = "分析网页内容"

try:
    emb1 = embedding_mod.get_embedding(text1)
    emb2 = embedding_mod.get_embedding(text2)
    emb3 = embedding_mod.get_embedding(text3)
    
    sim_12 = embedding_mod.cosine_similarity(emb1, emb2)
    sim_13 = embedding_mod.cosine_similarity(emb1, emb3)
    
    print(f"    '{text1}' vs '{text2}': {sim_12:.4f}")
    print(f"    '{text1}' vs '{text3}': {sim_13:.4f}")
except Exception as e:
    print(f"    [!] 相似度测试失败: {e}")

# 3. 测试 Matcher
print("\n[3] 测试 Matcher...")
try:
    matcher = matcher_mod.Matcher()
    
    test_cases = [
        "执行终端命令并获取结果",
        "分析网页内容并提取关键信息",
        "检测代码中的敏感凭证",
    ]
    
    for desc in test_cases:
        result = matcher.match(desc)
        print(f"\n    任务: {desc}")
        print(f"      策略: {result.strategy}")
        print(f"      相似度: {result.similarity:.4f}")
        print(f"      消息: {result.message}")
except Exception as e:
    print(f"    [!] Matcher 测试失败: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 60)
print("[✓] Embedding & Matcher 测试完成")
print("=" * 60)