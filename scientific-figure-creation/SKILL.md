---
name: scientific-figure-creation
description: "当用户需要围绕科研绘图生成或编辑可复用图稿时触发：从材料中提取实体/关系/数据/图面约束，判断装置示意图、流程图、通路图、数据图等图型并应用对应标注规则，用固定材料生成真实图稿或完成指定编辑，交付可编辑源文件（SVG）与导出件（PNG/PDF），并为每个关键元素标注来源、版本与导出检查，产出 result.json。触发词：科研绘图、示意图、流程图、通路图、机制图、数据图、图稿生成、图稿编辑、矢量图、SVG、可编辑来源、来源标注、图例、make_figure。"
---

# scientific-figure-creation — 科研绘图：生成图稿，也保留可编辑来源

围绕科研绘图总课题，把「科学含义、视觉表达、版式规范、后续可编辑」四件事同时做到：从材料提取实体/关系/数据/约束 → 选择合适图型并生成/编辑图稿 → 交付可编辑源文件与导出件 → 每个关键元素都能回到文字/图表/数据的定位。核心标准十二个字：**图型选对、标注有据、源可编辑、元素可溯**。

---

## 1. 用途与边界

**解决什么**
- 从科研材料（论文/正文/表格/数据）提取实体、关系、数据和图面约束。
- 判断并绘制四类图稿：**装置示意图**、**流程图**、**通路图/机制图**、**数据图（折线/柱状等）**。
- 用固定材料生成**真实图稿**（不编造数据/结构），或完成**指定编辑**（只改应改的，保留正确内容）。
- 交付**可编辑源文件**（分层/带 id 的 SVG）与**导出件**（PNG/PDF），并为每个关键元素标注来源、版本、导出检查。
- 产出 `result.json`（含来源映射、修改记录、不确定性）。

**不解决什么**
- 不做超出材料的新科学推断（显著性检验、新结论）。
- 不用生成式模型凭空「补全」材料中没有的结构或数据。
- 不把位图整体嵌入 SVG 冒充矢量；不谎报「已在他处验证」。

**适用 / 不适用**
- 适用：有明确科研材料支撑的示意图/流程图/通路图/数据图生成或编辑，且可追溯到原文/数据。
- 不适用（须标 `unable`/`partial`）：材料缺失、无法判断图型、元素无来源且无法补全。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户要求「画示意图/流程图/通路图/数据图」或「编辑科研图稿」并提供科研材料。
2. `case.json` + `task.md` 指向科研绘图领域总课题。
3. 出现触发词：科研绘图、示意图、流程图、通路图、机制图、数据图、图稿生成/编辑、SVG、可编辑来源、来源标注、make_figure。

---

## 3. 输入与输出

**输入**
- 科研材料：`/input/case.json`、`/input/task.md` 及材料（正文段落、表格、数据表、图稿模板）。
- 图面约束（尺寸、字体、调色板、导出格式等）。**读实际文件，不凭文件名臆造。**

**输出（写入输出目录）**
- 可编辑源文件：`figure.svg`（元素带 `id` 与 `data-source`，可回到原文）。
- 导出件：`figure.png`/`figure.pdf`（按目标格式/尺寸/分辨率）。
- 来源映射：`source_mapping.json`（元素 id → 来源定位 + 版本）。
- 导出检查：`export_check.json`（尺寸/字体/调色板/元素数/离板色）。
- `result.json`：平台统一结果。

---

## 4. 工作流程

> 详细规则见 `references/figure-workflow.md`；脚本化参考实现见 `references/make_figure.py`（`python references/make_figure.py <spec.json> <输出目录>`）。

### 第 1 步 — 读材料，提取实体/关系/数据/约束

1. 读 `case.json`/`task.md`，确定任务类型（生成 or 编辑）与材料位置。
2. 从正文/表格/数据中提取：**实体**（装置部件/流程节点/通路蛋白/数据系列）、**关系**（连接/流向/调控/映射）、**数据**（表格列/序列）、**图面约束**（尺寸、字体、调色板、标注位置）。

### 第 2 步 — 判断图型并应用标注规则

| 图型 | 识别信号 | 标注规则 |
|---|---|---|
| 装置示意图 | 部件、连接、方位 | 每个部件命名并标来源段落；箭头表流向 |
| 流程图 | 步骤、顺序、分支 | 节点表动作、边表顺序/条件，编号可溯 |
| 通路图/机制图 | 蛋白/分子、激活/抑制 | 边类型（arrow=激活、bar=抑制）+ 来源 |
| 数据图 | 坐标轴、系列、数值 | 轴名/单位、系列颜色与图例、数据映射到原文表 |

硬性规则：**每个关键元素都要有 `data-source` 指向原文定位（段落/表格/字段/行号）；无来源的元素必须标 `missing`，不得臆造。**

### 第 3 步 — 生成真实图稿或完成指定编辑

1. 生成：用 `make_figure.py`（spec.json 描述 kind=chart/diagram、节点/边/系列、调色板、来源映射）确定性生成 SVG；或按材料手工构建 SVG。
2. 编辑：只改应改的元素（文本/颜色/边类型/数据映射），保留正确的结构与数据路径；所有改动记 `changes`（from→to→reason）。
3. 红线：数据图的数据必须来自材料中的真实数据，不插值、不补造；结构图的节点/边必须来自材料，不生成式补充。

### 第 4 步 — 交付可编辑源文件与导出件

1. 源文件：`figure.svg` 元素带 `id`（可分组、可重编辑）。
2. 导出件：`figure.png`（预览）/`figure.pdf`（交付），检查尺寸/分辨率/字体/调色板。
3. 导出检查（`export_check.json`）：实测尺寸、字体、调色板、元素数、离板色、缺来源，`pass` 如实。

### 第 5 步 — 写 result.json（来源/版本/修改/不确定性）

1. `main_result`：产物文件名、图型、元素数、缺来源/离板色列表、是否通过。
2. `evidence`：每个元素「结论→来源定位→原文片段→confidence」；`changes`：编辑改动记录；`uncertainty`：缺来源/无法判断项；`limits`：部分完成说明。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "figure": "figure.svg",
    "source_mapping": "source_mapping.json",
    "export_check": "export_check.json",
    "kind": "chart | diagram",
    "element_count": 51,
    "missing_sources": [],
    "off_palette": [],
    "pass": true
  },
  "evidence": [
    {"claim": "元素 's1' 的来源标注为 '表2 第3列'",
     "location": "figure.svg data-source / source_mapping.json",
     "quote": "表2 第3列", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [],
  "limits": ""
}
```

字段要求：`main_result` 放真正产出；`evidence` 是「结论→来源定位」映射；`changes` 记录改动痕迹；`uncertainty` 明确无法判断项。**另须镜像 `case.json` 中 `output_contract` 的全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 材料缺失 | 无正文/表格/数据 | `unable`，写明缺什么材料。 |
| 无法判断图型 | 材料含混 | `partial`，写清已做与无法判断部分。 |
| 元素无来源 | 来源映射为空 | 标 `missing`，`status=partial`，`uncertainty` 列出。 |
| 颜色离板 | 用了调色板外颜色 | `off_palette` 列出，`export_check.pass=false`。 |
| 数据缺失/矛盾 | 表格与数据不符 | 不补造、不硬凑，标 `uncertainty`。 |
| 导出失败 | 渲染报错 | `unable`，写明失败点与人工接管位置。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`；**不编造数据/结构/来源**。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`spec.json`（kind=diagram，节点=受体/激酶/效应，边=激活/调控，来源标注到正文段落）+ `make_figure.py`。

**调用方式**：`python references/make_figure.py spec.json 输出目录` → 产出 figure.svg + source_mapping.json + export_check.json + result.json。

**示意输出片段**（节选，仅演示结构，**非任何正式案例答案**）：

```json
{
  "main_result": {"figure": "figure.svg", "kind": "diagram", "missing_sources": ["e:n1:n2"]},
  "evidence": [
    {"claim": "元素 'n1' 的来源标注为 '正文 §2 第1段'",
     "location": "figure.svg data-source", "quote": "正文 §2 第1段", "confidence": "high"}
  ]
}
```

> 以上内容均为**示意**，运行时一律以实际材料为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 四类图型（装置示意/流程/通路/数据图）的选择与标注规则均已覆盖。
4. ☐ 每个关键元素都有 `data-source` 来源定位，无来源的标 `missing` 不臆造。
5. ☐ 数据图的数据来自材料真实数据，不插值不补造。
6. ☐ 编辑只改应改的，改动全部记 `changes`（from→to→reason）。
7. ☐ 交付可编辑 SVG + 导出 PNG/PDF，导出检查实测（尺寸/字体/调色板/离板色）。
8. ☐ `source_mapping.json` 元素 id → 来源 + 版本齐全。
9. ☐ `result.json` 含 `case_id`、`status` 如实、`evidence`/`uncertainty`/`changes`/`limits` 齐全。
10. ☐ 未完成项诚实标 `partial`/`unable`；无生成式伪造、无预制答案、无凭证。
11. ☐ 脚本确定性、可复跑，异常分支清楚。
