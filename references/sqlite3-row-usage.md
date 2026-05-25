# sqlite3.Row 正确使用方式

## 问题背景

`sqlite3.Row` 对象不支持 `.get()` 方法，需要使用索引访问。

## 两种数据库访问方式

### 方式 1：db_cursor() - 返回 sqlite3.Row

```python
with db_cursor() as cursor:
    cursor.execute("SELECT * FROM table")
    rows = cursor.fetchall()  # 返回 sqlite3.Row 列表

# 访问字段
row["field"]  # ✅ 正确
row.get("field")  # ❌ AttributeError
```

**正确访问方式**：
```python
# 方式 A：直接索引（字段不存在会报 KeyError）
value = row["field"]

# 方式 B：安全访问
value = row["field"] if "field" in row.keys() else None
```

### 方式 2：execute_query() - 返回字典

```python
rows = execute_query("SELECT * FROM table")
# 返回字典列表：[dict(row) for row in cursor.fetchall()]

# 访问字段
row.get("field")  # ✅ 正确（字典）
row["field"]  # ✅ 正确（字典）
```

## 性能考虑

| 方式 | 性能 | 适用场景 |
|------|------|----------|
| db_cursor() + Row | 高（零拷贝） | 大量数据处理、向量计算 |
| execute_query() + 字典 | 中（需转换） | 少量数据、需要 .get() 语义 |

## 案例参考

**vector_store.py**：使用 db_cursor() 处理大量向量数据，性能优先

**evolver.py / specialization.py**：使用 execute_query() 处理少量统计数据，语义清晰

## 相关文件

- `database.py` - 数据库连接和查询函数定义
- `vector_store.py:197` - 修复案例
