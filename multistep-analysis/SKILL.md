---
name: multistep-analysis
description: "当用户需要把一份原始数据通过多步骤编排（导入→字段处理→统计→作图→报告）推进到可交回的报告，且要求每一步可追溯、口径失配不传导到结论时触发。触发词：多步骤分析、多步编排、分析流水线、端到端一致性、口径一致、步骤失配、数据导入、字段核对、字段对齐、统计分析、作图、报告回填、数字回填、可追溯、步骤账本、过程可复核、复算、原始数据问题还是分析步骤改变、Concrete、Iris、Wine。核心：每一步记录输入/规则/结果/版本，报告数字可回到计算与数据行，发现是数据问题还是某一步改变了结果。"
---

# multistep-analysis — 多步骤科研数据分析编排

把「一批原始表格 + 一句需求」编排成「导入 → 字段处理 → 统计 → 作图 → 报告」的可追溯流水线。核心痛点与标准十二个字：**步步入账、口径锁定、端到端一致、可回定位**。任何一步口径走偏，后面的数字和图形就整体失真——本 Skill 用「步骤账本」把每一步的输入/规则/结果/版本记下来，并在结尾做端到端一致性核对，让「报告数字」永远能回到「计算」和「数据行」。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面规则执行。

---

## 1. 用途与边界

**解决什么**
- 多步骤分析编排：把数据导入、字段核对、清洗、统计、作图、报告六段**在同一环境里串通**，每一步产出明确、可校验。
- **步骤账本**：每一步记录 `输入（文件/哈希）→ 规则（口径/阈值/方法）→ 结果（产物/计数/哈希）→ 版本 → 状态`，缺一步失配也能定位是哪一步。
- **口径锁定**：清洗规则、统计方法、聚合层级、图表误差表示都在执行前写死，不在中途悄悄改。
- **端到端一致性核对**：报告里的每个数字从结果表**重算一遍**，逐条比对；同时比对「每步输入的版本」与「上一步产出的版本」，发现漂移立即标出。
- **可回定位**：最终结论能回到「哪次计算（代码/SQL）→ 哪个统计量 → 哪些数据行」。

**不解决什么**
- 不替用户做实验设计、不写论文、不做出版级美化。
- 不臆造缺失值/统计量；不推断超证据范围（相关性不写因果，样本内结论不推广总体）。
- 不替代专门的数据库权限治理（如涉及跨表查询，按 `research-db-query` 规则执行）。

**适用 / 不适用**
- 适用：原始表格多、字段口径易混、需要「导入→清洗→统计→出图→报告」一条龙且要求可复算的场景；UCI 类快照（Concrete/Iris/Wine）等结构化数据。
- 不适用（须标 `unable` 或 `partial`）：文件损坏无法读取、空表、任务要求的列/分组字段缺失且无法确定、字典缺失导致字段语义无法对齐。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户要求「把这份数据从原始表推到报告 / 一条龙分析 / 多步流水线 / 可复算 / 可追溯」。
2. `case.json` + `task.md` 指向结构化数据材料，任务类型为多步骤分析、字段对齐、清洗、统计、作图、报告回填。
3. 出现触发词：多步骤分析、分析流水线、端到端一致性、口径一致、步骤失配、数据导入、字段核对、统计分析、报告回填、可追溯、步骤账本、复算。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：案例标识（`case_id`）、材料清单、任务约束、**输出契约字段**（`output_contract`，必须逐字段镜像到 result.json）。
- `/input/task.md`：本题任务说明与验收点（算到哪一列、分哪几组、出什么图、报告要什么数字）。
- 材料文件：数据表、数据字典（字段语义/单位/主键/分类编码）、可选 SQLite、QC 规则。**从 `case.json` 解析真实路径**（常见字段：`materials`/`files`/`data`/`dictionary`/`rules`/`path`，通常在 `/input/` 下）。**必须读实际文件，不得凭文件名或标签臆造内容。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `ledger.json`：步骤账本（每步 input/rules/result/version/status）。
- `consistency.json`：端到端一致性核对结果（报告 == 数据 == 统计）与版本漂移标记。
- `artifacts/`：每步产物（`caliber.json`、`raw_snapshot.csv`、`field_map.json`、`cleaned.csv`、`statistics.json`、`plots/*.svg`、`report.md`、`change_log.csv`）。其中 `caliber.json` 是**统计口径锁定**产物：第 1 步冻结分析口径并生成哈希，每步引用同一版本，结尾重哈希校验是否被中途改写。
- `pipeline.py`（或等价脚本）与 `run.log`：可复跑代码、依赖版本、执行顺序。

---

## 4. 工作流程

> 详细规则见 `references/step-ledger.md`；可复跑参考实现见 `references/pipeline.py`。这里给出主干与硬性规则。

### 第 1 步 — 读输入、定边界、建账本

1. 读 `/input/case.json` 与 `/input/task.md`，记下 `case_id`、材料路径、验收点、`output_contract` 字段清单。
2. **先读数据字典**：字段语义、单位、主键、分类编码；确定「要读到哪张表、算到哪一列、分哪几组」。
3. **建步骤账本**：规划每一步（导入→字段核对→清洗→统计→作图→报告），每步预先写死「输入是什么、规则是什么、产出是什么」。后续每完成一步，就往账本里写一条记录。
4. 记录输入哈希与版本，备份原始快照。

### 第 2 步 — 逐步执行，每步入账（六段）

> 每一步完成即写账本条目：`{step_id, name, input{artifact+version}, rules, result{artifact+version+计数}, status}`。**input 的 version 必须等于上一步 result 的 version**，否则就是口径失配。

1. **1_import（数据导入）**：读表（编码探测、分隔符探测）、记录行列数、写 `raw_snapshot.csv`。
2. **2_field_check（字段核对）**：逐列判类型（数值/分类/编码型分类）、缺失形态、单位是否一致、主键；输出 `field_map.json`。**编码型分类不聚合为数值。**
3. **3_clean（清洗与异常处理）**：缺失只标不填、异常值 IQR/物理上下限标注、去重按真实主键；写 `cleaned.csv` + `change_log.csv`，记录「清洗掉多少行、按什么规则、异常值怎么定」。
4. **4_stats（统计分析）**：描述统计 + 分组比较；先校验前提，不满足降级；写 `statistics.json`。
5. **5_plot（作图）**：按形态与意图选图，误差表示与底层数据一致；写 `plots/*.svg` + `plot_manifest.json`。
6. **6_report（报告生成）**：正文数字、表格、图形**同源**，从 `statistics.json`/`plot_manifest.json` 回填；写 `report.md`。

### 第 3 步 — 端到端一致性核对（硬性）

1. **数字回填核对**：报告里每个数字，从 `cleaned.csv`（数据）与 `statistics.json`（计算）**重新算一遍**，逐条比对，不一致立即修正。
2. **版本漂移核对**：逐条比对「每步 input 的 version」与「上一步 result 的 version」，不一致 → 标出漂移区间（哪两步之间断了），**不静默忽略**。
3. 结论可回定位：报告数字 → 统计量 → 数据行（行号/列名），形成「结论→计算→数据」两级证据链。
4. 输出 `consistency.json`，把「是否一致 + 哪些检查 + 漂移区间」写清。

### 第 4 步 — 诚实标注与写 result.json

1. 每步失败/降级写清：哪一步、什么原因、可人工接管的位置（缺哪列、缺哪个字段语义、哪条前提不满足）。
2. 区分「原始数据问题」与「分析步骤改变结果」：前者写 `uncertainty`/`limits`（数据缺什么），后者写 `changes`（哪一步改了什么口径、为什么）。
3. 写 `/app/output/result.json`（第 5 节模板）；`status` 如实：`success`/`partial`/`unable`/`refused`。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "pipeline": {
      "steps": ["1_import", "2_field_check", "3_clean", "4_stats", "5_plot", "6_report"],
      "completed": 6,
      "failed": [],
      "ledger": "ledger.json 的路径"
    },
    "field_map": {"col": {"numeric": true, "missing_types": {"missing": 2}}},
    "cleaning": {"rows_before": 1030, "rows_after": 1029, "outliers_flagged": 1, "duplicates_removed": 1},
    "statistics": {"descriptive": [{"field": "col", "n": 1029, "mean": 1.2, "std": 0.3, "median": 1.1}], "group_comparison": {"test": "welch", "p": 0.04}},
    "visualizations": ["plots/hist_col.svg", "plots/box_col.svg"],
    "report": "artifacts/report.md 的路径",
    "consistency": {"report_matches_data": true, "drift": []}
  },
  "evidence": [
    {"claim": "报告 col 均值 1.2 由 cleaned.csv 第 col 列 1029 个观测计算，与 statistics.json 一致", "location": "cleaned.csv 列 col · statistics.json#descriptive[0] · report.md 表格", "quote": "1.2", "confidence": "high"}
  ],
  "uncertainty": ["字典未定义字段 / 无法判断项 / 某步前提不满足项"],
  "changes": [{"from": "步骤口径旧值", "to": "新值", "reason": "哪一步、为什么改"}],
  "limits": "部分完成时的限制说明（含哪一步失败、可人工接管位置）"
}
```

字段要求：`main_result` 放真正的编排产出（步骤清单、字段映射、清洗、统计、图、报告、一致性结果）；`evidence` 是「结论→计算→数据」映射；`uncertainty` 明确无法判断项；`changes` 记录口径改动痕迹；`limits` 说明部分完成限制。**另必须镜像 `case.json` 中 `output_contract` 的全部字段**，缺一个都不算完整。

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 空表 / 全列缺失 | 0 行或某字段全空 | `status=unable` 或该字段标缺失率 1.0，`limits` 说明，不填补。 |
| 列缺失 / 字段名不符 | task 要求的列在数据里找不到 | 标 `uncertainty`「缺少该列」，`limits` 写清需补哪列；不臆造该列。 |
| 类型不符 / 编码型分类当数值 | 整数值列但语义是类别 | 按字典判分类，只做频次/分组，不聚合为数值。 |
| 单位不一致 | 同字段多种单位写法 | 按字典换算或保留原值原单位，标 `uncertainty`，不擅自换算。 |
| 统计前提不满足 | 方差齐性/正态性不通过、样本量过小 | 降级到非参数/分组描述统计，写清口径。 |
| 某步脚本报错 | 某步退出非 0、import 失败 | 该步标 `failed`，记录报错，`limits` 写人工接管位置；后续步骤标注「输入不完整」。 |
| 版本漂移 | 某步 input 版本 ≠ 上一步 result 版本 | `consistency.json` 标漂移区间，不静默忽略，定位是哪一步口径走偏。 |
| 报告数字与数据不一致 | 自检发现回填数字对不上 | 以数据/统计重算为准修正报告，写进 `changes`。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`，不覆盖原始文件。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/case.json` 指向 `/input/iris.csv`（150 行，含少量缺失与 1 个离群点）与 `/input/dictionary.yaml`，`task.md` 要求「导入→字段核对→清洗→按 species 分组统计→作图→报告，并保证数字可回算」。

**调用方式**：Agent 触发 `multistep-analysis` → 按第 4 节流程执行 → 产出 `/app/output/result.json` + `ledger.json` + `consistency.json` + `artifacts/`。

**示意输出片段**（节选，仅演示结构，**不是任何正式案例的答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "pipeline": {"steps": ["1_import", "2_field_check", "3_clean", "4_stats", "5_plot", "6_report"], "completed": 6, "failed": [], "ledger": "ledger.json"},
    "field_map": {"sepal_length": {"numeric": true, "missing_types": {"missing": 2}}},
    "cleaning": {"rows_before": 150, "rows_after": 149, "outliers_flagged": 1, "duplicates_removed": 1},
    "statistics": {"descriptive": [{"field": "sepal_length", "n": 148, "mean": 5.84, "std": 0.83, "median": 5.80}], "group_comparison": {"test": "welch", "p": 0.001}},
    "visualizations": ["plots/hist_sepal_length.svg", "plots/box_sepal_length.svg"],
    "report": "artifacts/report.md",
    "consistency": {"report_matches_data": true, "drift": []}
  },
  "evidence": [
    {"claim": "报告 sepal_length 均值 5.84 由 cleaned.csv 148 个观测计算，与 statistics.json 一致", "location": "cleaned.csv 列 sepal_length · statistics.json#descriptive[0] · report.md", "quote": "5.84", "confidence": "high"}
  ],
  "uncertainty": ["1 个 <0.1 值判为低于检出限，未参与均值"],
  "changes": [{"from": "重复行", "to": "删除", "reason": "3_clean 按主键去重，保留非缺失字段更多者"}],
  "limits": ""
}
```

> 以上 `case_id`、数值、字段均为**示意**，运行时一律以 `/input` 实际材料为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 先读了数据字典，确定了「读哪张表、算哪一列、分哪几组」，未凭字段名猜语义。
4. ☐ 步骤账本完整：每一步有 `input/rules/result/version/status`，input 版本 == 上一步 result 版本。
5. ☐ 六段（导入→字段核对→清洗→统计→作图→报告）在同一环境串通，无跳步、无静默改口径。
6. ☐ 清洗掉多少行、按什么规则、异常值怎么定，全部写清；未静默丢数据。
7. ☐ 统计先校验前提，不满足降级；口径写进报告；未把编码型分类当数值聚合。
8. ☐ 报告数字、表格、图形同源，每个数字从数据/统计重算一致。
9. ☐ 端到端一致性核对完成：`consistency.json` 记录「是否一致 + 检查项 + 版本漂移区间」。
10. ☐ 区分了「原始数据问题」与「分析步骤改变结果」：前者 `uncertainty`/`limits`，后者 `changes`。
11. ☐ `evidence`/`uncertainty`/`changes`/`limits` 齐全，结论可回到「计算 + 数据行」。
12. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。
