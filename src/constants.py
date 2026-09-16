"""
统一常量定义模块
单一数据源，避免重复定义导致的不一致问题
"""

# 角色兼容性矩阵
ROLE_COMPATIBILITY = {
    'researcher': {'researcher': 1.0, 'analyst': 0.9, 'developer': 0.4, 'executor': 0.3, 'tester': 0.5},
    'analyst': {'analyst': 1.0, 'researcher': 0.9, 'developer': 0.5, 'executor': 0.4, 'tester': 0.7},
    'developer': {'developer': 1.0, 'tester': 0.8, 'executor': 0.7, 'analyst': 0.5, 'researcher': 0.4},
    'executor': {'executor': 1.0, 'developer': 0.7, 'tester': 0.6, 'analyst': 0.4, 'researcher': 0.3},
    'tester': {'tester': 1.0, 'developer': 0.8, 'analyst': 0.7, 'researcher': 0.5, 'executor': 0.6},
    'coordinator': {'coordinator': 1.0, 'executor': 0.8, 'analyst': 0.6, 'developer': 0.6, 'tester': 0.5, 'researcher': 0.6}
}

# 人格适配矩阵
PERSONALITY_FIT = {
    'detailed': {'detailed': 1.0, 'rigorous': 0.9, 'balanced': 0.7, 'creative': 0.5, 'concise': 0.3},
    'concise': {'concise': 1.0, 'balanced': 0.8, 'creative': 0.6, 'rigorous': 0.4, 'detailed': 0.3},
    'rigorous': {'rigorous': 1.0, 'detailed': 0.9, 'balanced': 0.7, 'concise': 0.4, 'creative': 0.5},
    'creative': {'creative': 1.0, 'balanced': 0.8, 'detailed': 0.5, 'concise': 0.6, 'rigorous': 0.4},
    'balanced': {'balanced': 1.0, 'detailed': 0.7, 'concise': 0.8, 'rigorous': 0.7, 'creative': 0.8}
}

# 匹配权重
MATCH_WEIGHTS = {
    'role': 0.35,
    'experience': 0.30,
    'personality': 0.15,
    'capability': 0.20
}

# 匹配阈值
MATCH_THRESHOLDS = {
    'low': {'reuse': 0.70, 'borrow': 0.50},
    'medium': {'reuse': 0.75, 'borrow': 0.55},
    'high': {'reuse': 0.80, 'borrow': 0.60}
}

# 默认角色
DEFAULT_ROLE = 'executor'

# 默认人格
DEFAULT_PERSONALITY = 'balanced'

# 默认模型
DEFAULT_MODEL = 'glm-5'

# 默认超时（秒）
DEFAULT_TIMEOUT = 300

# 并发 Agent 数由运行时（Hermes）控制，此处不设上限
# 保留常量名以兼容导入（tests/test_integrity.py），值仅作展示上报用
MAX_CONCURRENT_AGENTS = None

# Embedding 模型
EMBEDDING_MODEL = 'nomic-embed-text'
EMBEDDING_DIM = 768
