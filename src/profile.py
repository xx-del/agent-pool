"""Agent 能力画像生成——只反映"擅长完成什么任务"，不注入任何无关内容。"""
import re
from typing import List

STOPWORDS = {
    "的", "是", "在", "和", "与", "或", "有", "无", "不", "为", "了", "对", "将",
    "被", "把", "等", "时", "中", "上", "下", "内", "外", "前", "后", "这", "那",
    "该", "此", "其", "如", "若", "则", "但", "而", "且", "也", "都", "就", "才",
    "只", "仅", "最", "很", "更", "还", "又", "再", "已", "正", "要", "会", "能",
    "可", "应", "需", "须", "进行", "执行", "检测", "脚本", "步骤",
    "条件", "满足", "输出", "结果", "文件", "路径", "目录", "the", "a", "an", "is",
    "are", "was", "were", "be", "been", "being", "have", "has", "had", "do", "does",
    "did", "will", "would", "could", "should", "may", "might", "must", "can", "to",
    "of", "in", "for", "on", "with", "at", "by", "from", "as", "into", "through",
    "during", "before", "after", "above", "below", "between", "under", "again",
    "further", "then", "once", "and", "but", "or", "nor", "so", "yet", "both",
    "each", "few", "more", "most", "other", "some", "such", "no", "not", "only",
    "own", "same", "than", "too", "very", "just", "now", "agent", "task", "请"
}

TASK_TYPE_PHRASE = {
    "cli_execution": "命令行执行",
    "file_operation": "文件操作",
    "security_scan": "安全检测",
    "ai_analysis": "智能分析",
    "data_processing": "数据处理",
    "network_operation": "网络操作",
    "general": "通用任务",
}

MAX_PROFILE_LEN = 200
MAX_KEYWORDS = 20
MAX_KEYWORD_LEN = 40
# 中文关键词上限：超过即视为整句/描述碎片，丢弃（宁可少不可脏）
MAX_CN_TERM_LEN = 8
# 常见文件扩展名：分词后独立成 token（如 urls.txt 切出的 txt）时一律剔除。
# 注意：url/api 等纯领域词不在表内，不受影响。
FILE_EXTENSIONS = {
    "txt", "json", "md", "csv", "yaml", "yml", "log", "py", "js",
    "html", "css", "png", "jpg", "zip", "rar", "pdf",
}


def _json_unescape(word: str) -> str:
    # 含字面 \uXXXX 序列 = JSON 双重编码污染的原始标记，无法作为可信关键词 → 丢弃
    return "" if "\\u" in word else word


def clean_keywords(raw: List[str]) -> List[str]:
    seen = set()
    out = []
    for w in raw or []:
        if not isinstance(w, str):
            continue
        w = _json_unescape(w).strip().lower()
        if not w or len(w) <= 1 or len(w) > MAX_KEYWORD_LEN:
            continue
        if w in STOPWORDS:
            continue
        if w not in seen:
            seen.add(w)
            out.append(w)
    return sorted(out)[:MAX_KEYWORDS]


def _extract_terms(text: str) -> List[str]:
    tokens = re.findall(r"[\u4e00-\u9fa5]{2,}|[a-zA-Z][a-zA-Z0-9_-]{1,}", text.lower())
    out = []
    for t in tokens:
        if t in STOPWORDS:
            continue
        # 中文整句不作关键词：超过上限的 token 直接丢弃（宁可少不可脏）
        if t[0] >= "\u4e00" and len(t) > MAX_CN_TERM_LEN:
            continue
        # 仅剔除明显路径碎片：http 开头 / 斜杠开头 / 已知扩展名独立成词或带点后缀。
        # 纯领域词（tcp_scan/port_scan/deep_scan/webadmin_url_list）即便含 _ 也保留。
        if t.startswith("http") or t.startswith("/"):
            continue
        if t in FILE_EXTENSIONS or any(t.endswith("." + ext) for ext in FILE_EXTENSIONS):
            continue
        out.append(t)
    return out


def build_agent_profile(task_description: str,
                        task_type: str = None,
                        domains: List[str] = None) -> dict:
    terms = _extract_terms(task_description)
    keywords = clean_keywords(terms)
    domain_phrase = "、".join(domains) if domains else ""
    type_phrase = TASK_TYPE_PHRASE.get(task_type or "", "通用任务")
    desc_parts = [type_phrase]
    if domain_phrase:
        desc_parts.append(f"领域:{domain_phrase}")
    if keywords:
        desc_parts.append("关键词:" + " ".join(keywords[:8]))
    profile = "；".join(desc_parts)[:MAX_PROFILE_LEN]
    return {"description": profile, "keywords": keywords}