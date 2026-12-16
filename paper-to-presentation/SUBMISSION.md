# SUBMISSION — paper-to-presentation（论文转学术 PPT）

## 好任务

论文是连续的叙述：一个问题、一套方法、若干组证据、一段讨论，读者可以来回翻页。学术 PPT 是页级的离散表达：一页一个主张，主张背后要挂着论文里的某张图、某张表或某段结论。这两者之间的转换不是「把段落切成行」，而是一次结构重写。

现有 Agent/工具最常见的失败不是「生成不出幻灯片」，而是生成了看起来像 PPT、却进不了真实科研流程的产物：把摘要和正文段落按顺序贴进页面，主线丢失；图表编号与正文引用错位，讲到第三页引用的其实是张不存在的图；示意图被当实验数据，数值与单位在搬运中被改写；长句溢出页面或缩成看不清的字号；讲解备注要么缺失、要么把页面文字重复一遍；导出后字体被替换、版面崩坏。

因此，把「论文→主线→页结构→证据→可讲解演示」这条链路做成一个**可被 Agent 调用、可独立复跑、可逐页核对**的 Skill，是一个真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`paper-to-presentation`，由 `SKILL.md`（本体）+ `references/`（详细工作流、质量自检清单、确定性参考脚本 `build_deck.py`）组成。

**关键流程**：① 读论文与约束，提取论文自身贡献（问题/方法/结果/限制）；② **重组叙事**（叙事弧 `问题→方法→结果→限制→结论`，不按论文章节逐节压缩）；③ **按听众与时长选页**（导师/评审/同行/普通听众不同取舍，10/15/20 分钟不同页数预算）；④ **页级证据回链**（每页回到论文图/表/公式编号或原句，防引用错位）；⑤ 生成**讲解备注**（解释条件/限制，不重复页面）；⑥ 生成可编辑 pptx + **真实渲染 PDF/PNG 预览**并逐页核对；⑦ 写 result.json。

**输入**：`/input/case.json`、`/input/task.md`、论文 PDF/文本、图表图片、可选模板。
**输出**：`/app/output/result.json`（含 `case_id` 与 `output_contract` 全部字段）+ `slides.pptx` + `slides.pdf` + `page_*.png` + `deck.json` + `speaker_notes.md` + `evidence_map.json` + `validate_report.json`。

**适用条件**：有文字层论文 + 明确听众/时长/页数约束的转 PPT 任务。**不适用**：加密/扫描件无文字层且 OCR 不可用、材料缺失、渲染工具不可用（如实标 `unable`/`partial`）。

**关键红线**：不编造论文没有的图表/数据/数值；页面引用编号必须与论文一致；「无法判断」不写成事实。

## 好效果

**相比基础 Agent 的增益（可验证）**：
- **叙事重组**：基础 Agent 逐节压缩贴段落；本 Skill 强制叙事弧并让脚本校验「结果页不得在方法页之前、method/result/limitation 角色覆盖」，避免主线丢失。
- **选页**：基础 Agent 无取舍、页数失控；本 Skill 按听众/时长给出页数与单页要点预算，超限告警并记录取舍。
- **证据回链**：基础 Agent 引用错位、数值改写；本 Skill 每页回链论文图/表/公式编号与**原句**，数值单位逐字照抄，防张冠李戴。
- **讲稿备注**：基础 Agent 备注缺失或重复页面；本 Skill 备注含过渡/强调点/条件限制/被问时定位，解释而非重复。
- **渲染一致性**：基础 Agent 交付后版面崩坏无预警；本 Skill 强制真实 PDF/PNG 预览并逐页核对，失败如实标 `partial`。
- **可复跑**：`build_deck.py` 确定性实现，内置叙事弧与预算校验，输出 `validate_report.json`/`render_manifest.json` 供他人复跑核对。

**验证方式**：`references/build_deck.py` 已本地实测通过（生成 pptx、检测「要点超限 + 听众预算超限」告警、叙事弧校验通过、页级 source_ref/quote/confidence + 备注四要素校验），`build`/`result` 产出并校验 result.json（七字段 + evidence 字段 + confidence 枚举），`render` 无 soffice 时降级 render_report `status=degraded`（exit 0）；详见脚本 `build`/`validate`/`render`/`result` 四个子命令。
