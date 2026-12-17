#!/usr/bin/env python3
"""
Agent Pool - Embedding 模块

提供文本嵌入功能，使用 Ollama API。
"""

import hashlib
import numpy as np
from typing import Optional, List
from datetime import datetime

from config import (
    EMBEDDING_MODEL,
    EMBEDDING_DIM,
    EMBEDDING_CACHE_TTL,
    EMBEDDING_MAX_QUERY_CHARS
)
from database import (
    db_cursor,
    execute_query,
    execute_insert,
    execute_update
)


# Ollama 客户端（延迟导入）
_ollama_client = None


def get_ollama_client():
    """获取 Ollama 客户端（单例）"""
    global _ollama_client
    if _ollama_client is None:
        import ollama
        _ollama_client = ollama
    return _ollama_client


def generate_cache_key(text: str) -> str:
    """
    生成缓存 key
    
    Args:
        text: 输入文本
    
    Returns:
        str: SHA256 哈希值
    """
    normalized = text.strip().lower()
    return hashlib.sha256(normalized.encode()).hexdigest()


def get_embedding_from_cache(cache_key: str) -> Optional[np.ndarray]:
    """
    从缓存获取 embedding
    
    Args:
        cache_key: 缓存 key
    
    Returns:
        np.ndarray: 向量数组，未命中返回 None
    """
    with db_cursor() as cursor:
        cursor.execute("""
            SELECT embedding, created_at FROM embedding_cache 
            WHERE cache_key = ?
        """, (cache_key,))
        
        row = cursor.fetchone()
        if row is None:
            return None
        
        # 检查 TTL
        created_at = datetime.fromisoformat(row["created_at"])
        age_seconds = (datetime.now() - created_at).total_seconds()
        if age_seconds > EMBEDDING_CACHE_TTL:
            return None
        
        # 反序列化
        embedding_bytes = row["embedding"]
        return np.frombuffer(embedding_bytes, dtype=np.float32)


def save_embedding_to_cache(cache_key: str, embedding: np.ndarray):
    """
    保存 embedding 到缓存
    
    Args:
        cache_key: 缓存 key
        embedding: 向量数组
    """
    embedding_bytes = embedding.astype(np.float32).tobytes()
    created_at = datetime.now().isoformat()
    
    execute_update("""
        INSERT OR REPLACE INTO embedding_cache (cache_key, embedding, created_at)
        VALUES (?, ?, ?)
    """, (cache_key, embedding_bytes, created_at))


def get_embedding(text: str, use_cache: bool = True) -> np.ndarray:
    """
    获取文本的 embedding 向量
    
    Args:
        text: 输入文本
        use_cache: 是否使用缓存
    
    Returns:
        np.ndarray: 768 维向量数组
    """
    cache_key = generate_cache_key(text)
    
    # 尝试从缓存获取
    if use_cache:
        cached = get_embedding_from_cache(cache_key)
        if cached is not None:
            return cached
    
    # 调用 Ollama API（截断只发生在发送层，cache key 仍基于完整原文本）
    client = get_ollama_client()
    response = client.embeddings(
        model=EMBEDDING_MODEL,
        prompt=text[:EMBEDDING_MAX_QUERY_CHARS],
        keep_alive=-1
    )
    
    embedding = np.array(response["embedding"], dtype=np.float32)
    
    # 保存到缓存
    if use_cache:
        save_embedding_to_cache(cache_key, embedding)
    
    return embedding


def get_embeddings_batch(texts: List[str], use_cache: bool = True) -> List[np.ndarray]:
    """
    批量获取 embedding
    
    Args:
        texts: 文本列表
        use_cache: 是否使用缓存
    
    Returns:
        List[np.ndarray]: 向量列表
    """
    embeddings = []
    
    for text in texts:
        embedding = get_embedding(text, use_cache=use_cache)
        embeddings.append(embedding)
    
    return embeddings


def cosine_similarity(vec1: np.ndarray, vec2: np.ndarray) -> float:
    """
    计算余弦相似度
    
    Args:
        vec1: 向量1
        vec2: 向量2
    
    Returns:
        float: 相似度 [0, 1]
    """
    dot_product = np.dot(vec1, vec2)
    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)
    
    if norm1 == 0 or norm2 == 0:
        return 0.0
    
    return float(dot_product / (norm1 * norm2))


def compute_similarities(query_vec: np.ndarray, vectors: List[np.ndarray]) -> List[float]:
    """
    计算查询向量与多个向量的相似度
    
    Args:
        query_vec: 查询向量
        vectors: 向量列表
    
    Returns:
        List[float]: 相似度列表
    """
    return [cosine_similarity(query_vec, v) for v in vectors]


if __name__ == "__main__":
    print("[*] 测试 Embedding 功能...")
    
    # 测试 embedding
    text = "这是一个测试文本"
    embedding = get_embedding(text)
    print(f"  文本: {text}")
    print(f"  向量维度: {len(embedding)}")
    print(f"  向量范围: [{embedding.min():.4f}, {embedding.max():.4f}]")
    
    # 测试相似度
    text2 = "这是另一个测试文本"
    embedding2 = get_embedding(text2)
    similarity = cosine_similarity(embedding, embedding2)
    print(f"\n  文本2: {text2}")
    print(f"  相似度: {similarity:.4f}")
    
    # 测试缓存
    print("\n  测试缓存命中...")
    embedding3 = get_embedding(text)  # 应该命中缓存
    print(f"  缓存命中: {np.allclose(embedding, embedding3)}")
    
    print("\n[✓] Embedding 功能测试完成")
