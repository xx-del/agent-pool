#!/usr/bin/env python3
"""
Handoff机制统计脚本
统计handoff触发次数和拦截次数
"""

import json
from pathlib import Path
from datetime import datetime

def read_stats():
    """读取统计数据"""
    log_file = Path("/tmp/handoff_intercept.log")
    if not log_file.exists():
        return {"intercepts": 0, "details": []}
    
    intercepts = []
    with open(log_file) as f:
        for line in f:
            try:
                entry = json.loads(line)
                intercepts.append(entry)
            except:
                pass
    
    return {
        "intercepts": len(intercepts),
        "details": intercepts[-10:]  # 最近10条
    }

def print_stats():
    """打印统计信息"""
    stats = read_stats()
    
    print("=" * 60)
    print("Handoff机制统计报告")
    print("=" * 60)
    print(f"拦截次数: {stats['intercepts']}")
    print()
    
    if stats['details']:
        print("最近拦截记录:")
        for i, entry in enumerate(stats['details'], 1):
            timestamp = datetime.fromtimestamp(entry['timestamp'])
            print(f"{i}. [{timestamp}] {entry['agent_id']} - {entry['task_id']}")
    
    print("=" * 60)

if __name__ == "__main__":
    print_stats()