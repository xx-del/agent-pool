# Agent 编排实现调研报告

**调研日期**: 2026-05-20  
**调研目的**: 分析业界 Agent 编排实现方式，评估 agent-pool 是否可以直接执行任务

---

## 📊 调研来源

### 1. Citadel (570⭐)
- **仓库**: SethGammon/Citadel
- **定位**: Agent orchestration harness for Claude Code and Codex
- **核心特点**: 四层路由 + 四种编排级别
- **GitHub**: https://github.com/SethGammon/Citadel

### 2. AI Maestro (682⭐)
- **仓库**: 23blocks-OS/ai-maestro
- **定位**: AI Agent Orchestrator with Skills System
- **核心特点**: Agent Messaging Protocol (AMP)、多机支持
- **GitHub**: https://github.com/23blocks-OS/ai-maestro

### 3. Colony (multi-agent-orchestration)
- **来源**: skills.sh
- **定位**: Multi-agent task delegation and process orchestration
- **核心特点**: 审计日志、检查点审批、Agent 学习
- **安装量**: 7,363

### 4. Subagent-Driven Development
- **来源**: skills.sh
- **定位**: Execute plans via delegate_task subagents
- **核心特点**: 两阶段审查（规范审查 → 代码质量审查）

---

## 🔑 核心发现：Citadel 的编排架构

### 四层路由机制（从便宜到昂贵）

```
┌─────────────────────────────────────────────────────────────┐
│ Tier 1: Pattern match                                       │
│ - 正则匹配，零 token，零模型调用                            │
│ - 即时响应                                                  │
│                                                             │
│ Tier 2: Session state                                       │
│ - 检查是否处于 campaign 中                                  │
│ - 零 token，零模型调用                                      │
│                                                             │
│ Tier 3: Keyword lookup                                      │
│ - 扫描输入匹配已安装技能的关键词                            │
│ - 零 token，零模型调用                                      │
│                                                             │
│ Tier 4: LLM classification                                  │
│ - 只有 1-3 层不匹配时才使用                                 │
│ - 约 500 tokens，结构化复杂度分析                           │
│ - 决定使用 Marshal、Archon 还是 Fleet                       │
└─────────────────────────────────────────────────────────────┘
```

**关键洞察**: 大多数请求在 1-3 层免费解决，Tier 4 是例外而非默认。

### 四种编排级别（从简单到复杂）

| 级别 | 角色 | 用途 | 模型 | 最大轮次 |
|------|------|------|------|----------|
| **Skill** | 领域专家 | 单步任务 | 默认 | 默认 |
| **Marshal** | 会话指挥官 | 多步任务 | 默认 | 50 |
| **Archon** | 自主战略家 | 多会话编排 | opus | 200 |
| **Fleet** | 并行协调器 | 多 agent 并行 | - | - |

---

## 💡 Citadel 的关键设计模式

### 1. Campaign Persistence（会话持久化）

**状态存储**: `.planning/campaigns/{slug}.md`

```markdown
# Campaign: {Name}

Status: active
Started: {ISO timestamp}
Direction: {original direction}

## Claimed Scope
- {directories this campaign will modify}

## Phases
1. [pending] Research: {what to investigate}
2. [pending] Build: {what to construct}
3. [pending] Verify: {what to check}

## Feature Ledger
| Feature | Status | Phase |

## Decision Log
{timestamped decisions with reasoning}

## Active Context
{where the campaign is right now}

## Continuation State
Phase: {current phase number}
Sub-step: {within the phase}
Files modified: {list}
Blocking: {any blockers}
```

**关键价值**:
- 每个决策、完成、阻塞都写入文件
- 跨会话恢复时从文件重建上下文
- 解决 AI 失忆问题

### 2. Coordination（协调机制）

**目录结构**:
```
.planning/coordination/
├── instances/    # 运行中的 agent 实例
└── claims/       # 范围声明（防止冲突）
```

**io.js 核心功能**:
```javascript
// 原子写入（防止竞态条件）
function writeJsonAtomic(filePath, data) {
  const tmp = `${filePath}.tmp.${process.pid}`;
  fs.writeFileSync(tmp, JSON.stringify(data, null, 2));
  fs.renameSync(tmp, filePath);
}

// 进程存活检测
function isProcessAlive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}
```

**关键价值**:
- `instances/` 追踪运行中的 agent（含 PID）
- `claims/` 防止范围冲突
- 原子写入确保并发安全
- 进程存活检测清理僵尸实例

### 3. Delegation Pattern（委托模式）

**每个 sub-agent 必须接收**:
```
1. 项目上下文 (CLAUDE.md) - 约定、架构
2. Agent 规则 (rules-summary.md) - 限制、偏好
3. 阶段特定方向 - 当前要做什么
4. 质量门控 - 如何验证完成
```

**核心原则**: 
> An agent without context is an agent that makes mistakes.

**Telemetry 集成**:
```bash
# Campaign 开始
node .citadel/scripts/telemetry-log.cjs \
  --event campaign-start \
  --agent archon \
  --session {campaign-slug}

# Agent 委托
node .citadel/scripts/telemetry-log.cjs \
  --event agent-start \
  --agent {delegate-name} \
  --session {campaign-slug}

# Agent 完成
node .citadel/scripts/telemetry-log.cjs \
  --event agent-complete \
  --agent {delegate-name} \
  --session {campaign-slug} \
  --status {success|partial|failed}
```

### 4. Telemetry（遥测）

**事件类型**:
- `campaign-start` / `campaign-complete`
- `agent-start` / `agent-complete`
- 成本追踪

**用途**:
- 追踪每个 agent 的启动和完成
- 计算真实成本
- 用于优化和调试

---

## 📋 Archon 设计模式（核心）

Archon 是 Citadel 的核心编排 agent，其设计模式代表了业界最佳实践。

### 核心原则

```
1. You do not write code.
   You decompose, direct, review.

2. You do not ask permission.
   You decide and move forward.

3. You do not stop.
   Unless circuit breaker triggers.

4. You do not present options.
   You pick the best one and explain why.

5. You maintain state.
   Every decision written to campaign file.
```

### 执行流程

```
┌─────────────────────────────────────────────────────────────┐
│ Archon 执行流程                                              │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ 1. 检查 active campaign                                     │
│    └─> 读取 .planning/campaigns/*.md                        │
│                                                             │
│ 2. 检查 scope claims                                        │
│    └─> 读取 .planning/coordination/claims/                  │
│                                                             │
│ 3. 读取 campaign state，继续执行                            │
│    └─> 从 Active Context 和 Continuation State 恢复        │
│                                                             │
│ 4. 委托给 Marshal/sub-agents                                │
│    └─> 使用 Agent/Skill 工具                                │
│    └─> 注入完整上下文                                       │
│                                                             │
│ 5. 质量检查，更新 ledger                                    │
│    └─> spot-check 输出                                      │
│    └─> 更新 Feature Ledger                                  │
│                                                             │
│ 6. 记录 telemetry                                           │
│    └─> agent-start/complete 事件                            │
│                                                             │
│ 7. 继续下一阶段或完成                                       │
│    └─> 更新 Campaign 状态                                   │
│    └─> 归档到 campaigns/completed/                          │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### Phase Types（阶段类型）

| 类型 | 执行内容 | 委托方式 |
|------|----------|----------|
| `research` | 只读调查 | Marshal assess mode |
| `plan` | 架构决策 | Marshal + architecture review |
| `build` | 代码变更 | Marshal → sub-agents |
| `wire` | 连接系统 | Marshal with specific targets |
| `verify` | 检查工作 | 运行测试、类型检查 |
| `prune` | 清理代码 | Marshal with removal targets |

### Circuit Breaker（熔断器）

**问题**: 如果 sub-agent 的 HANDOFF 报告同一问题重复失败？

**处理**:
1. ❌ 不要用细微变化重新委托相同工作
2. ✅ 在 Decision Log 记录阻塞
3. ✅ 跳到下一阶段或暂停 campaign
4. ✅ 明确报告阻塞

---

## 🔄 与 agent-pool 的对比

### 功能对比

| 特性 | Citadel | agent-pool |
|------|---------|------------|
| **编排方式** | 四层路由 | 能力匹配 + 向量相似度 |
| **持久化** | Campaign 文件 (Markdown) | SQLite DB |
| **委托模式** | Archon → Marshal → sub-agents | 返回 JSON 计划，主 AI 执行 |
| **直接执行** | ✅ 是（通过 Agent/Skill 工具） | ❌ 否（plan 模式） |
| **协调机制** | ✅ instances + claims + 原子写入 | ❌ 无 |
| **遥测** | ✅ 完整（start/complete/cost） | ⚠️ 部分 |
| **跨会话恢复** | ✅ 从 Campaign 文件重建 | ❌ 无 |
| **并行执行** | ✅ Fleet mode + worktree 隔离 | ✅ batch_execute |
| **能力匹配** | ❌ 无（基于关键词和路由） | ✅ REUSE/BORROW/GENERATE |
| **动态生成** | ❌ 无 | ✅ Generator 创建新 Agent |
| **Handoff 接力** | ❌ 无（使用 Fleet 并行） | ✅ 检测并接力 |
| **Evolver 优化** | ❌ 无 | ✅ 自适应阈值 + 谱系追踪 |

### 架构对比

```
┌─────────────────────────────────────────────────────────────┐
│ Citadel 架构                                                 │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ 用户输入                                                     │
│     ↓                                                       │
│ Router（四层路由）                                           │
│     ↓                                                       │
│ 选择编排级别: Skill / Marshal / Archon / Fleet              │
│     ↓                                                       │
│ Archon:                                                      │
│   - 读取 Campaign 文件                                       │
│   - 检查 Coordination（claims）                             │
│   - 委托给 sub-agents（通过 Agent/Skill 工具）              │
│   - 记录 Telemetry                                          │
│   - 更新 Campaign 状态                                       │
│                                                             │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│ agent-pool 架构                                              │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ 用户输入                                                     │
│     ↓                                                       │
│ Matcher（能力匹配 + 向量相似度）                             │
│     ↓                                                       │
│ 选择策略: REUSE / BORROW / GENERATE                         │
│     ↓                                                       │
│ Orchestrator:                                                │
│   - 匹配或生成 Agent                                         │
│   - 返回 JSON 执行计划                                       │
│   - 主 AI 解析并执行 delegate_task                           │
│   - （可选）检测 Handoff 并接力                              │
│   - 回传结果给 Evolver 优化                                  │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 关键差异

| 差异点 | Citadel | agent-pool |
|--------|---------|------------|
| **谁执行委托** | Archon 直接调用 Agent/Skill 工具 | 返回计划，主 AI 执行 |
| **状态持久化** | Markdown 文件（人类可读） | SQLite DB（机器可读） |
| **跨会话恢复** | 从 Campaign 文件重建 | 无（每次从零开始） |
| **冲突避免** | claims 声明 | 无 |

---

## 🎯 核心启示

### 1. 编排器 ≠ 执行器

**Citadel 的 Archon 设计**:
```
Archon 不写代码，只：
- 分解任务
- 委托给其他 agent
- 审查结果
```

**关键洞察**:
> Archon 使用 Agent/Skill 工具委托给其他 agent，这与 agent-pool 的 plan 模式一致！

**验证了 agent-pool 的设计是正确的**:
- 编排器负责分解和委托
- 不直接执行任务
- 通过工具（delegate_task）委托给执行器

### 2. Campaign 文件 = 持久化状态

**Citadel 的做法**:
- 每个决策、完成、阻塞都写入 Campaign 文件
- 跨会话恢复时从文件重建上下文
- Markdown 格式，人类可读，易于调试

**agent-pool 可以借鉴**:
- 当前只存储 Agent 定义到 DB
- 可以添加 Campaign 表存储执行状态
- 支持 `continue` 命令从上次中断处恢复

### 3. Coordination 机制是必需的

**Citadel 的 Coordination**:
```
instances/
  - 追踪运行中的 agent（PID、启动时间）
  - 检测僵尸进程并清理

claims/
  - 声明即将修改的范围
  - 防止多个 agent 冲突

io.js
  - 原子写入（防止竞态条件）
  - 进程存活检测
```

**agent-pool 缺失的关键功能**:
- 无法追踪运行中的 agent
- 无法防止范围冲突
- 无原子写入机制

### 4. Telemetry 是必需的

**Citadel 的 Telemetry**:
```bash
--event campaign-start
--event agent-start
--event agent-complete
--event campaign-complete
```

**用途**:
- 追踪每个 agent 的生命周期
- 计算真实成本（token 数量 × 价格）
- 用于优化和调试

**agent-pool 当前状态**:
- 有 feedback 机制回传结果
- 但缺少完整的遥测事件

---

## 📝 改进建议

### 短期改进（1-2 天）

#### 1. 添加 Telemetry

**新增字段**: `agent_pool_telemetry` 表

```sql
CREATE TABLE agent_pool_telemetry (
    id INTEGER PRIMARY KEY,
    event_type TEXT,          -- 'match', 'execute_start', 'execute_complete', 'handoff'
    agent_id TEXT,
    task_id TEXT,
    timestamp INTEGER,
    duration_ms INTEGER,
    token_input INTEGER,
    token_output INTEGER,
    cost_usd REAL,
    status TEXT,              -- 'success', 'partial', 'failed'
    metadata TEXT             -- JSON
);
```

**记录事件**:
```python
def record_telemetry(event_type, agent_id, task_id, **kwargs):
    db.insert('agent_pool_telemetry', {
        'event_type': event_type,
        'agent_id': agent_id,
        'task_id': task_id,
        'timestamp': int(time.time() * 1000),
        **kwargs
    })
```

#### 2. 添加进程追踪

**新增字段**: `agent_pool_instances` 表

```sql
CREATE TABLE agent_pool_instances (
    id INTEGER PRIMARY KEY,
    instance_id TEXT UNIQUE,
    agent_id TEXT,
    pid INTEGER,
    task_id TEXT,
    started_at INTEGER,
    last_heartbeat INTEGER,
    status TEXT               -- 'running', 'completed', 'failed', 'zombie'
);
```

**心跳机制**:
```python
def update_heartbeat(instance_id):
    db.update('agent_pool_instances', 
              {'last_heartbeat': int(time.time() * 1000)},
              {'instance_id': instance_id})

def cleanup_zombies():
    threshold = int(time.time() * 1000) - 3600000  # 1 小时
    zombies = db.query(
        "SELECT * FROM agent_pool_instances WHERE last_heartbeat < ?", 
        [threshold]
    )
    for z in zombies:
        if not is_process_alive(z['pid']):
            db.update('agent_pool_instances', 
                     {'status': 'zombie'}, 
                     {'instance_id': z['instance_id']})
```

### 中期改进（3-5 天）

#### 3. 添加 Campaign 持久化

**新增字段**: `agent_pool_campaigns` 表

```sql
CREATE TABLE agent_pool_campaigns (
    id INTEGER PRIMARY KEY,
    campaign_id TEXT UNIQUE,
    name TEXT,
    description TEXT,
    status TEXT,              -- 'active', 'completed', 'paused', 'failed'
    created_at INTEGER,
    updated_at INTEGER,
    current_phase INTEGER,
    total_phases INTEGER,
    phases TEXT,              -- JSON: [{name, status, agent_id, result}]
    decision_log TEXT,        -- JSON: [{timestamp, decision, reasoning}]
    feature_ledger TEXT,      -- JSON: [{feature, status, phase}]
    continuation_state TEXT   -- JSON: {phase, sub_step, files_modified, blocking}
);
```

**API**:
```python
def create_campaign(name, description, phases):
    campaign_id = f"campaign-{int(time.time())}"
    db.insert('agent_pool_campaigns', {
        'campaign_id': campaign_id,
        'name': name,
        'description': description,
        'status': 'active',
        'phases': json.dumps(phases),
        ...
    })
    return campaign_id

def continue_campaign(campaign_id):
    campaign = db.query_one(
        "SELECT * FROM agent_pool_campaigns WHERE campaign_id = ?", 
        [campaign_id]
    )
    # 从 continuation_state 恢复上下文
    state = json.loads(campaign['continuation_state'])
    return resume_from_state(state)
```

#### 4. 添加 Claims 机制

**新增字段**: `agent_pool_claims` 表

```sql
CREATE TABLE agent_pool_claims (
    id INTEGER PRIMARY KEY,
    claim_id TEXT UNIQUE,
    agent_id TEXT,
    instance_id TEXT,
    scope TEXT,               -- 声明的范围（目录、文件等）
    claimed_at INTEGER,
    expires_at INTEGER
);
```

**使用方式**:
```python
def claim_scope(agent_id, scope, duration_ms=3600000):
    claim_id = f"claim-{uuid.uuid4().hex[:8]}"
    db.insert('agent_pool_claims', {
        'claim_id': claim_id,
        'agent_id': agent_id,
        'scope': scope,
        'claimed_at': int(time.time() * 1000),
        'expires_at': int(time.time() * 1000) + duration_ms
    })
    return claim_id

def check_conflict(scope):
    conflicts = db.query(
        """SELECT * FROM agent_pool_claims 
           WHERE scope = ? AND expires_at > ?""",
        [scope, int(time.time() * 1000)]
    )
    return len(conflicts) > 0
```

### 长期改进（1-2 周）

#### 5. 实现类似 Archon 的自主编排 Agent

**设计原则**:
1. 不写代码，只分解、委托、审查
2. 不请求许可，自主决策
3. 不停止，除非熔断器触发
4. 不呈现选项，选择最佳方案并解释
5. 维护状态，所有决策写入 DB

**实现**:
```python
class Archon:
    def __init__(self, db):
        self.db = db
        self.matcher = Matcher(db)
        self.orchestrator = Orchestrator(db)
    
    def execute(self, direction):
        # 1. 创建或恢复 Campaign
        campaign = self._get_or_create_campaign(direction)
        
        # 2. 检查 Claims
        if self._check_conflicts(campaign):
            return self._handle_conflict(campaign)
        
        # 3. 执行当前阶段
        current_phase = campaign['phases'][campaign['current_phase']]
        
        # 4. 委托给合适的 Agent
        result = self._delegate(current_phase)
        
        # 5. 质量检查
        if not self._quality_check(result):
            return self._handle_failure(campaign, result)
        
        # 6. 更新状态
        self._update_campaign(campaign, result)
        
        # 7. 记录 Telemetry
        self._record_telemetry(campaign, result)
        
        # 8. 继续下一阶段或完成
        return self._continue_or_complete(campaign)
```

#### 6. 添加熔断器

**设计**:
```python
class CircuitBreaker:
    def __init__(self, threshold=3, timeout=300000):
        self.threshold = threshold  # 连续失败阈值
        self.timeout = timeout      # 重置超时（毫秒）
        self.failures = {}          # {issue: count}
        self.last_failure = {}      # {issue: timestamp}
    
    def record_failure(self, issue):
        key = self._hash_issue(issue)
        self.failures[key] = self.failures.get(key, 0) + 1
        self.last_failure[key] = int(time.time() * 1000)
    
    def should_skip(self, issue):
        key = self._hash_issue(issue)
        
        # 检查是否超过阈值
        if self.failures.get(key, 0) >= self.threshold:
            # 检查是否超时
            if int(time.time() * 1000) - self.last_failure[key] > self.timeout:
                self.failures[key] = 0
                return False
            return True
        return False
```

---

## 📊 优先级矩阵

| 改进项 | 价值 | 工作量 | 优先级 |
|--------|------|--------|--------|
| Telemetry | 高 | 低 | P0 |
| 进程追踪 | 中 | 低 | P1 |
| Campaign 持久化 | 高 | 中 | P1 |
| Claims 机制 | 中 | 中 | P2 |
| Archon 自主编排 | 高 | 高 | P2 |
| 熔断器 | 中 | 中 | P2 |

---

## 🎯 结论

### agent-pool 能否直接执行？

**答案**: ❌ 不应该，但技术上可以。

**理由**:
1. **Citadel 的设计验证了 plan 模式是正确的**
   - Archon 不直接执行，只分解和委托
   - 通过 Agent/Skill 工具委托给其他 agent
   - 这与 agent-pool 返回 JSON 计划的模式一致

2. **编排器 ≠ 执行器**
   - 编排器负责：分解任务、匹配 Agent、委托执行
   - 执行器负责：实际执行任务、返回结果
   - agent-pool 是编排器，不是执行器

3. **技术限制**
   - agent-pool 是技能，delegate_task 是 Hermes 核心工具
   - 技能运行在独立进程，无法直接调用 Hermes 工具
   - 需要通过主 AI 上下文调用

### 应该改进什么？

**核心改进方向**:
1. ✅ **添加 Telemetry** - 追踪执行过程和成本
2. ✅ **添加进程追踪** - 检测僵尸进程
3. ✅ **添加 Campaign 持久化** - 跨会话恢复
4. ✅ **添加 Claims 机制** - 防止范围冲突
5. ⚠️ **考虑 Archon 自主编排** - 提升自主性
6. ⚠️ **添加熔断器** - 防止失败循环

### 保持 plan 模式的理由

| 理由 | 说明 |
|------|------|
| **符合业界实践** | Citadel 的 Archon 也用委托模式 |
| **保持灵活性** | 主 AI 有完整控制权 |
| **易于调试** | 可以在主 AI 层面干预 |
| **工具隔离** | 技能不应直接调用核心工具 |

---

## 📚 参考资料

1. **Citadel**: https://github.com/SethGammon/Citadel
2. **AI Maestro**: https://github.com/23blocks-OS/ai-maestro
3. **Citadel Routing Demo**: https://sethgammon.github.io/Citadel/
4. **Citadel Skills Reference**: docs/SKILLS.md
5. **Citadel Hooks Reference**: docs/HOOKS.md
6. **Citadel Fleet Guide**: docs/FLEET.md
7. **Citadel Security Model**: SECURITY.md

---

**报告作者**: AI Agent  
**审核状态**: 待审核  
**下次更新**: 实现 Telemetry 后
