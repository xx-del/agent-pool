#!/usr/bin/env python3
"""
Agent Pool - 配置管理模块

集中管理所有配置项。
"""

from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional
import json


# ============================================================
# 路径配置
# ============================================================
# 数据目录：XDG-compliant user data directory
DATA_DIR = Path.home() / ".local" / "share" / "agent-pool"
DATA_DIR.mkdir(parents=True, exist_ok=True)

POOL_DIR = DATA_DIR  # Keep for backward compatibility
OLD_POOL_DIR = Path.home() / ".hermes" / "skills" / "openclaw-imports" / "agent-pool" / "pool"

DB_PATH = DATA_DIR / "agent_pool.db"
AGENTS_DIR = DATA_DIR / "agents"
LOGS_DIR = DATA_DIR / "logs"

# ============================================================
# 数据迁移：从旧位置迁移到新位置
# ============================================================
# 旧数据目录（用于迁移）
LEGACY_DATA_DIR = Path.home() / ".hermes" / "agents-pool"
LEGACY_DB_PATH = LEGACY_DATA_DIR / "agent_pool.db"

# 自动迁移：如果新位置没有数据但旧位置有数据，则迁移
if LEGACY_DB_PATH.exists() and not DB_PATH.exists():
    import shutil
    print(f"[*] 检测到旧数据位置: {LEGACY_DATA_DIR}")
    print(f"[*] 迁移数据到新位置: {DATA_DIR}")
    try:
        shutil.copy2(LEGACY_DB_PATH, DB_PATH)
        print("[✓] 数据库迁移完成")
    except Exception as e:
        print(f"[✗] 迁移失败: {e}")
        print(f"    请手动复制 {LEGACY_DB_PATH} 到 {DB_PATH}")

# 旧数据文件路径（用于迁移）
OLD_CONFIG_FILE = OLD_POOL_DIR / "config.json"
OLD_VECTORS_FILE = OLD_POOL_DIR / "vectors.json"
OLD_MEMORY_FILE = OLD_POOL_DIR / "memory.json"
OLD_STATS_FILE = OLD_POOL_DIR / "stats.json"
OLD_HISTORY_FILE = OLD_POOL_DIR / "history.jsonl"


# ============================================================
# 模型配置
# ============================================================
EMBEDDING_MODEL = "nomic-embed-text"  # Ollama embedding 模型
EMBEDDING_MAX_QUERY_CHARS = 1000  # 发送前截断；nomic 2048 token 上限，中文≈1.5 token/字
EMBEDDING_DIM = 768                    # 向量维度

DEFAULT_MODEL = "glm-5"               # 默认 Agent 模型
DEFAULT_PROVIDER = "custom"            # 默认 Provider


# ============================================================
# 匹配策略配置
# ============================================================
REUSE_THRESHOLD = 0.80      # 复用阈值：>= 0.80 直接复用
BORROW_THRESHOLD = 0.65     # 借用阈值：0.65-0.80 借用配置
# < 0.65 生成新 Agent


# ============================================================
# Agent 能力定义
# ============================================================
CAPABILITIES = {
    "web_research": {
        "keywords": ["search", "web", "browse", "find", "lookup", "research", "internet"],
        "description": "Web research and browsing"
    },
    "data_analysis": {
        "keywords": ["analyze", "data", "statistics", "process", "transform"],
        "description": "Data analysis and processing"
    },
    "code_generation": {
        "keywords": ["code", "write", "implement", "develop", "program", "script"],
        "description": "Code generation and implementation"
    },
    "file_operations": {
        "keywords": ["file", "read", "write", "create", "modify", "manage"],
        "description": "File system operations"
    },
    "api_integration": {
        "keywords": ["api", "http", "request", "fetch", "call", "endpoint"],
        "description": "API integration and HTTP requests"
    },
    "cli_execution": {
        "keywords": ["cli", "terminal", "execute", "run", "command", "shell"],
        "description": "CLI and terminal command execution"
    },
    "document_processing": {
        "keywords": ["document", "pdf", "word", "text", "parse", "extract"],
        "description": "Document processing and parsing"
    },
    "testing": {
        "keywords": ["test", "verify", "validate", "check", "assert"],
        "description": "Testing and validation"
    },
    "automation": {
        "keywords": ["automate", "workflow", "pipeline", "batch", "schedule"],
        "description": "Workflow automation"
    },
    "security": {
        "keywords": ["security", "scan", "detect", "vulnerability", "credential"],
        "description": "Security scanning and detection"
    },
    "monitoring": {
        "keywords": ["monitor", "watch", "track", "observe", "alert"],
        "description": "Monitoring and tracking"
    },
    "communication": {
        "keywords": ["send", "notify", "message", "email", "report"],
        "description": "Communication and notifications"
    }
}


# ============================================================
# 能力到工具集映射
# ============================================================
# ⚠️ 已弃用：CAPABILITY_TO_TOOLSETS 映射
#
# 此映射已不再使用。原因：
# 1. 工具限制在生产环境中导致大量失败
# 2. 子agent因缺少必要工具（如 delegation）而无法完成任务
# 3. 维护复杂度高，容易出错
#
# 解决方案：所有子agent使用全部可用工具（toolsets=None）
# 子agent已通过 goal 和 context 约束行为，无需额外工具限制
#
# 保留此映射以保持向后兼容，但不应再使用
CAPABILITY_TO_TOOLSETS = {
    "web_research": ["web", "browser"],
    "data_analysis": ["terminal", "file"],
    "code_generation": ["terminal", "file"],
    "file_operations": ["file", "terminal"],
    "api_integration": ["web", "terminal"],
    "cli_execution": ["terminal"],
    "document_processing": ["file"],
    "testing": ["terminal", "file"],
    "automation": ["terminal", "file", "cronjob"],
    "security": ["terminal", "file"],
    "monitoring": ["terminal"],
    "communication": ["web"]
}
# 注意：此映射已弃用，_infer_toolsets() 不再使用它


# ============================================================
# 性能配置
# ============================================================
MAX_CONCURRENT_AGENTS = None   # 由运行时控制，不设上限
DEFAULT_TIMEOUT = 300          # 默认超时（秒）
MAX_RETRIES = 3                # 最大重试次数
EMBEDDING_CACHE_TTL = 86400    # Embedding 缓存 TTL（秒）


# ============================================================
# 统计配置
# ============================================================
SUCCESS_RATE_ALPHA = 0.3       # 成功率 EMA 平滑系数
AVG_DURATION_ALPHA = 0.2       # 平均耗时 EMA 平滑系数


# ============================================================
# 日志配置
# ============================================================
LOG_LEVEL = "INFO"
LOG_FORMAT = "%(asctime)s [%(levelname)s] %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


# ============================================================
# 语义匹配配置
# ============================================================

# 匹配权重（2026-09-14 修订）：capability 维度已弃用（capabilities_embedding 2026-04-20 起不再生成），
#  → 权重归 0；能力仅在显式传 required_capabilities 时做子集过滤（matcher._filter_by_capabilities）
#  identity/experience/description 归一化：0.30 / 0.35 / 0.35（description 画像化后为主语义特征）
COMPREHENSIVE_WEIGHTS = {
    "identity": 0.30,
    "experience": 0.35,
    "capability": 0.0,
    "description": 0.35,
}

# 身份向量内部权重
IDENTITY_WEIGHTS = {
    "role": 0.40,          # 角色
    "personality": 0.30,   # 人格
    "values": 0.30         # 价值观
}

# 经验向量内部权重
EXPERIENCE_WEIGHTS = {
    "task_types": 0.70,    # 任务类型
    "description": 0.30    # 描述
}

# 默认人格
DEFAULT_PERSONALITY = "balanced"
DEFAULT_STYLE = "detailed"

# 专业化触发条件
SPECIALIST_MIN_TASKS = 3              # 最小重复次数
SPECIALIST_MIN_SUCCESS_RATE = 0.80    # 最小成功率

# 任务复杂度阈值
COMPLEXITY_LOW_KEYWORDS = 3           # 关键词数 ≤ 3 为低复杂度
COMPLEXITY_HIGH_KEYWORDS = 8          # 关键词数 ≥ 8 为高复杂度

# 领域检测关键词
DOMAIN_KEYWORDS = {
    "date_parsing": ["日期", "date", "时间", "时间段", "范围", "解析日期"],
    "dns_resolution": ["dns", "域名解析", "ip地址", "nslookup", "域名"],
    "port_scanning": ["端口", "masscan", "nmap", "扫描", "port"],
    "url_analysis": ["url", "网站", "域名", "http", "https"],
    "credential_detection": ["凭证", "敏感", "密码", "密钥", "token"],
    "file_processing": ["文件", "读取", "写入", "解析", "file"],
    "ai_analysis": ["ai", "分析", "分类", "评分", "智能"]
}

# 专家 Agent 配置
SPECIALIST_EXPIRE_DAYS = 30           # 专家 Agent 过期天数（未使用）
SPECIALIST_MAX_COUNT = 50             # 最大专家数量


# ============================================================
# 工具函数
# ============================================================
# Evolver 配置
# ============================================================
EVOLVER_OPTIMIZATION_THRESHOLD = 0.6   # 性能分数阈值
EVOLVER_MIN_TASKS_FOR_ANALYSIS = 3     # 最小任务数
EVOLVER_SUCCESS_RATE_DROP = 0.15       # 成功率下降阈值
EVOLVER_MAX_HISTORY = 20               # 最大优化历史数

# ============================================================
# Evolver 增强配置
# ============================================================
# 自适应阈值配置
EVOLVER_ADAPTIVE_THRESHOLD_ENABLED = True
EVOLVER_ADAPTIVE_WINDOW = 20          # 计算基线的任务窗口
EVOLVER_ADAPTIVE_Z_SCORE = 2.0        # 异常检测 Z 分数阈值

# 策略权重配置
EVOLVER_STRATEGY_WEIGHTS = {
    "description": 0.30,
    "keywords": 0.25,
    "capabilities": 0.20,
    "comprehensive": 0.25
}

# 经验向量索引配置
EVOLVER_EXPERIENCE_INDEX_ENABLED = True
EVOLVER_EXPERIENCE_TOP_K = 5          # 检索 Top-K 经验

# 优化谱系配置
EVOLVER_LINEAGE_ENABLED = True
EVOLVER_LINEAGE_MAX_DEPTH = 10        # 谱系最大深度

# 批量经验传播配置
EVOLVER_PROPAGATION_ENABLED = True
EVOLVER_PROPAGATION_MIN_SUCCESS_RATE = 0.80  # 传播源最小成功率
EVOLVER_PROPAGATION_MAX_TARGETS = 5          # 单次传播最大目标数

# 性能预测配置
EVOLVER_PREDICTION_ENABLED = True
EVOLVER_PREDICTION_RISK_THRESHOLD = 0.6  # 高风险阈值


# ============================================================
def ensure_directories():
    """确保所有必要目录存在"""
    POOL_DIR.mkdir(parents=True, exist_ok=True)
    AGENTS_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)


def get_capability_keywords() -> List[str]:
    """获取所有能力关键词"""
    keywords = []
    for cap_info in CAPABILITIES.values():
        keywords.extend(cap_info["keywords"])
    return list(set(keywords))


def get_capability_for_keyword(keyword: str) -> Optional[str]:
    """根据关键词获取能力名称"""
    keyword_lower = keyword.lower()
    for cap_name, cap_info in CAPABILITIES.items():
        if keyword_lower in [k.lower() for k in cap_info["keywords"]]:
            return cap_name
    return None


if __name__ == "__main__":
    print("[*] Agent Pool 配置信息:")
    print(f"  数据库路径: {DB_PATH}")
    print(f"  Agent 目录: {AGENTS_DIR}")
    print(f"  Embedding 模型: {EMBEDDING_MODEL}")
    print(f"  Embedding 维度: {EMBEDDING_DIM}")
    print(f"  复用阈值: {REUSE_THRESHOLD}")
    print(f"  借用阈值: {BORROW_THRESHOLD}")
    print(f"  能力数量: {len(CAPABILITIES)}")
    print(f"  总关键词数: {len(get_capability_keywords())}")