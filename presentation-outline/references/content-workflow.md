# 学术汇报内容组织详细工作流（references）

本文件是 `SKILL.md` 第 4 节的展开：给出主线提取、页级主张、证据回链、讲稿备注、问答准备、听众/时长/页数适配的判定规则与 outline.json 结构。运行时一律以 `/input` 实际材料为准；本文件提供**默认规则**，材料/任务与之冲突时以输入为准并记录。

---

## A. 主线提取规则（问题 → 方法 → 结果 → 限制）

| 要素 | 论文里通常在哪 | 提取成什么 |
|---|---|---|
| 研究问题 | 摘要、Introduction 末段（we study / gap） | 一句话：对象 + 缺口 + 目标 |
| 方法 | Methods 节 | 1~3 条动词短语 |
| 结果 | Results、图表题注、Abstract 结论句 | 每条结果挂图/表 + 数字 + 页码 |
| 限制 | Discussion / Limitations / 结论末段 | 适用条件、未验证项、边界 |

硬性规则：结果必须有数字或图/表支撑；只有文字断言无数字的「结果」标 `confidence=low`；「限制」缺失写 `uncertainty`「论文未报告限制」，不编造。

### A.1 主结论 vs 支撑细节

主结论 = 论文自身宣称的贡献 → 单独占页；支撑细节 = 对照/消融/中间步骤 → 压缩为要点或移备注/备份页。判断：删掉这页主线还讲得通吗？

---

## B. 页级主张与信息分层

### B.1 页角色（role）

| role | 职责 | claim 是否必需 |
|---|---|---|
| title | 标题/作者/单位/场合 | 否 |
| hook | 一句话抛出问题 | 建议 |
| problem | 研究问题与动机 | 是 |
| method | 方法框架与关键步骤 | 是 |
| result | 每个关键结果一页 | 是 |
| limitation | 限制与适用条件 | 是 |
| conclusion | 总结 takeaway | 是 |
| backup | 附录/被问时补充 | 否 |

### B.2 信息密度上限

单页 ≤6 要点、标题 ≤60 字、单条要点 ≤96 字、单页主张 1 句。超限处置：改写短语 → 拆两页 → 移备注/备份，禁止缩字号硬塞。

### B.3 改写规则（长句→短语，不改事实）

保留数字/单位/方法名/结论表述逐字照抄；只删连接词/从句/修饰。数值不取整、不换单位、结论限定语不丢。每处改写记 `changes`（from→to→reason）。

---

## C. 图表引用与证据回链

### C.1 每张图/表必须携带

```json
{"path": "figs/fig3.png", "caption": "Fig 3 题注（照抄）", "source_ref": "论文图 3 · 第 5 页"}
```

正文引用某图时与图注编号一致（防张冠李戴）。

### C.2 重绘 vs 原图引用

有数据表 → 可重绘（记 `changes` 与数据来源）；仅位图/示意图 → 只引用原图标「原图引用」；缺失 → 标 `uncertainty`，不凭空生成。

### C.3 页级 source_ref 三字段（硬性）

内容页（非 title/hook/backup/section/agenda/thankyou）必须带：

```json
{"source_ref": "论文图 3 · 第 5 页", "source_quote": "2.10", "source_confidence": "high"}
```

缺任一项 `validate` 判失败；缺来源页标「[无来源]」，不臆造页码。

### C.4 evidence 条目

每条 `{claim, location, quote, confidence}`；`location` 精确到页码/图表/公式编号；`confidence`：原文直引=high、合并/重述=medium、猜测/缺失=low。

---

## D. 讲解顺序与讲稿备注

### D.1 讲解顺序

默认叙事弧：hook → problem → method → result（先主结论后支撑）→ limitation → conclusion。不按论文章节顺序搬运。

### D.2 讲稿备注四要素（结构化对象）

```json
{"transition": "上一页→本页关系", "emphasis": "最该记住的数字/结论",
 "conditions": "成立前提/数据范围/caveat", "followup": "被问时看论文第 X 页·图 Y"}
```

红线：备注不得把页面 bullets 逐条重复；四要素逐字段非空（不适用写「无」）。

---

## E. 问答准备（四类追问）

| 追问类型 | 预判方向 | 示例 |
|---|---|---|
| mechanism（机制） | 为什么有效、原理 | 「组件 B 为何有效？」 |
| data（数据） | 样本量、口径、统计 | 「数据规模多大？缺失如何处理？」 |
| control（对照） | 与基线/消融比 | 「与基线比如何？」 |
| limitation（局限） | 可推广性、边界 | 「能否推广到其他任务？」 |

每条：`{topic, question, answer, source_ref, backup_slide, confidence}`。答案不得超出原材料（超出标 low）；`validate` 检查四类覆盖，缺类告警。

---

## F. 听众 / 时长 / 固定页数适配

| 听众 | 信息侧重 | 术语粒度 | 单页要点上限 |
|---|---|---|---|
| 导师/评审（defense） | 方法正确性、结果边界、可核验性 | 中 | 5 |
| 同行（expert） | 技术细节、对照/消融 | 细 | 6 |
| 普通听众（general） | 直观结论、少术语 | 粗 | 4 |

| 时长 | 页数预算 |
|---|---|
| 10 分钟 | 6–8 页 |
| 15 分钟 | 10–12 页 |
| 20 分钟 | 14–16 页 |

固定页数（精确页数）时：先排必选页（title+problem+method+每主结论+limitation+conclusion）；必选页 > 固定页数 → 合并同 role、limitation 并 conclusion、支撑细节移 backup，丢主线即失败；必选页 < 固定页数 → 用 backup/支撑页填满；保留优先级：主结论 > 方法 > 问题 > 限制 > 支撑细节。

---

## G. outline.json 结构（脚本输入）

```json
{
  "case_id": "…", "deck_title": "…",
  "meta": {"audience": "defense|expert|general", "time_minutes": 10, "page_count": 8},
  "mainline": {"question": "…", "method": ["…"],
               "results": [{"fig": "Fig 3", "finding": "…", "source_ref": "…"}],
               "limitations": ["…"]},
  "slides": [
    {"index": 1, "role": "result", "title": "…", "claim": "…", "bullets": ["…"],
     "figures": [{"path": "…", "caption": "…", "source_ref": "…"}],
     "speaker_note": {"transition": "…", "emphasis": "…", "conditions": "…", "followup": "…"},
     "source_ref": "…", "source_quote": "…", "source_confidence": "high",
     "evidence": [{"claim": "…", "location": "…", "quote": "…", "confidence": "high"}]}
  ],
  "qa": [{"topic": "mechanism", "question": "…", "answer": "…", "source_ref": "…", "backup_slide": 5, "confidence": "high"}],
  "uncertainty": [], "changes": [], "limits": ""
}
```

`build_outline.py` 按此结构确定性生成 pptx + 校验；`validate` 输出 `validate_report.json`（主线/页级/证据/备注/问答/预算）。
