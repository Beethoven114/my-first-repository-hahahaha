# SUBMISSION — setup-route-diagram（实验装置图与技术路线图）

## 好任务

科研人员在写实验方案、组会汇报、基金申请和论文方法部分时，需要把「装置怎么搭、步骤怎么走、物料从哪来到哪去、技术路线分几个阶段」画成一张别人能看懂的图。这类图不是装饰：每个部件、每条管路、每个箭头都对应真实实验条件，错一个连接方向、漏一个关键单元，读者对整套方案的理解就会偏。现有 Agent 的典型失败是部件名称对不上、管路被凭空补齐、流向箭头反向、步骤编号错位、只输出栅格截图、字体未嵌入导致中文变方框。

因此，把「材料→部件/步骤/流向→连接与编号→可编辑源文件」做成一个**可被 Agent 调用、确定性可复跑、实体与连接可回溯、编号可对照**的 Skill，是真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`setup-route-diagram`，由 `SKILL.md`（本体）+ `references/`（工作流、质量自检清单、确定性脚本 `make_setup.py`）组成。

**关键流程（五步）**：① 读材料抽取部件/步骤/流向；② 连接与流向建模（管路/线路/物料流 + 正向/回流/双向，分流/合流/回流/废料出口）；③ 步骤全局编号 1..N 与阶段/里程碑划分；④ 生成或编辑并交付可编辑 SVG + PNG/PDF；⑤ 写 result.json（来源/版本/修改/不确定性）。

**脚本（双图型）**：`python references/make_setup.py <spec.json> <输出目录>`。`kind:"apparatus"` 画装置图（components + connections，校验悬空连接与方向）；`kind:"route"` 画技术路线图（phases → 编号步骤 → milestones + phase_links）。产出 `figure.svg` + `source_mapping.json`（含步骤编号对照）+ `export_check.json`（含悬空连接）+ `result.json`。

**关键红线**：不凭空补齐管路、不反方向、不跳步骤；部件名称与材料一致；连接悬空进 `dangling_connections` 标 `partial`；无来源标 missing；无位图冒充矢量。

**适用**：有明确材料（装置清单/方法段落/工艺描述/研究内容）支撑的装置图或技术路线图生成或编辑。**不适用**：部件/步骤/流向信息缺失、接口冲突、方向无法判断（如实 `unable`/`partial`）。

## 好效果

用自备样例实测（本机 Python 3.12，纯标准库生成 SVG，无第三方渲染依赖）：

- **装置图**（反应釜→冷凝管→收集瓶，蒸汽/冷凝液/回流，全部部件与连接有来源）：`figure.svg` 生成，无缺来源、无悬空连接、无离板色，`result.json` 为 `success`。
- **技术路线图**（材料合成→表征→分析三阶段，共 8 步 + 3 个里程碑，阶段链接有来源）：`figure.svg` 生成，`source_mapping.json` 含 `step_numbering` 全局 1..8 对照，`result.json` 为 `success`。
- **来源缺失/悬空分支**（样例故意漏来源或引用不存在的部件）：`missing`/`dangling_connections` 正确列出，`result.json` 降为 `partial` 并写清 limits——证明「不补造、不悬空」红线生效。
- **可编辑与可溯源**：SVG 部件/连接/步骤带 `id`/`data-source`，文字为 `<text>`，lxml 可解析；`result.json` 含 `case_id`/`status`/`evidence`/`uncertainty`/`changes`/`limits` 齐全。

仍会失败/受限的情况：复杂装置的自动布局是 rank 式排布，密集部件仍需人工微调；PNG/PDF 预览需运行时渲染工具；实验方案本身的科学性不判断，本 Skill 只保证部件/连接/步骤/流向的正确表达与可追溯性。
