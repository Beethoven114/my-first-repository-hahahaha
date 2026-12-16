---
name: pathway-diagram
description: "当用户需要依据固定科研材料生成或编辑生物机制图与通路图时触发：识别生物实体（基因/蛋白/复合物/细胞/区室）与相互作用（激活/抑制/结合/修饰/转运），把关系映射为可区分的箭头类型与端点样式，按受体→胞内→核内的区室层级布局，自动生成图例并校验颜色/线宽编码一致性，为每个实体与每条边回链到原文或权威命名，交付可编辑源文件(SVG)与导出件(PNG/PDF)，产出 result.json。触发词：机制图、通路图、信号通路、基因、蛋白、复合物、激活、抑制、磷酸化、结合、转运、区室、跨膜、反馈环、图例、相互作用、箭头语义、pathway、mechanism diagram。"
---

# pathway-diagram — 生物机制图与通路图

把一份机制陈述画成一张**可被逐条质疑**的通路图：每个实体、每条边都回溯到原文或权威命名，激活/抑制/结合/修饰/转运有可区分的箭头语义，区室位置与通路方向本身传达正确的机制结构，图例与颜色编码自洽。核心标准十六个字：**实体画对、语义分明、方向正确、边有出处**。本 Skill 是方法规则与流程约束，不是预制答案。

---

## 1. 用途与边界

**解决什么**
- 从材料提取生物实体（基因/蛋白/复合物/细胞类型/亚细胞区室）与相互作用（激活/抑制/结合/修饰/转运）。
- 把相互作用映射为可区分的箭头类型与端点样式：激活=实心箭头、抑制=T 形端、结合=无箭头实线、修饰=箭头+修饰标注（P/Ub/Me/Ac）、转运=虚线箭头。
- 按区室（胞外/膜/胞质/核）层级布局，明确上下游方向、跨膜与区室位置、分支与反馈环。
- 自动生成图例并校验颜色/线宽/节点形状与实际编码一致；为每个实体与每条边标注来源与证据强度。

**不解决什么**
- 不臆造材料中不存在的机制、实体或相互作用。
- 不把「输入句子里的名词」平铺成节点随意连线；不把同义/异名误画为不同实体。
- 不负责数值统计与显著性检验；不负责实验方案设计。

**适用 / 不适用**
- 适用：有明确机制材料（正文段落/图注/通路描述）支撑的通路图生成或编辑，实体可回溯。
- 不适用（标 `unable`/`partial`）：机制材料缺失、相互作用方向/类型无法判断、实体无法消歧且无法补全。

---

## 2. 触发条件

满足任一即调用：
1. 用户要求「画机制图/通路图/信号通路」或「编辑通路图」并提供机制材料。
2. `case.json` + `task.md` 指向生物机制图与通路图课题。
3. 出现触发词：机制图、通路图、信号通路、激活、抑制、磷酸化、结合、转运、区室、跨膜、反馈环、图例、相互作用、箭头语义。

---

## 3. 输入与输出

**输入**
- `/input/case.json`（`case_id`、材料清单、任务约束、`output_contract`）、`/input/task.md`（图型/布局/图例要求）。
- 机制材料：正文段落、图注、通路描述。**读实际文件，不凭文件名臆造。**

**输出（写入 `/app/output/`）**
- `result.json`：平台统一结果（第 5 节），含 `case_id` 与 `output_contract` 全部字段。
- `figure.svg`：可编辑源文件（实体/边带 `id`/`data-source`，文字为 `<text>`）。
- `relation_map.json`：实体/边 id → 类型/证据/来源 + 缺来源 + 未明确类型清单。
- `export_check.json`：尺寸/字体/调色板/节点数/边数/离板色/通过状态。
- `figure.png` / `figure.pdf`：渲染预览。

**脚本（确定性生成 + 关系校验）**
```
python references/make_pathway.py <spec.json> <输出目录>
```

---

## 4. 工作流程

> 详细规则见 `references/pathway-workflow.md`；质量自检见 `references/quality-checklist.md`；脚本 `references/make_pathway.py`。

### 第 1 步 — 读材料，提取实体与相互作用

1. 读 `case.json`/`task.md`，记下 `case_id` 与机制材料位置。
2. 提取**实体**：基因（斜体）、蛋白、复合物、细胞类型、亚细胞区室；对同义名/旧名做归一，同名异义做消歧。
3. 提取**相互作用**：从「促进/抑制/磷酸化/泛素化/结合/募集/转运」等文字判定类型与方向。

### 第 2 步 — 语义映射与来源回链

1. 相互作用类型 → 箭头样式（见第 1 节），**边类型与材料原文必须一致**。
2. 每个实体与每条边标注来源定位（正文段落/图注/权威命名）与证据强度（high/medium/low）。
3. **材料未给出方向或类型的关系标 `unknown`，不臆造、不静默。**

### 第 3 步 — 区室布局与方向

1. 区室自上而下：胞外 → 膜 → 胞质 → 核；受体画在膜上、胞内信号在胞质、转录因子在核。
2. 通路方向按上下游：受体→胞内→核内；分支与反馈环走向明确，不颠倒。
3. 布局本身传达机制结构，不只是「名词平铺成圈」。

### 第 4 步 — 图例与数据编码

1. 图例自动列出实际用到的边类型与节点种类，说明颜色/线宽/形状分别编码什么。
2. 图例、图面、来源数据三者一致：颜色映射、线宽、节点大小不得与实际画法矛盾。
3. 图中标注的数值（表达量/显著性/置信度）必须有来源，找不到来源就不标数值。

### 第 5 步 — 写 result.json（来源/版本/修改/不确定性）

1. `main_result`：产物文件名、节点数/边数、用到的边类型、未明确类型、缺来源、离板色、是否通过。
2. `evidence`：每个实体/边「结论→来源定位→原文片段→confidence」；`uncertainty`：未明确关系/缺来源/实体歧义；`changes`：编辑改动；`limits`：部分完成说明。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "figure": "figure.svg",
    "relation_map": "relation_map.json",
    "export_check": "export_check.json",
    "node_count": 5,
    "edge_count": 4,
    "used_edge_types": ["activation", "binding"],
    "unknown_types": [],
    "missing_sources": [],
    "off_palette": [],
    "pass": true
  },
  "evidence": [
    {"claim": "边 EGFR→RAS 类型 activation 来源正文 §2.1 第2段",
     "location": "figure.svg data-source / relation_map.json",
     "quote": "正文 §2.1 第2段", "confidence": "high"}
  ],
  "uncertainty": ["某边类型未明确 / 某实体来源缺失 / 同名异义待消歧"],
  "changes": [{"from": "旧类型/旧标签", "to": "新类型/新标签", "reason": "修改理由"}],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放真正产出；`evidence` 是「结论→来源定位」映射；`uncertainty` 明确未明确关系/缺来源/歧义；`changes` 记录改动；`limits` 说明限制。**另须镜像 `output_contract` 全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 机制材料缺失 | 无正文/图注/通路描述 | `unable`，写明缺什么材料。 |
| 方向/类型未给出 | 材料只说「相关」未说方向 | 标 `unknown`，`uncertainty` 列出，不臆造。 |
| 实体同名异义/异名同义 | 同名基因与蛋白、旧名与新名 | 归一/消歧，无法判定则标 `uncertainty`。 |
| 边无来源 | 来源映射为空 | 标 `missing`，`partial`，不补造。 |
| 图例与图面矛盾 | 图例项与实际配色/线宽不一致 | 以实际画法为准改图例，`changes` 记录。 |
| 节点过多不可读 | 元素密集重叠 | `partial`，写清拥挤点与建议（分层/缩略）。 |
| 导出失败 | 渲染报错 | `unable`，写明失败点与人工接管位置。 |

任何失败写清**原因 + 可人工接管位置**；宁可 `partial` 不硬凑 `success`；不臆造生物机制。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：机制材料（EGF 结合 EGFR → 激活 RAS → 磷酸化 ERK → 诱导 MYC）+ `task.md` 要求区室布局 + 图例。

**调用方式**：写 `spec.json`（compartments/nodes/edges 类型+来源齐全）→ `python references/make_pathway.py spec.json /app/output` → 产出 `figure.svg` + `relation_map.json` + `export_check.json` + `result.json` → 渲染 PNG/PDF。

**示意输出片段**（节选，仅演示结构，**非正式案例答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {"figure": "figure.svg", "node_count": 5, "edge_count": 4,
                  "used_edge_types": ["activation", "binding"], "unknown_types": [], "pass": true},
  "evidence": [
    {"claim": "边 EGFR→RAS 类型 activation 来源正文 §2.1 第2段",
     "location": "figure.svg data-source", "quote": "正文 §2.1 第2段", "confidence": "high"}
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
2. ☐ 实体画对：基因（斜体）与蛋白、复合物与家族成员、细胞与区室不混用。
3. ☐ 相互作用语义分明：激活/抑制/结合/修饰/转运有可区分箭头与端点样式。
4. ☐ 通路方向与区室布局正确：受体在膜、胞内信号在胞质、转录因子在核，上下游不颠倒。
5. ☐ 每个实体与每条边回链到原文/权威命名，证据强度标注；未明确的标 `unknown`。
6. ☐ 图例、颜色/线宽/形状编码与图面自洽；数值标注有来源。
7. ☐ 交付可编辑 SVG（文字为 `<text>`，实体/边带 id）+ PNG/PDF 预览。
8. ☐ `relation_map.json` 实体/边 id → 类型/证据/来源齐全，`missing`/`unknown_types` 列出。
9. ☐ `result.json` 含 `case_id`/`status`/`evidence`/`uncertainty`/`changes`/`limits` 齐全。
10. ☐ 脚本确定性、可复跑；异常分支清楚；`result.json` 与 `relation_map.json` 一致。
