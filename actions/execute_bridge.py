#!/usr/bin/env python3
"""
Agent Pool Python Bridge - 供 Node.js 调用的 Python API 桥接

用法:
  echo '{"description": "任务描述"}' | python execute_bridge.py
  python execute_bridge.py < task.json
"""

import sys
import json
from pathlib import Path

# 添加 agent-pool-py/src 到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from orchestrator import Orchestrator

def main():
    # 从 stdin 读取 JSON 参数
    try:
        task_data = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        print(json.dumps({"success": False, "error": f"Invalid JSON: {e}"}))
        sys.exit(1)
    
    # 提取参数
    description = task_data.get("description", "")
    capabilities = task_data.get("capabilities")
    model = task_data.get("model")
    timeout = task_data.get("timeout", 300)
    mode = task_data.get("mode", "plan")  # 默认 plan 模式，返回执行计划
    
    # 创建 Orchestrator
    orch = Orchestrator(mode=mode)
    
    # 执行
    result = orch.execute(
        description,
        required_capabilities=capabilities,
        model=model,
        timeout=timeout
    )
    
    # 输出 JSON 结果
    print(json.dumps(result, ensure_ascii=False))
    
    # 根据模式决定退出码
    if mode == "execute":
        sys.exit(0 if result.get("success") else 1)
    else:
        sys.exit(0)

if __name__ == "__main__":
    main()
