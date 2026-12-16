# SUBMISSION — schematic-diagram（科研示意图生成与编辑）

## 好任务

科研示意图要能直接进论文、答辩稿和基金本子：把实验流程、结构关系、机制链条画成读者一眼能懂、审稿人挑不出错的图。现有 Agent 的失败形态高度集中：把「机制图」当「配图」生成、实体画错（抑制画成激活、上下游颠倒、包含画成并列）、图里出现材料中不存在的基因名/浓度/时间点、图例与数据对不上、只输出位图文字不可选、导出件不满足期刊要求。

因此，把「材料→实体关系抽取→层级布局→图例映射→可编辑源文件→定向编辑」做成一个**可被 Agent 调用、确定性可复跑、元素可回溯、编辑可留痕**的 Skill，是真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`schematic-diagram`，由 `SKILL.md`（本体）+ `references/`（工作流、质量自检清单、确定性脚本 `make_schematic.py`）组成。

**关键流程（五步）**：① 读材料抽取实体/属性/关系；② 关系建模与层级布局（包含=分组容器、上下游/因果=方向、时序=编号）；③ 图例与数据映射逐项一致；④ 生成或定向编辑并交付可编辑 SVG + PNG/PDF；⑤ 写 result.json（来源/版本/修改/不确定性）。

**脚本（双模式）**：`python references/make_schematic.py <spec.json> <输出目录>`。`mode:"generate"` 产出 `figure.svg` + `source_mapping.json` + `export_check.json` + `result.json`；`mode:"edit"` 按 `edits[]`（set_text/set_stroke/set_fill/set_edge_type/remove）定向修改，产出 `figure_edited.svg` + `changes.json`（逐条 from→to→reason），非目标元素字节不变。

**关键红线**：材料没有的实体/浓度/时间点/单位不进图；编辑只改应改的、改动全记录；无来源标 missing；图例与数据逐项一致；无位图冒充矢量。

**适用**：有明确来源材料支撑的科研流程/结构关系/概念示意生成或编辑。**不适用**：来源材料缺失、关系无法抽取、层级/方向无法判断（如实 `unable`/`partial`）。

## 好效果

用自备样例实测（本机 Python 3.12，纯标准库 + lxml，无第三方渲染依赖）：

- **生成**（反应器→泵→色谱柱→检测器，flow/causal 关系，全部元素有来源）：`figure.svg` 生成，4 节点 3 边，`source_mapping.json` 完整，无缺来源、无离板色，`result.json` 为 `success`。
- **定向编辑**：对生成结果依次 `set_text`（反应器→催化反应器）、`set_stroke`（检测器高亮为红）、`set_edge_type`（泵→色谱柱 flow→causal），`changes.json` 逐条记录 from→to→reason 且 `status=ok`；再故意删除不存在的 id，正确记录 `not_found` 并降级 `partial`——证明「只改应改的、未命中不静默」红线生效。
- **可编辑与可溯源**：SVG 实体/边带 `id`/`data-source`，文字为 `<text>`，lxml 可解析；`result.json` 含 `case_id`/`status`/`evidence`/`uncertainty`/`changes`/`limits` 齐全。

仍会失败/受限的情况：复杂层级/多分支图的自动布局是 rank 式排布，密集时仍需人工微调；PNG/PDF 预览需运行时渲染工具；科学含义最终由 LLM Judge 判断，脚本只保证关系语法映射、布局、来源回链、定向编辑与导出检查的确定性。
