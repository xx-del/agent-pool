# Agent Pool 一致性检查方法论

## 检查维度

### 1. CLI 命令可用性

验证所有文档声明的 CLI 命令是否可用：

```bash
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool --help
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool list
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool match "测试"
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool execute "测试"
python ~/.hermes/skills/openclaw-imports/agent-pool/bin/agent-pool stats
```

### 2. Python API 可用性

验证文档声明的导入方式是否正确：

```python
import sys
sys.path.insert(0, '~/.hermes/skills/openclaw-imports/agent-pool/src')

# 核心模块
from matcher import matcher, MatchResult
from orchestrator import orchestrator, Orchestrator
from similarity import similarity_calculator, SimilarityCalculator
from evolver import Evolver
from handoff import HandoffDetector, HandoffHandler, HandoffRequest
```

### 3. 数据库表一致性

验证文档声明的数据库表是否存在：

```bash
sqlite3 ~/.hermes/agents-pool/agent_pool.db "
SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;
"
```

关键表：agents, vectors, memory, stats, tasks, agent_lineage, optimization_lineage, agent_experience_index

### 4. 功能实现一致性

验证文档声明的功能是否在代码中实现：

- **四维度相似度**：检查 similarity.py 是否存在 SimilarityCalculator 类
- **自适应阈值**：检查 matcher.py 是否使用 get_adaptive_thresholds()
- **谱系追踪**：检查 orchestrator.py 是否包含 _record_lineage()、get_lineage()
- **Evolver 功能**：检查 AdaptiveThreshold 类、谱系追踪、经验传播逻辑
- **Handoff 功能**：检查 HandoffDetector/Handler/Request 类

### 5. 引用文档完整性

验证 SKILL.md 中引用的所有文档是否存在：

```bash
cd ~/.hermes/skills/openclaw-imports/agent-pool
for doc in references/*.md; do
  [ -f "$doc" ] && echo "✅ $doc" || echo "❌ $doc"
done
```

---

## 常见不一致类型

| 类型 | 说明 | 修复方案 |
|------|------|----------|
| 导入方式错误 | 文档声明的导入路径与实际不符 | 修正为正确的 sys.path.insert + from 导入 |
| 引用文档缺失 | 文档引用的文件不存在 | 创建文档或移除引用 |
| CLI 命令缺失 | 文档声明的命令未实现 | 实现命令或移除文档声明 |
| 功能未实现 | 文档声明的功能代码中不存在 | 实现功能或更新文档 |

---

## 检查脚本模板

```python
import sys
sys.path.insert(0, 'src')

print("=== 一致性检查 ===\n")

# 1. 模块导入
try:
    from matcher import matcher, MatchResult
    print("✅ matcher 模块")
except Exception as e:
    print(f"❌ matcher 模块: {e}")

# 2. 功能验证
from orchestrator import Orchestrator
o = Orchestrator()
checks = [
    ('_record_lineage', '谱系追踪'),
    ('get_lineage', '谱系查询'),
    ('_propagate_experience', '经验传播'),
]
for method, name in checks:
    if hasattr(o, method):
        print(f"✅ {name}")
    else:
        print(f"❌ {name}")

# 3. 常量验证
from constants import MATCH_WEIGHTS
total = sum(MATCH_WEIGHTS.values())
print(f"\n权重总和: {total} {'✅' if abs(total - 1.0) < 0.01 else '❌'}")
```

---

## 检查记录

### 2026-05-11 检查结果

**发现问题**：
1. SKILL.md 第 74、92 行导入方式错误
2. SKILL.md 第 149 行引用不存在的 field_completion.md

**修复状态**：✅ 已修复

**验证结果**：
- CLI 命令：9/9 可用
- Python API：5/5 可用
- 数据库表：8/8 存在
- 核心功能：全部实现
