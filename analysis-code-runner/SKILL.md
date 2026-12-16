---
name: analysis-code-runner
description: "当用户需要为科研数据分析生成并执行确定性 Python 代码、且结果必须可复核时触发：先读数据字典（字段语义/类型/单位/取值范围/主键），再写字段对齐、无硬编码路径、固定随机种子、口径显式的确定性代码，执行时记录输入哈希/依赖版本/seed/行数列数/退出码与日志，然后对结果做一致性核对（与字典、原始行数、金标准、重算对照），并对缺列、类型不符、依赖缺失、查询为空、数值溢出等异常给出识别/重试/降级/终止/转人工的明确处置。触发词：科研代码生成、代码生成与执行、分析代码、写代码跑数据、运行调试、可复现、确定性、随机种子、seed、数据字典、字段对齐、依赖版本、环境配置、结果校验、金标准、静默错误、跑通了但算错了、异常处理、run code、reproducible、analysis code。"
---

# analysis-code-runner — 科研分析代码生成与执行

把「读数据字典 → 写确定性代码 → 执行 → 记录输入/依赖/seed/输出 → 结果一致性核对 → 异常处理」这条链路做成**可复跑、可复核、失败可定位**的流程。核心标准十二个字：**先读字典、代码对齐、留痕可查、算错必抓**。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面规则执行。

---

## 1. 用途与边界

**解决什么**
- **分析代码生成**：根据数据字典与任务描述生成清洗/统计/可视化代码，重点是字段对齐、口径显式化、缺失/异常处理策略可解释，而非堆砌图表类型。
- **环境与可复现**：声明依赖与版本、固定随机种子、输入路径不写死；记录输入 SHA-256、pandas/numpy 版本、seed、行/列数、退出码、执行日志，保证换机重跑得到同一套数字。
- **运行调试**：让代码在真实数据上跑通，处理路径、编码、类型、内存与超时问题，保留每次执行的命令行、日志与退出状态。
- **结果验证**：与数据字典、原始行数、金标准、重算结果对照，覆盖数值/结构/图表/查询结果，识别「跑通了但算错了」的静默错误（缺失当 0、重复未去重、t 检验前提未查、查询条件漏字段）。
- **错误处理**：对缺列、类型不符、依赖缺失、查询为空、数值溢出等异常给出识别/重试/降级/终止/转人工的明确策略，并保留失败现场。

**不解决什么**
- 不做实验方案设计、机理解释、论文写作；不负责为来源数据没有的指标外推或补算总体统计量。
- 不覆盖「科研数据分析」全部环节（只做代码生成→执行→验证→错误处理这一环）。

**适用 / 不适用**
- 适用：有数据表 + 数据字典（或可从上下文确定字段语义）+ 明确分析任务的场景；需可复现、可核对的统计/清洗/查询代码。
- 不适用（须标 `unable`/`partial`）：数据无法读取、字典缺失且字段语义无法确定、依赖无法安装且无替代方案、任务超出「写代码跑数据」范围。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供数据/字典并要求「写代码分析 / 跑数据 / 出统计结果 / 做 t 检验 / 可复现 / 复跑 / 验证结果」。
2. `case.json` + `task.md` 指向科研数据材料，任务类型为代码生成与执行、数据分析脚本、结果验证。
3. 出现触发词：分析代码、代码生成与执行、运行调试、可复现、随机种子、数据字典、字段对齐、结果校验、金标准、静默错误、跑通了但算错了、异常处理、run code、reproducible。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：`case_id`、材料清单、任务约束、**输出契约字段**（`output_contract`，必须逐字段镜像到 result.json）。
- `/input/task.md`：本题任务说明与验收点。
- 材料文件：数据表（CSV/TSV/XLSX/SQLite）、数据字典（字段语义/类型/单位/取值范围/主键）、可能的金标准或 QC 规则。**从 `case.json` 解析真实路径**（常见字段：`materials`/`files`/`data`/`dictionary`/`path`，通常在 `/input/` 下）。**必须读实际文件，不得凭文件名或标签臆造内容。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `run.log`：运行日志（输入哈希、依赖版本、seed、执行顺序、退出状态）。
- `analysis_report.json`：步骤执行结果 + 校验结果 + 问题清单（text）。
- 步骤产物：`summary.csv` / `group_stats.csv` / `correlation.csv` / `comparison.json` 等（按 spec 的 `save` 字段）。
- `analysis.py`（可选）：`generate` 生成的独立确定性脚本（text，可带走到别处复跑）。

**脚本（确定性生成 + 执行 + 校验）**
```
python run_analysis.py run      <analysis_spec.json> <输出目录>
python run_analysis.py check    <analysis_spec.json> <输出目录>
python run_analysis.py generate <analysis_spec.json> <输出目录>
```

---

## 4. 工作流程

> 详细规则见 `references/codegen-workflow.md`；可复跑参考实现见 `references/run_analysis.py`。这里给出主干与硬性规则。

### 第 1 步 — 读数据字典，锁定字段映射与口径

1. 读 `/input/case.json` 与 `/input/task.md`，记下 `case_id`、材料路径、`output_contract` 字段、任务验收点。
2. **先读数据字典**：字段名→语义、类型、单位、取值范围、主键、变量角色。字典没有的字段语义标注「字典未定义」，不猜。
3. 确认统计口径：缺失值处理策略（只标不填 / 明确规则才填）、去重（真实主键 + 近似键）、`mean±SD` vs `median[IQR]`、`n(%)`；把口径**显式写进代码注释与 rules**，不埋在代码里隐式假设。
4. 记录输入版本：每个输入文件 SHA-256、行数、列数、编码探测结果。

### 第 2 步 — 写确定性、字段对齐的代码（硬性规则）

1. **字段对齐**：代码里用到的列名**逐字来自数据字典**，不写死「猜测的列名」；先校验列存在（`if col not in df.columns: 报错`），缺列即失败，不静默跑错。
2. **无硬编码路径**：路径通过参数/`case.json` 传入，相对路径相对 spec 所在目录解析；不写死本机绝对路径。
3. **固定随机种子**：涉及随机（采样、初始化）处 `np.random.seed(seed)` 且 seed 记入 provenance；无随机也声明 `seed`（=0）以统一口径。
4. **口径显式化**：缺失值不默认当 0、不默认按均值填补；`<LOD`/`ND` 不当 0；分组统计先确认是否去重；t 检验写清是否 Welch、正态性是否检验。
5. **确定性**：固定操作顺序、固定排序键、不用时间戳当数据；换机重跑同一输入得到同一结果。

### 第 3 步 — 执行并留痕（输入/依赖/seed/输出）

1. 用 `run_analysis.py run`（或等价确定性脚本）执行；**记录 provenance**：Python/pandas/numpy 版本、seed、输入文件 SHA-256、行/列数、退出码、执行顺序。
2. 每步执行结果（成功/失败、受影响条数、产物路径）写 `run.log` 与 `analysis_report.json`；失败步骤**保留现场**（报错信息 + 输入哈希），不删除、不覆盖。
3. 依赖缺失/版本不匹配：记录缺失的包与版本，说明降级或替代方案（如用 numpy 手写 Welch/相关，不依赖 scipy），不假装已安装。

### 第 4 步 — 结果一致性核对（识别「跑通了但算错了」）

1. **与数据字典对照**：字段存在、类型正确（数值/分类/日期）、取值范围符合字典。
2. **与原始行数对照**：`rows_eq` 校验行数不变/符合预期；分组计数之和 == 总行数（去重前后说明清楚）。
3. **与金标准对照**：`stat_eq` 把关键统计量（均值/中位数/sd/计数）与金标准值比对（含 tolerance）；不一致即报 issues。
4. **重算自检**：`check` 子命令从源数据**重新计算**关键数字并与已产出的结果比对；不一致以源数据重算为准修正，不写「大概/约」。
5. 静默错误专项排查：缺失是否被当 0、重复是否未去重就分组、t 检验前提是否检查、查询条件是否漏字段、图表数据是否与源一致。

### 第 5 步 — 异常处理与写 result.json

1. 异常按第 6 节矩阵处置（识别→重试/降级/终止/转人工），每类写清**原因 + 可人工接管位置**。
2. 写 `/app/output/result.json`（第 5 节模板）；`status` 如实：`success`/`partial`/`unable`/`refused`；`uncertainty` 记录未报告项/无法判断项；`changes` 记录口径改动（from→to→reason）；`limits` 说明部分完成限制。
3. 产物齐全：`run.log` + `analysis_report.json` + 步骤产物 + （可选）`analysis.py`，保证与 result.json 一致。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "outputs": ["summary.csv", "group_stats.csv", "correlation.csv", "comparison.json"],
    "steps": [{"index": 1, "op": "group_stats", "save": "group_stats.csv", "status": "ok", "error": null}],
    "checks": {"issues": [], "warnings": []},
    "provenance": {"python": "3.12.14", "pandas": "3.0.1", "numpy": "2.3.5", "seed": 42,
                   "inputs": [{"name": "data", "path": "data.csv", "sha256": "…"}],
                   "dataframes": {"data": {"rows": 150, "columns": 5}}},
    "report": "analysis_report.json",
    "run_log": "run.log"
  },
  "evidence": [
    {"claim": "sepal_length(species=setosa).mean 与金标准一致", "location": "checks[stat_eq]", "quote": "expect=4.95", "confidence": "high"}
  ],
  "uncertainty": ["字段 X 字典未定义 / 无法判断项"],
  "changes": [
    {"from": "缺失值未处理", "to": "标缺失并剔除出统计（n 另计）", "reason": "口径显式化"}
  ],
  "limits": "部分完成时的限制说明（如：某检验依赖 scipy 缺失，改用 numpy 手写近似）"
}
```

字段要求：`main_result` 放真正的产出（产物清单、步骤结果、校验结果、provenance、报告与日志路径）；`evidence` 是「结论→定位」映射；`uncertainty` 明确无法判断项；`changes` 记录口径改动；`limits` 说明限制。**另须镜像 `output_contract` 全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 输入文件缺失/损坏 | 文件不存在、打开报错、空文件 | `status=unable`，`limits` 写缺什么，不臆造数据 |
| 缺列 | 代码引用的列不在数据中 | 报错退出（exit 2），列明缺失列名；不静默跑错 |
| 类型不符 | 数值列是字符串、分类列是数值 | 按字典类型校验，不符报 issue；可安全转换则转换并记 `changes` |
| 依赖缺失 | import 报 ModuleNotFoundError | 记录缺失包与版本，用替代实现（numpy 手写）或 `unable`，不假装已装 |
| 查询为空 | groupby/过滤后空结果 | 报「查询为空」，检查过滤条件是否漏字段；不把空当 0 |
| 数值溢出/除零 | inf/nan/除零警告 | 标 `uncertainty`，写清发生位置；不静默替换为「合理值」 |
| 样本量不足 | n<2 无法算 sd/t 检验 | 标 `partial`，写清「样本量不足，无法检验」，不硬报 p 值 |
| 金标准不符 | stat_eq 差异超 tolerance | 报 issue，回查口径（是否去重/缺失处理/单位），以源数据重算为准 |
| 行数不符 | rows_eq 校验失败 | 回查清洗/去重/查询条件，`limits` 写清差异来源 |

任何失败写清**原因 + 可人工接管位置**；宁可 `partial` 不硬凑 `success`；输入与产物不覆盖（原始数据、旧产物可回退）。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/case.json` 指向 `/input/data.csv`（Iris 类数据）与 `/input/dictionary.json`（`sepal_length` 单位 cm、范围 0–20；`species` 分类），`task.md` 要求「按 species 分组统计 sepal_length 均值/标准差/样本量，并做 setosa vs versicolor 的 Welch 检验，结果可复核」。

**调用方式**：Agent 触发 `analysis-code-runner` → 写 `analysis_spec.json`（字段对齐字典 + seed=42 + steps + checks 含金标准）→ `python run_analysis.py run analysis_spec.json /app/output` → `python run_analysis.py check ...` → 写 `result.json`。

**示意输出片段**（节选，仅演示结构，**不是任何正式案例的答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "outputs": ["group_stats.csv", "comparison.json"],
    "steps": [{"index": 1, "op": "group_stats", "save": "group_stats.csv", "status": "ok"}],
    "checks": {"issues": [], "warnings": []},
    "provenance": {"python": "3.12.14", "pandas": "3.0.1", "seed": 42,
                   "dataframes": {"data": {"rows": 150, "columns": 5}}}
  },
  "evidence": [
    {"claim": "sepal_length(species=setosa).mean 与金标准一致", "location": "checks[stat_eq]", "quote": "expect=5.0", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [],
  "limits": ""
}
```

> 以上 `case_id`、数值、字段均为**示意**，运行时一律以 `/input` 实际材料与字典为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词；正文含全部 8 章节。
2. ☐ 已读数据字典与任务，未凭字段名猜语义；统计口径（缺失/去重/检验）已显式化。
3. ☐ 代码字段逐字对齐字典；缺列先校验并失败，不静默跑错；无硬编码路径；固定 seed。
4. ☐ provenance 齐全：输入 SHA-256、依赖版本、seed、行/列数、退出码、执行顺序。
5. ☐ 结果已与字典（字段/类型/范围）、原始行数、金标准、重算结果对照。
6. ☐ 静默错误专项排查通过：缺失未当 0、重复未漏去重、t 检验前提已说明、查询条件无漏字段。
7. ☐ 异常处理矩阵已落实：缺列/类型不符/依赖缺失/查询为空/溢出各有明确处置与失败现场。
8. ☐ `run_analysis.py run` 与 `check` 已跑通；报告数字与结果一致，无模糊数。
9. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`；`evidence`/`uncertainty`/`changes`/`limits` 齐全。
10. ☐ 未编造统计量、未把「无法判断」写成事实、未提交预制答案；产物写入 `/app/output/`。
