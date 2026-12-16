# 数据库查询与跨表分析详细工作流（references）

本文件是 `SKILL.md` 第 4 节的展开：只读连接、schema 发现、查询设计、结果抽取、跨表分析与字段解释的可执行规则。运行时一律以 `/input` 的字典、任务与材料为准。

---

## A. 只读连接与快照版本

```python
import sqlite3, hashlib
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()

uri = "file:%s?mode=ro" % path.replace("\\", "/")
conn = sqlite3.connect(uri, uri=True)   # 只读，绝不修改授权快照
conn.row_factory = sqlite3.Row
```

记录：数据库文件 SHA-256（快照版本）、`sqlite3.sqlite_version`。

---

## B. schema 发现

1. 列库表：
   ```sql
   SELECT name, type FROM sqlite_master
   WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name;
   ```
2. 每表字段与主键：`PRAGMA table_info(<表>)` → cid/name/type/notnull/pk。
3. 行数：`SELECT COUNT(*) FROM <表>`。
4. 外键：`PRAGMA foreign_key_list(<表>)` → from/table/to。
5. **候选关联键（关键）**：很多库不声明外键约束，不能只看 FK。用「跨表同名字段」补全：某字段名（尤其 `*_id`/`*_key`/`*_code`）出现在 ≥2 张表 → 列为候选关联键，**仍需人工/字典确认语义**（同名 ≠ 必然关联）。
6. **候选唯一键与基数方向（防一对多累计）**：对每列统计 `COUNT(DISTINCT <col>)` 与 `NULL` 数；`distinct == 行数` 的列记为**候选唯一键**。对每个候选关联键，标出每张表在该列上是 `unique`（"1" 侧）还是 `duplicated`（"多"侧）——JOIN 时「1 侧」是聚合锚点，「多侧」必须 `GROUP BY` 聚合，否则行数按多侧读数重复累计。`schema.json` 里落到 `candidate_keys`、`column_stats`、`suggested_join_keys[].cardinality`。

---

## C. 查询设计（防行数膨胀）

1. **先定粒度**：问题是「每个样本一条」还是「每条读数一条」；聚合粒度与问题匹配。
2. **关联键核对**：跨表 JOIN 逐条核对 `ON` 条件；漏写 `ON` 会退化为笛卡尔积，行数 = 左表行 × 右表行。
3. **一对多控制**：`1 表 JOIN 多表` 时，用 `GROUP BY` 主键 + 聚合函数（`COUNT/AVG/SUM`）得到「每个样本一条」，而不是先 JOIN 再数行（那会把同一样本的多条读数重复累计）。
4. **筛选/排序/分页**：`WHERE` 时间范围/状态过滤写清；`ORDER BY` 明确；`LIMIT/OFFSET` 分页。
5. **编码型字段不直接聚合**：状态/等级/类别字段用 `GROUP BY` 计数，不 `SUM/AVG`。

### 常见 SQL 模板

- 每个样本的读数条数与均值（一对多，防膨胀）：
  ```sql
  SELECT s.sample_code, COUNT(m.measurement_id) AS n, ROUND(AVG(m.value), 3) AS avg_v
  FROM samples s
  JOIN measurements m ON s.sample_id = m.sample_id
  GROUP BY s.sample_id
  ORDER BY s.sample_id;
  ```
- 按分类计数（编码型字段）：
  ```sql
  SELECT status, COUNT(*) AS n FROM samples GROUP BY status ORDER BY status;
  ```
- 时间范围筛选（口径写清，注意时间格式）：
  ```sql
  SELECT ... FROM ... WHERE created_at BETWEEN '2024-01-01' AND '2024-12-31' ...;
  ```

---

## D. 结果抽取

- 成功查询：结果集稳定导出 CSV（UTF-8、空值保留为 `NULL`/空、字段类型注明）。
- 记录：列名、行数、耗时、结果产物路径。
- 缺失值/重复记录先识别并写清口径，再进统计；不静默覆盖。

---

## E. 跨表分析与字段解释

1. **跨表结论**：写清「用了哪些表、以什么键连接、聚合到哪一层、筛选了什么」。
2. **字段解释**：结果里每个字段给定义与依据（字典条目 / schema / 查询逻辑）；识别易混字段（如样本状态 vs 实验状态、样本编号 vs 读数编号）并说明取舍。
3. **独立复算**：结论数值能被他人在同一快照重跑 SQL 复现；给出行数核对（结果行数 == 预期粒度行数）。
4. **不超证据**：查询能说什么就说，不反推个体、不推因果。

---

## F. 失败处理

每条查询记录 SQL + 状态 + 错误。失败时回看 schema/字典定位原因，修复后重跑；仍失败写 `failed_queries`：

```json
[{"query_id": 2, "sql": "SELECT * FROM nonexistent_table", "error": "no such table: nonexistent_table"}]
```

错误分类：`no such table/column`（表/字段名错）→ 回看 schema；语法错 → 改 SQL；类型不符 → 按字典改口径；除零 → 加 `NULLIF`/`CASE` 保护；空结果 → 检查筛选条件是否过严，如实标 0 行。

---

## G. 可复跑参考实现（query_db.py）

`references/query_db.py` 是确定性参考实现，CLI：

```
python query_db.py --db data.db [--query "SQL"] [--queries queries.json] [--out out_dir]
```

产出：`schema.json`（表/字段/主键/行数/外键/候选关联键 + `candidate_keys` 唯一键 + `column_stats` 各列 null/distinct + `suggested_join_keys[].cardinality` 一侧/多侧方向）、`query_log.json`（每条 SQL + 状态 + 列 + 行数 + 结果产物）、`failed_queries.json`、`results/*.csv`、`run.log`。全程只读（`mode=ro`），失败查询不中断整体执行，统一进 `failed_queries`；`--queries` 文件按 UTF-8（含 BOM）安全读取。
