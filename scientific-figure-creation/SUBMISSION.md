# SUBMISSION — scientific-figure-creation（科研绘图领域总课题）

## 好任务

科研绘图要同时满足科学含义、视觉表达、版式规范和后续编辑。常见失败是：结构/标注错误、数据图失真、机制关系表达不清，以及生成的图无法回到原文、难以复用。靠 AI 徒手画 SVG 往往元素没来源、数据凭空捏造、位图冒充矢量。

因此，把「从材料提取实体/关系/数据/约束 → 选择图型并标注 → 生成真实图稿或完成编辑 → 交付可编辑源 + 导出件 + 来源映射」做成一个**可被 Agent 调用、确定性、可复跑**的 Skill，是覆盖装置示意/流程图/通路图/数据图的总课题，值得做。

## 好作品

本作品是一个 Skill：`scientific-figure-creation`，由 `SKILL.md`（本体）+ `references/`（绘图工作流、质量自检清单、脚本 `make_figure.py`）组成。

**入口**：`SKILL.md` 给出四类图型（装置示意/流程图/通路图/数据图）的选择与标注规则，以及「每个关键元素带 `data-source`、无来源标 missing」的硬性红线。**脚本**：`python references/make_figure.py <spec.json> <输出目录>`，按 spec 确定性生成 `figure.svg`（元素带 `id`/`data-source`，可编辑、可溯源）、`source_mapping.json`（元素 id → 来源 + 版本 + missing）、`export_check.json`（尺寸/字体/调色板/离板色/元素数/pass）、`result.json`。

**关键判断规则**：数据图数据必须来自材料真实数据；通路图边类型（arrow=激活、bar=抑制）与材料一致；编辑只改应改的、全部记 `changes`；导出检查实测离板色与缺来源；缺来源/离板色如实 `partial`。

**适用**：有明确材料支撑的示意图/流程图/通路图/数据图生成或编辑。**不适用**：材料缺失、图型无法判断、元素无来源且无法补全（如实 `unable`/`partial`）。

## 好效果

用自备样例实测（本机 Python，纯标准库生成 SVG，无第三方依赖）：

- **数据图**（kind=chart，series Group A 来源「表2 第3列」）：`figure.svg` 生成、`source_mapping.json` 来源完整、`export_check.json` 无离板色、`result.json` 为 `success`。
- **通路图**（kind=diagram，受体→激酶→效应，来源「正文 §2 第1/2/3段」，但两条边未给来源）：`figure.svg` 生成，边来源正确标 `missing`（`e:n1:n2`、`e:n2:n3`），`result.json` 为 `partial` 并如实列出缺来源与 limits——证明「无来源不臆造」的红线生效。
- **可编辑与可溯源**：SVG 元素带 `id`/`data-source`，文字为 `<text>`，无位图冒充矢量；`result.json` 含 `case_id`/`status`/`evidence`/`uncertainty`/`changes`/`limits` 齐全。

仍会失败/受限的情况：`make_figure.py` 的 diagram 布局是简单的 rank 布局，复杂回路/分支图需人工调位置；数据图仅支持折线（不支持柱状/散点，需扩展 spec）；科学含义的最终判断仍由 LLM Judge 完成，脚本只保证图稿生成、来源标注与导出检查的确定性。
