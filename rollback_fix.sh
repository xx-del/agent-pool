#!/bin/bash
# 回滚脚本：恢复原始文件

echo "开始回滚..."

# 回滚 matcher.py
if [ -f src/matcher.py.backup ]; then
    cp src/matcher.py.backup src/matcher.py
    echo "✓ 已回滚 matcher.py"
else
    echo "✗ 未找到 matcher.py.backup"
fi

# 回滚 hermes_client.py
if [ -f src/hermes_client.py.backup ]; then
    cp src/hermes_client.py.backup src/hermes_client.py
    echo "✓ 已回滚 hermes_client.py"
else
    echo "✗ 未找到 hermes_client.py.backup"
fi

echo "回滚完成。"
