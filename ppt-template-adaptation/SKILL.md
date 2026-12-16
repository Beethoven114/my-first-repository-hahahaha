---
name: ppt-template-adaptation
description: "当用户需要把已有学术演示稿适配到新模板/母版、或套用统一版式时触发：识别模板母版/版式/占位符结构并真实继承，处理字号层级、图表比例、页内空间与内容挤出边界，统一字体/颜色/图表适配与批量一致性，并校验导出渲染与 pptx 一致。触发词：模板适配、模板套用、母版、版式、占位符、换模板、套模板、版式约束、字号层级、图表缩放、字体颜色、批量一致性、页面溢出、导出渲染、format adaptation、template adaptation、layout adaptation。"
---

# ppt-template-adaptation — 学术 PPT 模板与格式适配

把一套已有演示稿（或新内容）适配到指定模板/母版，使母版/版式/占位符被**真实继承**、页内内容不挤出边界、整册版式与导出结果可被他人复跑并逐页核对。核心标准六个字：**真继承、不挤出、可复跑**。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面的规则执行。

---

## 1. 用途与边界

**解决什么**
- **模板套用**：识别模板的母版、版式与占位符结构，把内容写入正确版式，保留主题字体与主题色，处理占位符缺失时的替代方案。
- **版式约束**：在固定版心内完成元素定位与对齐，处理文本框溢出、标题过长、多图并排、跨页一致，形成可解释的字号与间距阶梯。
- **字体颜色**：中英文字体搭配、字号层级、主题色与强调色、对比度与印刷可读性，避免字体缺失回退导致版式错乱。
- **图表适配**：按容器等比缩放/裁切图表，保留坐标轴与图例可读性，统一图表编号与正文引用，处理矢量图与位图混排。
- **批量一致性**：整册多页统一应用规则，页脚/页码/标题位置/留白/字号层级一致，批量处理后校验文件完整性与导出结果。
- **导出渲染一致**：pptx 与导出 PDF/PNG 一致，导出环节的字体替换、图片丢失、备注错位都被记录。

**不解决什么**
- 不重设计科研图表的数据可视化、不改写页面内容的事实、不编辑模板本身的母版设计（除非任务明确要求）、不开发 PPT 软件。
- 不编造内容：页内文字/数字与源材料一致，只做版式适配。

**适用 / 不适用**
- 适用：有目标模板（`.potx/.pptx`）的版式迁移、套用单位/会议统一版式、已有演示稿的字体/颜色/图表/批量一致化、导出渲染一致性检查。
- 不适用（须标 `unable`/`partial`）：模板损坏/无母版结构、占位符完全无法满足且无替代方案、源稿损坏无法打开、渲染工具不可用。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供已有演示稿 + 目标模板，要求「适配/套模板/换模板/统一版式/批量调整/改字体颜色/图表缩放/导出一致性」。
2. `case.json` + `task.md` 指向源演示稿 + 目标模板，任务为「模板与格式适配 / 版式迁移」。
3. 出现触发词：模板适配、套模板、换模板、母版、版式、占位符、字号层级、图表缩放、批量一致性、页面溢出、导出渲染、template adaptation、layout adaptation。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：`case_id`、材料清单、目标模板路径、源稿路径、版式约束（字号/颜色/页脚规范）、`output_contract`（必须逐字段镜像）。
- `/input/task.md`：任务说明与验收点。
- 材料文件：目标模板 `.potx/.pptx`、源演示稿 `.pptx`（或 deck.json 内容）、图表图片、字体/颜色规范。**从 `case.json` 解析真实路径**（常见字段：`materials`/`files`/`template`/`deck`/`source`/`figures`/`policy`/`path`）。**必须读实际文件，不得凭文件名或标签臆造内容。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `adapted.pptx`：适配后的可编辑演示文件（运行时二进制产物）。
- `adapted.pdf` + `page_NN.png`：真实渲染预览（运行时二进制产物）。
- `policy.json`：实际应用的字体/颜色/字号策略（text）。
- `validate_report.json` + `render_manifest.json`：母版继承/溢出/批量一致性校验与渲染清单（text）。
- `changes.json`：逐处版式改动记录（from→to→reason）。

---

## 4. 工作流程

> 详细规则见 `references/workflow.md`；可复跑参考实现见 `references/adapt_template.py`（模板套用 + 溢出校验 + 批量一致性校验）。这里给出主干与硬性规则。

### 第 1 步 — 读取输入，识别模板结构与边界

1. 读 `/input/case.json` 与 `/input/task.md`，记下 `case_id`、模板路径、源稿路径、版式约束、`output_contract` 字段清单。
2. **先解析目标模板**：列出母版（slide master）、版式（slide layout）与占位符（placeholder 的 idx/type/尺寸/位置）。**这是「真继承」的前提**——不解析占位符就套模板，等于没继承。
3. 读源稿：逐页提取标题/正文/图表/备注，记录现状（字号、颜色、位置、页数）；并**锁定源稿主线四要素**（问题/方法/结果/限制），适配不丢主线页。
4. 记录输入版本（文件路径/哈希/页数）；源稿/模板损坏走异常处理。

### 第 2 步 — 模板套用（真实继承）

1. 把源稿每页内容写入模板**对应的版式**：标题页 → Title Slide 版式；分节 → Section Header；内容页 → Title and Content / Two Content。
2. 内容写入**占位符**（标题占位符、正文占位符、页脚占位符），不是新建文本框覆盖；占位符缺失时才用文本框兜底并记录。占位符类型决策表（`PP_PLACEHOLDER_TYPE`）：页标题→TITLE/CENTER_TITLE，副标题/作者→SUBTITLE，正文要点→BODY，图表→OBJECT，页脚→FOOTER，页码→SLIDE_NUMBER，日期→DATE；写错类型即「没真继承」（详见 `references/workflow.md` A.1）。
3. 保留主题字体与主题色：文字字号/颜色继承模板主题，不被源稿旧样式覆盖；**页内数字/单位/方法名逐字保留，版式适配不改写这些事实**，任何版式改动记 `changes`。
4. 页脚/页码/日期占位符按模板规则填充，整册一致。
5. **讲稿备注原样带入**：源稿备注逐页带入适配稿，缺失标 `uncertainty`；**每页页脚放证据回链**「location | quote」，源稿无证据则留占位由上游补齐，不编造页码（规则见 `references/workflow.md` H）。

### 第 3 步 — 版式约束（字号层级 + 页内空间 + 溢出边界）

1. **字号层级阶梯**（默认，可被 policy 覆盖）：标题 28 / 小节标题 24 / 主张 20 / 正文 18 / 图注 12 / 页脚 9。
2. **溢出判定**：估算文本渲染高度 vs 占位符高度；超限 → ① 拆页 → ② 删非必要要点 → ③ 改短语。**禁止靠缩字号到不可读来硬塞。**
3. **标题过长**：截断到主张句或换行分两级；**多图并排**：按容器等比缩放，坐标轴/图例保留可读性；**大表**：只上关键行并注明完整表位置。
4. 对齐：标题/正文/图表在版心内对齐，跨页标题位置一致。
5. **固定页数**：适配默认 1:1 页映射（源稿 N 页 → 适配稿 N 页）；case.json 指定**不同**精确页数时按「必选页→合并同 role/移 backup→保留优先级」处理，丢主线即失败；因空间删内容时按听众画像取舍（导师保方法边界、同行保细节、普通听众删术语）（规则见 `references/workflow.md` I）。

### 第 4 步 — 字体颜色与图表适配

1. **字体**：中英文搭配（中文宋体/雅黑 + 西文 Times/Arial 按模板），声明字体避免回退；缺失字体改用可用字体并记 `limits`。
2. **颜色**：主题色与强调色取自模板；正文/标题对比度足够；强调色不滥用。
3. **图表**：按容器等比缩放（`scale = min(容器宽/原宽, 容器高/原高)`，不拉伸变形）或居中裁切，保留坐标轴/图例可读（缩放后仍不可读则保留原尺寸或拆页）；图表编号与正文引用一致；矢量图与位图混排统一处理；位图只标「原图引用」。

### 第 5 步 — 批量一致性与导出渲染

1. **批量一致性**：整册统一页脚/页码/标题位置/留白/字号层级/配色；用脚本校验「所有页共享同一母版 + 字体颜色一致」。
2. **导出渲染一致**：产出真实 PDF/PNG 预览（`office_render`/`office_convert` 或 soffice），逐页核对：pptx 与导出页序一致、字体替换、图片丢失、项目符号、备注错位、溢出/裁切。导出差异写进 `changes`/`limits`。
3. 渲染失败 → `partial` + `limits`「视觉检查未完成」；无 soffice 时 `adapt_template.py render` 降级 render_report `status=degraded`（exit 0）并提示 office_render，不误报失败。

### 第 6 步 — 写 result.json 与产物

按第 5 节模板写 result.json；`changes` 记录每处版式改动（字号/位置/颜色/图表缩放/占位符映射）；`uncertainty` 记录无法判断的版式问题；`adapt`/`result` 子命令**产出并校验 `result.json`**（case_id/status/main_result/evidence/uncertainty/changes/limits 七字段 + `output_contract` 镜像），校验失败列 issues；产物齐全。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "adapted_file": "adapted.pptx",
    "render": {"pdf": "adapted.pdf", "png": ["page_01.png", "page_02.png"]},
    "template": {
      "file": "template.pptx",
      "masters": ["slideMaster1"],
      "layouts_used": ["Title Slide", "Title and Content"],
      "inherited": true
    },
    "layout_policy": {
      "title": {"font": "Microsoft YaHei", "size": 28, "color": "1F4E79"},
      "body": {"font": "Microsoft YaHei", "size": 18, "color": "222222"},
      "footer": {"font": "Microsoft YaHei", "size": 9, "color": "666666"}
    },
    "adaptations": [
      {"slide": 2, "what": "标题字号", "from": "20", "to": "28", "reason": "统一主题标题层级"}
    ],
    "batch_check": "validate_report.json：母版/字体/颜色一致、无溢出",
    "render_check": "渲染核对结果"
  },
  "evidence": [
    {"claim": "关键结论", "location": "页码/图表/公式编号", "quote": "原文片段(简短)", "confidence": "high|medium|low"}
  ],
  "uncertainty": ["无法判断的版式问题"],
  "changes": [
    {"from": "旧字号/旧位置/旧颜色", "to": "新值", "reason": "模板适配理由"}
  ],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放真正的产出（适配文件、渲染件、模板继承关系、版式策略、逐处适配、批量校验、渲染检查）；`evidence` 是「结论→源材料定位」映射；`changes` 记录每处版式改动；`uncertainty`/`limits` 诚实齐全。**另必须镜像 `case.json` 中 `output_contract` 的全部字段。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 模板损坏/无母版 | 打开报错、无 slide master/layout | `status=unable`，`limits` 写「模板无母版结构」。 |
| 占位符缺失 | 目标版式无对应占位符 | 用文本框兜底并记录，`changes` 写占位符映射；不硬改母版。 |
| 文本溢出 | 渲染后文字出界/被裁 | 拆页/删要点/改短语，重渲染，不缩字号硬塞。 |
| 字体缺失回退 | 导出字体被替换 | 改用可用字体，`limits` 记录替换与影响页。 |
| 图表变形 | 拉伸导致坐标轴/图例失真 | 按容器等比缩放（不拉伸），仍不行则裁切并标「原图引用」。 |
| 图表源文件失效 | 图路径不存在 | 标 `uncertainty`，不放占位图、不凭空生成。 |
| 批量不一致 | 只有前几页套了新模板 | 脚本校验母版/字体/颜色一致性，未套页重做。 |
| 导出与 pptx 不一致 | 字体替换/图片丢失/备注错位 | 逐页核对并记录差异，必要时重渲染。 |
| 渲染工具不可用 | office_render/soffice 均失败 | 保留 pptx 与脚本校验，`partial` + `limits`「视觉检查未完成」。 |
| 占位符类型写错 | 标题写进 BODY、正文写进 TITLE | 回模板按 `PP_PLACEHOLDER_TYPE` 决策表重写；仍无对应占位符才用文本框兜底并记录。 |
| 数字/单位/方法名被改动 | 适配稿页内事实与源稿不符 | 版式适配不触碰事实，以源稿为准还原，`changes` 记录；无法确认标 `uncertainty`。 |
| 渲染降级（无 soffice） | render 子命令 status=degraded | 走 office_render/office_convert 出预览；仍无预览 `partial` + `limits`。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`，不覆盖源稿与模板（另存 `adapted.pptx`）。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/case.json` 指向 `/input/source.pptx`（3 页）与 `/input/template.pptx`，`task.md` 要求「套用模板母版、统一字号/颜色、检查溢出、输出 ppdx + 渲染预览」。

**调用方式**：Agent 触发 `ppt-template-adaptation` → 按第 4 节流程执行 → 产出 `/app/output/result.json` + `adapted.pptx` + `adapted.pdf` + `page_*.png`。

**示意输出片段**（节选，仅演示结构，**不是任何正式案例的答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "adapted_file": "adapted.pptx",
    "render": {"pdf": "adapted.pdf", "png": ["page_01.png"]},
    "template": {"file": "template.pptx", "masters": ["slideMaster1"], "layouts_used": ["Title Slide", "Title and Content"], "inherited": true},
    "layout_policy": {"title": {"font": "Microsoft YaHei", "size": 28, "color": "1F4E79"}, "body": {"font": "Microsoft YaHei", "size": 18, "color": "222222"}},
    "adaptations": [{"slide": 2, "what": "标题字号", "from": "20", "to": "28", "reason": "统一主题标题层级"}],
    "batch_check": "validate_report.json：单母版、字体一致、无溢出",
    "render_check": "渲染核对通过"
  },
  "evidence": [
    {"claim": "第 2 页标题已套用主题版式", "location": "adapted.pptx 第 2 页 · Title and Content", "quote": "研究问题", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [{"from": "标题字号 20", "to": "28", "reason": "统一主题标题层级"}],
  "limits": ""
}
```

> 以上 `case_id`、数值、标题均为**示意**，运行时一律以 `/input` 实际材料为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 已解析模板母版/版式/占位符与源稿现状，未凭文件名臆造。
4. ☐ **母版/版式/占位符真实继承**（内容写入占位符，非文本框覆盖），主题字体/主题色保留。
5. ☐ 字号层级统一；溢出已处置（拆页/删要点/改短语），未缩字号硬塞。
6. ☐ 图表按容器等比缩放未变形，编号与正文引用一致。
7. ☐ 批量一致性校验通过（全册单母版、字体/颜色/页脚一致）。
8. ☐ 可编辑 pptx 已生成；**已产出真实渲染 PDF/PNG 预览**，pptx 与导出一致，差异已记录。
9. ☐ `uncertainty`/`changes`/`limits` 诚实齐全，失败写清原因与人工接管位置。
10. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。

---

## 附：脚本接口

`references/adapt_template.py` 为确定性参考实现，支持模板套用、溢出/批量一致性校验、渲染：

```bash
python adapt_template.py adapt    --template t.pptx --source s.pptx --out o.pptx [--policy policy.json] [--meta meta.json] [--outdir dir]  # 套用+校验+渲染清单+result.json
python adapt_template.py validate --pptx o.pptx --template t.pptx [--outdir dir]     # 母版继承/溢出/字体一致性
python adapt_template.py render   --pptx o.pptx [--outdir dir]                       # soffice 出 PDF；无 soffice 降级 render_report=degraded（exit 0）
python adapt_template.py result   --pptx o.pptx --template t.pptx --result result.json [--render render_report.json] [--meta meta.json]  # 组装并校验 result.json
```

`--meta meta.json` 可带 `case_id`/`evidence`/`uncertainty`/`changes`/`limits`/`output_contract`；`adapt`/`result` 产出 `result.json` 并经 `check_result` 校验（七字段 + evidence 字段 + confidence 枚举）。`policy.json` 字体/颜色策略与校验细节见 `references/workflow.md`。
