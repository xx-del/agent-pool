# Agent Pool 数据库结构

数据库路径：`~/.hermes/agents-pool/agent_pool.db`

## agents 表

```sql
CREATE TABLE agents (
    id TEXT PRIMARY KEY,
    name TEXT,
    role TEXT,
    description TEXT,
    model TEXT,
    skills TEXT,        -- JSON array
    capabilities TEXT,  -- JSON array
    preferences TEXT,   -- JSON object
    keywords TEXT,      -- JSON array
    personality TEXT,   -- 人格类型（detailed/concise/rigorous/creative/balanced）
    style TEXT,         -- 输出风格（detailed/concise）
    "values" TEXT,      -- 价值观列表（JSON数组）
    field_prompts TEXT, -- 字段补全提示词（JSON对象）
    status TEXT,        -- active/inactive
    total_tasks INTEGER,
    success_rate REAL,
    avg_duration REAL,
    is_specialist INTEGER DEFAULT 0,
    specialization_domain TEXT,
    source_workflow TEXT,
    created_at TEXT,
    updated_at TEXT
);
```

### 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | TEXT | Agent 唯一标识 |
| `name` | TEXT | Agent 名称 |
| `role` | TEXT | 角色（researcher/analyst/developer/executor/tester） |
| `personality` | TEXT | 人格类型（新生成为 NULL，执行时补全） |
| `style` | TEXT | 输出风格（新生成为 NULL，执行时补全） |
| `values` | TEXT | 价值观列表（新生成为 NULL，执行时补全） |
| `field_prompts` | TEXT | 字段补全提示词（JSON 对象） |
| `is_specialist` | INTEGER | 是否为专家 Agent（0/1） |
| `source_workflow` | TEXT | 来源工作流名称（用于专家匹配隔离） |

## vectors 表

```sql
CREATE TABLE vectors (
    agent_id TEXT PRIMARY KEY,
    description_embedding BLOB,  -- 768 维向量
    capabilities_embedding BLOB,
    keywords_embedding BLOB,
    updated_at TEXT
);
```

## memory 表

```sql
CREATE TABLE memory (
    agent_id TEXT,
    key TEXT,
    value TEXT,
    created_at TEXT,
    PRIMARY KEY (agent_id, key)
);
```

## stats 表

```sql
CREATE TABLE stats (
    agent_id TEXT PRIMARY KEY,
    total_tasks INTEGER DEFAULT 0,
    success_count INTEGER DEFAULT 0,
    total_duration REAL DEFAULT 0,
    success_rate REAL DEFAULT 0,
    avg_duration REAL DEFAULT 0,
    last_task_at TEXT
);
```

## tasks 表

```sql
CREATE TABLE tasks (
    task_id TEXT PRIMARY KEY,
    agent_id TEXT,
    timestamp TEXT,
    status TEXT,  -- running/success/failed
    strategy TEXT,
    duration REAL,
    error TEXT,
    error_message TEXT
);
```

## embedding_cache 表

```sql
CREATE TABLE embedding_cache (
    text_hash TEXT PRIMARY KEY,
    embedding BLOB,
    created_at TEXT
);
```

## optimization_lineage 表（Evolver 增强）

```sql
CREATE TABLE optimization_lineage (
    optimization_id TEXT PRIMARY KEY,
    agent_id TEXT,
    source TEXT,  -- auto/manual/propagation
    related_experiences TEXT,  -- JSON array
    effect_verified INTEGER,  -- 1=改进, -1=退化, 0=中性
    rollback_available INTEGER DEFAULT 1,
    created_at TEXT
);
```

## 开发注意事项

### SQLite 保留字处理

`values`、`index`、`key` 等是 SQLite 保留字，必须用双引号包裹：

```sql
ALTER TABLE agents ADD COLUMN "values" TEXT DEFAULT '[]';
```

### 多模块协作修改清单

添加新字段时需修改：
- `database.py` - 表结构定义
- `registry.py` - INSERT/UPDATE 语句 + data 字典
- `generator.py` - 生成 Agent 时填充字段
- `matcher.py` - BORROW 策略传递字段
- `vector_store.py` - 向量同步（如需要）
