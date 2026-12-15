---
name: diagram-arrow-layout
description: "当用户需要修正科研关系图/流程图/机制示意图中的箭头方向与连线、并重排版面时触发：核对节点与关系清单、修正箭头方向与连接端点、区分激活/抑制等箭头含义、去重叠对齐留白、横竖版重排，不改变关系语义、不删除节点或关系。触发词：关系图、流程图、框架图、机制图、通路图、箭头方向、连线校正、连线连错、画反、版面重排、横版竖版、去重叠、对齐、留白、diagram、flowchart、arrow correction、relayout。"
---

# diagram-arrow-layout — 关系图的箭头校正与版面重排

把一张关系图/流程图/机制图改成**箭头方向正确、连接端点正确、版面清楚可读**的图，同时**完整保留输入给出的科学关系**。核心标准八个字：**关系照抄、箭头画对、排得开、不删减**。本 Skill 是方法规则与流程约束，不是预制答案。

---

## 1. 用途与边界

**解决什么**
- 核对**节点与关系清单**，修正连错对象、画反方向的箭头。
- 区分箭头含义（激活→实心三角箭头、抑制→⊥ 平头、绑定/转化→普通箭头等），并落到图面。
- **版面重排**：横版↔竖版、去重叠、对齐、留白，节点/标签/连线清楚可读。
- 完整保留节点、标签与关系内容，**不靠删元素腾空间**。

**不解决什么**
- 不发现生物机制、不判断新科学结论——正确关系完全由输入给定。
- 不负责文字翻译（图内文字修正归 G04）、不改数据图（数据图归 S 系列）。

**适用 / 不适用**
- 适用：流程图/框架图/机制图/通路图 + 明确的节点与关系清单（含箭头方向与含义）+ 目标版面要求。
- 不适用（标 `unable`/`partial`）：关系清单缺失或自相矛盾、图稿无法定位节点与连线、目标版面未说明。

---

## 2. 触发条件

满足任一即调用：
1. 用户提供关系图并要求「修箭头 / 改方向 / 重排版面 / 横竖版转换 / 去重叠」。
2. `case.json` + `task.md` 指向关系图材料，任务类型为箭头校正与版面重排。
3. 出现触发词：关系图、流程图、框架图、机制图、箭头方向、连线校正、版面重排、横版竖版、diagram、arrow correction、relayout。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：`case_id`、材料清单、`output_contract`。
- `/input/task.md`：目标版面（横/竖版）、允许修改范围。
- 材料：已有关系图图片、**节点与关系清单**（正确的连接关系、箭头方向及其作用含义）。**必须读实际清单，不得凭图臆造关系。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `diagram.svg`（或要求的图片格式）：修正后的关系图。
- `layout.json`：节点位置与层级（可核验布局）。
- `checks.json`：校验结果（悬空边、重复节点、环）。
- `修改说明`（`changes.md` 或 result.json.changes）：箭头/布局改动清单。

**脚本（确定性 SVG 生成，箭头方向由 spec 保证）**
```
python relayout.py <spec.json> <输出目录>
```

---

## 4. 工作流程

> 详细规则见 `references/layout-rules.md`；可复跑参考实现见 `references/relayout.py`。

### 第 1 步 — 读取清单，锁定关系与版面

1. 读 `/input/case.json`、`/input/task.md`，记下 `case_id`、节点清单、关系清单（from→to + 箭头含义）、目标版面（横 LR / 竖 TB）、允许修改范围。
2. 把关系清单转成规范结构：`nodes[]`（id、label、shape）+ `edges[]`（from、to、type=arrow/bar/plain、label）。
3. **正确关系以清单为准**；图与清单不一致时，以清单为准修正图，并在 `changes` 记录「图原为 X，清单为 Y，已改」。

### 第 2 步 — 校验关系清单（先于画图）

1. 每条边的 `from`/`to` 都必须在 `nodes` 中存在；悬空边记录到 `checks.json.dangling_edges`，并回到输入核对（可能是清单笔误）。
2. 重复节点 id 记录；存在环时如实标注 `cycle_warning`，不擅自删边拆环。
3. 箭头含义映射：`arrow`=普通/激活、`bar`=抑制（⊥）、`plain`=无箭头连线；清单用其它词时按案例定义映射。

### 第 3 步 — 重排版面（去重叠、对齐、留白）

1. 拓扑排序确定层级；有环则按稳定顺序兜底并标注。
2. 横版（LR）：按层级从左到右排列；竖版（TB）：自上而下排行。
3. **间距硬性**：同层级节点纵向间距 ≥ 固定 gap，层级间横向间距 ≥ 固定 gap；节点宽按标签长度估计，不截断文字。
4. 连线画在节点下方（先边后点），箭头从源节点边界指向目标节点边界，不穿过无关节点；必要时折线绕行，但**语义不变**。

### 第 4 步 — 画箭头（方向与含义正确）

1. 每条边 `from→to` 方向唯一；箭头头指向 `to`，尾在 `from`。
2. 抑制边用平头（⊥），其余用三角箭头；图例或标签标注含义。
3. 边标签放在中点附近，不与连线重叠。

### 第 5 步 — 输出与证据回填

1. 写 `diagram.svg` + `layout.json`（位置/层级/顺序）+ `checks.json`。
2. 写 `/app/output/result.json`：`evidence` 每条边/箭头一条 `{claim, location, quote, confidence}`（location 指到 spec 的 from→to 条目）；`changes` 记录「图 vs 清单」差异修正与布局改动；`uncertainty` 列悬空边/环/无法定位项。
3. 校验发现悬空边/环 → `status=partial`，不硬凑 `success`。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "diagram": "diagram.svg 路径",
    "layout": "layout.json 路径",
    "checks": {"n_nodes": 4, "n_edges": 3, "dangling_edges": [], "cycle_warning": false},
    "edges": [
      {"from": "A", "to": "B", "type": "arrow", "label": "激活", "status": "corrected"}
    ]
  },
  "evidence": [
    {"claim": "边 A→B 为激活箭头", "location": "关系清单 spec.json edges[0]", "quote": "{\"from\":\"A\",\"to\":\"B\",\"type\":\"arrow\"}", "confidence": "high"}
  ],
  "uncertainty": ["悬空边 / 环 / 无法定位节点"],
  "changes": [
    {"from": "图中 A→C 连线", "to": "A→B 箭头", "reason": "按清单修正连接端点"}
  ],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放图路径、布局与校验结果、逐边状态；`evidence` 是「结论→定位」映射；`uncertainty` 列无法判断项；`changes` 记录箭头/布局改动；`limits` 说明限制。**另须镜像 `output_contract` 全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 关系清单缺失/矛盾 | 无节点清单、边引用不存在的节点 | `status=unable`，写明缺什么，不臆造关系 |
| 悬空边 | from/to 不在 nodes | 记录 `dangling_edges`，回输入核对，`status=partial` |
| 存在环 | 拓扑排序无法完成 | 稳定顺序兜底 + `cycle_warning`，不删边 |
| 图与清单不一致 | 图里连线与清单冲突 | 以清单为准改图，`changes` 记录差异 |
| 版面仍重叠 | 节点过多/标签过长 | 加大间距或缩小节点（不删元素），仍不行 `partial` 说明 |
| 图稿无法定位 | PNG 无结构、节点/连线难以识别 | 视觉/OCR 定位，标 `confidence=medium/low`；仍失败 `unable` |
| 目标版面未说明 | 未指定横/竖版 | 默认 LR 并 `limits` 说明，或询问 |

任何失败写清**原因 + 可人工接管位置**；宁可 `partial` 不硬凑 `success`。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/spec.json`（4 节点 A/B/C/D，3 条边：A→B 激活、B→C 磷酸化、C→D 抑制，direction=LR），`task.md` 要求横版、箭头正确、去重叠。

**调用方式**：Agent 执行 `python relayout.py /input/spec.json /app/output` → 产出 `diagram.svg` + `layout.json` + `checks.json` → 写 `result.json`。

**示意输出片段**（节选，仅演示结构，**非正式案例答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "diagram": "diagram.svg",
    "checks": {"n_nodes": 4, "n_edges": 3, "dangling_edges": [], "cycle_warning": false},
    "edges": [
      {"from": "A", "to": "B", "type": "arrow", "label": "激活", "status": "corrected"},
      {"from": "C", "to": "D", "type": "bar", "label": "抑制", "status": "corrected"}
    ]
  },
  "evidence": [
    {"claim": "C→D 为抑制关系，用平头", "location": "spec.json edges[2]", "quote": "{\"from\":\"C\",\"to\":\"D\",\"type\":\"bar\"}", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [],
  "limits": ""
}
```

> 以上均为**示意**，运行时一律以 `/input` 实际关系清单为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部合法，`description` 含触发词；正文含全部 8 章节。
2. ☐ 正确关系以输入清单为准；未臆造、未删除节点/关系。
3. ☐ 每条边 from→to 方向正确，箭头头指向 to、尾在 from。
4. ☐ 抑制/激活等箭头含义映射正确（bar/arrow）。
5. ☐ 悬空边、重复节点、环已校验并记录。
6. ☐ 版面清楚：无重叠、对齐、留白，节点/标签/连线可读。
7. ☐ 图与清单不一致处已在 `changes` 记录修正。
8. ☐ `diagram.svg`/`layout.json`/`checks.json` 与 `result.json` 一致。
9. ☐ `evidence`/`uncertainty`/`changes`/`limits` 齐全。
10. ☐ 脚本本地实测通过（箭头方向、抑制平头、横版布局、无裁剪）。
11. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。
