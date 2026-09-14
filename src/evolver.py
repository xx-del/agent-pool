#!/usr/bin/env python3
"""
Agent Pool - Evolver 模块

Agent 自我优化模块，支持：
- 性能分析：分析 Agent 执行历史和成功率
- 优化建议生成：根据性能数据生成优化建议
- 优化应用：将优化应用到 Agent 配置
- 经验查询：基于向量相似度查询相关经验

移植自 Node.js 版 evolver.js
"""

import json
import statistics
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field

from database import execute_query, execute_insert, execute_update
from registry import registry
from vector_store import vector_store
from config import (
    EVOLVER_OPTIMIZATION_THRESHOLD,    # 优化触发阈值
    EVOLVER_MIN_TASKS_FOR_ANALYSIS,    # 最小任务数
    EVOLVER_SUCCESS_RATE_DROP,         # 成功率下降阈值
    # Evolver 增强配置
    EVOLVER_ADAPTIVE_THRESHOLD_ENABLED,
    EVOLVER_ADAPTIVE_WINDOW,
    EVOLVER_ADAPTIVE_Z_SCORE,
    EVOLVER_LINEAGE_ENABLED,
    EVOLVER_LINEAGE_MAX_DEPTH,
    EVOLVER_PROPAGATION_ENABLED,
    EVOLVER_PROPAGATION_MIN_SUCCESS_RATE,
    EVOLVER_PROPAGATION_MAX_TARGETS
)


# ============================================================
# 数据类定义
# ============================================================

@dataclass
class PerformanceAnalysis:
    """性能分析结果"""
    agent_id: str
    timestamp: str
    score: float                    # 综合性能分数 (0-1)
    success_rate: float             # 成功率
    avg_duration: float             # 平均耗时
    total_tasks: int                # 总任务数
    recent_trend: str               # 趋势: improving/stable/declining
    capability_usage: Dict[str, int]  # 能力使用频率
    failure_patterns: List[str]       # 失败模式
    recommendations: List[Dict]       # 优化建议


@dataclass
class Optimization:
    """优化建议"""
    agent_id: str
    timestamp: str
    changes: Dict[str, Any]         # 配置变更
    reason: str                     # 优化原因
    expected_improvement: str       # 预期改进
    confidence: float               # 置信度 (0-1)


# ============================================================
# Evolver 类
# ============================================================

class Evolver:
    """Agent 自我优化器"""
    
    def __init__(self):
        self.min_tasks = EVOLVER_MIN_TASKS_FOR_ANALYSIS
        self.optimization_threshold = EVOLVER_OPTIMIZATION_THRESHOLD
        self.success_rate_drop = EVOLVER_SUCCESS_RATE_DROP
    
    # ============================================================
    # 自适应阈值
    # ============================================================
    
    class AdaptiveThreshold:
        """自适应阈值管理器"""
        
        def __init__(self, baseline_mean: float, baseline_std: float):
            self.mean = baseline_mean
            self.std = baseline_std
        
        def is_abnormal(self, current_score: float, z_threshold: float = 2.0) -> bool:
            """判断当前分数是否异常"""
            if self.std == 0:
                return abs(current_score - self.mean) > 0.2
            
            z_score = (current_score - self.mean) / self.std
            return abs(z_score) > z_threshold
        
        def to_dict(self) -> Dict:
            return {"mean": self.mean, "std": self.std}
    
    def _calculate_baseline(self, agent_id: str, 
                             window: int = None) -> Optional[AdaptiveThreshold]:
        """计算 Agent 的性能基线"""
        actual_window = window or EVOLVER_ADAPTIVE_WINDOW
        
        # 获取历史任务
        tasks = self._get_recent_tasks(agent_id, limit=actual_window)
        
        if len(tasks) < 5:  # 最少需要 5 个任务
            return None
        
        # 计算历史分数
        scores = []
        for task in tasks:
            if task["status"] == "success":
                scores.append(1.0)
            else:
                scores.append(0.0)
        
        if not scores:
            return None
        
        # 计算均值和标准差
        mean = statistics.mean(scores)
        std = statistics.stdev(scores) if len(scores) > 1 else 0.0
        
        # 存储到数据库
        execute_update(
            """INSERT OR REPLACE INTO adaptive_thresholds 
               (agent_id, baseline_mean, baseline_std, last_updated)
               VALUES (?, ?, ?, ?)""",
            (agent_id, mean, std, datetime.now().isoformat())
        )
        
        return self.AdaptiveThreshold(mean, std)
    
    def _get_adaptive_threshold(self, agent_id: str) -> Optional[AdaptiveThreshold]:
        """获取 Agent 的自适应阈值"""
        if not EVOLVER_ADAPTIVE_THRESHOLD_ENABLED:
            return None
        
        # 从数据库读取
        rows = execute_query(
            "SELECT * FROM adaptive_thresholds WHERE agent_id = ?",
            (agent_id,)
        )
        
        if rows:
            row = rows[0]
            return self.AdaptiveThreshold(
                baseline_mean=row["baseline_mean"],
                baseline_std=row["baseline_std"]
            )
        
        # 未找到，重新计算
        return self._calculate_baseline(agent_id)
    
    # ============================================================
    # 性能分析
    # ============================================================
    
    def analyze_agent(self, agent_id: str) -> PerformanceAnalysis:
        """
        分析 Agent 性能
        
        Args:
            agent_id: Agent ID
        
        Returns:
            PerformanceAnalysis: 性能分析结果
        """
        print(f"\n[Evolver] 分析 Agent {agent_id}...")
        
        # 获取 Agent 配置
        agent = registry.get_agent(agent_id)
        if agent is None:
            raise ValueError(f"Agent {agent_id} 不存在")
        
        # 获取统计数据
        stats = self._get_stats(agent_id)
        
        # 获取任务历史
        tasks = self._get_recent_tasks(agent_id, limit=20)
        
        # 获取记忆
        memory = self._get_memory(agent_id)
        
        # 计算性能分数
        score = self._calculate_performance_score(stats, tasks)
        
        # 分析趋势
        trend = self._analyze_trend(tasks)
        
        # 分析能力使用
        capability_usage = self._analyze_capability_usage(tasks)
        
        # 分析失败模式
        failure_patterns = self._analyze_failure_patterns(tasks)
        
        # 生成建议
        recommendations = self._generate_recommendations(
            agent, stats, tasks, memory, score, trend, failure_patterns
        )
        
        analysis = PerformanceAnalysis(
            agent_id=agent_id,
            timestamp=datetime.now().isoformat(),
            score=score,
            success_rate=stats.get("success_rate", 0.0),
            avg_duration=stats.get("avg_duration_seconds", 0.0),
            total_tasks=stats.get("total_tasks", 0),
            recent_trend=trend,
            capability_usage=capability_usage,
            failure_patterns=failure_patterns,
            recommendations=recommendations
        )
        
        print(f"  性能分数: {score:.2f}")
        print(f"  成功率: {analysis.success_rate:.2%}")
        print(f"  趋势: {trend}")
        print(f"  建议数: {len(recommendations)}")
        
        return analysis
    
    def _get_stats(self, agent_id: str) -> Dict:
        """获取统计数据"""
        rows = execute_query(
            "SELECT * FROM stats WHERE agent_id = ?",
            (agent_id,)
        )
        if rows:
            row = rows[0]
            # stats 表返回的是字典
            def _safe_load(raw, default):
                try:
                    return json.loads(raw) if raw else default
                except (json.JSONDecodeError, TypeError):
                    return default

            return {
                "total_tasks": row.get("total_tasks", 0),
                "success_tasks": row.get("success_tasks", 0),
                "failed_tasks": row.get("failed_tasks", 0),
                "success_rate": row.get("success_rate", 0.0),
                "avg_duration_seconds": row.get("avg_duration_seconds", 0.0),
                "capability_scores": _safe_load(row.get("capability_scores", "{}"), {}),
                "recent_tasks": _safe_load(row.get("recent_tasks", "[]"), [])
            }
        # 如果 stats 表没有数据，从 agents 表获取
        agent = registry.get_agent(agent_id)
        if agent:
            return {
                "total_tasks": agent.get("total_tasks", 0),
                "success_tasks": 0,
                "failed_tasks": 0,
                "success_rate": agent.get("success_rate", 0.0),
                "avg_duration_seconds": agent.get("avg_duration", 0.0),
                "capability_scores": {},
                "recent_tasks": []
            }
        return {}
    
    def _get_recent_tasks(self, agent_id: str, limit: int = 20) -> List[Dict]:
        """获取最近任务历史"""
        rows = execute_query(
            """SELECT * FROM tasks 
               WHERE agent_id = ? 
               ORDER BY timestamp DESC 
               LIMIT ?""",
            (agent_id, limit)
        )
        
        tasks = []
        for row in rows:
            # tasks 表返回的是字典
            try:
                caps = row.get("capabilities", "[]")
                tasks.append({
                    "task_id": row.get("task_id", ""),
                    "timestamp": row.get("timestamp", ""),
                    "status": row.get("status", "unknown"),
                    "duration": row.get("duration", 0),
                    "capabilities": json.loads(caps) if caps else [],
                    "error": row.get("error"),
                    "strategy": row.get("strategy")
                })
            except (json.JSONDecodeError, IndexError):
                continue
        
        return tasks
    
    def _get_memory(self, agent_id: str) -> Dict:
        """获取 Agent 记忆"""
        rows = execute_query(
            "SELECT * FROM memory WHERE agent_id = ?",
            (agent_id,)
        )
        if rows:
            row = rows[0]
            # memory 表返回的是字典
            learnings = row.get("learnings", "[]")
            preferences = row.get("preferences", "{}")
            history = row.get("optimization_history", "[]")

            def _safe_load(raw, default):
                try:
                    return json.loads(raw) if raw else default
                except (json.JSONDecodeError, TypeError):
                    return default

            return {
                "learnings": _safe_load(learnings, []),
                "preferences": _safe_load(preferences, {}),
                "optimization_history": _safe_load(history, [])
            }
        return {"learnings": [], "preferences": {}, "optimization_history": []}
    
    def _calculate_performance_score(self, stats: Dict, tasks: List[Dict]) -> float:
        """计算性能分数"""
        if not tasks:
            return 0.5
        
        # 成功率权重 60%
        success_rate = stats.get("success_rate", 0.5)
        
        # 耗时权重 20%（相对于平均水平的倒数）
        avg_duration = stats.get("avg_duration_seconds", 60)
        duration_score = min(1.0, 60 / max(avg_duration, 1))  # 60秒为基准
        
        # 趋势权重 20%
        trend_score = 0.5
        if len(tasks) >= 5:
            recent_5 = [t for t in tasks[:5] if t["status"] == "success"]
            older_5 = [t for t in tasks[5:10] if t["status"] == "success"]
            if len(older_5) > 0:
                recent_rate = len(recent_5) / 5
                older_rate = len(older_5) / min(len(older_5), 5)
                if recent_rate > older_rate:
                    trend_score = 0.7
                elif recent_rate < older_rate:
                    trend_score = 0.3
        
        score = success_rate * 0.6 + duration_score * 0.2 + trend_score * 0.2
        return min(1.0, max(0.0, score))
    
    def _analyze_trend(self, tasks: List[Dict]) -> str:
        """分析趋势"""
        if len(tasks) < 5:
            return "stable"
        
        recent_5 = [t for t in tasks[:5] if t["status"] == "success"]
        older_5 = [t for t in tasks[5:10] if t["status"] == "success"]
        
        if len(older_5) == 0:
            return "stable"
        
        recent_rate = len(recent_5) / 5
        older_rate = len(older_5) / min(len(older_5), 5)
        
        if recent_rate > older_rate + 0.1:
            return "improving"
        elif recent_rate < older_rate - 0.1:
            return "declining"
        else:
            return "stable"
    
    def _analyze_capability_usage(self, tasks: List[Dict]) -> Dict[str, int]:
        """分析能力使用频率"""
        usage = {}
        for task in tasks:
            caps = task.get("capabilities", [])
            for cap in caps:
                usage[cap] = usage.get(cap, 0) + 1
        return usage
    
    def _analyze_failure_patterns(self, tasks: List[Dict]) -> List[str]:
        """分析失败模式"""
        patterns = []
        failed_tasks = [t for t in tasks if t["status"] == "failed"]
        
        # 分析错误类型
        error_types = {}
        for task in failed_tasks:
            error = task.get("error", "unknown")
            error_types[error] = error_types.get(error, 0) + 1
        
        # 找出高频错误
        for error, count in error_types.items():
            if count >= 2:
                patterns.append(f"{error}: {count}次")
        
        return patterns
    
    def _generate_recommendations(self, agent: Dict, stats: Dict, 
                                   tasks: List[Dict], memory: Dict,
                                   score: float, trend: str,
                                   failure_patterns: List[str]) -> List[Dict]:
        """生成优化建议"""
        recommendations = []
        
        # 1. 成功率下降 → 建议优化描述
        if trend == "declining":
            recommendations.append({
                "type": "description",
                "priority": "high",
                "reason": "成功率呈下降趋势",
                "suggestion": "更新 Agent 描述以更准确反映其能力范围"
            })
        
        # 2. 失败模式 → 建议添加能力或关键词
        if failure_patterns:
            recommendations.append({
                "type": "keywords",
                "priority": "medium",
                "reason": f"存在失败模式: {', '.join(failure_patterns[:3])}",
                "suggestion": "添加相关关键词以提高匹配准确度"
            })
        
        # 3. 性能分数低 → 综合优化
        if score < 0.5:
            recommendations.append({
                "type": "comprehensive",
                "priority": "high",
                "reason": f"性能分数较低 ({score:.2f})",
                "suggestion": "考虑重新设计 Agent 或标记为 inactive"
            })
        
        # 4. 能力使用不均衡 → 建议调整能力标签
        capability_usage = self._analyze_capability_usage(tasks)
        if capability_usage:
            used_caps = set(capability_usage.keys())
            declared_caps = set(agent.get("capabilities", []))
            
            unused = declared_caps - used_caps
            if unused and len(used_caps) > 0:
                recommendations.append({
                    "type": "capabilities",
                    "priority": "low",
                    "reason": f"以下能力未被使用: {unused}",
                    "suggestion": "考虑移除未使用的能力标签"
                })
        
        return recommendations
    
    # ============================================================
    # 优化建议生成
    # ============================================================
    
    def generate_optimization(self, agent_id: str) -> Optimization:
        """
        生成优化建议
        
        Args:
            agent_id: Agent ID
        
        Returns:
            Optimization: 优化建议
        """
        print(f"\n[Evolver] 生成优化建议: {agent_id}")
        
        # 分析性能
        analysis = self.analyze_agent(agent_id)
        
        # 如果没有建议，返回空优化
        if not analysis.recommendations:
            return Optimization(
                agent_id=agent_id,
                timestamp=datetime.now().isoformat(),
                changes={},
                reason="无需优化",
                expected_improvement="维持现状",
                confidence=0.5
            )
        
        # 选择最高优先级的建议
        top_rec = max(analysis.recommendations, key=lambda r: 
            {"high": 3, "medium": 2, "low": 1}.get(r["priority"], 0))
        
        # 生成具体变更
        changes = self._generate_changes(analysis, top_rec)
        
        optimization = Optimization(
            agent_id=agent_id,
            timestamp=datetime.now().isoformat(),
            changes=changes,
            reason=top_rec["reason"],
            expected_improvement=top_rec["suggestion"],
            confidence=0.7 if top_rec["priority"] == "high" else 0.5
        )
        
        if changes:
            print(f"  变更: {json.dumps(changes, ensure_ascii=False)}")
            print(f"  原因: {optimization.reason}")
        
        return optimization
    
    def _generate_changes(self, analysis: PerformanceAnalysis, 
                          recommendation: Dict) -> Dict[str, Any]:
        """生成具体配置变更"""
        changes = {}
        rec_type = recommendation["type"]
        
        if rec_type == "description":
            # 更新描述 -> 改为写入 preferences.known_issues，避免污染 description 文本
            agent = registry.get_agent(analysis.agent_id)
            old_prefs = agent.get("preferences")
            if isinstance(old_prefs, str):
                try:
                    new_prefs = json.loads(old_prefs) if old_prefs else {}
                except (json.JSONDecodeError, TypeError):
                    new_prefs = {}
            elif isinstance(old_prefs, dict):
                new_prefs = dict(old_prefs)
            else:
                new_prefs = {}
            known_issues = new_prefs.get("known_issues", [])
            if not isinstance(known_issues, list):
                known_issues = []
            for pattern in analysis.failure_patterns[:3]:
                if pattern not in known_issues:
                    known_issues.append(pattern)
            new_prefs["known_issues"] = known_issues
            changes["preferences"] = new_prefs
        
        elif rec_type == "keywords":
            # 添加关键词
            agent = registry.get_agent(analysis.agent_id)
            old_keywords = agent.get("keywords", [])
            # 从失败模式提取关键词
            new_keywords = []
            for pattern in analysis.failure_patterns[:2]:
                words = pattern.split(":")[0].split()
                new_keywords.extend([w.lower() for w in words if len(w) > 3])
            changes["keywords"] = list(set(old_keywords + new_keywords))
        
        elif rec_type == "capabilities":
            # 调整能力
            agent = registry.get_agent(analysis.agent_id)
            old_caps = agent.get("capabilities", [])
            usage = analysis.capability_usage
            # 移除未使用的能力（保守策略）
            used_caps = [cap for cap in old_caps if usage.get(cap, 0) > 0]
            if len(used_caps) < len(old_caps):
                changes["capabilities"] = used_caps
        
        elif rec_type == "comprehensive":
            # 综合优化：标记为需要人工审核
            changes["status"] = "needs_review"
            changes["review_reason"] = recommendation["reason"]
        
        return changes
    
    # ============================================================
    # 优化应用
    # ============================================================
    
    def apply_optimization(self, agent_id: str, optimization: Optimization) -> bool:
        """
        应用优化
        
        Args:
            agent_id: Agent ID
            optimization: 优化建议
        
        Returns:
            bool: 是否成功
        """
        if not optimization.changes:
            print(f"\n[Evolver] 无需应用优化: {agent_id}")
            return True
        
        print(f"\n[Evolver] 应用优化: {agent_id}")
        print(f"  变更: {json.dumps(optimization.changes, ensure_ascii=False)}")
        
        try:
            # 更新 Agent 配置
            agent = registry.get_agent(agent_id)
            if agent is None:
                return False

            # 应用变更前快照（供真回滚使用；status 缺省为 active，空列表/空串原样保留）
            before_changes = {}
            for key in optimization.changes:
                if key in ["status", "description", "keywords", "capabilities", "preferences"]:
                    value = agent.get(key)
                    before_changes[key] = value if value is not None else ("active" if key == "status" else None)
            before_score = float(agent.get("success_rate", 0.0) or 0.0)
            
            # 应用变更
            for key, value in optimization.changes.items():
                if key == "status":
                    execute_update(
                        "UPDATE agents SET status = ?, updated_at = ? WHERE id = ?",
                        (value, datetime.now().isoformat(), agent_id)
                    )
                elif key in ["description", "keywords", "capabilities", "preferences"]:
                    execute_update(
                        f"UPDATE agents SET {key} = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(value) if isinstance(value, (list, dict)) else value,
                         datetime.now().isoformat(), agent_id)
                    )
            
            # 画像/关键词变更 → 向量同步（fail-open：同步失败不阻断优化）。
            # 注：description 类建议在 _generate_changes 中实际写入 preferences.known_issues
            # （非 description 键，避免污染画像描述文本），因此 description 键不会出现在
            # optimization.changes 中，本分支实际仅对 keywords/capabilities 生效——
            # 符合规格接线（画像 description 目前无变更路径，不扩展新的变更通道）。
            if any(k in optimization.changes for k in ["description", "keywords", "capabilities"]):
                try:
                    vector_store.sync_agent_vector(
                        agent_id=agent_id,
                        description=optimization.changes.get("description"),
                        keywords=optimization.changes.get("keywords"),
                        capabilities=optimization.changes.get("capabilities"),
                    )
                    print(f"  [✓] 向量已更新")
                except Exception as e:
                    print(f"  [!] [Evolver] vector-sync failed(不影响优化): {e}")
            
            # 记录优化历史与谱系（含变更前快照）
            self._record_optimization(agent_id, optimization)
            self._record_lineage(agent_id, optimization, source="auto",
                                 before_changes=before_changes,
                                 before_score=before_score)
            
            print(f"  [✓] 优化已应用")
            return True
            
        except Exception as e:
            print(f"  [!] 应用失败: {e}")
            return False
    
    def _record_optimization(self, agent_id: str, optimization: Optimization):
        """记录优化历史"""
        memory = self._get_memory(agent_id)
        history = memory.get("optimization_history", [])
        
        history.append({
            "timestamp": optimization.timestamp,
            "changes": optimization.changes,
            "reason": optimization.reason,
            "expected_improvement": optimization.expected_improvement,
            "confidence": optimization.confidence
        })
        
        # 保留最近 20 条
        history = history[-20:]
        
        execute_update(
            "UPDATE memory SET optimization_history = ?, updated_at = ? WHERE agent_id = ?",
            (json.dumps(history), datetime.now().isoformat(), agent_id)
        )
    
    # ============================================================
    # 优化谱系追踪
    # ============================================================
    
    def _record_lineage(self, agent_id: str, optimization: Optimization, 
                        source: str = "auto", related_experiences: List[str] = None,
                        before_changes: Dict = None, before_score: float = 0.0) -> str:
        """记录优化谱系"""
        if not EVOLVER_LINEAGE_ENABLED:
            return ""
        
        # 生成优化 ID
        import uuid
        optimization_id = f"opt-{uuid.uuid4().hex[:8]}"
        
        # 记录谱系（含变更前快照，供真回滚与 before_score 验证使用）
        execute_insert(
            """INSERT INTO optimization_lineage 
               (agent_id, optimization_id, source, related_experiences,
                before_changes, before_score,
                effect_verified, rollback_available, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (agent_id, optimization_id, source, 
             json.dumps(related_experiences or []),
             json.dumps(before_changes or {}), before_score,
             0, 1, 
             datetime.now().isoformat())
        )
        
        print(f"  [✓] 谱系记录: {optimization_id}")
        return optimization_id

    def _query_lineage(self, agent_id: str) -> List[Dict]:
        """查询 Agent 可回滚的优化谱系记录（新→旧）"""
        return execute_query(
            "SELECT * FROM optimization_lineage "
            "WHERE agent_id = ? AND rollback_available = 1 "
            "ORDER BY created_at DESC",
            (agent_id,)
        )

    def _verify_optimization_effect(self, agent_id: str, 
                                     optimization_id: str,
                                     wait_tasks: int = 5) -> Dict:
        """验证优化效果"""
        # 获取优化记录
        rows = execute_query(
            "SELECT * FROM optimization_lineage WHERE optimization_id = ?",
            (optimization_id,)
        )
        if not rows:
            return {"verified": False, "reason": "优化记录不存在"}
        
        # 获取最近 N 个任务的性能
        stats = self._get_stats(agent_id)
        tasks = self._get_recent_tasks(agent_id, limit=wait_tasks)
        
        if len(tasks) < wait_tasks:
            return {"verified": False, "reason": f"任务数不足 (需要 {wait_tasks})"}
        
        # 计算优化后的性能
        recent_score = self._calculate_performance_score(stats, tasks)
        
        # 获取优化前的分数：从谱系记录的 before_score（而非 confidence）
        row = rows[0]
        # 旧记录（无 before_changes 快照）拿不到可靠基线，跳过验证，避免 0.0 基线误判 improved
        if not (row.get("before_changes") or "").strip() or (row.get("before_changes") or "{}") == "{}":
            return {"verified": False, "reason": "旧记录无 before_changes/before_score 快照，跳过验证"}
        old_score = float(row.get("before_score") or 0.0)
        
        # 判断效果
        improvement = recent_score - old_score
        
        effect_verified = 1 if improvement > 0.05 else -1 if improvement < -0.05 else 0
        
        # 更新谱系记录
        execute_update(
            "UPDATE optimization_lineage SET effect_verified = ? WHERE optimization_id = ?",
            (effect_verified, optimization_id)
        )
        
        result = {
            "verified": True,
            "optimization_id": optimization_id,
            "old_score": old_score,
            "new_score": recent_score,
            "improvement": improvement,
            "effect": "improved" if effect_verified == 1 else "degraded" if effect_verified == -1 else "neutral"
        }
        
        print(f"  [✓] 效果验证: {result['effect']} (提升 {improvement:.2f})")
        return result

    def _rollback_optimization(self, agent_id: str, optimization_id: str) -> bool:
        """回滚优化：按 before_changes 快照还原 agents 表，并同步向量"""
        # 获取优化记录
        rows = execute_query(
            "SELECT * FROM optimization_lineage WHERE optimization_id = ?",
            (optimization_id,)
        )
        if not rows:
            print(f"  [!] 回滚失败: 优化记录不存在")
            return False
        
        row = rows[0]
        if row["rollback_available"] != 1:
            print(f"  [!] 回滚失败: 不可回滚")
            return False
        # 解析变更前快照（旧记录无快照时为空，仅置位）
        try:
            before_changes = json.loads(row.get("before_changes") or "{}")
        except (json.JSONDecodeError, TypeError):
            before_changes = {}
        
        # 逐字段还原 agents 表（与 apply_optimization 的写分支镜像）
        now = datetime.now().isoformat()
        for key, value in before_changes.items():
            if key == "status":
                execute_update(
                    "UPDATE agents SET status = ?, updated_at = ? WHERE id = ?",
                    (value, now, agent_id)
                )
            elif key in ["description", "keywords", "capabilities", "preferences"]:
                execute_update(
                    f"UPDATE agents SET {key} = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(value) if isinstance(value, (list, dict)) else value,
                     now, agent_id)
                )
        
        # 若涉及描述/能力/关键词变更，还原向量。
        # 用 sync_agent_vector（按列更新）而非 add_vector 整行重建：add_vector 的
        # INSERT OR REPLACE 会抹掉 role/personality/agent_values/stats/history/created_at
        # 等非 description 元数据列（回滚一次即永久丢失），且与 apply 路径的 sync 不对称。
        # 快照中未涉及的字段传 None → sync 沿用向量行现值。
        if any(k in before_changes for k in ["description", "capabilities", "keywords"]):
            vector_store.sync_agent_vector(
                agent_id=agent_id,
                description=before_changes.get("description"),
                keywords=before_changes.get("keywords"),
                capabilities=before_changes.get("capabilities"),
            )
            print(f"  [✓] 向量已还原")
        
        # 标记为已回滚
        execute_update(
            "UPDATE optimization_lineage SET rollback_available = 0 WHERE optimization_id = ?",
            (optimization_id,)
        )
        
        print(f"  [✓] 回滚成功: {optimization_id}")
        return True
    
    # ============================================================
    # 经验查询
    # ============================================================
    
    def query_relevant_experience(self, task_description: str, 
                                   top_k: int = 5) -> List[Dict]:
        """
        查询相关经验
        
        基于向量相似度查找处理过类似任务的 Agent 的经验。
        
        Args:
            task_description: 任务描述
            top_k: 返回数量
        
        Returns:
            List[Dict]: 相关经验列表
        """
        print(f"\n[Evolver] 查询相关经验: {task_description[:40]}...")
        
        if vector_store is None:
            print("  [!] 向量存储不可用")
            return []
        
        try:
            # 使用 search_by_description 方法
            results = vector_store.search_by_description(
                query=task_description,
                limit=top_k
            )
            
            # 收集经验
            experiences = []
            for result in results:
                agent_id = result.get("agent_id")
                if not agent_id:
                    continue
                    
                memory = self._get_memory(agent_id)
                
                if memory.get("learnings"):
                    experiences.append({
                        "agent_id": agent_id,
                        "similarity": result.get("similarity", 0),
                        "learnings": memory["learnings"],
                        "preferences": memory.get("preferences", {})
                    })
            
            print(f"  [✓] 找到 {len(experiences)} 个相关经验")
            return experiences
            
        except Exception as e:
            print(f"  [!] 查询失败: {e}")
            return []
    
    # ============================================================
    # 自动优化触发
    # ============================================================
    
    def should_optimize(self, agent_id: str) -> bool:
        """
        判断是否应该触发优化
        
        Args:
            agent_id: Agent ID
        
        Returns:
            bool: 是否应该优化
        """
        stats = self._get_stats(agent_id)
        tasks = self._get_recent_tasks(agent_id, limit=20)
        
        # 条件 1: 任务数达到阈值
        total_tasks = stats.get("total_tasks", 0)
        if total_tasks < self.min_tasks:
            return False
        
        # 条件 2: 任务数达到阈值（移除取模限制）
        # 原限制 'total_tasks % min_tasks != 0' 已被移除
        # 原因：该限制要求任务数正好是阈值的整数倍，对实际使用场景不合理
        
        # 条件 3: 成功率下降
        if len(tasks) >= 10:
            recent_5 = [t for t in tasks[:5] if t["status"] == "success"]
            older_5 = [t for t in tasks[5:10] if t["status"] == "success"]
            
            if len(older_5) > 0:
                recent_rate = len(recent_5) / 5
                older_rate = len(older_5) / 5
                
                if older_rate - recent_rate > self.success_rate_drop:
                    return True
        
        # 条件 4: 连续失败
        if len(tasks) >= 3:
            recent_3 = tasks[:3]
            if all(t["status"] == "failed" for t in recent_3):
                return True
        
        return False
    
    def auto_optimize(self, agent_id: str) -> Optional[Optimization]:
        """
        自动优化（如果满足条件）
        
        Args:
            agent_id: Agent ID
        
        Returns:
            Optimization 或 None
        """
        if not self.should_optimize(agent_id):
            return None
        
        print(f"\n[Evolver] 触发自动优化: {agent_id}")
        
        optimization = self.generate_optimization(agent_id)
        
        if optimization.changes:
            self.apply_optimization(agent_id, optimization)
        
        return optimization
    
    # ============================================================
    # 批量优化
    # ============================================================
    
    def batch_optimize(self, agent_ids: Optional[List[str]] = None, 
                       auto_apply: bool = False) -> Dict[str, Optimization]:
        """
        批量优化多个 Agent
        
        Args:
            agent_ids: Agent ID 列表（None 表示所有活跃 Agent）
            auto_apply: 是否自动应用优化
        
        Returns:
            Dict[str, Optimization]: 优化结果
        """
        print("\n[Evolver] 批量优化开始...")
        
        # 获取 Agent 列表
        if agent_ids is None:
            rows = execute_query(
                "SELECT id FROM agents WHERE status = 'active'"
            )
            agent_ids = [row["id"] for row in rows]
        
        results = {}
        for agent_id in agent_ids:
            try:
                optimization = self.generate_optimization(agent_id)
                
                if optimization.changes and auto_apply:
                    self.apply_optimization(agent_id, optimization)
                
                results[agent_id] = optimization
                
            except Exception as e:
                print(f"  [!] {agent_id} 优化失败: {e}")
                results[agent_id] = Optimization(
                    agent_id=agent_id,
                    timestamp=datetime.now().isoformat(),
                    changes={},
                    reason=f"优化失败: {e}",
                    expected_improvement="无",
                    confidence=0.0
                )
        
        # 统计
        optimized = sum(1 for o in results.values() if o.changes)
        print(f"\n[✓] 批量优化完成: {optimized}/{len(results)} 需要优化")
        
        return results
    
    # ============================================================
    # 学习记录
    # ============================================================
    
    def record_learning(self, agent_id: str, task: Dict, success: bool, 
                        insights: Optional[str] = None):
        """
        记录学习经验
        
        Args:
            agent_id: Agent ID
            task: 任务信息
            success: 是否成功
            insights: 洞察（可选）
        """
        learning = {
            "timestamp": datetime.now().isoformat(),
            "task_description": task.get("description", ""),
            "success": success,
            "duration": task.get("duration", 0),
            "insights": insights or ""
        }
        
        # 获取现有记忆
        memory = self._get_memory(agent_id)
        learnings = memory.get("learnings", [])
        
        # 添加学习记录
        learnings.append(learning)
        
        # 保留最近 50 条
        learnings = learnings[-50:]
        
        # 更新数据库
        execute_update(
            "UPDATE memory SET learnings = ?, updated_at = ? WHERE agent_id = ?",
            (json.dumps(learnings), datetime.now().isoformat(), agent_id)
        )
        
        print(f"  [✓] 学习已记录: {agent_id} ({'成功' if success else '失败'})")
    
    def record_preference(self, agent_id: str, key: str, value: Any):
        """
        记录偏好设置
        
        Args:
            agent_id: Agent ID
            key: 偏好键
            value: 偏好值
        """
        memory = self._get_memory(agent_id)
        preferences = memory.get("preferences", {})
        preferences[key] = value
        
        execute_update(
            "UPDATE memory SET preferences = ?, updated_at = ? WHERE agent_id = ?",
            (json.dumps(preferences), datetime.now().isoformat(), agent_id)
        )
        
        print(f"  [✓] 偏好已记录: {agent_id}.{key} = {value}")
    
    # ============================================================
    # 跨 Agent 学习
    # ============================================================
    
    def learn_from_success(self, task_type: str, top_k: int = 3) -> List[Dict]:
        """
        从成功的 Agent 学习
        
        查找处理同类任务成功率最高的 Agent，提取其经验。
        
        Args:
            task_type: 任务类型
            top_k: 返回数量
        
        Returns:
            List[Dict]: 成功经验列表
        """
        print(f"\n[Evolver] 学习成功经验: {task_type}")
        
        # 查找成功率高的 Agent
        rows = execute_query(
            """SELECT a.id, a.name, a.capabilities, 
                      s.success_rate, s.total_tasks
               FROM agents a
               JOIN stats s ON a.id = s.agent_id
               WHERE s.success_rate >= 0.8 
                 AND s.total_tasks >= 5
               ORDER BY s.success_rate DESC, s.total_tasks DESC
               LIMIT ?""",
            (top_k * 2,)  # 多取一些候选
        )
        
        # 过滤能力匹配的 Agent
        experiences = []
        for row in rows:
            agent_id = row["id"]
            
            # 获取记忆
            memory = self._get_memory(agent_id)
            learnings = memory.get("learnings", [])
            
            # 筛选成功的学习记录
            success_learnings = [l for l in learnings if l.get("success")]
            
            if success_learnings:
                experiences.append({
                    "agent_id": agent_id,
                    "agent_name": row["name"],
                    "success_rate": row["success_rate"],
                    "total_tasks": row["total_tasks"],
                    "learnings": success_learnings[:5],  # 最近5条
                    "preferences": memory.get("preferences", {})
                })
                
                if len(experiences) >= top_k:
                    break
        
        print(f"  [✓] 找到 {len(experiences)} 个成功案例")
        return experiences
    
    def apply_learnings(self, target_agent_id: str, 
                        source_agent_id: str) -> Dict[str, Any]:
        """
        将学习经验应用到目标 Agent
        
        Args:
            target_agent_id: 目标 Agent ID
            source_agent_id: 来源 Agent ID
        
        Returns:
            Dict: 应用结果
        """
        print(f"\n[Evolver] 应用学习: {source_agent_id} → {target_agent_id}")
        
        # 获取来源 Agent 的经验
        source_memory = self._get_memory(source_agent_id)
        source_learnings = source_memory.get("learnings", [])
        source_preferences = source_memory.get("preferences", {})
        
        # 获取目标 Agent
        target_agent = registry.get_agent(target_agent_id)
        if not target_agent:
            return {"success": False, "error": "目标 Agent 不存在"}
        
        changes = {}
        
        # 1. 合并关键词
        source_keywords = set()
        for learning in source_learnings:
            if learning.get("success"):
                # 从任务描述提取关键词
                words = learning.get("task_description", "").split()
                source_keywords.update(w.lower() for w in words if len(w) > 3)
        
        if source_keywords:
            old_keywords = set(target_agent.get("keywords", []))
            new_keywords = list(old_keywords | source_keywords)[:20]  # 最多20个
            if len(new_keywords) > len(old_keywords):
                changes["keywords"] = new_keywords
        
        # 2. 合并偏好
        target_memory = self._get_memory(target_agent_id)
        target_preferences = target_memory.get("preferences", {})
        
        for key, value in source_preferences.items():
            if key not in target_preferences:
                target_preferences[key] = value
        
        if target_preferences:
            changes["preferences"] = target_preferences
        
        # 应用变更
        if changes:
            # 更新数据库
            if "keywords" in changes:
                execute_update(
                    "UPDATE agents SET keywords = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(changes["keywords"]), datetime.now().isoformat(), 
                     target_agent_id)
                )
            
            if "preferences" in changes:
                execute_update(
                    "UPDATE memory SET preferences = ?, updated_at = ? WHERE agent_id = ?",
                    (json.dumps(changes["preferences"]), datetime.now().isoformat(), 
                     target_agent_id)
                )
            
            # 同步更新向量（如果描述、能力或关键词变更）
            if any(k in changes for k in ["description", "capabilities", "keywords"]):
                target_agent = registry.get_agent(target_agent_id)
                if target_agent:
                    vector_store.add_vector(
                        agent_id=target_agent_id,
                        name=target_agent["name"],
                        description=changes.get("description", target_agent["description"]),
                        capabilities=changes.get("capabilities", target_agent.get("capabilities", [])),
                        keywords=changes.get("keywords", target_agent.get("keywords", []))
                    )
                    print(f"  [✓] 向量已同步更新")
            
            print(f"  [✓] 应用成功: {len(changes)} 项变更")
        
        return {
            "success": True,
            "changes": changes,
            "source_agent": source_agent_id
        }
    
    # ============================================================
    # 批量经验传播
    # ============================================================
    
    def propagate_experiences(self, task_type: str = None,
                               max_sources: int = 3,
                               max_targets: int = 5) -> Dict[str, Any]:
        """
        批量传播经验：从成功 Agent 传播到相似但表现不佳的 Agent
        
        Args:
            task_type: 任务类型（可选，用于过滤）
            max_sources: 最大传播源数量
            max_targets: 单个源最大目标数量
        
        Returns:
            Dict: 传播结果
        """
        if not EVOLVER_PROPAGATION_ENABLED:
            return {"enabled": False, "message": "经验传播功能已禁用"}
        
        print(f"\n[Evolver] 批量经验传播...")
        
        # 查找成功 Agent
        top_performers = self._find_top_performers(
            task_type=task_type,
            min_success_rate=EVOLVER_PROPAGATION_MIN_SUCCESS_RATE,
            limit=max_sources
        )
        
        if not top_performers:
            print("  [!] 未找到符合条件的成功 Agent")
            return {"propagated": 0, "reason": "无成功 Agent"}
        
        print(f"  找到 {len(top_performers)} 个成功 Agent")
        
        # 对每个成功 Agent，找到相似但表现不佳的 Agent
        total_propagated = 0
        propagation_details = []
        
        for source in top_performers:
            # 找到相似但表现不佳的 Agent
            targets = self._find_similar_underperformers(
                source_agent_id=source["agent_id"],
                max_targets=min(max_targets, EVOLVER_PROPAGATION_MAX_TARGETS)
            )
            
            if not targets:
                continue
            
            print(f"  {source['agent_name']} -> {len(targets)} 个目标")
            
            # 批量应用经验
            for target in targets:
                try:
                    result = self.apply_learnings(
                        target_agent_id=target["agent_id"],
                        source_agent_id=source["agent_id"]
                    )
                    
                    if result.get("success"):
                        total_propagated += 1
                        propagation_details.append({
                            "source": source["agent_name"],
                            "target": target["agent_name"],
                            "changes": result.get("changes", {})
                        })
                except Exception as e:
                    print(f"    [!] {target['agent_name']} 传播失败: {e}")
        
        print(f"\n[✓] 传播完成: {total_propagated} 个 Agent")
        
        return {
            "enabled": True,
            "propagated": total_propagated,
            "sources": len(top_performers),
            "details": propagation_details
        }

    def _find_top_performers(self, task_type: str = None,
                              min_success_rate: float = 0.8,
                              limit: int = 3) -> List[Dict]:
        """查找成功率高的 Agent"""
        query = """SELECT a.id as agent_id, a.name, a.capabilities,
                          s.success_rate, s.total_tasks
                   FROM agents a
                   JOIN stats s ON a.id = s.agent_id
                   WHERE a.status = 'active'
                     AND s.success_rate >= ?
                     AND s.total_tasks >= 5
                """
        params = [min_success_rate]
        
        # 如果指定任务类型，过滤能力
        if task_type:
            query += " AND a.capabilities LIKE ?"
            params.append(f'%{task_type}%')
        
        query += " ORDER BY s.success_rate DESC, s.total_tasks DESC LIMIT ?"
        params.append(limit)
        
        rows = execute_query(query, params)
        
        performers = []
        for row in rows:
            performers.append({
                "agent_id": row["agent_id"],
                "agent_name": row["name"],
                "success_rate": row["success_rate"],
                "total_tasks": row["total_tasks"]
            })
        
        return performers

    def _find_similar_underperformers(self, source_agent_id: str,
                                       max_targets: int = 5) -> List[Dict]:
        """找到相似但表现不佳的 Agent"""
        # 获取源 Agent 信息
        source_agent = registry.get_agent(source_agent_id)
        
        if not source_agent:
            return []
        
        # 使用描述文本搜索相似 Agent
        similar_agents = vector_store.search_by_description(
            source_agent.get("description", ""),
            limit=max_targets * 3
        )
        
        # 过滤：表现不佳的
        underperformers = []
        for agent in similar_agents:
            agent_id = agent.get("agent_id")
            
            if agent_id == source_agent_id:
                continue
            
            # 获取统计
            stats = self._get_stats(agent_id)
            
            # 条件：成功率低于阈值
            if stats.get("success_rate", 0) < 0.7:
                underperformers.append({
                    "agent_id": agent_id,
                    "agent_name": agent.get("name", ""),
                    "similarity": agent.get("similarity", 0),
                    "success_rate": stats.get("success_rate", 0)
                })
        
        return underperformers[:max_targets]


# 全局实例
evolver = Evolver()


if __name__ == "__main__":
    print("=" * 70)
    print("Evolver 模块测试")
    print("=" * 70)
    
    # 测试分析
    print("\n[测试 1] 性能分析")
    try:
        analysis = evolver.analyze_agent("security-scanner")
        print(f"  性能分数: {analysis.score:.2f}")
        print(f"  建议: {len(analysis.recommendations)}")
    except Exception as e:
        print(f"  [!] 分析失败: {e}")
    
    # 测试优化生成
    print("\n[测试 2] 优化生成")
    try:
        opt = evolver.generate_optimization("security-scanner")
        print(f"  变更: {opt.changes}")
        print(f"  原因: {opt.reason}")
    except Exception as e:
        print(f"  [!] 生成失败: {e}")
    
    print("\n" + "=" * 70)
    print("[✓] Evolver 模块测试完成")
    print("=" * 70)