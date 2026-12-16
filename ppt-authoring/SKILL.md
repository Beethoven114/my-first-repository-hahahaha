---
name: ppt-authoring
description: "当用户需要把论文或研究材料组织成结构清楚、证据可追溯、可编辑并符合模板要求的学术汇报演示稿时触发：提取研究问题/方法/结果/限制形成主线，设计页级主张、图表引用与讲解顺序，按模板生成可编辑 pptx 与讲稿备注，为每页内容回链论文/材料定位，并产出真实渲染的 PDF/PNG 预览供检查。触发词：学术 PPT、论文转 PPT、制作汇报、演示稿、幻灯片、学术汇报、组会汇报、开题/中期/答辩 PPT、项目评审 PPT、生成 pptx、页级主张、演讲备注、讲稿、汇报大纲、deck、slide deck、presentation。"
---

# ppt-authoring — 学术汇报演示稿制作（总课题）

把任意一份论文/研究材料组织成**主线成立、证据可回溯、可编辑、可放映并符合模板**的学术汇报产物。核心标准六个词：**提主线、定页级、挂证据、写备注、套模板、查渲染**。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面的规则执行。

---

## 1. 用途与边界

**解决什么**
- 从论文/材料提取**研究问题 → 方法 → 结果 → 限制**，形成可讲解的叙事主线（不是按论文章节顺序搬运）。
- 设计**页级主张**：一页一句主张，主张背后挂着论文里的图、表、公式或某段结论。
- 确定**图表引用与讲解顺序**：哪些结果值得单独占页、图 3 与图 4 谁先出现、一页放几个要点。
- 按模板生成**可编辑 pptx** 与**讲稿/备注**（备注解释而非重复页面文字）。
- 为每页内容**回链论文/材料定位**（页码/段落/图表/公式编号），并**检查导出渲染**（可打开、可播放、可编辑、PDF/PNG 与 pptx 一致）。

**不解决什么**
- 不做论文精读结论的生成、科研绘图的数据可视化算法本身、学术写作润色、PPT 软件本身的开发。
- 不编造缺失的数据/图表/数值：材料里没有的，只标 `uncertainty`，不脑补。

**适用 / 不适用**
- 适用：有明确论文/研究材料的组会、开题/中期、答辩、项目评审、基金申请等汇报场景；有目标模板（`.potx/.pptx`）或需按给定版式约束成稿。
- 不适用（须标 `unable`/`partial`）：材料缺失或无法打开、模板占位符完全无法满足内容（且无替代方案）、渲染工具不可用且无法给出任何预览、材料与任务领域严重不符。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供论文/材料并要求「做成 PPT / 汇报稿 / 演示 / 组会 / 答辩 / 评审」。
2. `case.json` + `task.md` 指向论文或研究材料，任务类型为「学术汇报 / 演示稿制作 / 论文转 PPT」。
3. 出现触发词：学术 PPT、论文转 PPT、制作汇报、演示稿、幻灯片、页级主张、演讲备注、讲稿、deck、presentation、生成 pptx。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：案例标识（`case_id`）、材料清单、任务约束（听众、时长、页数上限）、**输出契约字段**（`output_contract`，必须逐字段镜像到 result.json）。
- `/input/task.md`：本题任务说明与验收点。
- 材料文件：论文 PDF（或已解析文本/JSON）、数据表、图表图片、目标模板 `.potx/.pptx`、可能的起始演示稿。**从 `case.json` 解析真实路径**（常见字段：`materials`/`files`/`paper`/`pdf`/`document`/`template`/`deck`/`figures`/`path`，通常在 `/input/` 下）。**必须读实际文件，不得凭文件名或标签臆造内容。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `slides.pptx`：可编辑演示文件（运行时二进制产物）。
- `deck.json`：页级大纲/主张/证据的机器可读结构（text）。
- `speaker_notes.md`：逐页讲稿/备注（text）。
- `evidence_map.json`：页级证据映射（text）。
- `slides.pdf` + `page_NN.png`：真实渲染的预览（运行时二进制产物，第 4 步第 6 小节）。
- `validate_report.json` + `render_manifest.json`：脚本化校验与渲染清单（text）。
- `changes.json`：所有改写/编辑痕迹（from→to→reason）。

---

## 4. 工作流程

> 详细规则见 `references/workflow.md`；可复跑参考实现见 `references/build_deck.py`。这里给出主干与硬性规则。

### 第 1 步 — 读取输入，锁定主线与边界

1. 读 `/input/case.json` 与 `/input/task.md`，记下 `case_id`、材料路径、验收点、`output_contract` 字段清单、听众/时长/页数约束。
2. 通读材料，提取四要素形成**主线骨架**：
   - 研究问题（要解决什么、为什么重要）；
   - 方法（核心做法，压到 1~3 条）；
   - 结果（关键证据，哪些值得单独占页）；
   - 限制（适用条件、未验证项）。
3. 记录输入版本：每个材料文件的路径、页数、可提取性（文字层/扫描件/加密）。**先确认材料可读**，读不出走异常处理。
4. 判定任务边界：是全链路（主线→页→pptx→渲染），还是只要求某几个环节（如只做大纲、只做模板适配）。**只做被要求的部分，但不遗漏要求内的任何验收点。**

### 第 2 步 — 设计页级主张与讲解顺序（硬性规则）

1. **一页一主张**：每页内容页只承载一句主张（`claim`），要点（bullets）只用于支撑该主张，不引入第二主张。
2. **页序按叙事弧，不按论文章节**：默认顺序 `hook(标题) → 问题 → 方法 → 结果 → 限制 → 结论`；结果页内按「先主结论、后支撑细节」排，方法页按「先整体框架、后关键步骤」排。
3. **信息密度上限**（防堆叠）：单页 ≤ 6 条要点，标题 ≤ 60 字，单条要点 ≤ 96 字；超出即拆分页面或改写为短语，**不靠缩字号硬塞**。
4. **图表引用**：每张图/表必须有 `caption`（图注）+ `source_ref`（回链：论文图/表编号 + 页码）；示意图不得当实验数据展示；数值/单位逐字照抄原文，不改写、不取整、不换单位。
5. **讲解顺序**：备注里写明每页的过渡句（上一页→本页→下一页）、强调点、被问到时补充的证据位置。
6. **按听众/时长/固定页数选页**：听众画像决定信息侧重/术语/单页要点上限（导师/评审≤5、同行≤6、普通听众≤4）；时长映射页数预算；case.json 给定**精确页数**时按「必选页 → 合并/移 backup → 保留优先级」处理（规则见 `references/workflow.md` I 节）。

### 第 3 步 — 按模板生成可编辑 pptx 与讲稿备注

1. 有模板：用 `references/build_deck.py`（或 `python-pptx`）读取模板的母版/版式/占位符，把内容写入正确占位符，保留主题字体与主题色；占位符不足时用文本框兜底并记录。
2. 无模板：用脚本的默认 16:9 版式生成，固定位置/字号/配色，保证确定性。
3. **每页讲稿备注（四要素，逐页落地）**：`speaker_note` 必须存在且**不重复页面 bullets**，逐页给出四要素——①过渡（上一页→本页关系）②强调点（本页最该记住的数字/结论）③条件/限制（成立前提、数据范围、置信度）④被问时（看论文哪页/哪图/哪表）。脚本支持结构化形式 `{"transition","emphasis","conditions","followup"}` 并逐字段校验，缺失即失败。
4. **证据页脚**：每页底部放证据回链，优先用页级 `source_ref`（页码/图表/章节）+ `source_quote`（原文简短 quote）；缺 `source_ref` 的页显式标「[无来源]」并降级 `status`，**绝不臆造页码**。

### 第 4 步 — 逐页回填证据、检查渲染

1. **证据映射（硬性）**：每个关键结论写一条 `{claim, location, quote, confidence}`；`location` 精确到「第 X 页/段落/图表/公式编号」，`quote` 是原文**简短片段**，`confidence`：原文直引=high、重述/合并=medium、猜测/缺失=low。
2. **页级 source_ref（硬性三字段）**：除 title/hook/backup 等结构性页外，每个内容页必须同时有 `source_ref`（页码/图表/章节）、`source_quote`（原文简短 quote）、`source_confidence`（high|medium|low）三字段；脚本校验缺一即失败。缺来源只标「[无来源]」，不臆造页码、不静默。
3. **数值/单位/方法名一致性（硬性）**：页面上任何数字、单位、方法名、结论表述必须与论文原文逐字一致——不取整（4.2 不写「约 4」）、不换单位（mg/L 不写 μg/mL）、不改写（improved 不写成「大幅提升」）；**改写只改表达（删从句/连词/修饰），不改事实**；每处表达改写都记入 `changes`（from→to→reason），凡涉及数值/单位/方法名的改动必须回原文复核并在 `changes` 记录。
4. **诚实标注（页级）**：读不出的图表、找不到的字段、材料冲突 → 按「页号 + 事项」写进 `uncertainty`（不只写全局）；low/medium 结论在页面显式标「[未验证]/[OCR 不确定]/[材料冲突]」；「无法判断」绝不写成事实。
5. **脚本校验 + result.json 产出**：`build_deck.py validate` 检查页数、备注四要素、要点超限、页级 source_ref/quote/confidence 缺失、文本溢出估算、主线覆盖、听众/时长/固定页数预算；`build`/`result` 子命令**产出并校验 `result.json`**（case_id/status/main_result/evidence/uncertainty/changes/limits 七字段 + `output_contract` 镜像），校验失败即列 issues。
6. **渲染检查**：对可编辑 Office/幻灯片产物，**必须同时产出真实渲染的 PDF/PNG 预览**（`office_render` 逐页 PNG + `office_convert` 出 PDF，或 `soffice --headless`）；逐页核对清单：文字溢出/被裁、图表等比缩放未变形、项目符号未变 tofu、字体与模板声明一致、页脚/页码/标题位置一致、导出页序 == pptx 页序。渲染失败走异常处理（无 soffice 时 `render` 子命令降级为 render_report `status=degraded` 并提示 office_render），并把「视觉检查未完成」如实写进 `limits`。

### 第 5 步 — 写入 result.json 与产物

1. 按第 5 节模板写 `/app/output/result.json`，`status` 如实：`success`/`partial`/`unable`/`refused`。
2. `changes` 记录所有「相对原文/旧稿」的改写（原文段落→页面短语、图表搬运、模板改动、编辑迭代），保留 from→to→reason。
3. 产物齐全：`slides.pptx`、`deck.json`、`speaker_notes.md`、`evidence_map.json`、渲染件、`validate_report.json`，保证与 result.json 一致。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "deck_file": "slides.pptx",
    "render": {"pdf": "slides.pdf", "png": ["page_01.png", "page_02.png"]},
    "mainline": {
      "question": "研究问题（一句话）",
      "method": ["核心做法 1", "核心做法 2"],
      "results": [{"fig": "Fig 3", "finding": "关键结论", "source_ref": "论文第 5 页"}],
      "limitations": ["适用条件/未验证项"]
    },
    "outline": [
      {"index": 1, "role": "title|problem|method|result|limitation|conclusion", "claim": "一句话主张", "figures": ["Fig 1"], "source_ref": "论文 §2 · 第 3 页"}
    ],
    "speaker_notes": "speaker_notes.md",
    "evidence_map": "evidence_map.json",
    "template": "使用的模板路径与母版/版式/占位符继承关系",
    "render_check": "validate_report.json 与渲染核对结果"
  },
  "evidence": [
    {"claim": "关键结论", "location": "页码/段落/图表/公式编号", "quote": "原文片段(简短)", "confidence": "high|medium|low"}
  ],
  "uncertainty": ["未报告项 / 无法判断项 / 材料冲突项"],
  "changes": [
    {"from": "原文段落/旧值", "to": "页面短语/新值", "reason": "改写理由"}
  ],
  "limits": "部分完成时的限制说明（如：第 4 页图表为位图未重绘、某页渲染失败）"
}
```

字段要求：`main_result` 放真正的产出（演示文件、渲染件、主线、页级大纲、讲稿、证据映射、模板、渲染检查）；`evidence` 是「结论→定位」映射；`uncertainty` 明确无法判断项；`changes` 记录改写痕迹；`limits` 说明部分完成限制。**另必须镜像 `case.json` 中 `output_contract` 的全部字段**，缺一个都不算完整。

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 材料缺失/无法打开 | case.json 无材料或文件不存在/损坏 | `status=unable`，`limits` 写缺什么、需人工补什么，不臆造。 |
| 论文为扫描件无文字层 | 抽页字符数 ≈ 0 | 走 OCR/视觉分支，结论 `confidence≤medium`，读不出写 `[OCR 不确定]`。 |
| 论文加密 | 打开报权限错 | `status=unable`，`limits` 写「加密，需人工提供密码」。 |
| 图表为位图/缺失 | 无矢量数据、图文件缺失 | 只引用原图不重绘，标注「原图引用」；缺失标 `uncertainty`，不画占位曲线、不凭空生成。 |
| 数值/单位被改写风险 | 页面数字与原文不一致 | 逐字照抄原文，`changes` 记录搬运过程，渲染后逐页核对。 |
| 模板占位符不足 | 内容放不下、无对应版式 | 用文本框兜底并记录，宁可拆页/删非必要要点，不缩字号到不可读。 |
| 文本溢出 | 渲染后文字出界/被裁 | 回第 2 步拆分页面或改短语，重渲染核对，不硬塞。 |
| 字体缺失回退 | 导出后字体被替换 | 用模板声明字体；缺失则改用可用字体并在 `limits` 记录。 |
| 渲染工具不可用 | office_render/soffice 均失败 | 保留 pptx 与脚本校验结果，`status=partial`，`limits` 写「视觉检查未完成」。 |
| 页数/时长超限 | 听众时长预算超出 | 按听众预算删次要页，`changes` 记录取舍理由。 |
| 内容页缺 source_ref/quote/confidence | 脚本报 missing source_ref/source_quote/invalid confidence | 回原文定位补三字段；仍无来源则该页标「[无来源]」并 `status=partial`，不臆造页码。 |
| 讲稿缺四要素 | 脚本报 speaker_note missing element | 按过渡/强调/条件限制/被问时逐项补齐；确实无信息写「无」并记 `uncertainty`。 |
| 数值/单位/方法名不一致 | 页面数字与原文逐字比对不符 | 以原文为准改正，`changes` 记录 from→to→reason，并回原文复核；无法确认的写 `uncertainty` 不改。 |
| 渲染降级（无 soffice） | render 子命令返回 status=degraded | 明确走 office_render/office_convert 出预览；仍无预览则 `status=partial` + `limits`「视觉检查未完成」。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`，不覆盖原文件（源文件与旧稿保留，可回退）。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/case.json` 指向 `/input/paper.pdf`（含 Fig 3、Table 1）与 `/input/template.pptx`，`task.md` 要求 10 分钟、≤8 页、输出可编辑 pptx + 渲染预览。

**调用方式**：Agent 触发 `ppt-authoring` → 按第 4 节流程执行 → 产出 `/app/output/result.json` + `slides.pptx` + `slides.pdf` + `page_*.png`。

**示意输出片段**（节选，仅演示结构，**不是任何正式案例的答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "deck_file": "slides.pptx",
    "render": {"pdf": "slides.pdf", "png": ["page_01.png", "page_02.png"]},
    "mainline": {"question": "如何降低某任务误差？", "method": ["方法 A"], "results": [{"fig": "Table 1", "finding": "误差 4.2 → 2.1", "source_ref": "第 5 页"}], "limitations": ["仅单数据集"]},
    "outline": [
      {"index": 2, "role": "result", "claim": "方法 A 将误差从 4.2 降到 2.1", "figures": ["Table 1"], "source_ref": "第 5 页 · 表 1"}
    ],
    "speaker_notes": "speaker_notes.md",
    "evidence_map": "evidence_map.json",
    "template": "template.pptx 的 Title and Content 版式",
    "render_check": "validate_report.json：passed=true"
  },
  "evidence": [
    {"claim": "方法 A 误差 2.1", "location": "第 5 页 · 表 1", "quote": "2.1", "confidence": "high"}
  ],
  "uncertainty": ["第 4 页图为位图，未重绘，仅原图引用"],
  "changes": [{"from": "摘要整段", "to": "一页一句主张", "reason": "信息分层，避免段落堆叠"}],
  "limits": ""
}
```

> 以上 `case_id`、数值、标题均为**示意**，运行时一律以 `/input` 实际材料为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 已读 `case.json`/`task.md` 与全部材料，未凭文件名臆造内容。
4. ☐ 主线四要素（问题/方法/结果/限制）齐全，页序按叙事弧而非论文章节顺序。
5. ☐ 一页一主张；单页 ≤6 要点、标题 ≤60 字、要点 ≤96 字。
6. ☐ 每页有讲稿备注且不重复页面文字；备注解释条件/限制/来源。
7. ☐ 每页有证据回链（页码/图表/公式编号 + 原文片段），`evidence` 非空且逐条对应。
8. ☐ 数值/单位/图表编号与原文一致，未改写、未取整、未换单位、未把示意图当数据。
9. ☐ 可编辑 pptx 已生成；**已产出真实渲染的 PDF/PNG 预览**并逐页核对（溢出/裁切/字体/一致性）。
10. ☐ `uncertainty`/`changes`/`limits` 诚实齐全，失败写清原因与人工接管位置。
11. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。

---

## 附：脚本接口

`references/build_deck.py` 为确定性参考实现（`python-pptx` 已随运行环境提供）：

```bash
python build_deck.py build    --deck deck.json --pptx out.pptx [--outdir dir]   # 生成+校验+渲染清单+result.json
python build_deck.py validate --deck deck.json --pptx out.pptx [--outdir dir]   # 校验（含主线覆盖+source_ref+备注四要素）
python build_deck.py render   --pptx out.pptx [--outdir dir]                    # soffice 出 PDF；无 soffice 降级 render_report=degraded（exit 0）
python build_deck.py result   --deck deck.json --pptx out.pptx --result result.json [--render render_report.json] [--meta meta.json]  # 组装并校验 result.json
```

`deck.json` 结构见 `references/workflow.md` 附录 G；每页新增硬字段 `source_ref`/`source_quote`/`source_confidence`，备注可用四要素对象；`meta` 可带 `audience`/`time_minutes`/`page_count`（固定页数）与 `uncertainty`/`changes`/`limits`。`build` 与 `result` 均产出 `result.json` 并经 `check_result` 校验（七字段 + evidence 字段 + confidence 枚举）；渲染是运行时步骤，pptx 是可编辑的「事实源」。
