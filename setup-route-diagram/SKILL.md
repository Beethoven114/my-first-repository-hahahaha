---
name: setup-route-diagram
description: "当用户需要依据固定科研材料绘制实验装置图与技术路线图时触发：从装置清单/装配说明/方法段落抽取部件与接口，从工艺描述抽取步骤顺序与材料流向，把研究内容划分为阶段与里程碑，用箭头/线型/颜色表达物料能量信息流向（分流/合流/回流/废料出口），编号与正文可逐条对照，交付可编辑源文件(SVG)与导出件(PNG/PDF)，为每个部件/连接/步骤回链到原文，产出 result.json。触发词：实验装置图、装置示意、技术路线图、路线图、流程图、步骤编号、材料流向、回流、分流、合流、里程碑、阶段、接口、管路、装配、setup diagram、workflow、apparatus。"
---

# setup-route-diagram — 实验装置图与技术路线图

把「装置怎么搭、步骤怎么走、物料从哪来到哪去、技术路线分几个阶段」画成一张别人能看懂的图：每个部件、每条管路、每个步骤都回到原文，连接方向与先后顺序成立，编号与正文可逐条对照，交付物可被打开、修改并复跑出同一张图。核心标准十六个字：**部件对名、连接对向、步骤对序、路线分明**。本 Skill 是方法规则与流程约束，不是预制答案。

---

## 1. 用途与边界

**解决什么**
- 从装置清单/装配说明/方法段落抽取部件与接口，画出单元装置结构与装配关系，处理同类部件区分与接口对齐。
- 把工艺描述转成带编号的流程图，明确主序列、并行支路、循环回流与终止条件，编号与正文可逐条对照。
- 用箭头、线型和颜色表达物料/能量/信息流向，处理分流、合流、回流与废料出口，避免方向相反或断头箭头。
- 把研究内容划分为阶段与里程碑，画出阶段目标、方法手段、输入输出与相互依赖。

**不解决什么**
- 不负责数据分析与数值拟合。
- 不判断实验方案本身的科学合理性。
- 不负责论文排版与期刊投稿格式适配。

**适用 / 不适用**
- 适用：有明确材料（装置清单/方法段落/工艺描述/研究内容）支撑的装置图或技术路线图生成或编辑。
- 不适用（标 `unable`/`partial`）：部件/步骤/流向信息缺失、接口冲突、连接方向无法判断。

---

## 2. 触发条件

满足任一即调用：
1. 用户要求「画装置图/技术路线图/流程图」或「编辑装置图」并提供材料。
2. `case.json` + `task.md` 指向实验装置与技术路线图课题。
3. 出现触发词：实验装置图、装置示意、技术路线图、路线图、步骤编号、材料流向、回流、分流、合流、里程碑、阶段、接口、管路、装配。

---

## 3. 输入与输出

**输入**
- `/input/case.json`（`case_id`、材料清单、任务约束、`output_contract`）、`/input/task.md`（图型/导出要求）。
- 来源材料：装置清单、装配说明、方法段落、工艺描述、研究内容。**读实际文件，不凭文件名臆造。**

**输出（写入 `/app/output/`）**
- `result.json`：平台统一结果（第 5 节），含 `case_id` 与 `output_contract` 全部字段。
- `figure.svg`：可编辑源文件（部件/连接/步骤带 `id`/`data-source`，文字为 `<text>`）。
- `source_mapping.json`：元素 id → 来源 + 缺来源清单 + 步骤编号对照。
- `export_check.json`：尺寸/字体/调色板/元素数/悬空连接/离板色/通过状态。
- `figure.png` / `figure.pdf`：渲染预览。

**脚本（确定性生成 + 悬空/方向校验）**
```
python references/make_setup.py <spec.json> <输出目录>
```

---

## 4. 工作流程

> 详细规则见 `references/setup-workflow.md`；质量自检见 `references/quality-checklist.md`；脚本 `references/make_setup.py`。

### 第 1 步 — 读材料，抽取部件/步骤/流向

1. 读 `case.json`/`task.md`，确定图型（装置图 apparatus / 技术路线图 route）与材料位置。
2. 装置图：抽取部件与接口；同类部件用编号区分（如「泵1/泵2」），接口对齐。
3. 技术路线图：抽取阶段、步骤、里程碑与阶段间依赖。

### 第 2 步 — 连接与流向建模

1. 连接类型（管路/线路/物料流）+ 方向（正向/回流/双向）与材料原文一致。
2. 材料/能量/信息流向用箭头、线型、颜色区分；分流、合流、回流、废料出口画清楚，不反向、不断头。
3. 每个部件、每条连接、每个步骤标注来源定位；无来源标 `missing`。

### 第 3 步 — 步骤编号与阶段划分

1. 步骤编号全局 1..N 按正文顺序，编号与正文可逐条对照，不错位。
2. 阶段（phase）划分目标/方法/输入输出/依赖，里程碑（产物/数据/结论）标注。
3. 阶段间箭头表达推进顺序，而非并列罗列。

### 第 4 步 — 生成或编辑，交付源文件与导出件

1. 写 `spec.json`（kind=apparatus 或 route），运行 `make_setup.py`，产出 `figure.svg` + `source_mapping.json` + `export_check.json` + `result.json`。
2. 编辑：只改应改的（标签/连接方向/步骤顺序），`changes` 记录 from→to→reason。
3. 导出：渲染 `figure.png`/`figure.pdf`，检查分辨率/字体嵌入/线宽/画布尺寸。

### 第 5 步 — 写 result.json（来源/版本/修改/不确定性）

1. `main_result`：产物文件名、图型、缺来源/悬空连接/离板色、是否通过。
2. `evidence`：每个部件/连接/步骤「结论→来源定位→原文片段→confidence」；`uncertainty`：缺来源/悬空/接口冲突；`changes`：编辑改动；`limits`：部分完成说明。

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
    "kind": "apparatus | route",
    "missing_sources": [],
    "off_palette": [],
    "dangling_connections": [],
    "pass": true
  },
  "evidence": [
    {"claim": "部件 'c1' 来源方法 §2.1 第1段",
     "location": "figure.svg data-source / source_mapping.json",
     "quote": "方法 §2.1 第1段", "confidence": "high"}
  ],
  "uncertainty": ["某部件缺来源 / 某连接悬空 / 接口冲突"],
  "changes": [{"from": "旧标签/旧方向/旧顺序", "to": "新标签/新方向/新顺序", "reason": "修改理由"}],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放真正产出；`evidence` 是「结论→来源定位」映射；`uncertainty` 明确缺来源/悬空/冲突；`changes` 记录改动；`limits` 说明限制。**另须镜像 `output_contract` 全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 部件/步骤信息缺失 | 无装置清单/方法段落/工艺描述 | `unable`，写明缺什么材料。 |
| 连接方向无法判断 | 描述含混 | 标 `uncertainty`，不反向、不臆造。 |
| 接口冲突 | 多处描述同一接口不同 | 标 `uncertainty`，以主要材料为准。 |
| 连接悬空 | 连接的端点无对应部件 | `dangling_connections` 列出，`partial`。 |
| 步骤编号错位 | 编号与正文顺序不符 | 重编号对齐正文，`changes` 记录。 |
| 图例与图形不一致 | 图例颜色与实际不符 | 以实际画法为准改图例，`changes` 记录。 |
| 画布溢出 | 部件/步骤过多 | `partial`，写清溢出点与分层建议。 |
| 导出失败 | 渲染报错 | `unable`，写明失败点与人工接管位置。 |

任何失败写清**原因 + 可人工接管位置**；宁可 `partial` 不硬凑 `success`；不编造部件/连接/步骤。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：方法段落（反应釜→冷凝管→收集瓶，蒸汽→冷凝液→回流）+ 研究内容（材料合成→表征→分析三阶段）。

**调用方式**：写 `spec.json`（kind=apparatus 或 route，components/connections/phases 来源齐全）→ `python references/make_setup.py spec.json /app/output` → 产出 `figure.svg` + `source_mapping.json` + `export_check.json` + `result.json` → 渲染 PNG/PDF。

**示意输出片段**（节选，仅演示结构，**非正式案例答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {"figure": "figure.svg", "kind": "apparatus", "missing_sources": [],
                  "dangling_connections": [], "pass": true},
  "evidence": [
    {"claim": "部件 'c1' 来源方法 §2.1 第1段", "location": "figure.svg data-source",
     "quote": "方法 §2.1 第1段", "confidence": "high"}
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
2. ☐ 部件名称与数量、接口对应与材料一致；同类部件已编号区分。
3. ☐ 连接方向正确（物料/能量/信息流向），分流/合流/回流/废料出口画清楚，不反向不断头。
4. ☐ 步骤编号全局 1..N 与正文顺序逐条对照；阶段划分与里程碑正确。
5. ☐ 每个部件/连接/步骤带 `data-source`，无来源标 `missing`。
6. ☐ 图例颜色/线型与图形一致；数值与单位标注有来源。
7. ☐ 交付可编辑 SVG（文字为 `<text>`，元素带 id）+ PNG/PDF 预览。
8. ☐ `source_mapping.json`（含步骤编号对照）与 `result.json` 一致；悬空连接已列出。
9. ☐ `result.json` 含 `case_id`/`status`/`evidence`/`uncertainty`/`changes`/`limits` 齐全。
10. ☐ 脚本确定性、可复跑；装置图与技术路线图两模式均实测通过。
