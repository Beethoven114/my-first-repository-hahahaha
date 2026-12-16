# 学术汇报演示稿制作详细工作流（references）

本文件是 `SKILL.md` 第 4 节的展开：给出每一步可执行的判定规则、页级大纲模板与渲染核对清单。运行时一律以 `/input` 实际材料为准；本文件提供**默认规则**，材料/工单与之冲突时以材料为准并记录。

---

## A. 主线提取规则（问题 → 方法 → 结果 → 限制）

### A.1 四要素定位

| 要素 | 论文里通常在哪 | 提取成什么 |
|---|---|---|
| 研究问题 | 摘要、Introduction 末段（"we study / we address / gap"） | 一句话：对象 + 缺口 + 目标 |
| 方法 | Methods / 方法 节 | 1~3 条动词短语（用什么、怎么做、关键参数） |
| 结果 | Results、图表题注、Abstract 结论句 | 每条结果挂一张图/表 + 数字 + 页码 |
| 限制 | Discussion / Limitations / 结论末段 | 适用条件、未验证项、可推广边界 |

硬性规则：**结果必须有数字或图/表支撑**；只有文字性断言、无图表无数字的「结果」标 `confidence=low`；「限制」缺失就写 `uncertainty`「论文未报告限制」，不编造。

### A.2 区分主结论与支撑细节

- 主结论 = 论文自身宣称的贡献（摘要/结论里反复出现的那个结论）→ 值得单独占页。
- 支撑细节 = 为主结论服务的对照实验、消融、中间步骤 → 压缩为要点或放备注/备份页。
- 判断标准：删掉这页，主线还讲得通吗？讲得通 → 它是支撑细节，可并入或删。

---

## B. 页级主张与信息分层

### B.1 页角色（role）与职责

| role | 职责 | claim 是否必需 |
|---|---|---|
| title | 标题/作者/单位/场合 | 否 |
| hook | 一句话抛出问题或反直觉点 | 建议 |
| problem | 研究问题与动机 | 是 |
| method | 方法框架与关键步骤 | 是 |
| result | 每个关键结果一页 | 是 |
| limitation | 限制与适用条件 | 是 |
| conclusion | 总结与 takeaway | 是 |
| backup | 附录/被问时补充证据 | 否 |

### B.2 信息密度上限（防堆叠）

- 单页 ≤ 6 条要点（bullets），标题 ≤ 60 字，单条要点 ≤ 96 字，单页主张 1 句。
- 超限处置顺序：① 改写为短语 → ② 拆成两页 → ③ 移入备注/备份页。**禁止缩字号到不可读来硬塞。**

### B.3 改写规则（长句 → 短语，不改事实）

1. 保留原文的**数字、单位、方法名、结论表述**逐字照抄；只把连接词、从句、修饰删成短语。
2. 术语表强制：方法名/指标/缩写首次出现时在备注或页脚给出全称，页面只放缩写的要与论文一致。
3. 数值不取整、不换单位（原文 4.2 就写 4.2，不写「约 4」；原文 mg/L 不写成 μg/mL）。

### B.4 数值/单位/方法名一致性核对表（第二轮）

| 对象 | 允许 | 禁止 | 若必须改动 |
|---|---|---|---|
| 数字 | 逐字照抄有效位（4.2、2.10、0.05） | 取整、改写有效位、「约/大约」 | 回原文复核 + `changes` 记 from→to→reason |
| 单位 | 原单位原大小写（mg/L、mmol/L、°C） | 换单位、丢大小写、丢 ±/°C | 同上 |
| 方法名/术语 | 与论文一致，缩写首次给全称 | 自行改名、混用缩写 | 同上 |
| 结论表述 | 保留限定语（范围/条件/置信度） | 把「in X」扩成普适、把 medium 写成确定 | 同上 |

**改写只改表达（删从句/连词/修饰、长句拆短语），不改事实**；任何一处表达改写都记入 `changes`（`{from: 原段落, to: 页面短语, reason: 信息分层}`）。交付前逐页把页面数字/单位/方法名与原文逐字比对一遍，不一致即改或标 `uncertainty`。

---

## C. 图表引用与证据保留

### C.1 每张图/表必须携带

```json
{"path": "figs/fig3.png", "caption": "Fig 3 题注（照抄原文）", "source_ref": "论文图 3 · 第 5 页"}
```

- `caption` 照抄论文图注（可缩短但编号/单位/关键条件不丢）。
- `source_ref` 回链到「图/表编号 + 页码」；正文引用某图时必须与图注编号一致（防张冠李戴）。

### C.2 哪些图可以重绘、哪些只能引用原图

| 情况 | 处置 |
|---|---|
| 有数据表/可复现数据 | 可重绘，但 `changes` 记录重绘依据与数据来源 |
| 仅位图/示意图/照片 | 只引用原图，标「原图引用」，不重绘、不猜测数据 |
| 图缺失/无法提取 | 标 `uncertainty`，不放占位图、不凭空生成曲线 |

### C.3 证据条目（evidence）

每条：`{claim, location, quote, confidence}`。`location` 精确到「第 X 页 · 段落/图表/公式编号」；`quote` 是原文**简短片段**（不是整段）；`confidence` 分级：原文直引=high、合并/重述=medium、缺失或猜测=low。

### C.4 页级 source_ref 三字段（硬性，第二轮）

每个内容页（除 `title/hook/backup/section/agenda/thankyou`）必须带三字段：

```json
{"source_ref": "论文图 3 · 第 5 页", "source_quote": "2.10", "source_confidence": "high"}
```

- `source_ref` = 页码/图表/章节（可查定位，非「大概」）；`source_quote` = 原文**简短 quote**（不是改写句）；`source_confidence` ∈ `high|medium|low`。
- 缺任一项脚本 `validate` 判失败；缺来源的页显式标「[无来源]」，**不臆造页码**。
- `evidence` 数组（逐条 `claim→location→quote→confidence`）用于更细粒度映射，可与三字段并存；脚本产出 `result.json` 时优先聚 `evidence`，无 `evidence` 时由三字段合成一条。

---

## D. 讲解顺序与备注（speaker note）

每页备注至少四句话：
1. **过渡**：上一页与这一页的关系（"刚才说了问题，现在看方法怎么解决"）。
2. **强调点**：本页听众最该记住的那一个数字/结论。
3. **条件/限制**：这个结论成立的前提、数据范围、置信度。
4. **被问到时**：去看论文哪一页/哪张图/哪个补充材料。

红线：备注**不得**把页面 bullets 逐条重复一遍。

### D.1 结构化四要素（脚本可校验，第二轮）

`speaker_note` 支持两种形式，脚本 `validate` 均校验：

1. **字符串**：自由写，但必须含四要素且不得等于 bullets 拼接（脚本检测「重复页面」）。
2. **对象**（推荐，逐字段校验，缺一判失败）：

```json
{"transition": "上一页→本页关系", "emphasis": "最该记住的数字/结论",
 "conditions": "成立前提/数据范围/caveat", "followup": "被问时看论文第 X 页·图 Y"}
```

---

## E. 模板约束与版面适配

1. 优先用模板的**母版/版式/占位符**（标题占位符、正文占位符、页脚占位符），不新建文本覆盖标题样式。
2. 主题字体/主题色从模板读取；无模板时用默认 16:9 + 固定字号阶梯（标题 28 / 主张 20 / 正文 18 / 图注 12 / 页脚 9）。
3. 长标题/多图/大表：标题过长截断到主张句；多图并排等比缩放；大表只上关键几行并注明「完整表见论文」。
4. 页脚、页码、标题位置、留白在整册保持一致。

---

## F. 导出渲染与可编辑性核对

1. 必出真实预览：`office_render` 逐页 PNG + `office_convert` 出 PDF（或 `soffice --headless --convert-to pdf`）。
2. 逐页核对项：文字溢出/被裁、图片变形或丢失、字体替换、项目符号错乱、备注错位、导出与 pptx 页序一致。
3. 核对结果写进 `render_check`；渲染失败 → `status=partial` + `limits`「视觉检查未完成」，但保留 pptx 与脚本校验结果。
4. 换机/换软件一致性：源文件仍可逐页编辑；导出字体声明与模板一致。
5. **render 降级（明确，不误报）**：`build_deck.py render` 无 soffice 时写 `render_report.json` `{status: degraded, degraded: true, reason}` 并 exit 0，同时提示改用 `office_render`（逐页 PNG）+ `office_convert`（PDF）；仅 soffice 存在但转换失败才 exit 1（`status=failed`）。

---

## G. deck.json 结构（脚本输入）

```json
{
  "case_id": "…",
  "deck_title": "…",
  "meta": {"audience": "expert|general|defense", "time_minutes": 10},
  "slides": [
    {
      "index": 1,
      "role": "title|hook|problem|method|result|limitation|conclusion|backup",
      "title": "页标题",
      "claim": "一句话主张（内容页必需）",
      "bullets": ["支撑要点 1", "支撑要点 2"],
      "figures": [{"path": "figs/fig3.png", "caption": "Fig 3 …", "source_ref": "论文图 3 · 第 5 页"}],
      "speaker_note": "讲稿备注（解释，不重复页面）",
      "evidence": [{"claim": "…", "location": "第 X 页 · 表 1", "quote": "…", "confidence": "high"}]
    }
  ]
}
```

`build_deck.py` 按此结构确定性生成 pptx；`validate` 输出 `validate_report.json`（页数/备注/要点上限/证据缺失/溢出估算/主线覆盖）。

---

## H. result.json 字段与 output_contract 镜像

1. `case_id` 来自 `case.json`。
2. **先读 `case.json` 的 `output_contract`，把其全部字段原样镜像进 `result.json`**（字段名、类型、结构都保持一致），再叠加本 Skill 的 `main_result`/`evidence`/`uncertainty`/`changes`/`limits`。
3. 缺失 `output_contract` 时，以本 Skill 的 `main_result` 结构为准，并在 `limits` 注明「case.json 未提供 output_contract，按本 Skill 默认结构输出」。

---

## I. 按听众/时长/固定页数选页 + 全来源与不确定（隐藏案例关键）

隐藏案例是「母版/版式驱动模板 + 固定听众/时长/页数 + 全来源与不确定规则」。本 Skill 必须写清：按听众/时长选上页信息、保留来源与标注不确定、处理固定页数约束与溢出。以下为硬性规则。

### I.1 听众画像 → 信息侧重 / 术语粒度 / 单页要点上限

| 听众 | 信息侧重 | 术语粒度 | 单页要点上限 |
|---|---|---|---|
| 导师/评审（defense） | 方法正确性、结果边界、可核验性 | 中 | 5 |
| 同行专家（expert） | 技术细节、对照/消融 | 细 | 6 |
| 普通听众（general） | 直观结论、少术语 | 粗 | 4 |

### I.2 时长 → 页数预算（默认，可被 case.json 覆盖）

| 时长 | 页数预算 |
|---|---|
| 10 分钟 | 6–8 页 |
| 15 分钟 | 10–12 页 |
| 20 分钟 | 14–16 页 |

### I.3 固定页数约束（case.json 给定「精确页数」而非「上限」时）

1. 先按主线排「必选页」：`title + problem + method + 每个主结论(result) + limitation + conclusion`。
2. **必选页 > 固定页数**：合并同 role 页（多 result 合并为一页多要点/多图并列）、limitation 并入 conclusion、支撑细节全部移入 backup；**丢主线即失败**——宁可 `partial` 也不硬删必选页。
3. **必选页 < 固定页数**：用 backup/支撑细节页（对照、消融、方法补充、被问时证据）填满，每页仍一主张、有来源。
4. **保留优先级**（固定页数时按此删/留）：主结论页 > 方法页 > 问题页 > 限制页 > 支撑细节页；同 role 内按「论文强调程度」排序。
5. 固定页数与时长预算冲突时，**固定页数为硬约束**，时长预算降级为「每页讲解时间估算」并记录取舍。

### I.4 固定页数下的溢出处置（不可靠拆页）

- 固定页数时**不能靠拆页**解决溢出（拆页破坏固定页数）。处置顺序：① 删次要要点 → ② 改短语 → ③ 移入备注/backup；仍放不下 → 标 `partial` 并写清取舍，**禁止缩字号到不可读硬塞**。

### I.5 全来源与页级不确定

1. **全来源（硬性）**：除 title/hook 外，每个内容页必须至少一条 `source_ref`（论文图/表/章节/页码）；页脚证据回链「location | quote」非空；无来源的内容页判不合格。
2. **页级不确定**：`confidence` 在页级体现；`uncertainty` 按「页号 + 事项」记录（如 `{"slide": 4, "item": "图 3 为位图未重绘", "reason": "仅原图引用"}`），不只写全局。
3. **页内标注**：low/medium 结论在页面显式标「[未验证]」「[OCR 不确定]」「[材料冲突]」；high 直引可不标注。

---

## J. result.json 脚本产出与校验（第二轮）

`build_deck.py build` 与 `build_deck.py result` 均产出并校验 `result.json`：

1. **七字段**：`case_id`（来自 deck/meta）、`status`（success/partial/unable/refused）、`main_result`（deck_file/outline/render/render_check）、`evidence`（逐页聚合，无 evidence 时由 source_ref 三字段合成）、`uncertainty`/`changes`/`limits`（来自 deck.meta 或 `--meta meta.json`）。
2. **status 推导**：无页=unable；`validate` 有 issues 或 render 降级=partial；否则 success。
3. **output_contract 镜像**：deck.meta 或 meta.json 提供 `output_contract` 时，其字段名 `setdefault` 进 result.json（值为待填）。
4. **check_result 校验**：七字段齐全、status 枚举、case_id 非空、evidence 逐条 claim/location/quote/confidence 齐全且 confidence 枚举、uncertainty/changes 为 list、limits 为 string；不合规即列 issues。
