---
name: paper-to-presentation
description: "当用户需要把一篇科研论文转成可讲解的学术 PPT 时触发：重组叙事而非逐节压缩，按听众与时长选择上页信息，把每页证据回链到论文图表与原句，并让讲解备注解释条件与限制。触发词：论文转 PPT、论文转汇报、paper to presentation、把这篇论文做成 PPT、论文演示稿、论文组会汇报、重组叙事、按听众选页、页级证据、讲解备注、演讲备注、presentation from paper。"
---

# paper-to-presentation — 论文转学术 PPT

把一篇论文转成**主线成立、页序可讲、证据可回到论文图表与原句**的学术演示稿。核心标准六个字：**重组、选页、回链、讲清**。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面的规则执行。

---

## 1. 用途与边界

**解决什么**
- 把连续叙述的论文**重组成离散的页级表达**（一次结构重写），而不是把摘要/段落按顺序贴进页面。
- **按听众与时长选择上页信息**：导师/评审/同行不同取舍，10 分钟与 20 分钟不同页数预算。
- **页级证据回链**：每页内容回到论文的图、表、公式或原句，保留编号、单位、图注与必要条件。
- **讲解备注解释条件/限制**：备注说明过渡、强调点与被问到的补充证据，不重复页面文字。

**不解决什么**
- 不做论文精读结论的生成（结论以论文原文为准）、科研绘图本身的图形设计美化、学术写作润色。
- 不编造论文没有的图表/数据/数值：缺了就标 `uncertainty`，不脑补。

**适用 / 不适用**
- 适用：有文字层的论文（PDF/文本）、有明确听众/时长/页数约束的转 PPT 任务、需要可编辑 pptx + 渲染预览。
- 不适用（须标 `unable`/`partial`）：论文加密/扫描件无文字层且 OCR 不可用、材料缺失、无任何听众/时长/页数约束且无法推定、渲染工具不可用。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供论文并要求「转 PPT / 做演示稿 / 组会汇报 / paper to presentation」。
2. `case.json` + `task.md` 指向论文材料，任务类型为「论文转学术 PPT / 演示稿制作」。
3. 出现触发词：论文转 PPT、论文演示稿、重组叙事、按听众选页、页级证据、讲解备注、presentation from paper。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：`case_id`、材料清单、听众/时长/页数约束、`output_contract`（必须逐字段镜像）。
- `/input/task.md`：任务说明与验收点。
- 材料文件：论文 PDF（或已解析文本/JSON）、图表图片、可选目标模板。**从 `case.json` 解析真实路径**（常见字段：`materials`/`files`/`paper`/`pdf`/`document`/`figures`/`template`/`path`）。**必须读实际文件，不得凭文件名或标签臆造内容。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `slides.pptx`：可编辑演示文件（运行时二进制产物）。
- `deck.json`：页级大纲/主张/证据（text）。
- `speaker_notes.md`：逐页讲稿备注（text）。
- `evidence_map.json`：页级证据映射（text）。
- `slides.pdf` + `page_NN.png`：真实渲染预览（运行时二进制产物）。
- `validate_report.json` + `render_manifest.json`：校验与渲染清单（text）。

---

## 4. 工作流程

> 详细规则见 `references/workflow.md`；可复跑参考实现见 `references/build_deck.py`（含叙事弧校验 + 听众/时长预算校验）。这里给出主干与硬性规则。

### 第 1 步 — 读取输入，识别论文与边界

1. 读 `/input/case.json` 与 `/input/task.md`，记下 `case_id`、材料路径、听众（导师/评审/同行）、时长、页数上限、`output_contract` 字段清单。
2. 通读论文，提取**论文自身的贡献**：问题、核心做法、关键证据、结论、限制。
3. 记录输入版本（文件路径/页数/可提取性）；扫描件/加密走异常处理。

### 第 2 步 — 重组叙事（不是逐节压缩）

1. **默认叙事弧**：`hook(标题) → 问题 → 方法 → 结果(每个关键结果一页) → 限制 → 结论`。**禁止**按「摘要→引言→方法→结果→讨论」逐节压缩。
2. **区分主结论与支撑细节**：主结论（论文反复宣称的贡献）单独占页；支撑细节（对照/消融/中间步骤）压成要点或进备注/备份页。
3. **结果页的取舍**：只上「支撑主线」的结果；判断标准是「删掉这页主线还讲得通吗」。
4. 每页内容页**一句主张**（claim），要点只支撑该主张。

### 第 3 步 — 按听众与时长选择上页信息

1. 听众画像决定信息量与术语粒度：
   - **导师/评审**：突出方法正确性与结果边界，多放限制与可核验性；
   - **同行专家**：可多放技术细节与对照；
   - **普通听众**：少术语、多直观结论、少页。
2. 时长预算（默认，可被 case.json 覆盖）：约 10 分钟 ~6-8 页、15 分钟 ~10-12 页、20 分钟 ~14-16 页；普通听众单页 ≤4 要点、同行 ≤6 要点。
3. **固定页数（case.json 给「精确页数」时）**：按「必选页 → 合并同 role/移 backup → 保留优先级」处理，丢主线即失败；固定页数下溢出靠删要点/改短语/移备注，**不靠拆页**（规则见 `references/workflow.md` B.3）。
4. 超预算：删次要页、合并支撑细节，`changes` 记录取舍理由。

### 第 4 步 — 页级证据回链 + 讲解备注

1. **证据回链（硬性）**：每页每条结论回链论文的图/表/公式编号或原句，`quote` 用论文**原句**（不是改写句）。防「讲到第三页引用不存在的图」：页面引用的图/表编号必须能在论文里找到，且图注与正文引用一致。
2. **页级 source_ref（硬性三字段）**：除 title/hook/backup 外每个内容页必须同时有 `source_ref`（论文图/表/章节/页码）、`source_quote`（论文**原句**简短 quote）、`source_confidence`（high|medium|low）三字段；脚本校验缺一即失败。缺来源页标「[无来源]」，不臆造页码。
3. **数值/单位/方法名逐字照抄（硬性）**：不取整、不换单位、不改写（improved 不写「大幅提升」）；**改写只改表达不改事实**，每处表达改写记 `changes`（from→to→reason）；示意图不当实验数据。
4. **页级不确定**：读不出的图表/未报告的限制/材料冲突按「页号 + 事项」写进 `uncertainty`；low/medium 结论页面显式标「[未验证]/[OCR 不确定]」。
5. **讲解备注（四要素，逐页落地）**：解释条件与限制——这个结论在什么条件下成立、数据范围是什么、有什么 caveat；逐页含①过渡②强调点③条件/限制④被问时（看论文哪页/哪图）。**不重复页面文字**；脚本支持结构化 `{"transition","emphasis","conditions","followup"}` 逐字段校验。

### 第 5 步 — 生成可编辑 pptx 与渲染核对

1. 用 `references/build_deck.py`（或 python-pptx）按模板/默认版式生成 pptx，写 deck.json、speaker_notes.md、evidence_map.json。有模板时优先写模板母版/版式/占位符、继承主题字体/主题色；无模板用默认 16:9 固定字号阶梯（规则见 `references/workflow.md` G）。
2. `build_deck.py validate` 校验：页数、备注四要素、要点超限、页级 source_ref/quote/confidence 缺失、溢出估算、**叙事弧角色覆盖**、**听众/时长/固定页数预算**；`build`/`result` 子命令**产出并校验 `result.json`**（七字段 + `output_contract` 镜像）。
3. **渲染核对**：产出真实 PDF/PNG 预览（`office_render`/`office_convert` 或 soffice），逐页核对溢出/裁切/字体/图表变形/项目符号/页序一致。渲染失败 → `partial` + `limits`「视觉检查未完成」；无 soffice 时 `render` 子命令降级为 render_report `status=degraded`（exit 0）并提示 office_render，不误报失败。

### 第 6 步 — 写 result.json 与产物

按第 5 节模板写 result.json；`changes` 记录「原文段落→页面短语」的改写与取舍；`uncertainty` 记录论文未报告的限制、读不出的图表、无法判断项。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "deck_file": "slides.pptx",
    "render": {"pdf": "slides.pdf", "png": ["page_01.png", "page_02.png"]},
    "audience": "expert | general | defense",
    "time_minutes": 12,
    "narrative_arc": ["title", "problem", "method", "result", "limitation", "conclusion"],
    "outline": [
      {"index": 1, "role": "result", "claim": "一句话主张", "figures": ["Fig 3"], "source_ref": "论文图 3 · 第 5 页"}
    ],
    "speaker_notes": "speaker_notes.md",
    "evidence_map": "evidence_map.json",
    "render_check": "validate_report.json 与渲染核对结果"
  },
  "evidence": [
    {"claim": "关键结论", "location": "第 X 页 · 图/表/公式编号", "quote": "论文原句(简短)", "confidence": "high|medium|low"}
  ],
  "uncertainty": ["论文未报告项 / 无法判断项 / 读不出的图表"],
  "changes": [
    {"from": "论文摘要整段", "to": "一页一句主张", "reason": "重组叙事，信息分层"}
  ],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放真正的产出（演示文件、渲染件、听众/时长、叙事弧、页级大纲、讲稿、证据映射、渲染检查）；`evidence` 是「结论→论文定位」映射且 `quote` 用原句；`uncertainty`/`changes`/`limits` 诚实齐全。**另必须镜像 `case.json` 中 `output_contract` 的全部字段。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 论文加密 | 打开报权限错 | `status=unable`，`limits` 写「加密，需人工提供密码」。 |
| 扫描件无文字层 | 抽页字符数 ≈ 0 | OCR/视觉分支，结论 `confidence≤medium`，读不出标 `[OCR 不确定]`。 |
| 图表缺失/位图 | 图文件缺失或仅位图 | 只引用原图不重绘；缺失标 `uncertainty`，不放占位图、不凭空生成。 |
| 引用错位（图号对不上） | 页面引用 Fig 3 但论文只有 Fig 2 | 回论文核对编号，修正页面引用或标 `uncertainty`，绝不保留错位。 |
| 数值/单位改写风险 | 页面数字与原文不一致 | 逐字照抄原句，渲染后逐页核对。 |
| 听众/时长超限 | 页数或要点超出预算 | 删次要页/合并支撑细节，`changes` 记录取舍。 |
| 文本溢出 | 渲染后文字出界 | 拆分页面或改短语，重渲染，不缩字号硬塞。 |
| 字体缺失回退 | 导出字体被替换 | 用模板字体，缺失则换可用字体并记 `limits`。 |
| 渲染工具不可用 | office_render/soffice 均失败 | 保留 pptx 与脚本校验，`partial` + `limits`「视觉检查未完成」。 |
| 内容页缺 source_ref/quote/confidence | 脚本报 missing source_ref/source_quote/invalid confidence | 回论文定位补三字段；仍无来源该页标「[无来源]」并 `status=partial`，不臆造。 |
| 讲稿缺四要素 | 脚本报 speaker_note missing element | 按过渡/强调/条件限制/被问时逐项补齐；确实无信息写「无」并记 `uncertainty`。 |
| 数值/单位/方法名不一致 | 页面数字与原句逐字比对不符 | 以论文原句为准改正并 `changes` 记 from→to→reason；无法确认写 `uncertainty` 不改。 |
| 渲染降级（无 soffice） | render 子命令 status=degraded | 走 office_render/office_convert 出预览；仍无预览 `partial` + `limits`。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`，不覆盖原文件。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/case.json` 指向 `/input/paper.pdf`（含 Fig 3、Table 1），`task.md` 要求「同行听众、15 分钟、≤12 页、可编辑 pptx + 渲染预览」。

**调用方式**：Agent 触发 `paper-to-presentation` → 按第 4 节流程执行 → 产出 `/app/output/result.json` + `slides.pptx` + `slides.pdf` + `page_*.png`。

**示意输出片段**（节选，仅演示结构，**不是任何正式案例的答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "deck_file": "slides.pptx",
    "render": {"pdf": "slides.pdf", "png": ["page_01.png"]},
    "audience": "expert",
    "time_minutes": 15,
    "narrative_arc": ["title", "problem", "method", "result", "limitation", "conclusion"],
    "outline": [
      {"index": 4, "role": "result", "claim": "方法 A 将误差从 4.2 降到 2.1", "figures": ["Table 1"], "source_ref": "论文表 1 · 第 5 页"}
    ],
    "speaker_notes": "speaker_notes.md",
    "evidence_map": "evidence_map.json",
    "render_check": "validate_report.json：passed=true"
  },
  "evidence": [
    {"claim": "方法 A 误差 2.1", "location": "第 5 页 · 表 1", "quote": "2.1", "confidence": "high"}
  ],
  "uncertainty": ["论文未报告跨数据集的泛化限制"],
  "changes": [{"from": "论文摘要整段", "to": "一页一句主张", "reason": "重组叙事，信息分层"}],
  "limits": ""
}
```

> 以上 `case_id`、数值、标题均为**示意**，运行时一律以 `/input` 实际材料为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 已读论文与全部材料，未凭文件名臆造内容。
4. ☐ 叙事弧成立（问题→方法→结果→限制→结论），**未按论文章节顺序逐节压缩**。
5. ☐ 已按听众/时长选页，页数/要点未超预算。
6. ☐ 一页一主张；每页证据回链论文图/表/公式编号或**原句**，无引用错位。
7. ☐ 数值/单位逐字照抄，未取整/换单位/改写；示意图未当实验数据。
8. ☐ 每页备注解释条件与限制，含过渡/强调点/被问时定位，不重复页面。
9. ☐ 可编辑 pptx 已生成；**已产出真实渲染 PDF/PNG 预览**并逐页核对。
10. ☐ `uncertainty`/`changes`/`limits` 诚实齐全，失败写清原因与人工接管位置。
11. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。

---

## 附：脚本接口

`references/build_deck.py` 为确定性参考实现，额外内置**叙事弧校验**与**听众/时长预算校验**：

```bash
python build_deck.py build    --deck deck.json --pptx out.pptx [--outdir dir]   # 生成+校验+渲染清单+result.json
python build_deck.py validate --deck deck.json --pptx out.pptx [--outdir dir]   # 校验（叙事弧+预算+source_ref+备注四要素）
python build_deck.py render   --pptx out.pptx [--outdir dir]                    # soffice 出 PDF；无 soffice 降级 render_report=degraded（exit 0）
python build_deck.py result   --deck deck.json --pptx out.pptx --result result.json [--render render_report.json] [--meta meta.json]  # 组装并校验 result.json
```

`deck.json` 支持 `meta.audience`、`meta.time_minutes` 与 `meta.page_count`（固定页数）；每页新增硬字段 `source_ref`/`source_quote`/`source_confidence`，备注可用四要素对象；结构见 `references/workflow.md` 附录 E。`build`/`result` 产出 `result.json` 并经 `check_result` 校验。
