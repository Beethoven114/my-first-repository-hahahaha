# 论文转学术 PPT 详细工作流（references）

本文件是 `SKILL.md` 第 4 节的展开：给出「重组叙事」「按听众/时长选页」「证据回链」「讲解备注」的可执行规则与模板。运行时一律以 `/input` 实际论文与约束为准；本文件提供**默认规则**，冲突时以 case.json 为准并记录。

---

## A. 重组叙事规则（区别于逐节压缩）

### A.1 逐节压缩 vs 重组叙事（反例→正例）

| 论文章节 | 逐节压缩（错） | 重组叙事（对） |
|---|---|---|
| Abstract | 整段贴进第 1 页 | 拆成「问题句」进 problem 页 +「结论句」进 conclusion 页 |
| Introduction | 每段一页 | 只取「缺口 + 目标」成 problem 页 |
| Methods | 全部步骤贴入 | 压成 1~3 条动词短语进 method 页 |
| Results | 每个小节一页 | 每个「主结论」一页，支撑细节进要点/备注 |
| Discussion | 整段贴入 | 拆成「限制」页 + 「结论」页 |

### A.2 叙事弧（默认，页角色）

```
title(标题) → hook(抛出问题) → problem(缺口+目标) → method(做法)
→ result(每个主结论一页) → limitation(条件/未验证) → conclusion(takeaway)
```

硬性规则：**结果页不得出现在方法页之前**；`result` 页必须挂图/表或数字；`limitation` 缺失时写 `uncertainty`「论文未报告限制」。

### A.3 主结论 vs 支撑细节

- 主结论 = 摘要/结论反复出现的那个宣称 → 单独占页。
- 支撑细节 = 对照实验/消融/中间步骤 → 要点化或进备份页。
- 判据：删掉这页，主线还讲得通吗？讲得通 → 支撑细节。

---

## B. 按听众与时长选页

### B.1 听众画像

| 听众 | 信息侧重 | 术语粒度 | 单页要点上限 |
|---|---|---|---|
| 导师/评审 | 方法正确性、结果边界、可核验性 | 中 | 5 |
| 同行专家 | 技术细节、对照实验 | 细 | 6 |
| 普通听众 | 直观结论、少术语 | 粗 | 4 |

### B.2 时长预算（默认，可被 case.json 覆盖）

| 时长 | 页数预算 | 备注 |
|---|---|---|
| 10 分钟 | ~6-8 页 | 结果只上主结论，方法压到 1-2 条 |
| 15 分钟 | ~10-12 页 | 可多上 1-2 个对照结果 |
| 20 分钟 | ~14-16 页 | 可加技术细节与限制展开 |

超预算处置：删次要页 → 合并支撑细节 → 移入备份页，`changes` 记录取舍理由。

### B.3 固定页数约束（case.json 给定「精确页数」而非「上限」时）

1. 先按叙事弧排「必选页」：`title + problem + method + 每个主结论(result) + limitation + conclusion`。
2. **必选页 > 固定页数**：合并同 role 页（多 result 合并为一页多要点/多图并列）、limitation 并入 conclusion、支撑细节移入 backup；**丢主线即失败**——宁可 `partial` 也不硬删必选页。
3. **必选页 < 固定页数**：用 backup/支撑细节页填满，每页仍一主张、有来源。
4. **保留优先级**：主结论页 > 方法页 > 问题页 > 限制页 > 支撑细节页；同 role 内按「论文强调程度」排序。
5. 固定页数与时长预算冲突时，**固定页数为硬约束**，时长预算降级为「每页讲解时间估算」并记录取舍。
6. **固定页数下溢出**：不可靠拆页解决（会破坏固定页数），按「删次要要点 → 改短语 → 移入备注」处置；仍放不下标 `partial`，禁止缩字号硬塞。

---

## C. 页级证据回链（核心）

### C.1 回链格式

每条结论一条：`{claim, location, quote, confidence}`。`location` = 「第 X 页 · 图/表/公式编号」；`quote` = 论文**原句**（不是改写句）；`confidence` = high（原文直引）/ medium（合并重述）/ low（缺失或猜测）。

### C.2 防引用错位

1. 页面引用的每个图/表/公式编号，必须在论文里真实存在（先列论文的图/表清单，再引用）。
2. 图注与正文引用一致（正文说「Fig 3 显示…」，页面就挂 Fig 3，不张冠李戴）。
3. 示意图/位图/照片：只标「原图引用」，不当实验数据，不重绘、不凭空生成曲线。

### C.3 数值与单位（红线）

- 数字、单位、方法名、结论表述**逐字照抄原文**；不取整（4.2 不写「约 4」）、不换单位（mg/L 不写 μg/mL）、不改写（"improved" 不写成 "大幅提升"）。
- 缩写首次出现给全称，页面只放缩写时与论文一致。
- **改写只改表达不改事实**：删从句/连词/修饰、长句拆短语可以，改数字/单位/方法名/结论表述不行；每处表达改写记 `changes`（from→to→reason）。
- 交付前逐页把页面数字/单位/方法名与论文原句逐字比对，不一致即改或标 `uncertainty`（核对表见下表）。

| 对象 | 允许 | 禁止 |
|---|---|---|
| 数字 | 逐字照抄有效位（4.2、2.10） | 取整、改写有效位、「约/大约」 |
| 单位 | 原单位原大小写（mg/L、°C） | 换单位、丢大小写、丢 ±/°C |
| 方法名/术语 | 与论文一致，缩写首现全称 | 自行改名、混用缩写 |
| 结论表述 | 保留限定语（范围/条件/置信度） | 把「in X」扩成普适、把 medium 写成确定 |

### C.4 全来源与页级不确定（隐藏案例关键）

1. **页级 source_ref 三字段（硬性）**：除 title/hook/backup 外，每个内容页必须同时带 `source_ref`（论文图/表/章节/页码）、`source_quote`（论文**原句**简短 quote）、`source_confidence`（high|medium|low）三字段；脚本 `validate` 缺一判失败。缺来源的页显式标「[无来源]」，不臆造页码。
2. **页级不确定**：`confidence` 在页级体现；`uncertainty` 按「页号 + 事项」记录（如 `{"slide": 4, "item": "图 3 为位图未重绘", "reason": "仅原图引用"}`），不只写全局。
3. **页内标注**：low/medium 结论在页面显式标「[未验证]」「[OCR 不确定]」「[材料冲突]」；high 直引可不标注。

---

## D. 讲解备注（解释条件与限制）

每页备注四要素（红线：不重复页面 bullets）：
1. **过渡**：上一页→本页的关系。
2. **强调点**：本页最该记住的一个数字/结论。
3. **条件/限制**：结论成立的前提、数据范围、置信度、caveat。
4. **被问到时**：去看论文哪页/哪图/哪个补充材料。

**结构化形式（脚本逐字段校验）**：`speaker_note` 可用对象 `{"transition","emphasis","conditions","followup"}`，脚本 `validate` 逐字段查非空，缺一判失败；用字符串时脚本检测「是否等于 bullets 拼接（重复页面）」。

---

## E. deck.json 结构（脚本输入）

```json
{
  "case_id": "…",
  "deck_title": "…",
  "meta": {"audience": "expert|general|defense", "time_minutes": 15},
  "slides": [
    {
      "index": 1,
      "role": "title|hook|problem|method|result|limitation|conclusion|backup",
      "title": "页标题",
      "claim": "一句话主张（内容页必需）",
      "bullets": ["支撑要点 1"],
      "figures": [{"path": "figs/fig3.png", "caption": "Fig 3 …", "source_ref": "论文图 3 · 第 5 页"}],
      "speaker_note": "讲稿备注（解释条件限制，不重复页面）",
      "evidence": [{"claim": "…", "location": "第 X 页 · 表 1", "quote": "论文原句", "confidence": "high"}]
    }
  ]
}
```

`build_deck.py` 会校验：页数/备注/要点上限/证据缺失/溢出估算 + **叙事弧角色覆盖** + **听众/时长/固定页数预算**（`meta.audience`/`time_minutes`/`page_count`）。

---

## F. 渲染核对

1. 必出真实预览：`office_render` 逐页 PNG + `office_convert` 出 PDF（或 soffice）。
2. 逐页核对：溢出/裁切、图表变形、字体替换、项目符号、页序一致、导出与 pptx 一致。
3. 渲染失败 → `partial` + `limits`「视觉检查未完成」，保留 pptx 与脚本校验结果。
4. **render 降级（明确不误报）**：`build_deck.py render` 无 soffice 时写 `render_report.json` `{status: degraded, degraded: true, reason}` 并 exit 0，提示改用 `office_render`+`office_convert`；仅 soffice 存在但转换失败才 exit 1（`status=failed`）。

---

## G. 模板约束与版面适配（六类要素之模板约束）

隐藏案例为「母版/版式驱动模板」：论文转 PPT 仍须在给定模板内成稿。规则：

1. **优先用模板母版/版式/占位符**：标题写标题占位符、正文写正文占位符、页脚写页脚占位符；不新建文本框覆盖标题样式；占位符缺失才用文本框兜底并记录。
2. **主题字体/主题色继承模板**：字号层级默认 标题 28 / 主张 20 / 正文 18 / 图注 12 / 页脚 9；主题色与强调色取自模板。
3. **长标题/多图/大表适配**：长标题截断到主张句或分两级；多图并排等比缩放、坐标轴/图例可读；大表只上关键行并注明「完整表见论文」。
4. **页脚/页码/标题位置/留白整册一致**；页码/日期占位符按模板规则填充。
5. 套用模板后**逐页核对**：内容仍在正确占位符、主题未被源稿旧样式覆盖、无溢出。

---

## H. result.json 脚本产出与校验（第二轮）

`build_deck.py build` 与 `build_deck.py result` 均产出并校验 `result.json`：

1. **七字段**：`case_id`（deck/meta）、`status`（success/partial/unable/refused）、`main_result`（deck_file/audience/time_minutes/outline/render/render_check）、`evidence`（逐页聚合，无 evidence 由 source_ref 三字段合成）、`uncertainty`/`changes`/`limits`（deck.meta 或 `--meta meta.json`）。
2. **status 推导**：无页=unable；`validate` 有 issues 或 render 降级=partial；否则 success。
3. **output_contract 镜像**：deck.meta/meta.json 提供 `output_contract` 时其字段名 `setdefault` 进 result.json。
4. **check_result 校验**：七字段齐全、status/confidence 枚举、case_id 非空、evidence 逐条 claim/location/quote/confidence、uncertainty/changes 为 list、limits 为 string。
