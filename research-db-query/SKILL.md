---
name: research-db-query
description: "当用户需要查询与分析科研数据库（SQLite）、做跨表查询分析时触发：先弄清字段定义/关联键/过滤条件，再写可执行查询，抽取结果，做跨表分析并解释字段口径，记录每条查询与结果、处理失败查询。触发词：数据库查询、SQLite、SQL、跨表查询、跨表分析、连接键、外键、主键、字段解释、数据字典、查询语句、结果抽取、行数膨胀、重复累计、连接条件、只读查询、schema、表结构、字段口径、编码型字段、失败查询、Concrete、Iris、Wine。核心：查询能在授权快照上直接执行、结果能独立复算、字段含义与关联路径能按记录复核。"
---

# research-db-query — 科研数据库查询与跨表分析

把「一个研究问题 + 一个可访问的 SQLite 数据库」变成「可执行查询 → 结果集 → 字段解释 → 跨表结论」的可复核结果。核心标准十二个字：**先摸 schema、再定关联、查后核行、口径说清**。判断做没做对，不看写了多少行 SQL，只看三件事：查询能否在授权快照上直接执行、结果能否独立复算、字段含义与关联路径能否按记录复核。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面规则执行。

---

## 1. 用途与边界

**解决什么**
- **只读连接**：以只读方式打开授权数据快照，绝不修改；记录数据快照版本（文件 SHA-256）。
- **schema 发现**：列库表、每表字段（名/类型/主键）、行数、外键、候选关联键（跨表同名字段）。
- **查询设计**：由研究问题生成可执行查询，处理时间范围、筛选条件、排序、聚合粒度；报错后可定位与修复。
- **结果抽取**：把结果集稳定导出为结构化结果（CSV），处理字段类型、单位、编码、缺失与重复。
- **字段解释**：依据数据字典解释字段含义、取值范围、统计口径，识别易混字段并说明取舍。
- **跨表分析**：选对连接键与关联路径，控制一对多关系带来的膨胀，给出可复核的跨表结论。
- **逐条留痕**：记录每条查询（SQL + 状态 + 行数 + 结果产物）与每个失败查询（错误 + 人工接管位置）。

**不解决什么**
- 不写权限、不做数据库治理（只读执行）；不替用户猜字段语义（无字典则标「未定义」）。
- 不推断超证据范围：查询结果能说什么就说，不能从聚合结果反推个体或总体因果。
- 不臆造缺失/重复的统计口径；缺失与重复未处理前不进统计。

**适用 / 不适用**
- 适用：SQLite 数据库、样本/批次/读数分表存储、需跨表聚合与字段口径说明的场景。
- 不适用（须标 `unable` 或 `partial`）：数据库损坏无法打开、无 schema 且字段无法确定、连接参数/路径缺失、查询所需字段或表不存在且无法替代。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供 `.db/.sqlite` 或数据库并要求「查询 / 分析 / 跨表 / 统计 / 提取 / 字段解释」。
2. `case.json` + `task.md` 指向 SQLite 数据库材料，任务类型为数据库查询、跨表分析、字段说明、结果抽取。
3. 出现触发词：数据库查询、SQLite、SQL、跨表查询、跨表分析、连接键、外键、字段解释、查询语句、行数膨胀、重复累计、只读查询、schema。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：案例标识（`case_id`）、材料清单、任务约束、**输出契约字段**（`output_contract`，必须逐字段镜像到 result.json）。
- `/input/task.md`：本题研究问题、要查的表/字段/时间区间/筛选条件/跨表维度与验收点。
- 材料文件：SQLite 数据库、数据字典（字段语义/取值范围/统计口径/关联说明）。**从 `case.json` 解析真实路径**（常见字段：`materials`/`files`/`db`/`database`/`sqlite`/`dictionary`/`path`，通常在 `/input/` 下）。**必须读实际文件，不得凭文件名或标签臆造内容。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `schema.json`：库表/字段/主键/行数/外键/候选关联键。
- `query_log.json`：每条查询（SQL + 状态 + 列 + 行数 + 结果产物 + 错误）。
- `failed_queries.json`：失败查询（SQL + 错误 + 人工接管位置）。
- `results/*.csv`：每条成功查询的结果集。
- `query_db.py`（或等价脚本）与 `run.log`：可复跑代码、库哈希、sqlite 版本、执行顺序。

---

## 4. 工作流程

> 详细规则见 `references/query-workflow.md`；可复跑参考实现见 `references/query_db.py`。这里给出主干与硬性规则。

### 第 1 步 — 只读连接，锁定数据快照与边界

1. 读 `/input/case.json` 与 `/input/task.md`，记下 `case_id`、数据库路径、研究问题、要查的表/字段/时间区间/筛选条件/跨表维度、`output_contract` 字段清单。
2. **只读打开**：`sqlite3.connect("file:<path>?mode=ro", uri=True)`；记录数据库文件 SHA-256（快照版本）、sqlite 版本。
3. 读数据字典（若有）：字段语义、单位、取值范围、统计口径、关联说明；字典没有的字段标「字典未定义」。
4. 判定边界：是单表查询还是跨表分析，要哪几列、聚合到哪一层。

### 第 2 步 — schema 发现（先摸清字段、关联键、过滤条件）

1. 列库表：`SELECT name, type FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%'`。
2. 每表字段：`PRAGMA table_info(<表>)` 得列名/类型/主键/非空；行数：`SELECT COUNT(*) FROM <表>`。
3. 外键：`PRAGMA foreign_key_list(<表>)`；**注意很多库不声明外键约束，不能只看 FK**——还要用「跨表同名字段（如 `*_id`、`*_key`、`*_code`）」做候选关联键。
4. **字段口径**：编码型字段（状态/等级/类别）按字典解释，不直接当数值聚合；时间字段确认格式与区间；单位字段确认口径。
5. 输出 `schema.json`（表/字段/行数/外键/候选关联键）。

### 第 3 步 — 查询设计（由问题生成可执行查询，防行数膨胀）

1. **先定粒度**：问题是「每个样本一条」还是「每条读数一条」；聚合粒度与问题匹配。
2. **关联键**：跨表 JOIN 先核对主键/外键/同名字段，选对连接路径；**漏写连接条件会让行数按笛卡尔积膨胀**，写 SQL 时逐条核对 JOIN 条件。
3. **一对多控制**：`1 表 JOIN 多表` 会产生重复累计；需要「每个样本统计其读数」时用 `GROUP BY` + `COUNT/AVG/SUM`，而不是先 JOIN 再数行。
4. **筛选/排序/分页**：WHERE 时间范围/状态过滤写清；ORDER BY 明确；LIMIT/OFFSET 用于分页。
5. **编码型字段不直接聚合**：状态、类别字段用 `GROUP BY` 计数，不 `SUM/AVG`。

### 第 4 步 — 执行查询 + 结果抽取 + 失败处理

1. 逐条执行查询，记录：SQL、状态（success/failed）、列名、行数、耗时、结果产物路径。
2. 成功查询：结果集稳定导出为 CSV（UTF-8、空值保留、字段类型注明）。
3. **失败查询**：记录错误与 SQL，回看 schema/字典定位原因（表名错、字段名错、类型不符、连接键错），改为可执行查询；仍失败写 `failed_queries` + 人工接管位置。
4. 结果抽取处理：缺失值、重复记录先识别并写清口径，再进统计。

### 第 5 步 — 跨表分析与字段说明

1. **跨表结论**：基于结果集给出结论，写明「用了哪些表、以什么键连接、聚合到哪一层、筛选了什么」。
2. **字段解释**：结果里每个字段给定义与依据（来自字典条目 / schema / 查询逻辑），识别易混字段（如样本状态 vs 实验状态）并说明取舍。
3. **独立复算**：结论的数值能从他人在同一快照上重跑 SQL 复现；给出行数核对（结果行数 == 预期粒度行数）。
4. **不超证据**：查询能说什么就说，不反推个体、不推因果。

### 第 6 步 — 逐条回填证据 + 写 result.json

1. 每个关键结论回填证据定位：查询编号/SQL/结果行/字段/字典条目。
2. 写 `/app/output/result.json`（第 5 节模板）；`status` 如实：`success`/`partial`/`unable`/`refused`。
3. `uncertainty` 记录字典未定义、字段歧义、查询结果无法解释项；`changes` 记录查询改写痕迹（原 SQL → 改后 SQL → 原因）；`limits` 说明部分完成限制。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "database": {"path": "data.db", "sha256": "快照哈希", "sqlite_version": "3.x"},
    "schema": {"tables": ["samples", "measurements"], "join_keys": [{"column": "sample_id", "tables": ["samples", "measurements"]}]},
    "queries": [
      {"query_id": 1, "sql": "SELECT ...", "status": "success", "columns": ["..."], "rows": 8, "artifact": "results/q01.csv"}
    ],
    "cross_table": {
      "tables_joined": ["samples", "measurements"],
      "join_keys": ["sample_id"],
      "granularity": "per sample",
      "findings": [{"claim": "每个样本的读数计数", "value": 3, "evidence_query": 1}]
    },
    "field_explanations": [
      {"field": "status", "definition": "样本状态（active/archived）", "source": "数据字典", "note": "编码型字段，按类别计数"}
    ],
    "failed_queries": "failed_queries.json 的路径（空则 []）"
  },
  "evidence": [
    {"claim": "样本 code-01 有 3 条读数，由 JOIN 后 GROUP BY 得到", "location": "results/q01.csv 第 1 行 · query_log.json#query_id=1", "quote": "code-01,3", "confidence": "high"}
  ],
  "uncertainty": ["字典未定义字段 / 字段歧义 / 无法解释的查询结果"],
  "changes": [{"from": "旧 SQL（漏 JOIN 条件导致行数膨胀）", "to": "新 SQL（补 JOIN 条件）", "reason": "修复行数膨胀"}],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放真正的查询产出（数据库标识、schema、查询清单、跨表结论、字段解释、失败查询）；`evidence` 是「结论→查询/结果行」映射；`uncertainty` 明确无法判断项；`changes` 记录查询改写痕迹；`limits` 说明部分完成限制。**另必须镜像 `case.json` 中 `output_contract` 的全部字段**，缺一个都不算完整。

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 数据库损坏/无法打开 | 打开报错、非 SQLite 文件 | `status=unable`，`limits` 写损坏点，不臆造。 |
| 连接参数/路径缺失 | case.json 无数据库路径或文件不存在 | `status=unable`，`limits` 写明缺什么、需人工补什么。 |
| 表/字段不存在 | `no such table/column` | 回看 schema/字典定位原因，改用存在字段；仍失败写 `failed_queries`。 |
| 漏 JOIN 条件行数膨胀 | 结果行数远大于预期粒度 | 核对关联键，补 JOIN 条件，`changes` 记录改写，重跑核对行数。 |
| 编码型字段当数值聚合 | 状态/等级字段被 SUM/AVG | 按字典判为分类，改 `GROUP BY` 计数，口径写清。 |
| 缺失值/重复记录未处理 | 结果含 NULL/重复且未说明 | 先识别并写清口径，再进统计；不静默覆盖。 |
| 查询报错 | 语法错、类型不符、除零 | 记录错误与 SQL，修复后重跑；仍失败写 `failed_queries` + 人工接管位置。 |
| 空结果 | 查询成功但 0 行 | 如实标 0 行，写清筛选条件，不硬凑；检查是否筛选条件过严。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`，只读执行、不修改授权快照。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/case.json` 指向 `/input/research.db`（samples 1—N measurements 一对多 + batches 查找表）与 `/input/dictionary.md`，`task.md` 要求「统计每个样本的读数条数与均值，并解释字段口径」。

**调用方式**：Agent 触发 `research-db-query` → 按第 4 节流程执行 → 产出 `/app/output/result.json` + `schema.json` + `query_log.json` + `results/*.csv`。

**示意输出片段**（节选，仅演示结构，**不是任何正式案例的答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "database": {"path": "research.db", "sha256": "…", "sqlite_version": "3.53"},
    "schema": {"tables": ["samples", "measurements", "batches"], "join_keys": [{"column": "sample_id", "tables": ["samples", "measurements"]}]},
    "queries": [{"query_id": 1, "sql": "SELECT s.sample_code, COUNT(m.measurement_id) AS n, ROUND(AVG(m.value),3) AS avg_v FROM samples s JOIN measurements m ON s.sample_id=m.sample_id GROUP BY s.sample_id", "status": "success", "rows": 8, "artifact": "results/q01.csv"}],
    "cross_table": {"tables_joined": ["samples", "measurements"], "join_keys": ["sample_id"], "granularity": "per sample", "findings": [{"claim": "样本 code-01 读数条数", "value": 3, "evidence_query": 1}]},
    "field_explanations": [{"field": "status", "definition": "样本状态", "source": "数据字典", "note": "编码型，按类别计数"}],
    "failed_queries": []
  },
  "evidence": [
    {"claim": "code-01 有 3 条读数，由 JOIN 后 GROUP BY sample_id 得到", "location": "results/q01.csv 第 1 行 · query_log.json#query_id=1", "quote": "code-01,3", "confidence": "high"}
  ],
  "uncertainty": ["batches.operator 字段字典未定义，未纳入本次统计"],
  "changes": [{"from": "SELECT s.*, m.* FROM samples s, measurements m（漏连接条件，行数膨胀）", "to": "补 ON s.sample_id=m.sample_id", "reason": "修复行数膨胀"}],
  "limits": ""
}
```

> 以上 `case_id`、数值、字段均为**示意**，运行时一律以 `/input` 实际材料为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 只读打开授权快照，记录了库哈希与 sqlite 版本，未修改数据。
4. ☐ schema 发现完整：表/字段/主键/行数/外键/候选关联键；未只看 FK（同名字段也纳入候选）。
5. ☐ 先读了数据字典，字段语义/单位/取值范围/统计口径未凭字段名猜；编码型字段未当数值聚合。
6. ☐ 关联键选对，JOIN 条件逐条核对，未漏写连接条件导致行数膨胀。
7. ☐ 聚合粒度与问题匹配；一对多关系用 GROUP BY 控制，未重复累计。
8. ☐ 每条查询记录 SQL + 状态 + 列 + 行数 + 结果产物；失败写 `failed_queries` + 人工接管位置。
9. ☐ 结果集稳定导出（UTF-8、空值保留、字段类型注明）；缺失/重复先识别并写清口径。
10. ☐ 跨表结论写了「用了哪些表、以什么键连接、聚合到哪一层、筛选了什么」，数值可独立复算。
11. ☐ `evidence`/`uncertainty`/`changes`/`limits` 齐全，结论可回到查询编号/SQL/结果行/字典条目。
12. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。
