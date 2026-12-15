---
name: figure-text-bilingual
description: "当用户需要修正科研图稿中的文字标签并做中英双语排版时触发：核对并修正错别字/术语/科学符号/单位写法、按中文/英文/双语版本要求重排标签、处理长标签换行与字号、避免文字重叠遮挡图形，只改文字不改图形与关系。触发词：图内文字修正、标签核对、错别字、术语符号、单位规范、中英双语排版、双语标签、长标签换行、文字拥挤、图注修正、figure text、bilingual label、label correction、文字重排。"
---

# figure-text-bilingual — 图内文字修正与中英双语排版

把科研图稿里的文字标签修成**准确、完整、易读**，并按要求输出中文/英文/双语版本，同时**只动文字、不动图形与逻辑关系**。核心标准八个字：**字准号全、版本照办、排得开、别乱动**。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面规则执行。

---

## 1. 用途与边界

**解决什么**
- 核对并修正标签中的**错别字、术语、科学符号、数字与单位**（如 `mmoL`→`mmol`、`Mito chondria`→`Mitochondria`、`μ`/`°`/`±`/上标缺失）。
- 按案例要求输出**中文 / 英文 / 中英双语**版本（双语通常中文在上、英文在下，或按案例指定顺序）。
- 处理**长标签换行、字号、间距与位置**，避免文字重叠、拥挤或遮挡关键图形。
- 只改目标文字标签，**非目标图形、颜色、连接关系、背景保持不变**。

**不解决什么**
- 不自行决定科学术语翻译：正确文字/中英对照表由输入给出，本 Skill 只按表执行（表缺失则标 `unable`）。
- 不为了缩短文字而删除科学限定语；不因提示词是中文就擅自把要求保持英文的图改成中文。
- 不负责发现新的科学结论、不改数据结构、不重画图形。

**适用 / 不适用**
- 适用：SVG/可编辑矢量图或可精确定位的图稿 + 明确正确文字或中英对照表 + 目标语言版本要求。
- 不适用（标 `unable`/`partial`）：对照表缺失、图稿无文字层且 OCR 无法可靠定位、目标语言版本未指定。

---

## 2. 触发条件

满足任一即调用：
1. 用户提供图稿并要求「改错字 / 修标签 / 换术语 / 规范单位 / 做中文/英文/双语版 / 文字重排」。
2. `case.json` + `task.md` 指向图稿材料，任务类型为文字修正与中英双语排版。
3. 出现触发词：图内文字、标签核对、错别字、术语符号、单位规范、中英双语、长标签换行、文字拥挤、label correction、bilingual。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：`case_id`、材料清单、任务约束、`output_contract`。
- `/input/task.md`：本题任务说明（目标语言版本、需修正的标签、保留范围）。
- 材料：原图（SVG 优先；PNG 需先定位文字）、**正确的替换文字或中英对照表**、字体要求。**必须读实际文件与对照表，不得凭标签臆造正确写法。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `figure_fixed.svg`（或要求的图片格式）：更新文字后的图稿，语言版本符合要求。
- `labels_report.json`：逐标签核对结果（原文字 → 新文字、语言版本、匹配方式、换行/字号）。
- `figure.png`（可选预览，非必要输出）。

**脚本（确定性 SVG 文字修正）**
```
python fix_text.py <input.svg> <corrections.json> <输出目录>
```

---

## 4. 工作流程

> 详细规则见 `references/text-rules.md`；可复跑参考实现见 `references/fix_text.py`。

### 第 1 步 — 读取输入，锁定语言版本与对照表

1. 读 `/input/case.json`、`/input/task.md`，记下 `case_id`、目标语言版本（中文/英文/双语）、需修正标签清单、保留范围。
2. 读中英对照表/正确文字，**逐标签建立「旧文字 → 新文字」映射**；表里没有的标签不改。
3. 确认图稿文字可定位：SVG 用 `id` 或文本内容定位；PNG 先 OCR/视觉定位文字框，定位不清的标 `uncertainty`。

### 第 2 步 — 核对文字、符号与单位（字准号全）

1. 每个标签核对四类：**拼写**（错别字/拼写错误）、**术语**（按对照表）、**符号**（μ/°C/±/上标下标/希腊字母/箭头）、**单位**（mmol/L、mg/mL、mAh/g、% 写法规范）。
2. 数字与单位**逐字符保留正确内容**：不得把 `mmol/L` 写成 `mmol`、不得丢 `±`、不得把 `°C` 写成 `C`。
3. 对照表给定的写法是唯一正确来源；拿不准的**不猜**，写进 `uncertainty`。

### 第 3 步 — 按语言版本排版（排得开）

1. **语言版本**：`zh` 只出中文、`en` 只出英文、`bilingual` 双语（默认中文在上英文在下，案例指定顺序优先）。
2. **换行**：标签估算宽度超过给定 `wrap_width`（或标签框宽）时换行；中文按字、英文按词断，不截断术语。
3. **字号**：换行后仍拥挤或标签过长时，按案例字体要求适度缩小字号；缩字号前先尝试换行/移位置。
4. **位置与间距**：双语两行用行距（约 1.2em）；标签不遮挡关键图形（箭头、节点、数据点），必要时沿空闲方向偏移。
5. **不得删除科学限定语**：`活性氧（ROS）` 不能因过长缩成 `ROS`；缩写首次出现保留全称。

### 第 4 步 — 只改文字，保护其余内容

1. 除目标标签外，**图形结构、颜色、连线、背景、未列出的文字一律不动**。
2. 修改后逐项核对：非目标元素与修改前字节一致（SVG 可比对未被选中的元素子树）。
3. 记录每处改动 `from→to→reason` 到 `changes`。

### 第 5 步 — 输出与证据回填

1. 写 `labels_report.json`：每个标签 `{matched_by, old, new, language, font_size}` + 未匹配项。
2. 写 `/app/output/result.json`；`evidence` 逐标签给「旧→新 + 位置（元素 id/坐标）+ 对照表来源」；`uncertainty` 列未定位/未匹配项；`changes` 记录所有文字改动。
3. 未匹配到任何定位的标签 → `status=partial`，不臆造、不静默。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "figure": "figure_fixed.svg 路径",
    "language": "bilingual",
    "labels": [
      {"id": "label1", "old": "Mito chondria", "new": ["线粒体", "Mitochondria"], "status": "fixed"}
    ],
    "unmatched": []
  },
  "evidence": [
    {"claim": "label1 拼写 Mito chondria 修正为 Mitochondria", "location": "figure.svg 元素 id=label1", "quote": "Mitochondria", "confidence": "high"}
  ],
  "uncertainty": ["labelX 无法定位 / 对照表未覆盖 / OCR 存疑"],
  "changes": [
    {"from": "Mito chondria", "to": "Mitochondria", "reason": "对照表拼写修正"}
  ],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放真正产出（图路径、语言版本、逐标签修正结果、未匹配项）；`evidence` 是「结论→定位」映射；`uncertainty` 明确未定位/未覆盖项；`changes` 记录 `from→to→reason`；`limits` 说明限制。**另须镜像 `output_contract` 全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 对照表缺失 | 无正确文字/无中英对照表 | `status=unable`，写明缺什么，不自行翻译 |
| 目标语言版本未指定 | task.md 未说明 zh/en/bilingual | 询问/写 `uncertainty`，不擅自决定 |
| 标签无法定位 | id 不存在、文本匹配无果、OCR 存疑 | 记入 `unmatched`，`status=partial`，不猜 |
| 长标签无法排开 | 换行+缩字号后仍溢出标签框 | 写 `limits`，标 `partial`，说明拥挤点与建议 |
| 非 SVG 图稿无文字层 | PNG 无 OCR 或定位不清 | OCR/视觉定位，标 `confidence=medium/low`；仍失败 `unable` |
| 要求保持英文却提供中文提示 | 任务语言与目标版本冲突 | 以目标语言版本为准，不改英文为中文 |
| 单位/符号无法确认 | 对照表未给出且上下文存疑 | 保留原样 + `uncertainty`，不脑补 |

任何失败写清**原因 + 可人工接管位置**；宁可 `partial` 不硬凑 `success`。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/figure.svg`（含标签 `Mito chondria`、`Nucleus`、`mmol/L`）+ 中英对照表（`Mito chondria→Mitochondria/线粒体`、`Nucleus→Nucleus/细胞核`），`task.md` 要求双语版。

**调用方式**：Agent 执行 `python fix_text.py /input/figure.svg /input/corrections.json /app/output` → 产出 `figure_fixed.svg` + `labels_report.json` → 写 `result.json`。

**示意输出片段**（节选，仅演示结构，**非正式案例答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "figure": "figure_fixed.svg",
    "language": "bilingual",
    "labels": [
      {"id": "label1", "old": "Mito chondria", "new": ["线粒体", "Mitochondria"], "status": "fixed"},
      {"id": "label2", "old": "Nucleus", "new": ["细胞核", "Nucleus"], "status": "fixed"}
    ],
    "unmatched": []
  },
  "evidence": [
    {"claim": "label1 修正为 Mitochondria（双语）", "location": "figure.svg id=label1", "quote": "Mitochondria", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [
    {"from": "Mito chondria", "to": "Mitochondria", "reason": "拼写修正"}
  ],
  "limits": ""
}
```

> 以上均为**示意**，运行时一律以 `/input` 实际材料与对照表为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部合法，`description` 含触发词；正文含全部 8 章节。
2. ☐ 正确文字/中英对照表是唯一来源；未自行翻译、未猜术语。
3. ☐ 文字、数字、符号、单位逐字符准确（μ/°C/±/上下标未丢）。
4. ☐ 语言版本严格符合案例要求（zh/en/bilingual），未擅自改变语言。
5. ☐ 换行/字号/间距合理，无重叠、拥挤、遮挡关键图形。
6. ☐ 未删除科学限定语（缩写保留全称、不截术语）。
7. ☐ 除目标标签外，图形/颜色/连线/背景/未列文字保持不变。
8. ☐ `labels_report.json` 与 `result.json` 一致；`unmatched` 已记录。
9. ☐ `evidence`/`uncertainty`/`changes`/`limits` 齐全。
10. ☐ 脚本本地实测通过（双语、单位保留、长标签换行、非文本元素不变）。
11. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。
