# SUBMISSION — data-figure-create-edit（科研数据图表生成与编辑）

## 好任务

科研数据图要同时做对四件事：把源数据映射成正确图元（柱高、点位置、色阶、箱体、误差线长度）、按目标期刊/模板调样式、校验标注（轴单位、量级、图例、误差线含义、显著性、样本量）、保留图与源数据的对应关系与可编辑源文件。常见失败是「画得像但不准」：数值与源表对不上、图例与系列错配、量级/单位写错、实体名拼错、导出位图文字被转曲，且没人能说清每根柱子来自源数据哪一列哪一行。

因此，把「读源数据→出图→样式→校验标注→源数据关联→可编辑源文件」做成一个**可被 Agent 调用、确定性可复跑、图元可回溯**的 Skill，是真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`data-figure-create-edit`，由 `SKILL.md`（本体）+ `references/`（工作流、质量自检清单、确定性脚本 `make_chart.py`）组成。

**关键流程（五步）**：① 读源数据，锁定图型（bar/line/scatter/box/heatmap）与约束；② 建图元↔字段映射（每个图元带 `id`/`data-source`/`data-value`，可回溯到「表号+行列」）；③ 校验标注（轴单位/量级、图例系列对应、误差线含义、显著性、样本量）；④ 生成或编辑并交付可编辑 SVG + PNG/PDF；⑤ 写 result.json（来源/版本/修改/不确定性）。

**脚本**：`python references/make_chart.py <spec.json> <输出目录>`，按 spec 确定性生成 `figure.svg`、`data_mapping.json`（图元 id→来源+数值+missing）、`export_check.json`（尺寸/字体/调色板/图元数/离板色/pass）、`result.json`。

**关键红线**：数据不插值不补造；空值标缺口；显著性不加星；无来源图元标 missing；无位图冒充矢量。

**适用**：有明确源数据支撑的数据图生成或编辑。**不适用**：源数据缺失、字段无法定位、图型无法判断（如实 `unable`/`partial`）。

## 好效果

用自备样例实测（本机 Python 3.12，纯标准库生成 SVG，无第三方渲染依赖）：

- **柱状图**（两系列，误差线+显著性+部分单点来源）：`figure.svg` 生成，6 个图元全部有来源，`data_mapping.json` 映射完整，`result.json` 为 `success`。
- **箱线图 / 折线图 / 散点图 / 热图**：分别实测通过，产出合法 SVG（lxml 可解析）、图元数与 `data_mapping.json` 一致、无离板色、`result.json` 为 `success`。
- **来源缺失分支**：样例故意漏来源时，`missing` 正确列出缺失图元，`result.json` 降为 `partial` 并写清 limits——证明「无来源不臆造」红线生效。
- **可编辑与可溯源**：SVG 每个图元 `<g id=... data-source=... data-value=...>`，文字为 `<text>`；`result.json` 含 `case_id`/`status`/`evidence`/`uncertainty`/`changes`/`limits` 齐全。

仍会失败/受限的情况：`make_chart.py` 只覆盖五类图型，不生成多面板组合图（需按 `spec` 扩展）；PNG/PDF 预览需运行时渲染工具（脚本只产出可编辑 SVG + JSON）；统计方法是否成立由数据分析方向负责，本 Skill 只保证数据到图元的正确映射与可追溯性。
