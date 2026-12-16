---
name: ppt-generation-editing
description: "当用户需要生成或编辑学术 PPT（演示稿）时触发：从论文/结果段落/提纲生成整稿骨架或单页，按指令压缩/扩写/换受众/换语言地改写页面并保持术语符号与论文一致，插入并核对图表/公式/引用，多轮修改保持版本可比对可回退，交付可编辑文件与可检查的页面预览。触发词：学术 PPT 生成、PPT 编辑、演示稿生成、幻灯片编辑、改一页、压缩页面、扩写页面、换受众、页序规划、图表插入、版本迭代、回退、页级主张、逐页 diff、生成 pptx、编辑 pptx。"
---

# ppt-generation-editing — 学术 PPT 生成与编辑

把科研材料做成**可讲、可核、可编辑、可回退**的学术演示稿：每页一个主张，图表/公式/引用可核对，编辑改动有记录、可回退。核心标准六个字：**一页一主张、改留有痕、可核可退**。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面的规则执行。

---

## 1. 用途与边界

**解决什么**
- **学术页面生成**：从论文正文、结果段落或提纲出发，完成内容取舍与页序规划，生成单页或整稿骨架，明确每页叙事角色。
- **内容编辑**：按指令压缩、扩写、换受众（导师/评审/同行）、换语言地改写页面内容，并保持术语、符号与论文一致。
- **图表插入**：从论文图表或数据表还原图表，处理图注、编号、单位与引用，明确哪些图可重绘、哪些只能引用原图。
- **演示稿迭代**：多轮修改保持版本可比对，记录每轮改了什么、为什么改、改坏后如何回退。
- **交付核验**：可编辑 pptx + 可检查的页面预览（PDF/PNG），图表/公式/引用可回溯论文。

**不解决什么**
- 不做论文精读与文献综述、科研绘图的数据可视化算法本身、学术写作润色、PPT 软件本身的开发。
- 不编造缺失的数据/图表/数值；缺了只标 `uncertainty`。

**适用 / 不适用**
- 适用：组会、开题/中期、答辩、评审等场景的演示稿生成与多轮编辑；已有起始稿需改内容/换受众/迭代；需图表插入与核对。
- 不适用（须标 `unable`/`partial`）：材料缺失、论文为位图且无法取数、模板槽位不足且无替代、渲染工具不可用。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户要求「生成/编辑学术 PPT、演示稿、幻灯片」，或给出「改一页/压缩/扩写/换受众/插入图表/回退」等编辑指令。
2. `case.json` + `task.md` 指向科研材料且任务为「学术 PPT 生成与编辑 / 演示稿迭代」。
3. 出现触发词：PPT 生成、PPT 编辑、演示稿生成、幻灯片编辑、页序规划、图表插入、版本迭代、逐页 diff、回退、页级主张、生成 pptx、编辑 pptx。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：`case_id`、材料清单、任务约束（页数、受众、语言、编辑指令）、`output_contract`（必须逐字段镜像）。
- `/input/task.md`：任务说明与验收点。
- 材料文件：论文/数据表/图表图片、可能的起始演示稿 `.pptx`、可选模板。**从 `case.json` 解析真实路径**（常见字段：`materials`/`files`/`paper`/`pdf`/`data`/`figures`/`deck`/`template`/`path`）。**必须读实际文件，不得凭文件名或标签臆造内容。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `slides.pptx`：当前版本可编辑演示文件（运行时二进制产物）。
- `deck.json` / `deck.vNNN.json`：当前与历史版本大纲（text）。
- `change_log.json`：逐条编辑记录（from→to→reason）。
- `speaker_notes.md` + `evidence_map.json`：讲稿与证据映射（text）。
- `slides.pdf` + `page_NN.png`：真实渲染预览（运行时二进制产物）。
- `validate_report.json` + `render_manifest.json`：校验与渲染清单（text）。

---

## 4. 工作流程

> 详细规则见 `references/workflow.md`；可复跑参考实现见 `references/build_deck.py`（生成 + 编辑 + 一页一主张校验 + 版本化）。这里给出主干与硬性规则。

### 第 1 步 — 读取输入，识别任务与边界

1. 读 `/input/case.json` 与 `/input/task.md`，记下 `case_id`、材料路径、页数/受众/语言约束、`output_contract` 字段清单。
2. 判定任务类型：整稿生成（从论文/提纲建骨架）、单页生成、内容编辑（压缩/扩写/换受众/换语言）、图表插入、多轮迭代。**只做被要求的部分，但不遗漏验收点。**
3. 记录输入版本（文件路径/哈希/页数）；若有起始稿，先通读起始稿现状。

### 第 2 步 — 学术页面生成（一页一主张）

1. **先提主线（四要素）**：锁定 问题/方法/结果/限制 形成叙事骨架；结果挂图/表+数字+页码，限制缺失写 `uncertainty` 不编造（规则见 `references/workflow.md` G）。
2. **页序规划**：默认叙事弧 `标题 → 问题 → 方法 → 结果(每个主结论一页) → 限制 → 结论`；每页标注叙事角色（`role`）。
3. **一页一主张（硬性）**：内容页每页只一句 `claim`；要点只支撑该主张；标题 ≤60 字、单页 ≤6 要点、要点 ≤96 字。
4. **内容取舍**：主结论单独占页，支撑细节要点化或进备份页。
5. **按听众/时长/固定页数选页**：听众画像决定单页要点上限与术语粒度；case.json 给**精确页数**时按「必选页→合并/移 backup→保留优先级」处理，丢主线即失败（规则见 `references/workflow.md` H）。
6. **讲解备注（四要素，逐页落地）**：每页备注写过渡/强调点/条件限制/被问时定位，不重复页面 bullets；支持结构化 `{"transition","emphasis","conditions","followup"}`，脚本逐字段校验缺一即失败（规则见 `references/workflow.md` I）。
7. 图表/公式/引用只上「论文里真实存在」的，编号与正文引用一致；除 title/hook/backup 外每个内容页**三字段齐备** `source_ref`（页码/图表/章节）+ `source_quote`（原文 quote）+ `source_confidence`（high|medium|low），缺一脚本判失败，缺来源页标「[无来源]」不臆造。

### 第 3 步 — 内容编辑（保持术语符号一致 + 记录改动）

1. **压缩**：删从句/修饰，保留数字/单位/方法名/结论表述逐字照抄；长句改短语；**只改表达不改事实**，每处表达改写记 `changes`（from→to→reason）。
2. **扩写**：只补「论文里有的」细节，不引入新事实；补的来源写进 `evidence`。
3. **换受众**：按听众画像改术语粒度与信息量（导师突出方法与边界、同行多细节、普通听众少术语），结论不变；数字/单位/方法名不动。
4. **换语言**：术语与符号跟论文原文对齐（缩写首次给全称）；数值/单位不随翻译改变。
5. **每次编辑写 `change_log`**：`{op, slide, field, from, to, reason}`；不直接改 pptx 母版，改动只落当前页/当前字段，防「改一页改坏所有页」。凡涉及数字/单位/方法名的改动必须回论文原文复核并记录，无法确认的标 `uncertainty` 不改。

### 第 4 步 — 图表插入与核对

1. 可重绘：有数据表/可复现数据 → 重绘并记录数据来源；仅位图/示意图/照片 → 只标「原图引用」不重绘。
2. 图注 `caption` + `source_ref`（图/表编号 + 页码）；数值/单位照抄原文。
3. 核对：页面引用的图表编号在论文里真实存在，图注与正文引用一致，防张冠李戴。

### 第 5 步 — 版本迭代与回退

1. 每次编辑生成新版本 `deck.vNNN.json`，保留历史版本；`change_log.json` 记录 from→to→reason，形成逐页 diff。
2. **回退**：从历史版本重放（revert 到某版本），或按 change_log 逆向撤销；回退后重新生成 pptx 并重渲染。
3. 交付版明确标注（`deck.json` 指向当前版），历史版本不删。

### 第 6 步 — 校验、渲染、写 result.json

1. `build_deck.py validate` 校验：页数、备注四要素、要点超限、页级 source_ref/quote/confidence 缺失、溢出估算、**一页一主张**（内容页无 claim 即失败）、**主线四要素覆盖**、**听众/时长/固定页数预算**；`build`/`result` 子命令**产出并校验 `result.json`**（七字段 + `output_contract` 镜像）。
2. **模板约束**：有模板优先写母版/版式/占位符、继承主题字体/主题色；字号层级 标题 28/主张 20/正文 18/图注 12/页脚 9；长标题/多图/大表按规则适配（见 `references/workflow.md` J）。
3. **渲染核对**：产出真实 PDF/PNG 预览并逐页核对（溢出/裁切/图表变形/字体/项目符号/页序）；渲染失败 → `partial` + `limits`；无 soffice 时 `render` 子命令降级 render_report `status=degraded`（exit 0）并提示 office_render，不误报失败。
4. 写 result.json，`changes` 汇总所有编辑痕迹，`uncertainty` 记录无法判断项。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "deck_file": "slides.pptx",
    "deck_version": "v3",
    "render": {"pdf": "slides.pdf", "png": ["page_01.png", "page_02.png"]},
    "outline": [
      {"index": 1, "role": "result", "claim": "一句话主张", "figures": ["Fig 3"], "source_ref": "论文图 3 · 第 5 页"}
    ],
    "edits": [
      {"op": "replace_text", "slide": 2, "from": "2.1", "to": "2.10", "reason": "补全有效位与原文一致"}
    ],
    "change_log": "change_log.json",
    "evidence_map": "evidence_map.json",
    "render_check": "validate_report.json 与渲染核对结果"
  },
  "evidence": [
    {"claim": "关键结论", "location": "页码/图表/公式编号", "quote": "原文片段(简短)", "confidence": "high|medium|low"}
  ],
  "uncertainty": ["未报告项 / 无法判断项 / 材料冲突项"],
  "changes": [
    {"from": "原文/旧值", "to": "改后值", "reason": "修改理由"}
  ],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放真正的产出（演示文件、版本号、渲染件、页级大纲、编辑记录、证据映射、渲染检查）；`evidence` 是「结论→定位」映射；`changes` 记录逐条编辑痕迹；`uncertainty`/`limits` 诚实齐全。**另必须镜像 `case.json` 中 `output_contract` 的全部字段。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 材料缺失/无法打开 | case.json 无材料或文件损坏 | `status=unable`，`limits` 写缺什么，不臆造。 |
| 论文为位图无法取数 | 图表无数据、仅图片 | 只标「原图引用」，不重绘、不凭空生成曲线。 |
| 编辑指令歧义/越界 | 指令不明确或超出材料 | 澄清或按最保守解释，`changes` 记录；无法判断则标 `uncertainty`。 |
| 一页一主张被破坏 | 内容页无 claim 或多主张 | 脚本校验失败 → 拆页或补 claim，不交付「无主张页」。 |
| 引用错位 | 页面引用编号论文里不存在 | 回论文核对，修正或标 `uncertainty`，绝不保留错位。 |
| 改动影响母版/全册 | 编辑后其他页变样 | 只改当前页/字段，重新打开校验全册未变；变样则回退。 |
| 文本溢出 | 渲染后出界/被裁 | 拆分页面或改短语，重渲染，不缩字号硬塞。 |
| 回退失败 | 历史版本缺失/损坏 | 保留 change_log 逐条逆向撤销；仍失败 `partial` + `limits`。 |
| 渲染工具不可用 | office_render/soffice 均失败 | 保留 pptx 与脚本校验，`partial` + `limits`「视觉检查未完成」。 |
| 内容页缺 source_ref/quote/confidence | 脚本报 missing source_ref/source_quote/invalid confidence | 回论文定位补三字段；仍无来源该页标「[无来源]」并 `status=partial`，不臆造。 |
| 讲稿缺四要素 | 脚本报 speaker_note missing element | 按过渡/强调/条件限制/被问时补齐；无信息写「无」并记 `uncertainty`。 |
| 数值/单位/方法名不一致 | 页面数字与原文逐字比对不符 | 以原文为准改正 + `changes` 记 from→to→reason；无法确认写 `uncertainty` 不改。 |
| 渲染降级（无 soffice） | render 子命令 status=degraded | 走 office_render/office_convert；仍无预览 `partial` + `limits`。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`，历史版本保留可回退。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/case.json` 指向 `/input/paper.pdf`（含 Table 1）与 `/input/deck_v1.pptx`，`task.md` 要求「改第 2 页数值有效位、为第 3 页补一页一主张、输出可编辑 pptx + 渲染预览」。

**调用方式**：Agent 触发 `ppt-generation-editing` → 按第 4 节流程执行 → 产出 `/app/output/result.json` + `slides.pptx` + `slides.pdf` + `page_*.png` + `change_log.json`。

**示意输出片段**（节选，仅演示结构，**不是任何正式案例的答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "deck_file": "slides.pptx",
    "deck_version": "v2",
    "render": {"pdf": "slides.pdf", "png": ["page_01.png"]},
    "outline": [{"index": 3, "role": "method", "claim": "提出方法 A", "figures": [], "source_ref": "论文 §2"}],
    "edits": [
      {"op": "replace_text", "slide": 2, "from": "2.1", "to": "2.10", "reason": "补全有效位与原文一致"},
      {"op": "set", "slide": 3, "field": "claim", "from": "", "to": "提出方法 A", "reason": "补一页一主张"}
    ],
    "change_log": "change_log.json",
    "evidence_map": "evidence_map.json",
    "render_check": "validate_report.json：passed=true"
  },
  "evidence": [
    {"claim": "方法 A 误差 2.10", "location": "第 5 页 · 表 1", "quote": "2.10", "confidence": "high"}
  ],
  "uncertainty": ["第 4 页图为位图，仅原图引用"],
  "changes": [
    {"from": "2.1", "to": "2.10", "reason": "补全有效位与原文一致"}
  ],
  "limits": ""
}
```

> 以上 `case_id`、数值、标题均为**示意**，运行时一律以 `/input` 实际材料为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 已读材料与起始稿，未凭文件名臆造内容。
4. ☐ 一页一主张：内容页每页一句 claim，脚本校验通过。
5. ☐ 图表/公式/引用可核对：编号在论文里真实存在，图注与正文引用一致。
6. ☐ 编辑改动有 `change_log`（from→to→reason），历史版本保留可回退。
7. ☐ 术语/符号/数值/单位与论文一致，换受众/换语言未改结论。
8. ☐ 可编辑 pptx 已生成；**已产出真实渲染 PDF/PNG 预览**并逐页核对。
9. ☐ `uncertainty`/`changes`/`limits` 诚实齐全，失败写清原因与人工接管位置。
10. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。

---

## 附：脚本接口

`references/build_deck.py` 为确定性参考实现，支持生成、编辑、校验（一页一主张）、版本化：

```bash
python build_deck.py build    --deck deck.json --pptx out.pptx [--outdir dir]     # 生成+校验+渲染清单+result.json
python build_deck.py edit     --deck deck.json --edit edits.json --out deck.v2.json [--outdir dir]  # 应用编辑+change_log
python build_deck.py validate --deck deck.json --pptx out.pptx [--outdir dir]     # 校验（一页一主张+source_ref+备注四要素）
python build_deck.py render   --pptx out.pptx [--outdir dir]                      # soffice 出 PDF；无 soffice 降级 render_report=degraded（exit 0）
python build_deck.py result   --deck deck.json --pptx out.pptx --result result.json [--render render_report.json] [--meta meta.json]  # 组装并校验 result.json
```

`edits.json` 编辑操作与 `deck.json` 结构见 `references/workflow.md` 附录 E；每页新增硬字段 `source_ref`/`source_quote`/`source_confidence`，备注可用四要素对象；`meta` 可带 `audience`/`time_minutes`/`page_count`（固定页数）与 `uncertainty`/`changes`/`limits`。`build`/`result` 产出 `result.json` 并经 `check_result` 校验；`edit` 输出新版本后需重跑 `build`/`result` 再生成 pptx + result.json。
