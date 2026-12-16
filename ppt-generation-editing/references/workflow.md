# 学术 PPT 生成与编辑详细工作流（references）

本文件是 `SKILL.md` 第 4 节的展开：给出页面生成、内容编辑、图表插入、版本迭代的可执行规则与模板。运行时一律以 `/input` 实际材料为准；本文件提供**默认规则**。

---

## A. 页面生成规则（一页一主张）

### A.1 页角色与主张

| role | 职责 | claim 是否必需 |
|---|---|---|
| title | 标题/作者/单位/场合 | 否 |
| problem | 研究问题与动机 | 是 |
| method | 方法框架与关键步骤 | 是 |
| result | 每个主结论一页 | 是 |
| limitation | 限制与适用条件 | 是 |
| conclusion | 总结与 takeaway | 是 |
| section/agenda/backup | 分节/目录/附录 | 否 |

硬性规则：内容页（problem/method/result/limitation/conclusion）**必须**有且仅有一句 claim；脚本 `validate` 对「内容页缺 claim」直接判失败。

### A.2 信息密度上限

- 单页 ≤6 要点、标题 ≤60 字、要点 ≤96 字；超限拆分页面或改短语，不缩字号硬塞。

### A.3 术语符号一致性

- 方法名/指标/缩写与论文一致；缩写首次出现给全称；数值/单位逐字照抄（不取整、不换单位）。
- **改写只改表达不改事实**：删从句/连词/修饰、长句拆短语可以，改数字/单位/方法名/结论表述不行；每处表达改写记 `changes`（from→to→reason）。
- 一致性核对：数字逐字照抄有效位（4.2、2.10，不写「约 4」）；单位原大小写（mg/L、°C，不换单位、不丢 ±/°C）；方法名/术语与论文一致；结论表述保留限定语（范围/条件/置信度）。交付前逐页与原文逐字比对。

---

## B. 内容编辑规则

### B.1 编辑操作类型

| 操作 | 含义 | 记录 |
|---|---|---|
| set | 改 title/claim/speaker_note | from→to→reason |
| replace_text | 页面文本子串替换 | from→to→hits→reason |
| append_bullet | 追加要点 | from=null→to→reason |
| remove_bullet | 删除要点 | from→to=null→reason |
| set_figure | 替换图表 path/caption/source_ref | from→to→reason |
| reorder | 重排页序（1..N 的排列） | from→to→reason |

### B.2 压缩/扩写/换受众/换语言

- **压缩**：删从句/修饰，保留数字/单位/方法名/结论表述。
- **扩写**：只补论文里有的细节，来源写进 `evidence`，不引入新事实。
- **换受众**：改术语粒度与信息量，结论不变（导师突出方法与边界、同行多细节、普通听众少术语）。
- **换语言**：术语符号与论文对齐，数值单位不随翻译改变。

### B.3 编辑纪律（防改坏全册）

- 只改当前页/当前字段，不直接改母版；编辑后重新打开校验全册未变。
- 每次编辑写 `change_log`，生成新版本 `deck.vNNN.json`，历史版本保留。

---

## C. 图表插入与核对

| 情况 | 处置 |
|---|---|
| 有数据表/可复现数据 | 可重绘，`changes` 记录数据来源 |
| 仅位图/示意图/照片 | 只标「原图引用」，不重绘、不猜测数据 |
| 图缺失/无法提取 | 标 `uncertainty`，不放占位图、不凭空生成 |

每张图：`{path, caption(照抄图注), source_ref(图/表编号+页码)}`；页面引用编号必须在论文里真实存在，图注与正文引用一致。

---

## D. 版本迭代与回退

1. 版本命名：`deck.json`（当前）、`deck.v1.json`、`deck.v2.json`…（历史）。
2. `change_log.json` 逐条记录 op/slide/field/from/to/reason，形成逐页 diff。
3. **回退**：从历史版本重放，或按 change_log 逆向撤销；回退后重生成 pptx 并重渲染。
4. 交付版明确标注；历史版本不删，保证可回到任意版本。

---

## E. deck.json 与 edits.json 结构（脚本输入）

### E.1 deck.json

```json
{
  "case_id": "…",
  "slides": [
    {
      "index": 1,
      "role": "title|problem|method|result|limitation|conclusion|backup",
      "title": "页标题",
      "claim": "一句话主张（内容页必需）",
      "source_ref": "论文图 3 · 第 5 页",          // 内容页必需：页码/图表/章节
      "source_quote": "2.10",                        // 内容页必需：原文简短 quote
      "source_confidence": "high",                   // 内容页必需：high|medium|low
      "bullets": ["支撑要点"],
      "figures": [{"path": "figs/fig3.png", "caption": "Fig 3 …", "source_ref": "论文图 3 · 第 5 页"}],
      "speaker_note": {"transition": "…", "emphasis": "…", "conditions": "…", "followup": "…"},
      "evidence": [{"claim": "…", "location": "第 X 页 · 表 1", "quote": "…", "confidence": "high"}]
    }
  ]
}
```

### E.2 edits.json

```json
{
  "ops": [
    {"op": "replace_text", "slide": 2, "from": "2.1", "to": "2.10", "reason": "补全有效位与原文一致"},
    {"op": "set", "slide": 3, "field": "claim", "value": "提出方法 A", "reason": "补一页一主张"},
    {"op": "append_bullet", "slide": 3, "value": "步骤二", "reason": "补方法要点"},
    {"op": "reorder", "order": [1, 3, 2], "reason": "结果页提前到方法页后"}
  ]
}
```

`build_deck.py edit` 应用这些操作，输出新版本 + `change_log.json`。

---

## F. 渲染核对

1. 必出真实预览：`office_render` 逐页 PNG + `office_convert` 出 PDF（或 soffice）。
2. 逐页核对：溢出/裁切、图表变形、字体替换、页序一致、编辑后全册未变样。
3. 渲染失败 → `partial` + `limits`「视觉检查未完成」，保留 pptx 与脚本校验。
4. **render 降级（明确不误报）**：`build_deck.py render` 无 soffice 时写 `render_report.json` `{status: degraded, degraded: true, reason}` 并 exit 0，提示改用 `office_render`+`office_convert`；仅 soffice 存在但转换失败才 exit 1（`status=failed`）。

---

## G. 论文主线提取（六类要素之主线）

生成/编辑前先锁定主线，避免「把段落贴进页面」：

| 要素 | 论文里通常在哪 | 提取成什么 |
|---|---|---|
| 研究问题 | 摘要、Introduction 末段 | 一句话：对象 + 缺口 + 目标 |
| 方法 | Methods | 1~3 条动词短语（用什么、怎么做、关键参数） |
| 结果 | Results、图表题注 | 每条结果挂图/表 + 数字 + 页码 |
| 限制 | Discussion/Limitations/结论末段 | 适用条件、未验证项、可推广边界 |

硬性规则：结果必须有数字或图/表支撑；只有文字断言无图表数字的结果标 `confidence=low`；限制缺失写 `uncertainty`「论文未报告限制」，不编造。

区分主结论与支撑细节：主结论（摘要/结论反复出现的宣称）单独占页；支撑细节（对照/消融/中间步骤）要点化或进备份页。判据：删掉这页主线还讲得通吗？

---

## H. 按听众/时长/固定页数选页（隐藏案例关键）

| 听众 | 信息侧重 | 术语粒度 | 单页要点上限 |
|---|---|---|---|
| 导师/评审（defense） | 方法正确性、结果边界、可核验性 | 中 | 5 |
| 同行专家（expert） | 技术细节、对照/消融 | 细 | 6 |
| 普通听众（general） | 直观结论、少术语 | 粗 | 4 |

时长→页数预算（默认）：10min~6-8 页、15min~10-12 页、20min~14-16 页。

**固定页数（case.json 给精确页数）**：
1. 先排必选页（title + problem + method + 每个主结论 + limitation + conclusion）。
2. 必选页 > 固定页数 → 合并同 role / limitation 并入 conclusion / 支撑细节进 backup；**丢主线即失败**，宁可 `partial` 也不硬删必选页。
3. 必选页 < 固定页数 → 用 backup/支撑细节页填满，每页仍一主张、有来源。
4. 保留优先级：主结论 > 方法 > 问题 > 限制 > 支撑细节；同 role 内按论文强调程度排序。
5. 固定页数下溢出**不靠拆页**，按「删次要要点 → 改短语 → 移备注」处置；仍放不下标 `partial`，禁止缩字号硬塞。

**全来源与页级不确定**：除 title/hook/backup 外每个内容页**三字段齐备** `source_ref`（页码/图表/章节）+ `source_quote`（原文 quote）+ `source_confidence`（high|medium|low），脚本缺一判失败；缺来源页标「[无来源]」不臆造。`uncertainty` 按「页号+事项」记录；low/medium 结论页面显式标「[未验证]/[OCR 不确定]/[材料冲突]」。

---

## I. 讲解备注（四要素，不重复页面）

每页备注四要素（红线：不重复页面 bullets）：
1. **过渡**：上一页→本页的关系。
2. **强调点**：本页最该记住的一个数字/结论。
3. **条件/限制**：结论成立前提、数据范围、caveat。
4. **被问时**：去看论文哪页/哪图/哪个补充材料。

**结构化形式（脚本逐字段校验）**：`speaker_note` 可用对象 `{"transition","emphasis","conditions","followup"}`，脚本 `validate` 逐字段查非空，缺一判失败；字符串形式脚本检测「是否等于 bullets 拼接（重复页面）」。

---

## J. 模板约束（生成与编辑都适用）

1. 有模板优先写母版/版式/占位符，继承主题字体/主题色；占位符缺失才用文本框兜底并记录。
2. 字号层级默认：标题 28 / 主张 20 / 正文 18 / 图注 12 / 页脚 9；主题色与强调色取自模板。
3. 长标题截断到主张句或分两级；多图并排等比缩放（坐标轴/图例可读）；大表只上关键行并注明「完整表见论文」。
4. 编辑只改当前页/字段，不直接改母版；改后重开校验全册未变。

---

## K. result.json 脚本产出与校验（第二轮）

`build_deck.py build` 与 `build_deck.py result` 均产出并校验 `result.json`：

1. **七字段**：`case_id`（deck/meta）、`status`（success/partial/unable/refused）、`main_result`（deck_file/outline/render/render_check）、`evidence`（逐页聚合，无 evidence 由 source_ref 三字段合成）、`uncertainty`/`changes`/`limits`（deck.meta 或 `--meta meta.json`）。
2. **status 推导**：无页=unable；`validate` 有 issues 或 render 降级=partial；否则 success。
3. **output_contract 镜像**：deck.meta/meta.json 提供 `output_contract` 时其字段名 `setdefault` 进 result.json。
4. **check_result 校验**：七字段齐全、status/confidence 枚举、case_id 非空、evidence 逐条 claim/location/quote/confidence、uncertainty/changes 为 list、limits 为 string。
5. `edit` 只出 `change_log` + 新版本 deck，之后须重跑 `build`/`result` 再生成 pptx + result.json。
