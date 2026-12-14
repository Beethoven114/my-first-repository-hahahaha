---
name: data-analysis-general
description: "当用户需要对一份科研数据集完成端到端数据分析时触发：先读数据字典→数据画像→清洗→描述统计→可视化→代码执行/数据库查询→质量报告，产出可复算、可逐项核回原始数据的结果。触发词：科研数据分析、数据分析、描述统计、假设检验、相关性、回归、数据可视化、代码复现、数据库查询、质量报告、可复算、结果可核验、数据画像、字段语义、数据字典、统计口径、不臆造、超出证据范围、Concrete、Iris、Wine。核心标准：结果保留数据来源与真实执行过程，报告数字与结果表逐项一致，不臆造缺失或统计量，不推断超证据范围。"
---

# data-analysis-general — 科研数据分析（总课题）

把任意一份科研数据（CSV/TSV/Excel 表格或 SQLite 表），走完「读数据字典 → 数据画像 → 清洗 → 描述统计 → 可视化 → 代码执行/数据库查询 → 质量报告」的**通用可复跑**链路，产出能被别人逐项复核的结果。核心标准十六个字：**先读字典、留源留痕、逐项可核、不超证据**。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面规则执行。

---

## 1. 用途与边界

**解决什么**
- 端到端科研数据分析：把一份原始数据推进到「清洗后的表 + 统计结果 + 图表 + 可复跑代码/查询 + 质量报告」，六环节可整体跑、也可只做其中几步。
- **先读数据字典**：字段语义、单位、取值范围、主键、分类编码含义；字典没有的字段不猜语义。
- **数据画像**：行列数、字段类型、缺失形态（未检测/低于检出限/录入缺失/真值 0）、取值分布、异常值。
- **描述统计**：n、缺失数、均值、标准差、中位数、四分位数、极值；相关性（Pearson/Spearman）；分组比较（先校验前提再下结论）。
- **可视化**：按数据形态与结论意图选图（直方图/箱线图/散点图/柱状图），坐标轴、聚合层级与底层数据一致。
- **代码执行/数据库查询**：脚本/查询确定性、可复跑，记录代码、版本、输入哈希、输出哈希与运行日志。
- **质量报告**：字段级问题清单 + 处理动作 + 影响范围，**报告每个数字都从结果表重算一遍**。

**不解决什么**
- 不替用户做实验方案设计、不写论文、不做出版级版面美化。
- 不臆造缺失值或统计量：来源表没有的指标（均值/方差/率/p 值）不为空列编造、不为小样本外推总体结论。
- 不推断超证据范围：相关性≠因果；p 值只描述「在该假设下的概率」，不下「有差异即有意义」的结论。
- 不替代专门的数据库权限治理（如需重权限/读写治理，按 `research-db-query` 的规则执行查询环节）。

**适用 / 不适用**
- 适用：仪器导出宽表、实验记录表、UCI 类机器学习快照（Concrete/Iris/Wine 等）、SQLite 数据表；需要「清洗+统计+出图+报告」一条龙或其中几步的场景。
- 不适用（须标 `unable` 或 `partial`）：文件损坏无法读取、字典缺失且字段语义无法确定、全列缺失、任务要求的统计方法前提完全不满足且无法降级。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供 `.csv/.tsv/.xlsx/.db` 或数据表并要求「分析 / 统计 / 出图 / 相关性 / 回归 / 分组比较 / 出报告 / 复现」。
2. `case.json` + `task.md` 指向科研数据材料，任务类型为数据分析、统计、可视化、代码执行、数据库查询、质量报告。
3. 出现触发词：科研数据分析、描述统计、假设检验、相关性、可视化、代码复现、数据库查询、质量报告、数据字典、统计口径、不臆造、超出证据范围。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：案例标识（`case_id`）、材料清单、任务约束、**输出契约字段**（`output_contract`，必须逐字段镜像到 result.json）。
- `/input/task.md`：本题任务说明与验收点（要算到哪一列、出什么图、给什么结论）。
- 材料文件：数据表、数据字典（字段语义/单位/取值范围/主键/分类编码）、SQLite 数据库、QC 规则。**从 `case.json` 解析真实路径**（常见字段：`materials`/`files`/`data`/`dictionary`/`rules`/`db`/`path`，通常在 `/input/` 下）。**必须读实际文件，不得凭文件名或标签臆造内容。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `cleaned.csv` / `raw_snapshot.csv`：清洗后表 / 原始快照（可回退）。
- `statistics.json` / `profile.json`：描述统计、相关性、分组比较 / 数据画像。
- `plots/*.svg`（或 `.png`）：图表（直方图/箱线图/散点图/柱状图）。
- `report.md` + `report.json`：质量与分析报告，数字与结果表一致。
- `analysis.py`（或等价脚本）与 `run.log`：可复跑代码、输入哈希、依赖版本、执行顺序。
- `change_log.csv`：逐条改动/标注记录（行/列/原值/新值/规则/理由）。

---

## 4. 工作流程

> 详细规则见 `references/analysis-workflow.md`；可复跑参考实现见 `references/analyze.py`。这里给出主干与硬性规则。

### 第 1 步 — 读取输入，锁定数据字典与边界

1. 读 `/input/case.json` 与 `/input/task.md`，记下 `case_id`、材料路径、验收点、`output_contract` 字段清单。
2. **先读数据字典**：字段名→语义、单位、取值范围（物理上下限）、主键、分类编码含义（如 Iris 的 `0/1/2` 对应物种）、是否必填。字典没有的字段语义标「字典未定义」而非猜测。
3. 记录输入版本：每个输入文件的 SHA-256、行数、列数、编码；**先备份原始快照**，任何失败不覆盖原文件。
4. 判定边界：是全链路分析，还是只要求某几环（只统计、只出图、只查库）。**只做被要求的部分，但不遗漏要求内的任何字段与结论。**

### 第 2 步 — 数据画像（先看清再动手）

1. 每列判类型：数值 / 分类 / 编码型分类（数值但语义是类别）/ 日期 / 文本 / 混合。**编码型分类绝不当作数值聚合**（如「样本状态 1/2/3」不可求均值）。
2. 缺失形态四分类（只标不填）：未检测 / 低于检出限（`<0.1`）/ 录入缺失（空、`-999`、`NA`）/ 真值 0。
3. 数值列：n、缺失数、均值、标准差、中位数、min/max、四分位数、偏态；分类列：取值频次与占比。
4. 异常值按「物理上下限优先 + IQR/z-score 提示」，保留/剔除/盖帽每条给理由。
5. 重复记录按真实主键识别，明确保留哪条。

### 第 3 步 — 清洗（只标不改、改动留痕）

1. 修复编码/存储故障（BOM、乱码、全角半角、智能引号、换行），改动进 `change_log`。
2. 缺失**只标注不填补**（仅当字典/工单明确给出填补规则时才填，且记录规则与来源）。
3. 异常值三选一裁决（保留/剔除/盖帽），每条写理由与证据定位，**绝不无理由删值**。
4. 去重：按真实主键 + 近似键归一化（大小写/空格/单位写法/编号格式），明确保留哪条及依据。
5. 单位/格式转换无损、可逆，留映射表；数值解析不丢原串。

### 第 4 步 — 统计（方法随结构走，结论不超证据）

1. **描述统计**（数值列）：n、缺失数、mean、sd、median、min、q1、q3、max。
2. **相关性**：Pearson（连续、近似线性、无强离群点）或 Spearman（秩、非正态/有离群点）；报 r 与 p，**不下因果结论**。
3. **分组比较**（有分类分组列时）：两组建 t（Welch）/ Mann-Whitney，多组建 ANOVA/Kruskal-Wallis；先校验前提（正态性、方差齐性、独立性、样本量、多重比较），前提不满足则降级到非参数或只报分组描述统计，**不硬套方法**。
4. **统计口径写进报告**：用了什么检验、为什么选它、前提是否满足、显著性水平、是否多重比较校正。
5. **不推断超证据范围**：相关性不写成因果；样本内结论不推广到总体；缺失导致的 n 变化写清。

### 第 5 步 — 可视化（图与数据同源）

1. **选图规则**（按数据形态 + 结论意图）：单数值分布→直方图/箱线图；两数值关系→散点图；分类计数→柱状图；分类×数值→分组箱线图；相关性矩阵→热图或条形排序。
2. **坐标轴、聚合层级、误差表示与底层数据一致**：误差棒注明是 SD/SE/CI；对数轴/截断轴明确标注，不放大或掩盖差异。
3. 每张图可回数据：图里的点/柱都能对应到结果表的具体行或统计量。

### 第 6 步 — 代码执行 / 数据库查询（可复跑、留痕迹）

1. **代码执行**：用确定性脚本（`analyze.py` 或等价），固定随机种子、固定执行顺序；记录代码、依赖版本、输入哈希、输出哈希、运行日志。**结果必须能从代码复算，不写「跑过但没留脚本」的数字。**
2. **数据库查询**：只读打开快照；先 `PRAGMA table_info` / 数据字典弄清字段与关联键；跨表 JOIN 先核对主键/外键避免行数膨胀；每条查询记录 SQL + 结果行数 + 状态；失败查询写清错误与人工接管位置。详细规则见 `research-db-query`。

### 第 7 步 — 逐条回填证据 + 质量报告 + 写 result.json

1. 为**每个**关键结论回填证据定位：行号/列名/原值/规则来源（字典条目、代码行、SQL、图文件）。
2. **质量报告（硬性）**：报告里每个数字都从 `cleaned.csv`/`statistics.json` **重新计算一遍**，不一致立即修正；报告不写「大概/约」的模糊数。
3. 写 `/app/output/result.json`（第 5 节模板）；`status` 如实：`success`/`partial`/`unable`/`refused`。
4. `changes` 记录所有改动（原值→新值→理由）；`uncertainty` 记录字典未定义、无法判断、材料冲突项。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "dataset": {"source": "数据文件路径", "rows": 1030, "columns": 9, "sha256": "输入哈希"},
    "cleaning": {
      "rows_before": 1030, "rows_after": 1029,
      "missing_flagged": 2, "not_detected_flagged": 0, "below_lod_flagged": 1,
      "outliers_kept": 1, "outliers_removed": 0, "outliers_capped": 0,
      "duplicate_groups": 1, "duplicate_rows_removed": 1
    },
    "statistics": {
      "descriptive": [{"field": "col", "n": 1030, "missing": 2, "mean": 1.2, "std": 0.3, "median": 1.1, "min": 0.1, "q1": 0.9, "q3": 1.4, "max": 2.0}],
      "correlation": {"col_a": {"col_b": 0.71}},
      "group_comparison": {"groups": {"A": {"n": 50, "mean": 1.2, "std": 0.3}}, "test": "welch t-test", "p": 0.04, "assumptions": "方差齐性未通过，用 Welch"}
    },
    "visualizations": ["plots/hist_col.svg", "plots/scatter_x_y.svg"],
    "code_or_query": [{"kind": "script", "path": "analysis.py", "exit": 0, "log": "run.log"}, {"kind": "sql", "sql": "SELECT ...", "rows": 8, "status": "success"}],
    "quality_report": "report.md 与 report.json 的路径"
  },
  "evidence": [
    {"claim": "col 列均值 1.2 由 cleaned.csv 第 col 列 1030 行（含 2 个缺失）计算", "location": "cleaned.csv 列 col · statistics.json#descriptive[0]", "quote": "1.2", "confidence": "high"}
  ],
  "uncertainty": ["字典未定义字段 / 无法判断项 / 材料冲突项"],
  "changes": [{"from": "原值", "to": "改后值", "reason": "规则来源"}],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放真正的分析产出（数据集标识、清洗汇总、统计、图、代码/查询、质量报告路径）；`evidence` 是「结论→定位」映射；`uncertainty` 明确无法判断项；`changes` 记录原值→新值→理由；`limits` 说明部分完成限制。**另必须镜像 `case.json` 中 `output_contract` 的全部字段**，缺一个都不算完整。

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 文件损坏/无法读取 | 打开报错、空文件、二进制混入 | `status=unable`，`limits` 写损坏点，不臆造。 |
| 编码乱码 | 大量 `�`/`Â`/`Î` 等错解字符 | 按映射表修复；无法确定→保留原串 + `uncertainty`。 |
| 字典缺失/字段语义不明 | 无字典或字段无定义 | 不猜语义，标 `uncertainty`「字典未定义」，仅做无歧义的处理。 |
| 编码型分类被当数值 | 整数值列但语义是类别（状态/等级/物种编码） | 按字典判为分类，只做频次/分组，不聚合为数值。 |
| 全列缺失 | 某字段全空/全 `-999` | 字段级标缺失率 1.0，`limits` 说明，不填补。 |
| 统计前提不满足 | 方差齐性/正态性不通过、样本量过小、组数过少 | 降级到非参数/只报分组描述统计，写清口径，不硬套。 |
| 脚本报错/依赖缺失 | import 失败、运行报非零退出 | 记录报错，改用无依赖降级路径（如纯 SVG 出图），`limits` 说明缺什么。 |
| SQL 查询失败 | 表/字段不存在、语法错、连接键错导致行数膨胀 | 记录错误 SQL 与原因，回看 schema 与字典，改为可执行查询；仍失败写 `failed_queries`。 |
| 报告数字与结果表不一致 | 自检发现计数对不上 | 以结果表重算为准修正报告，不写模糊数。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`，不覆盖原始文件（始终可回退到 `raw_snapshot.csv`）。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/case.json` 指向 `/input/iris.csv`（150 行，4 数值特征 + 1 分类列，含少量缺失与 1 个离群点）与 `/input/dictionary.yaml`，`task.md` 要求完成「画像→清洗→描述统计→相关性→分组比较→出图→质量报告」。

**调用方式**：Agent 触发 `data-analysis-general` → 按第 4 节流程执行 → 产出 `/app/output/result.json` + `cleaned.csv` + `statistics.json` + `plots/*.svg` + `report.md` 等。

**示意输出片段**（节选，仅演示结构，**不是任何正式案例的答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "dataset": {"source": "iris.csv", "rows": 150, "columns": 5, "sha256": "…"},
    "cleaning": {"rows_before": 150, "rows_after": 149, "missing_flagged": 2, "outliers_flagged": 1, "duplicate_rows_removed": 1},
    "statistics": {
      "descriptive": [{"field": "sepal_length", "n": 148, "missing": 2, "mean": 5.84, "std": 0.83, "median": 5.80, "min": 4.30, "q1": 5.10, "q3": 6.40, "max": 7.90}],
      "correlation": {"petal_length": {"petal_width": 0.96}},
      "group_comparison": {"groups": {"setosa": {"n": 50, "mean": 1.46}, "versicolor": {"n": 50, "mean": 4.26}, "virginica": {"n": 50, "mean": 5.55}}, "test": "ANOVA", "p": 0.001, "assumptions": "正态性近似满足"}
    },
    "visualizations": ["plots/hist_sepal_length.svg", "plots/scatter_petal_length_vs_petal_width.svg"],
    "code_or_query": [{"kind": "script", "path": "analyze.py", "exit": 0, "log": "run.log"}],
    "quality_report": "report.md"
  },
  "evidence": [
    {"claim": "sepal_length 均值 5.84 由 148 个非缺失观测计算", "location": "cleaned.csv 列 sepal_length · statistics.json#descriptive[0]", "quote": "5.84", "confidence": "high"}
  ],
  "uncertainty": ["petal_length 有 1 个 <0.1 值判为低于检出限，未参与均值"],
  "changes": [{"from": "重复行（主键相同）", "to": "删除", "reason": "按主键去重，保留非缺失字段更多者"}],
  "limits": ""
}
```

> 以上 `case_id`、数值、字段均为**示意**，运行时一律以 `/input` 实际材料为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 先读了数据字典（字段语义/单位/取值范围/主键/分类编码），未凭字段名猜语义。
4. ☐ 数据画像覆盖：类型、缺失四分类、分布、异常值、重复记录。
5. ☐ 清洗「只标不改」为默认，改动全部进 `change_log`（原值→新值→规则→来源）。
6. ☐ 统计方法随结构走：先校验前提，不满足则降级，口径写进报告；未把编码型分类当数值聚合。
7. ☐ 相关性未写成因果；未把样本内结论推广到总体；未推断超证据范围。
8. ☐ 图表与数据同源：坐标轴/聚合层级/误差表示一致，每张图可回数据行。
9. ☐ 代码/查询可复跑：记录代码、版本、输入哈希、输出哈希、运行日志；失败查询写清原因。
10. ☐ 质量报告每个数字从结果表重算一致，无模糊数。
11. ☐ `evidence`/`uncertainty`/`changes`/`limits` 齐全，结论可回到行号/列名/代码行/SQL/图文件。
12. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。
