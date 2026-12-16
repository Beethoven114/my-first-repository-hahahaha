---
name: presentation-outline
description: "当用户需要把论文或研究材料组织成结构清楚、证据可追溯、可编辑并符合模板要求的学术汇报内容时触发：提取研究问题/方法/结果/限制形成主线，按听众与时长设计页级主张、图表引用与讲解顺序（叙事弧而非按章节搬运），为每页回链论文定位并编写过渡/强调/条件/被问四要素讲稿备注，预判机制/数据/对照/局限四类追问并绑定来源与备用页，生成可编辑 pptx 并产出真实渲染的 PDF/PNG 预览。触发词：学术汇报内容组织、汇报大纲、内容组织、页级主张、讲解顺序、叙事主线、演讲备注、讲稿、问答准备、追问预判、组会/开题/中期/答辩汇报、论文转汇报、deck outline、presentation outline、slide outline、narrative。"
---

# presentation-outline — 学术汇报内容组织

把任意一份论文/研究材料组织成**主线成立、页级可讲、证据可回溯、问答有备**的学术汇报内容。核心标准十六个字：**提主线、定页级、挂证据、写备注、配听众、备问答**。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面规则执行。

---

## 1. 用途与边界

**解决什么**
- **主线提取**：从论文/材料提取「研究问题 → 方法 → 结果 → 限制」，形成可讲解的叙事主线（**不是按论文章节顺序搬运**）。
- **页级主张与讲解顺序**：一页一句主张，主张背后挂着图、表、公式或某段结论；结果页内先主结论后支撑细节。
- **图表引用与证据回链**：每张图/表有 caption + source_ref（图/表编号 + 页码）；每页内容回链来源定位，数值/单位逐字照抄原文。
- **讲稿备注**：每页备注含过渡/强调点/条件限制/被问时定位四要素，解释而非重复页面文字。
- **问答准备**：预判针对机制、数据、对照、局限的追问，每条绑定来源位置 + 备用页 + 口径一致的回答要点。
- **听众/时长/页数适配**：听众画像决定信息侧重与术语粒度，时长映射页数预算，固定页数按「必选页→合并/移备份→保留优先级」取舍。
- **可编辑演示与渲染预览**：生成可编辑 pptx + 讲稿备注，并产出真实渲染的 PDF/PNG 预览供检查。

**不解决什么**
- 不做论文精读结论的生成、科研绘图本身、学术写作成稿（分别由相邻课题承担）。
- 不编造缺失的数据/图表/数值：材料里没有的只标 `uncertainty`，不脑补。

**适用 / 不适用**
- 适用：有明确论文/材料的组会、开题/中期、答辩、评审、基金等汇报场景，需从已有内容材料组织成可讲页面。
- 不适用（须标 `unable`/`partial`）：材料缺失或无法打开、材料与任务领域严重不符、渲染工具不可用且无法给出任何预览。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供论文/材料并要求「组织汇报 / 汇报大纲 / 讲什么 / 页级安排 / 问答准备 / 组会/答辩讲稿」。
2. `case.json` + `task.md` 指向论文或研究材料，任务类型为「学术汇报内容组织 / 论文转汇报大纲」。
3. 出现触发词：汇报内容组织、汇报大纲、页级主张、讲解顺序、叙事主线、演讲备注、讲稿、问答准备、追问预判、组会/开题/中期/答辩汇报、deck outline、presentation outline、narrative。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：`case_id`、材料清单、任务约束（听众、时长、页数）、**输出契约字段**（`output_contract`，必须逐字段镜像到 result.json）。
- `/input/task.md`：本题任务说明与验收点。
- 材料文件：论文 PDF（或已解析文本/JSON）、图表图片、数据表、可能的起始演示稿/模板。**从 `case.json` 解析真实路径**（常见字段：`materials`/`files`/`paper`/`pdf`/`document`/`figures`/`path`，通常在 `/input/` 下）。**必须读实际文件，不得凭文件名或标签臆造内容。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `slides.pptx`：可编辑演示文件（运行时二进制产物）。
- `outline.json`：页级大纲/主张/证据的机器可读结构（text）。
- `speaker_notes.md`：逐页讲稿/备注（text）。
- `evidence_map.json`：页级证据映射（text）。
- `qa_prep.md`：问答准备清单（text）。
- `slides.pdf` + `page_NN.png`：真实渲染的预览（运行时二进制产物）。
- `validate_report.json`：脚本化校验结果（text）。

**脚本（确定性大纲构建 + 校验）**
```
python build_outline.py build    --outline outline.json --pptx out.pptx [--outdir dir]
python build_outline.py validate --outline outline.json --pptx out.pptx [--outdir dir]
python build_outline.py render   --pptx out.pptx [--outdir dir]
python build_outline.py result   --outline outline.json --pptx out.pptx --result result.json [--render render_report.json] [--meta meta.json]
```

---

## 4. 工作流程

> 详细规则见 `references/content-workflow.md`；可复跑参考实现见 `references/build_outline.py`。这里给出主干与硬性规则。

### 第 1 步 — 读输入，锁定主线与听众/时长/页数边界

1. 读 `/input/case.json` 与 `/input/task.md`，记下 `case_id`、材料路径、`output_contract`、听众/时长/页数约束。
2. 通读材料，提取四要素形成**主线骨架**：研究问题（对象+缺口+目标）、方法（1~3 条）、结果（关键证据，挂图/表+数字+页码）、限制（适用条件/未验证项）。
3. 记录输入版本：材料路径、页数、可提取性（文字层/扫描件/加密）。**先确认材料可读**，读不出走异常处理。
4. 判定任务边界：是全链路（主线→页→pptx→渲染），还是只要求某几环（只做大纲/只做问答准备）。只做被要求的部分，但不遗漏验收点。

### 第 2 步 — 设计页级主张与讲解顺序（硬性规则）

1. **一页一主张**：每页内容页只承载一句主张，要点（bullets）只支撑该主张，不引入第二主张。
2. **页序按叙事弧，不按论文章节**：默认 `hook(标题) → 问题 → 方法 → 结果 → 限制 → 结论`；结果页内先主结论后支撑细节；判断标准——删掉这页主线还讲得通吗？讲得通就是支撑细节，可并入或移备份。
3. **信息密度上限**：单页 ≤6 条要点、标题 ≤60 字、单条要点 ≤96 字；超出即拆分页面或改短语，**不靠缩字号硬塞**。
4. **图表引用**：每张图/表有 caption（照抄原文）+ source_ref（图/表编号 + 页码）；示意图不得当实验数据；数值/单位逐字照抄，不改写、不取整、不换单位。
5. **讲解顺序**：备注写明每页过渡句（上一页→本页→下一页）、强调点、被问时补充证据的位置。
6. **按听众/时长/固定页数选页**：导师/评审（defense）≤5 要点/页、同行（expert）≤6、普通听众（general）≤4；时长映射页数预算；给定**精确页数**时按「必选页 → 合并/移 backup → 保留优先级」处理，丢主线即失败。

### 第 3 步 — 逐页挂证据、写讲稿备注、备问答

1. **证据回链（硬性三字段）**：除 title/hook/backup 等结构页外，每个内容页必须有 `source_ref`（页码/图表/章节）+ `source_quote`（原文简短 quote）+ `source_confidence`（high|medium|low）；缺来源标「[无来源]」并降级 `status`，不臆造页码。
2. **数值/单位/方法名逐字一致**：页面数字/单位/方法名/结论表述与原文一致——不取整（4.2 不写「约 4」）、不换单位（mg/L 不写 μg/mL）、不改写（improved 不写「大幅提升」）；改写只改表达，记 `changes`（from→to→reason）。
3. **讲稿备注（四要素，逐页）**：`speaker_note` 含①过渡②强调点③条件/限制④被问时定位；**不重复页面 bullets**；结构化对象逐字段非空（不适用写「无」）。
4. **问答准备（四类追问）**：预判①机制（为什么有效）②数据（样本量/口径）③对照（与基线比）④局限（可推广性）四类追问，每条绑定来源位置 + 备用页 + 口径一致的回答要点；答案不得超出原材料，超出部分标 `confidence=low`。
5. **诚实标注（页级）**：读不出的图表、找不到的字段、材料冲突 → 按「页号+事项」写进 `uncertainty`；low/medium 结论页面显式标「[未验证]/[材料冲突]」。

### 第 4 步 — 生成可编辑演示、校验、渲染预览

1. 用 `build_outline.py build` 把 `outline.json` 渲染成可编辑 pptx + 讲稿备注 + 证据页脚。
2. **脚本校验（硬性）**：`validate` 检查主线四要素、页角色覆盖、叙事顺序（problem→method→result→limitation→conclusion）、一页一主张、要点上限、页级 source_ref/quote/confidence、备注四要素、听众/时长/固定页数预算、问答四类覆盖；缺一报 issues。
3. **渲染预览（硬性）**：对可编辑演示产物必须产出真实渲染的 PDF/PNG 预览（`office_render` + `office_convert` 或 `soffice --headless`），逐页核对文字溢出/图表变形/字体替换/页序一致；渲染失败走异常处理（无 soffice 时 `render` 降级为 `status=degraded` 并提示 office_render），并把「视觉检查未完成」写进 `limits`。

### 第 5 步 — 写 result.json 与产物

1. 写 `/app/output/result.json`（第 5 节模板）；`status` 如实：`success`/`partial`/`unable`/`refused`。
2. `changes` 记录所有「相对原文」的取舍与改写（原文段落→页面短语、图表搬运、页序调整），保留 from→to→reason。
3. 产物齐全：`slides.pptx` + `outline.json` + `speaker_notes.md` + `evidence_map.json` + `qa_prep.md` + 渲染件 + `validate_report.json`，保证与 result.json 一致。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "deck_file": "slides.pptx",
    "render": {"pdf": "slides.pdf", "png": ["page_01.png"], "status": "success"},
    "mainline": {
      "question": "研究问题",
      "method": ["核心做法"],
      "results": [{"fig": "Table 1", "finding": "误差 4.2→2.1", "source_ref": "论文第 5 页"}],
      "limitations": ["仅单数据集"]
    },
    "outline": [
      {"index": 2, "role": "result", "claim": "误差从 4.2 降到 2.1", "source_ref": "论文第 5 页 · 表 1"}
    ],
    "qa": [{"topic": "mechanism", "question": "为何有效？", "answer": "…", "source_ref": "…", "backup_slide": 5}],
    "render_check": {"passed": true, "issues": []}
  },
  "evidence": [
    {"claim": "关键结论", "location": "页码/段落/图表/公式编号", "quote": "原文片段", "confidence": "high|medium|low"}
  ],
  "uncertainty": ["未报告项 / 无法判断项 / 材料冲突项（按页号+事项）"],
  "changes": [
    {"from": "原文段落", "to": "页面短语", "reason": "信息分层"}
  ],
  "limits": "部分完成时的限制说明（如：某页渲染失败）"
}
```

字段要求：`main_result` 放真正的产出（演示文件、渲染件、主线、页级大纲、问答准备、渲染检查）；`evidence` 是「结论→定位」映射；`uncertainty` 明确无法判断项（页级）；`changes` 记录取舍改写；`limits` 说明限制。**另须镜像 `output_contract` 全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 材料缺失/无法打开 | case.json 无材料或文件损坏 | `status=unable`，`limits` 写缺什么，不臆造 |
| 论文为扫描件无文字层 | 抽页字符数 ≈0 | OCR/视觉分支，`confidence≤medium`；读不出标「[OCR 不确定]」 |
| 论文加密 | 打开报权限错 | `status=unable`，写「需人工提供密码」 |
| 图表为位图/缺失 | 无矢量数据、图文件缺失 | 只引用原图标「原图引用」；缺失标 `uncertainty`，不凭空生成 |
| 数值/单位被改写风险 | 页面数字与原文不符 | 逐字照抄原文，`changes` 记录，渲染后逐页核对 |
| 内容页缺 source_ref/quote/confidence | validate 报 missing source_* | 回原文定位补三字段；无来源标「[无来源]」+ `partial` |
| 讲稿缺四要素 | validate 报 missing speaker_note element | 逐项补齐，确实无信息写「无」+ `uncertainty` |
| 问答缺来源/备用页 | qa entry 缺 source_ref/backup_slide | 补来源与备用页；无法补则标 `partial` |
| 页数/时长超限 | 听众预算超出 | 按保留优先级删次要页，`changes` 记录取舍理由 |
| 文本溢出 | 渲染后文字出界 | 回第 2 步拆页/改短语，重渲染核对 |
| 字体缺失回退 | 导出后字体被替换 | 用模板声明字体；缺失改用可用字体并 `limits` 记录 |
| 渲染工具不可用 | office_render/soffice 均失败 | 保留 pptx 与校验结果，`status=partial` + `limits`「视觉检查未完成」 |

任何失败写清**原因 + 可人工接管位置**；宁可 `partial` 不硬凑 `success`；源文件与旧稿保留可回退。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/case.json` 指向 `/input/paper.pdf`（含 Table 1、Fig 3）与 `/input/template.pptx`，`task.md` 要求 10 分钟、≤7 页、听众为答辩评委、输出可编辑 pptx + 渲染预览 + 问答准备。

**调用方式**：Agent 触发 `presentation-outline` → 提取主线 + 设计页级 + 写 `outline.json`（含 qa）→ `python build_outline.py build --outline outline.json --pptx slides.pptx` → `render` 出 PDF/PNG → 写 `result.json`。

**示意输出片段**（节选，仅演示结构，**不是任何正式案例的答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "deck_file": "slides.pptx",
    "render": {"pdf": "slides.pdf", "status": "success"},
    "mainline": {"question": "如何降低任务 X 误差？", "method": ["方法 A"], "results": [{"fig": "Table 1", "finding": "误差 4.2→2.1", "source_ref": "论文第 5 页"}], "limitations": ["仅单数据集"]},
    "outline": [{"index": 4, "role": "result", "claim": "误差从 4.2 降到 2.1", "source_ref": "论文第 5 页 · 表 1"}],
    "qa": [{"topic": "mechanism", "question": "组件 B 为何有效？", "answer": "引入先验约束", "source_ref": "论文第 4 页", "backup_slide": 5}]
  },
  "evidence": [
    {"claim": "方法 A 误差 2.1", "location": "论文第 5 页 · 表 1", "quote": "2.1", "confidence": "high"}
  ],
  "uncertainty": ["第 4 页图为位图，仅原图引用"],
  "changes": [{"from": "摘要整段", "to": "一页一句主张", "reason": "信息分层"}],
  "limits": ""
}
```

> 以上 `case_id`、数值、标题均为**示意**，运行时一律以 `/input` 实际材料为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词；正文含全部 8 章节。
2. ☐ 已读 `case.json`/`task.md` 与全部材料，未凭文件名臆造内容。
3. ☐ 主线四要素（问题/方法/结果/限制）齐全；页序按叙事弧（problem→method→result→limitation→conclusion），未按章节搬运。
4. ☐ 一页一主张；单页 ≤6 要点、标题 ≤60 字、要点 ≤96 字。
5. ☐ 每页有讲稿备注四要素（过渡/强调/条件/被问）且不重复页面文字。
6. ☐ 每页有证据回链（source_ref/quote/confidence 三字段），`evidence` 非空且逐条对应。
7. ☐ 数值/单位/图表编号与原文一致，未改写、未取整、未换单位、未把示意图当数据。
8. ☐ 问答准备覆盖机制/数据/对照/局限四类，每条绑定来源+备用页+回答要点，未超出原材料。
9. ☐ 已按听众画像与时长/固定页数选页；固定页数下按保留优先级取舍，未丢主线。
10. ☐ 可编辑 pptx 已生成；**已产出真实渲染的 PDF/PNG 预览**并逐页核对。
11. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`；`uncertainty`/`changes`/`limits` 诚实齐全；产物写入 `/app/output/`。
