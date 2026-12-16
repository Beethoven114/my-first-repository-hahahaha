---
name: data-figure-create-edit
description: "当用户需要依据固定科研材料生成或编辑数据图表（柱状图/折线图/散点图/箱线图/热图）时触发：从表格/统计结果/实验记录提取系列与数值，把每个图元映射回源数据字段，校验轴标签与单位、刻度量级、图例与系列对应、误差线与显著性含义、样本量，交付可编辑源文件(SVG)与导出件(PNG/PDF)，并为每个图元标注来源、版本与导出检查，产出 result.json。触发词：数据图表、柱状图、折线图、散点图、箱线图、热图、多面板、数据映射、误差线、显著性标记、图例、源数据关联、样式调整、标注校验、可编辑源文件、SVG、make_chart、数据图生成、数据图编辑。"
---

# data-figure-create-edit — 科研数据图表生成与编辑

把源数据变成一张**能进论文、可被逐格复核**的数据图：每个柱高/点位置/箱体/色阶都能回到源数据字段，轴、单位、图例、误差线、显著性、样本量与数据逐项一致，交付可编辑源文件与合规导出件。核心标准十六个字：**数据可溯、映射正确、标注一致、源可编辑**。本 Skill 是方法规则与流程约束，不是预制答案。

---

## 1. 用途与边界

**解决什么**
- 从表格、统计结果或实验记录提取系列（x/y）、误差（yerr）、样本量（sample_n）、显著性标记，按图型生成柱状/折线/散点/箱线/热图。
- 建立**图元→源数据字段**的双向映射：每个柱/点/箱体/色块带 `id`、`data-source`、`data-value`，可回溯到「表号 + 行列/字段」。
- 校验标注：轴标签与单位、刻度范围与量级、图例与系列对应、误差线含义、显著性标记、样本量。
- 按目标期刊/模板调整字号、线宽、配色、图例位置、留白；交付可编辑 SVG 与 PNG/PDF 导出件并做导出检查。

**不解决什么**
- 不重算统计方法本身（显著性检验是否成立由数据分析方向负责）。
- 不插值、不补造缺失数据；材料没有的数值不进图。
- 不把位图嵌入 SVG 冒充矢量；不谎称「已在某软件验证」而未实际运行。

**适用 / 不适用**
- 适用：有明确源数据（表格/CSV/统计结果）支撑的数据图生成或编辑，且可追溯到字段。
- 不适用（标 `unable`/`partial`）：源数据缺失、字段无法定位、图型无法判断、数值矛盾且无法回到原文。

---

## 2. 触发条件

满足任一即调用：
1. 用户要求「画数据图 / 改数据图 / 校验标注 / 对齐期刊样式」并提供源数据。
2. `case.json` + `task.md` 指向数据图表生成与编辑课题。
3. 出现触发词：数据图表、柱状图、折线图、散点图、箱线图、热图、数据映射、误差线、显著性、图例、源数据关联、make_chart。

---

## 3. 输入与输出

**输入**
- `/input/case.json`（`case_id`、材料清单、任务约束、`output_contract`）、`/input/task.md`（图型要求、目标期刊/模板、导出格式）。
- 源数据：表格/CSV/统计结果（系列、数值、误差、样本量、显著性）。**读实际文件，不凭文件名臆造。**

**输出（写入 `/app/output/`）**
- `result.json`：平台统一结果（第 5 节），含 `case_id` 与 `output_contract` 全部字段。
- `figure.svg`：可编辑源文件（每个图元带 `id`/`data-source`/`data-value`，文字为 `<text>`）。
- `data_mapping.json`：图元 id → 源数据字段 + 数值 + 缺来源清单。
- `export_check.json`：尺寸/字体/调色板/图元数/离板色/是否通过。
- `figure.png` / `figure.pdf`：渲染预览（按目标格式/尺寸/分辨率）。

**脚本（确定性生成 + 数据映射校验）**
```
python references/make_chart.py <spec.json> <输出目录>
```

---

## 4. 工作流程

> 详细规则见 `references/chart-workflow.md`；质量自检见 `references/quality-checklist.md`；脚本 `references/make_chart.py`。

### 第 1 步 — 读源数据，锁定图型与约束

1. 读 `case.json`/`task.md`，记下 `case_id`、图型（bar/line/scatter/box/heatmap）、目标期刊或模板、导出格式与尺寸。
2. 读源数据文件，提取每个系列：`id/label/x/y/yerr/sample_n/significance`，以及每列的**字段名与行号**（用于来源标注）。
3. 记下图面约束：字号、线宽、配色（palette）、图例位置、面板布局、留白。

### 第 2 步 — 建数据映射（图元↔字段）

1. 每个系列一个 `id`，每个图元 `{系列id}.{序号}`；来源定位优先用「表号 + 行列」，缺行列时用字段名。
2. 系列级来源覆盖其全部图元；单点来源覆盖系列级来源。**无来源的图元标 `missing`，不臆造。**
3. 数据必须来自材料真实数值：不插值、不补造；`None`/空值标为缺口，不进图并在 `uncertainty` 说明。

### 第 3 步 — 校验标注（轴/单位/图例/误差线/显著性/样本量）

1. **轴与单位**：轴名、单位、量级写对；刻度范围覆盖数据、刻度数量合理，不出现「量级写错」（如把 mA 写成 A）。
2. **图例与系列**：图例项、配色、线型/标记与系列一一对应，数目一致。
3. **误差线**：误差线长度=源数据 yerr；注明误差含义（SD/SE/CI）与样本量 n。
4. **显著性**：显著性标记（\*/**/ns）与源数据给出的显著性一一对应，不得自行加星。
5. **科学实体命名**：基因/蛋白/物种/化合物名称按源数据原文拼写，不猜不缩写。

### 第 4 步 — 生成或编辑，交付源文件与导出件

1. 生成：写 `spec.json`，运行 `make_chart.py`，产出 `figure.svg` + `data_mapping.json` + `export_check.json` + `result.json`。
2. 编辑：只改应改的元素（文本/颜色/数据映射/图例），保留正确结构与数据路径；每处改动记 `changes`（from→to→reason）。
3. 导出：把 `figure.svg` 用运行时可用工具渲染为 `figure.png`/`figure.pdf`，检查分辨率/色彩空间/字体嵌入/透明背景，参数写入 `export_check.json`。

### 第 5 步 — 写 result.json（来源/版本/修改/不确定性）

1. `main_result`：产物文件名、图型、图元数、缺来源/离板色、是否通过。
2. `evidence`：逐图元「结论→来源定位→原文片段→confidence」；`uncertainty`：缺来源/空值/无法判断；`changes`：编辑改动；`limits`：部分完成说明。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "figure": "figure.svg",
    "data_mapping": "data_mapping.json",
    "export_check": "export_check.json",
    "kind": "bar | line | scatter | box | heatmap",
    "glyph_count": 12,
    "missing_sources": [],
    "off_palette": [],
    "pass": true
  },
  "evidence": [
    {"claim": "图元 s1.1 的值 2.4 来源表2 第3行",
     "location": "figure.svg data-source / data_mapping.json",
     "quote": "表2 第3行", "confidence": "high"}
  ],
  "uncertainty": ["某图元缺来源 / 某值为空 / 显著性未给出"],
  "changes": [{"from": "旧值/旧标签", "to": "新值/新标签", "reason": "修改理由"}],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放真正产出；`evidence` 是「结论→来源定位」映射；`uncertainty` 明确缺来源/空值/无法判断；`changes` 记录改动；`limits` 说明限制。**另须镜像 `output_contract` 全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 源数据缺失 | 无表格/CSV/统计结果 | `unable`，写明缺什么数据。 |
| 字段无法定位 | 无表号/行列/字段名 | 用字段名兜底；仍无来源标 `missing`，`partial`。 |
| 数值矛盾 | 表格与图形数据不符 | 不硬凑，标 `uncertainty`，以源数据文件为准。 |
| 空值/NaN | y/yerr 含空 | 缺口不进图，`uncertainty` 列出，`partial`。 |
| 量级/单位存疑 | 轴单位与数值量级对不上 | 保留原样 + `uncertainty`，不脑补换算。 |
| 颜色离板 | 用了调色板外颜色 | `off_palette` 列出，`pass=false`，`partial`。 |
| 导出失败 | 渲染报错 | `unable`，写明失败点与人工接管位置。 |
| 显著性未给出 | 无显著性标记来源 | 不自行加星，`uncertainty` 说明。 |

任何失败写清**原因 + 可人工接管位置**；宁可 `partial` 不硬凑 `success`；不编造数据/来源。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：源数据表（系列 `s1` 数值 1.2/2.4/3.1，来源「表2 第3列」）+ `task.md` 要求柱状图 + 误差线 + 显著性。

**调用方式**：写 `spec.json`（kind=bar，series/yerr/significance/sources 齐全）→ `python references/make_chart.py spec.json /app/output` → 产出 `figure.svg` + `data_mapping.json` + `export_check.json` + `result.json` → 渲染 PNG/PDF。

**示意输出片段**（节选，仅演示结构，**非正式案例答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {"figure": "figure.svg", "kind": "bar", "glyph_count": 3, "missing_sources": [], "pass": true},
  "evidence": [
    {"claim": "图元 s1.1 的值 2.4 来源表2 第3行", "location": "figure.svg data-source", "quote": "表2 第3行", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [],
  "limits": ""
}
```

> 以上均为**示意**，运行时一律以 `/input` 实际材料与源数据为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部合法，`description` 含触发词；正文含全部 8 章节。
2. ☐ 已读源数据文件，系列/数值/误差/样本量/显著性提取完整且可回字段。
3. ☐ 每个图元带 `id`/`data-source`/`data-value`，无来源标 `missing`，不臆造。
4. ☐ 数据来自材料真实数值，不插值不补造；空值标缺口。
5. ☐ 轴名/单位/量级正确；刻度范围覆盖数据；图例与系列一一对应。
6. ☐ 误差线长度=源数据 yerr 并注明含义与样本量 n；显著性不加星。
7. ☐ 科学实体命名按原文，不拼错不缩写。
8. ☐ 交付可编辑 SVG（文字为 `<text>`，无位图冒充矢量）+ PNG/PDF 预览。
9. ☐ `data_mapping.json` 图元↔字段映射齐全，`export_check.json` 实测离板色/图元数/pass。
10. ☐ `result.json` 含 `case_id`/`status`/`evidence`/`uncertainty`/`changes`/`limits` 齐全。
11. ☐ 脚本确定性、可复跑；异常分支清楚；`result.json` 与 `data_mapping.json` 数字一致。
