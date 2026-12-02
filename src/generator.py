#!/usr/bin/env python3
"""
Agent Pool - Generator 模块

生成新的 Agent 配置。
"""

import hashlib
import json
import logging
import random
import re
from datetime import datetime
from typing import Dict, List, Any, Optional

from config import (
    DEFAULT_MODEL,
    CAPABILITIES,
    AGENTS_DIR
)
from registry import registry
from database import execute_query
from vector_store import vector_store
from templates import template_manager
from prompt_templates import prompt_template_generator

logger = logging.getLogger(__name__)


# 匹配 root_<工作流>_step_<n> 形式的步骤 ID（工作流名可含中文）
_STEP_ID_RE = re.compile(r"root_[A-Za-z0-9_\u4e00-\u9fa5]+_step_\d+")
# 形如 (ID: ...) 的行内 ID 括注，连同括号整体删除
_INLINE_ID_RE = re.compile(r"[\(\（][^)\）]*\bID\s*[:：][^)\）]*[\)\）]")
# 8 位日期（20xxxxxx）。用数字边界而非 \b：\b 在中文相邻时不成立
_DATE_RE = re.compile(r"(?<!\d)20\d{6}(?!\d)")
# 残留的 "ID: xxx"（无括号）
_BARE_ID_RE = re.compile(r"\bID\s*[:：]\s*[^\s\)\），,。；;]*")
# 文本开头的 `## 任务` 标题行（hook 入口带、CLI 入口不带）。只认「整行仅标题」的形式：
# 其后必须是换行 / '#'（下一段标题紧贴）/ 文本结束，避免误吃 "## 任务清单" 这类真实内容。
_TASK_HEADING_RE = re.compile(r"^\s*#{1,6}[ \t]*任务[ \t]*[:：]?[ \t]*(?:\r?\n|(?=#)|$)")

# 步骤头：`## 步骤: 名称` / `步骤：名称`（允许 0-6 个 #）
_STEP_HEADING_RE = re.compile(r"^[ \t]*#{0,6}[ \t]*步骤[ \t]*[:：]", re.MULTILINE)
# 规范段终止符之一：角色行
_ROLE_LINE_RE = re.compile(r"^[ \t]*角色[ \t]*[:：]")
# 围栏起始（``` 或 ~~~）
_FENCE_PREFIXES = ("```", "~~~")
# 步骤字段块的首行，如 `**做什么**: ...` / `**执行指令**:`
_FIELD_LINE_RE = re.compile(r"^[ \t]*\*\*[^*\n]{1,30}\*\*[ \t]*[:：]")


def _split_blocks(lines: List[str]) -> List[List[str]]:
    """按空行切块，但不切在围栏内部。"""
    blocks: List[List[str]] = []
    current: List[str] = []
    in_fence = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(_FENCE_PREFIXES):
            in_fence = not in_fence
            current.append(line)
            continue
        if not in_fence and not stripped:
            if current:
                blocks.append(current)
                current = []
            continue
        current.append(line)
    if current:
        blocks.append(current)
    return blocks


def _canonical_task_text(task_description: Optional[str]) -> str:
    """取任务文本的「步骤规范段」。

    规则（按顺序）：
    1. 从第一个 `步骤:` 标题行起取样——丢弃 `## 任务` 之类的前置包装头；
    2. 围栏（``` / ~~~）外的 `角色:` 行终止；
    3. 按空行切块（不切围栏内部），只保留到**最后一个** `**字段**:` 块为止——
       其后追加的补充指令、收尾说明一律丢弃。
       实测：无 `---` 尾标的步骤 goal（占真实语料 6 成）靠这条规则才能忽略尾部。
    没有 `步骤:` 标题时原样返回——ad-hoc 任务沿用旧的整文取样行为。
    """
    text = task_description or ""
    if not text:
        return ""

    match = _STEP_HEADING_RE.search(text)
    if not match:
        return text

    lines: List[str] = []
    in_fence = False
    for line in text[match.start():].splitlines():
        stripped = line.strip()
        if stripped.startswith(_FENCE_PREFIXES):
            in_fence = not in_fence
            lines.append(line)
            continue
        if not in_fence and _ROLE_LINE_RE.match(line):
            break
        lines.append(line)

    blocks = _split_blocks(lines)
    last_field = -1
    for index, block in enumerate(blocks):
        if block and _FIELD_LINE_RE.match(block[0]):
            last_field = index
    kept = blocks[: last_field + 1] if last_field >= 0 else blocks
    return "\n".join(line for block in kept for line in block).strip()


def _task_signature(task_description: Optional[str]) -> str:
    """任务签名：取规范段 → 归一化 → sha256 前 16 位。

    归一化：去开头的 `## 任务` 标题行、去 8 位日期、去 root_<wf>_step_<n> 的 ID、
    去行内 ID 括注、压缩空白。
    步骤身份由「步骤名」承担，不由 ID、运行日期与入口包装头承担，因此同一步骤
    （无论从 hook 还是 CLI 进来、在哪天跑）得到相同签名，不同步骤名得到不同签名。
    取样范围：从 `步骤:` 标题行起，到围栏外 `角色:` 行或最后一个 `**字段**:` 块止；
    尾部追加的补充指令与前置包装头不参与签名。
    """
    text = _canonical_task_text(task_description)[:4000]
    text = _TASK_HEADING_RE.sub("", text, count=1)
    text = _INLINE_ID_RE.sub("", text)
    text = _STEP_ID_RE.sub("", text)
    text = _DATE_RE.sub("", text)
    text = _BARE_ID_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _find_reusable_agent(signature: str, source_workflow: Optional[str]) -> Optional[str]:
    """按任务签名找工作流内的可复用 Agent id。

    有工作流时走 registry.find_by_signature（其内部对双方 trim）；
    无工作流上下文时只认 source_workflow 为 NULL/空白的历史行——否则会复用
    任意工作流下的同签名 Agent，破坏任务 4 建立的工作流隔离。
    """
    if not signature:
        return None

    if source_workflow is not None:
        hit = registry.find_by_signature(signature, source_workflow)
        return hit["id"] if hit else None

    row: Any = execute_query(
        "SELECT id FROM agents WHERE task_signature = ? AND status = 'active'"
        " AND (source_workflow IS NULL OR trim(source_workflow) = '')"
        " ORDER BY success_rate DESC, COALESCE(last_used, '') DESC LIMIT 1",
        (signature,),
        fetch="one",
    )
    return row["id"] if row else None


class Generator:
    """Agent 生成器"""
    
    def generate(self, task_description: str,
                 required_capabilities: List[str] = None,
                 model: str = None,
                 preferences: Dict = None,
                 is_specialist: int = 0,
                 specialization_domain: str = None,
                 source_workflow: str = None) -> Dict[str, Any]:
        """
        生成新的 Agent 配置
        
        Args:
            task_description: 任务描述
            required_capabilities: 所需能力
            model: 模型名称
            preferences: 偏好设置
            is_specialist: 是否为专家 Agent (0/1)
            specialization_domain: 专业化领域
            source_workflow: 来源工作流名称（如果有工作流上下文）
        
        Returns:
            Dict: Agent 配置
        """
        # 生成 Agent ID
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        random_suffix = random.randint(100000, 999999)

        # 专家 Agent 使用领域名称作为 ID 前缀
        if is_specialist == 1 and specialization_domain:
            agent_id = f"specialist-{specialization_domain}-{timestamp}-{random_suffix}"
        else:
            # 普通 Agent 保持原逻辑，但添加随机后缀确保唯一性
            safe_name = task_description[:30].replace(" ", "-").lower()
            safe_name = "".join(c if c.isalnum() or c == "-" else "" for c in safe_name)
            agent_id = f"{safe_name}-generated-{timestamp}-{random_suffix}"
        
        # 推断能力
        if not required_capabilities:
            required_capabilities = self._infer_capabilities(task_description)
        
        # 推断关键词
        keywords = self._infer_keywords(task_description, required_capabilities)

        # 能力画像化：description 用结构化能力画像（防任务原文污染），关键词画像词优先
        profile_description = None
        profile_keywords = []
        try:
            from profile import build_agent_profile
            _profile = build_agent_profile(task_description)
            profile_description = _profile.get("description")
            profile_keywords = _profile.get("keywords") or []
            # 剔除任务文本中出现的文件扩展名碎片（如 urls.txt → "txt"）
            ext_fragments = {
                m.group(1)
                for m in re.finditer(r"\.([a-zA-Z0-9]{1,8})(?![a-zA-Z0-9])",
                                     task_description.lower())
            }
            if ext_fragments:
                profile_keywords = [k for k in profile_keywords if k not in ext_fragments]
        except ImportError:
            pass  # 画像模块不可用 → 保持原行为（description=任务原文、_infer_keywords）
        
        # 推断技能
        skills = self._infer_skills(required_capabilities)
        
        # 获取模板推荐作为参考
        template_rec = template_manager.recommend_template(task_description, required_capabilities)
        
        # 准备上下文用于生成提示词
        context = {
            "task_description": task_description,
            "task_type": self._infer_task_type(task_description),
            "required_capabilities": required_capabilities or [],
            "time_constraint": "normal",
            "environment": "development",
            "risk_tolerance": "medium",
            "receiver": "main_agent",
            "output_usage": "direct",
            "token_budget": "normal"
        }
        
        # 生成提示词（供主 Agent 推断字段用）
        field_prompts = prompt_template_generator.generate_all_prompts(context)
        
        # 构建配置（字段待补全）
        # personality/style/values 由主 Agent 根据提示词推导，执行时补全
        # preferences 复制一份，避免把画像串写回调用方传入的字典
        prefs = dict(preferences) if preferences else {
            "timeout": 300,
            "max_retries": 3,
            "verbose": True
        }
        # 画像串保留在 preferences，不覆盖 description（description 必须是任务原文，
        # 否则同一工作流步骤下次匹配时相似度崩到 0.42，永远走 generate）
        if profile_description:
            prefs["profile_description"] = profile_description
        config = {
            "id": agent_id,
            "name": f"Generated: {task_description[:50]}",
            "role": template_rec["role"],
            "personality": None,  # 待补全
            "personality_desc": None,
            "style": None,  # 待补全
            "style_desc": None,
            "values": None,  # 待补全
            "values_desc": None,
            "field_prompts": json.dumps(field_prompts, ensure_ascii=False),
            "description": task_description[:4000],
            "task_signature": _task_signature(task_description),
            "model": model or DEFAULT_MODEL,
            "skills": skills,
            "capabilities": template_rec.get("capabilities", required_capabilities or []),
            "preferences": prefs,
            "keywords": profile_keywords if profile_keywords else keywords,
            "evolvable": True,
            "generated": True,
            "is_specialist": is_specialist,
            "source_workflow": source_workflow  # 来源工作流（用于专家匹配隔离）
        }
        
        # 专家 Agent 额外字段
        if is_specialist:
            config["specialization_domain"] = specialization_domain or self._infer_domain(task_description)
            config["name"] = f"Specialist: {config['specialization_domain']}"
        
        return config
    
    def generate_and_save(self, task_description: str,
                          required_capabilities: List[str] = None,
                          model: str = None,
                          preferences: Dict = None,
                          is_specialist: int = 0,
                          specialization_domain: str = None,
                          source_workflow: str = None) -> str:
        """
        生成并保存 Agent
        
        Args:
            task_description: 任务描述
            required_capabilities: 所需能力
            model: 模型名称
            preferences: 偏好设置
            is_specialist: 是否为专家 Agent (0/1)
            specialization_domain: 专业化领域
            source_workflow: 来源工作流名称（如果有工作流上下文）
        
        Returns:
            str: Agent ID
        """
        # 幂等：同签名 + 同来源工作流已存在就直接复用，不新建、不重复写向量。
        # 依据：工作流重跑同一步骤时，旧行为每次生成新 agent（签名相同、id 不同），
        # 长期把 agents 表与向量库撑大且污染匹配。
        signature = _task_signature(task_description)
        existing_id = _find_reusable_agent(signature, source_workflow)
        if existing_id:
            self._record_config_drift(existing_id, task_description,
                                      required_capabilities, model)
            registry.touch_agent(existing_id)
            return existing_id

        config = self.generate(
            task_description,
            required_capabilities,
            model,
            preferences,
            is_specialist,
            specialization_domain,
            source_workflow
        )
        
        agent_id = registry.add_agent(config)
        
        # 添加向量
        vector_store.add_vector(
            agent_id=agent_id,
            name=config["name"],
            description=config["description"],
            capabilities=config["capabilities"],
            keywords=config["keywords"]
        )
        
        return agent_id
    
    def _resolved_capabilities(self, task_description: str,
                               required_capabilities: List[str] = None) -> List[str]:
        """按 generate() 的落库口径折算 capabilities。

        generate() 存的是模板推荐能力（required_capabilities 只参与选型、不直接入库），
        漂移比较必须用同一口径，否则「传了能力但模板没变」会被误报成漂移。
        """
        template_rec = template_manager.recommend_template(task_description, required_capabilities)
        return list(template_rec.get("capabilities") or required_capabilities or [])

    def _record_config_drift(self, agent_id: str, task_description: str,
                             required_capabilities: List[str] = None,
                             model: str = None) -> Dict[str, Any]:
        """签名命中但「此刻重新生成会得到不同配置」时告警并落盘。

        复用是已裁定行为：这里只观察，不新建、不改返回值。漂移项写入旧 agent 的
        preferences['config_drift']（形如 {"model": [旧, 新]}），供人工/evolver 后续裁决。
        """
        old_agent = registry.get_agent(agent_id) or {}
        if not old_agent:  # 行已消失（并发删除）：没有可比较的旧配置
            return {}
        drift: Dict[str, Any] = {}

        old_model = old_agent.get("model")
        new_model = model or DEFAULT_MODEL
        if old_model and old_model != new_model:
            drift["model"] = [old_model, new_model]

        old_caps = sorted(set(old_agent.get("capabilities") or []))
        new_caps = sorted(set(self._resolved_capabilities(task_description, required_capabilities)))
        if old_caps != new_caps:
            drift["capabilities"] = [old_caps, new_caps]

        if not drift:
            return {}

        prefs = old_agent.get("preferences")
        prefs = dict(prefs) if isinstance(prefs, dict) else {}
        prefs["config_drift"] = drift
        registry.update_agent(agent_id, {"preferences": prefs})
        logger.warning(
            "签名命中但配置漂移: agent_id=%s workflow=%s drift=%s（仍复用旧 agent）",
            agent_id, old_agent.get("source_workflow"), drift,
        )
        return drift

    def _infer_capabilities(self, task_description: str) -> List[str]:
        """
        从任务描述推断所需能力
        
        Args:
            task_description: 任务描述
        
        Returns:
            List[str]: 能力列表
        """
        desc_lower = task_description.lower()
        capabilities = []
        
        for cap_name, cap_info in CAPABILITIES.items():
            for keyword in cap_info["keywords"]:
                if keyword in desc_lower:
                    capabilities.append(cap_name)
                    break
        
        return list(set(capabilities))
    
    def _infer_keywords(self, task_description: str,
                        capabilities: List[str]) -> List[str]:
        """
        推断关键词
        
        Args:
            task_description: 任务描述
            capabilities: 能力列表
        
        Returns:
            List[str]: 关键词列表
        """
        keywords = []
        
        # 从能力中提取关键词
        for cap in capabilities:
            if cap in CAPABILITIES:
                keywords.extend(CAPABILITIES[cap]["keywords"])
        
        # 从任务描述中提取重要词
        # 简单实现：提取 4 字以上的词
        words = task_description.split()
        for word in words:
            if len(word) >= 4:
                keywords.append(word.lower())
        
        return list(set(keywords))
    
    def _infer_skills(self, capabilities: List[str]) -> List[str]:
        """
        根据能力推断所需技能
        
        Args:
            capabilities: 能力列表
        
        Returns:
            List[str]: 技能列表
        """
        # 能力到技能的映射
        capability_skills = {
            "web_research": ["web-search", "brave-search"],
            "data_analysis": ["data-science"],
            "code_generation": ["code-generation"],
            "file_operations": ["filesystem"],
            "api_integration": ["http-client"],
            "cli_execution": ["terminal", "shell-script"],
            "document_processing": ["document-processing"],
            "testing": ["test-driven-development"],
            "automation": ["automation-workflows"],
            "security": ["security", "credential-detection-manual"],
            "monitoring": ["monitoring"],
            "communication": ["communication"]
        }
        
        skills = []
        for cap in capabilities:
            if cap in capability_skills:
                skills.extend(capability_skills[cap])
        
        return list(set(skills))
    
    def _infer_role(self, task_description: str) -> str:
        """
        推断 Agent 角色
        
        Args:
            task_description: 任务描述
        
        Returns:
            str: 角色名称
        """
        desc_lower = task_description.lower()
        
        role_keywords = {
            "researcher": ["research", "search", "find", "lookup", "investigate"],
            "developer": ["code", "implement", "develop", "write", "build"],
            "analyst": ["analyze", "analyze", "process", "transform", "statistics"],
            "executor": ["execute", "run", "perform", "complete", "do"],
            "tester": ["test", "verify", "validate", "check"],
            "assistant": ["help", "assist", "support", "guide"]
        }
        
        for role, keywords in role_keywords.items():
            for kw in keywords:
                if kw in desc_lower:
                    return role
        
        return "assistant"
    
    def _infer_domain(self, task_description: str) -> str:
        """
        推断专业化领域
        
        Args:
            task_description: 任务描述
        
        Returns:
            str: 领域名称
        """
        desc_lower = task_description.lower()
        
        domain_keywords = {
            "asset-collection": ["asset", "资产", "收集", "收集", "scan", "扫描", "domain", "子域"],
            "credential-detection": ["credential", "凭证", "secret", "敏感", "password", "密码"],
            "web-reconnaissance": ["recon", "侦察", "crawl", "爬取", "spider", "蜘蛛"],
            "vulnerability-scan": ["vuln", "漏洞", "scan", "扫描", "security", "安全"],
            "code-analysis": ["code", "代码", "分析", "静态", "static", "review", "审计"]
        }
        
        for domain, keywords in domain_keywords.items():
            for kw in keywords:
                if kw in desc_lower:
                    return domain
        
        return "general"
    
    def _infer_task_type(self, task_description: str) -> str:
        """
        推断任务类型
        
        Args:
            task_description: 任务描述
        
        Returns:
            str: 任务类型
        """
        desc_lower = task_description.lower()
        
        # 任务类型关键词映射
        type_keywords = {
            "research": ["research", "研究", "分析", "analyze", "investigate", "调查"],
            "execution": ["执行", "execute", "运行", "run", "deploy", "部署", "install", "安装"],
            "testing": ["test", "测试", "验证", "verify", "audit", "审计", "review", "审查"],
            "development": ["开发", "develop", "创建", "create", "实现", "implement", "设计", "design"],
            "monitoring": ["监控", "monitor", "检测", "detect", "watch", "观察"]
        }
        
        for task_type, keywords in type_keywords.items():
            for kw in keywords:
                if kw in desc_lower:
                    return task_type
        
        return "general"


# 全局实例
generator = Generator()


if __name__ == "__main__":
    print("[*] 测试 Generator...")
    
    # 测试生成
    task = "执行终端命令检测敏感凭证"
    config = generator.generate(task)
    
    print(f"  任务: {task}")
    print(f"  Agent ID: {config['id']}")
    print(f"  角色: {config['role']}")
    print(f"  能力: {config['capabilities']}")
    print(f"  技能: {config['skills']}")
    print(f"  关键词: {config['keywords'][:10]}...")
    
    print("\n[✓] Generator 测试完成")