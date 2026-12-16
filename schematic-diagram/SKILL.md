---
name: schematic-diagram
description: "当用户需要依据固定科研材料生成或编辑科研示意图（实验流程、结构关系、概念示意、装置示意）时触发：从文字/数据表/草图中抽取实体与关系，处理包含/并列/上下游/因果/时序等图形语法，安排层级、布局与图例，保证图例/配色/标记与数据逐项一致，交付可编辑源文件(SVG)与导出件(PNG/PDF)，编辑时只改应改的元素并逐条记录 changes(from→to→reason)，产出 result.json。触发词：示意图、结构图、关系图、流程图、概念图、装置示意、实体关系、包含、并列、上下游、因果、时序、层级、图例、可编辑矢量、示意图生成、示意图编辑、schematic、diagram。"
---

# schematic-diagram — 科研示意图生成与编辑

把科研流程、结构关系、机制链条画成一张**读者一眼能懂、审稿人挑不出错**的示意图：实体与关系正确、层级与方向成立、图例与数据一致、源文件可编辑、导出合规。核心标准十六个字：**实体可溯、关系对路、布局清楚、只改应改**。本 Skill 是方法规则与流程约束，不是预制答案。

---

## 1. 用途与边界

**解决什么**
- 从文字描述、数据表或草图中抽取实体、属性、相互作用类型与方向，形成可核对的**实体—关系清单**。
- 处理包含、并列、上下游、因果、时序等图形语法，保证层级深度、箭头方向与分组边界正确。
- 安排分区、留白、对齐、字号层级与元素避让，避免重叠、文字溢出、引导线交叉。
- 让图例项、配色、标记形状与数据表的分类/数值严格对应，支持数据更新后重绘。
- 生成分层、可编辑文字、可替换字体的 SVG；编辑时**只改应改的元素并逐条记录 `changes`**。

**不解决什么**
- 不负责统计图表的数值计算与统计方法选择。
- 不做海报封面等版式设计、艺术插画与图像美化。
- 不臆造材料中不存在的实体/关系/数值/单位。

**适用 / 不适用**
- 适用：有明确来源材料支撑的科研流程/结构关系/概念示意生成或编辑，实体可回溯。
- 不适用（标 `unable`/`partial`）：来源材料缺失、实体关系无法抽取、层级/方向无法判断。

---

## 2. 触发条件

满足任一即调用：
1. 用户要求「画示意图/结构图/流程图」或「编辑示意图」并提供科研材料。
2. `case.json` + `task.md` 指向科研示意图生成与编辑课题。
3. 出现触发词：示意图、结构图、关系图、流程图、概念图、实体关系、包含、并列、上下游、因果、时序、层级、图例、可编辑矢量。

---

## 3. 输入与输出

**输入**
- `/input/case.json`（`case_id`、材料清单、任务约束、`output_contract`）、`/input/task.md`（图型/层级/图例/导出要求）。
- 来源材料：文字描述、数据表、草图。**读实际文件，不凭文件名臆造。**

**输出（写入 `/app/output/`）**
- `result.json`：平台统一结果（第 5 节），含 `case_id` 与 `output_contract` 全部字段。
- `figure.svg`：可编辑源文件（实体/边带 `id`/`data-source`，文字为 `<text>`）。
- `source_mapping.json`：元素 id → 来源 + 缺来源清单。
- `export_check.json`：尺寸/字体/调色板/节点数/边数/离板色/通过状态。
- `figure.png` / `figure.pdf`：渲染预览。
- 编辑模式额外产出 `figure_edited.svg` + `changes.json`（逐条 from→to→reason）。

**脚本（生成 + 定向编辑，均确定性）**
```
python references/make_schematic.py <spec.json> <输出目录>
```
- 生成：`spec.json` 含 `mode:"generate"` + `nodes`/`edges`/`sources`。
- 编辑：`spec.json` 含 `mode:"edit"` + `input_svg` + `edits[]`（set_text/set_stroke/set_fill/set_edge_type/remove）。

---

## 4. 工作流程

> 详细规则见 `references/schematic-workflow.md`；质量自检见 `references/quality-checklist.md`；脚本 `references/make_schematic.py`。

### 第 1 步 — 读材料，抽取实体与关系

1. 读 `case.json`/`task.md`，确定任务类型（生成 or 编辑）与材料位置。
2. 抽取**实体**（装置部件/流程节点/概念对象）与**属性**（名称/数值/单位）。
3. 抽取**关系**并判定类型与方向：包含、并列、上下游、因果、时序、流向。

### 第 2 步 — 关系建模与层级布局

1. 关系类型 → 图形语法：流向=箭头、因果=箭头（虚线）、包含=菱形端、时序=虚线箭头、并列=无箭头实线。
2. 处理层级：包含关系用分组容器、上下游/因果按从左到右或从上到下、时序按编号顺序。
3. 每个实体与每条边标注来源定位；无来源标 `missing`，不臆造。

### 第 3 步 — 图例与数据映射一致

1. 图例项、配色、标记形状与数据表的分类/数值严格对应，数目一致。
2. 数值与单位标注有来源；改动数据后图同步更新。
3. 布局避免重叠、文字溢出、引导线交叉；分组边界清晰。

### 第 4 步 — 生成或编辑，交付源文件与导出件

1. 生成：写 `spec.json`（mode=generate），运行脚本产出 `figure.svg` + `source_mapping.json` + `export_check.json` + `result.json`。
2. 编辑：写 `spec.json`（mode=edit + edits[]），脚本只改目标元素、其余字节不变，产出 `figure_edited.svg` + `changes.json`（from→to→reason）。
3. 导出：渲染 `figure.png`/`figure.pdf`，检查分辨率/字体嵌入/线宽/色彩空间。

### 第 5 步 — 写 result.json（来源/版本/修改/不确定性）

1. `main_result`：产物文件名、节点数/边数、缺来源/离板色、是否通过（编辑模式：应用数/失败数）。
2. `evidence`：每个元素「结论→来源定位→原文片段→confidence」；`uncertainty`：缺来源/关系无法判断；`changes`：编辑改动；`limits`：部分完成说明。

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
    "kind": "schematic",
    "node_count": 4,
    "edge_count": 3,
    "missing_sources": [],
    "off_palette": [],
    "pass": true
  },
  "evidence": [
    {"claim": "元素 'n1' 来源正文 §3 第1段",
     "location": "figure.svg data-source / source_mapping.json",
     "quote": "正文 §3 第1段", "confidence": "high"}
  ],
  "uncertainty": ["某元素缺来源 / 某关系方向无法判断"],
  "changes": [{"from": "旧标签/旧颜色/旧类型", "to": "新标签/新颜色/新类型", "reason": "修改理由"}],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放真正产出；`evidence` 是「结论→来源定位」映射；`uncertainty` 明确缺来源/无法判断；`changes` 记录改动（编辑模式逐条）；`limits` 说明限制。**另须镜像 `output_contract` 全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 来源材料缺失 | 无文字/数据表/草图 | `unable`，写明缺什么材料。 |
| 关系方向/类型无法判断 | 描述含混 | 标 `uncertainty`，`partial`，不臆造。 |
| 元素无来源 | 来源映射为空 | 标 `missing`，`partial`。 |
| 图例与数据不一致 | 图例项与分类/数值数目不符 | 以数据表为准改图例，`changes` 记录。 |
| 编辑目标未命中 | id 不存在 / 无文字子元素 | `changes` 标 `not_found`，`status=partial`，不静默。 |
| 数据更新需重绘 | 源数据变化 | 用新数据重跑脚本，映射同步更新。 |
| 导出失败 | 渲染报错 | `unable`，写明失败点与人工接管位置。 |

任何失败写清**原因 + 可人工接管位置**；宁可 `partial` 不硬凑 `success`；不编造实体/关系/数值。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：来源材料（反应器→泵→色谱柱→检测器的流程描述）+ `task.md` 要求示意图 + 图例。

**调用方式**：写 `spec.json`（mode=generate，nodes/edges 类型+来源齐全）→ `python references/make_schematic.py spec.json /app/output` → 产出 `figure.svg` + `source_mapping.json` + `export_check.json` + `result.json`；编辑时写 mode=edit + edits[] 产出 `figure_edited.svg` + `changes.json`。

**示意输出片段**（节选，仅演示结构，**非正式案例答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {"figure": "figure.svg", "kind": "schematic", "node_count": 4, "edge_count": 3,
                  "missing_sources": [], "pass": true},
  "evidence": [
    {"claim": "元素 'n1' 来源正文 §3 第1段", "location": "figure.svg data-source",
     "quote": "正文 §3 第1段", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [],
  "limits": ""
}
```

> 以上均为**示意**，运行时一律以 `/input` 实际材料为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部合法，`description` 含触发词；正文含全部 8 章节。
2. ☐ 实体/关系抽取完整，可回到原文定位；属性（数值/单位）有来源。
3. ☐ 包含/并列/上下游/因果/时序的图形语法正确，层级与方向成立。
4. ☐ 每个关键元素带 `data-source`，无来源标 `missing`，不臆造。
5. ☐ 图例、配色、标记形状与数据表分类/数值逐项一致，数目一致。
6. ☐ 布局无重叠、文字溢出、引导线交叉；分组边界清晰。
7. ☐ 编辑只改应改的，`changes` 逐条记录 from→to→reason；非目标元素字节不变。
8. ☐ 交付可编辑 SVG（文字为 `<text>`，元素带 id）+ PNG/PDF 预览。
9. ☐ `source_mapping.json`/`changes.json` 与 `result.json` 一致；`missing`/未命中已记录。
10. ☐ `result.json` 含 `case_id`/`status`/`evidence`/`uncertainty`/`changes`/`limits` 齐全。
11. ☐ 脚本确定性、可复跑；生成与编辑两模式均实测通过。
