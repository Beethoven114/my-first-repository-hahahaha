# SUBMISSION — ppt-authoring（学术汇报演示稿制作 · 总课题）

## 好任务

科研人员几乎每隔一段时间就要把同一份研究材料「翻译」成幻灯片：组会、开题/中期、答辩、项目评审、基金申请。这一步的难点不在于把论文段落复制进页面，而在于取舍与重排——哪些结果值得单独占页、方法要压到几条、图 3 和图 4 谁先出现、一页放几个要点听众才跟得上。

现有 AI Agent/工具在这类任务上的典型失败是：把摘要和正文段落按顺序贴进页面，主线丢失；图表编号与正文引用错位，讲到第三页引用的其实是张不存在的图；示意图被当成实验数据，数值与单位在搬运中被改写；长句塞进窄文本框溢出或被缩成看不清的字号；讲解备注要么缺失、要么把页面文字重复一遍；导出 PDF 或换机打开后字体被替换、版面崩坏。

因此，把「主线提取 → 页级主张 → 图表引用 → 讲稿备注 → 模板套用 → 导出渲染」这条链路做成一个**可被 Agent 调用、可独立复跑、可逐页核对**的 Skill，是一个真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`ppt-authoring`，由 `SKILL.md`（本体）+ `references/`（详细工作流、质量自检清单、确定性参考脚本 `build_deck.py`）组成。

**关键流程**：① 读 `/input/case.json` + `/input/task.md`，锁定主线与听众/时长/页数边界；② 提取问题/方法/结果/限制四要素，形成叙事主线（不按论文章节搬运）；③ 设计页级主张（一页一主张、单页 ≤6 要点、标题 ≤60 字），确定图表引用与讲解顺序；④ 按模板生成可编辑 pptx 与讲稿备注（备注解释而非重复页面）；⑤ 逐页回填证据定位（页码/图表/公式编号 + 原文片段）；⑥ 脚本化校验 + **真实渲染 PDF/PNG 预览**并逐页核对；⑦ 写 result.json 与全部产物。

**输入**：`/input/case.json`、`/input/task.md`、论文/材料、目标模板。
**输出**：`/app/output/result.json`（含 `case_id` 与 `output_contract` 全部字段）+ `slides.pptx` + `slides.pdf` + `page_*.png` + `deck.json` + `speaker_notes.md` + `evidence_map.json` + `validate_report.json`。

**适用条件**：有明确论文/材料的组会、开题/中期、答辩、评审、基金等汇报场景。**不适用**：材料缺失/加密无法打开、模板占位符完全无法满足且无替代方案、渲染工具不可用（此时如实标 `unable`/`partial`）。

**关键红线**：不编造缺失的数据/图表/数值；「无法判断」不写成事实；可编辑幻灯片产物必须同时给出真实渲染的 PDF/PNG 预览。

## 好效果

**相比基础 Agent 的增益（可验证）**：
- **主线**：基础 Agent 按论文章节顺序贴段落；本 Skill 强制「问题→方法→结果→限制→结论」叙事弧，并让脚本校验主线角色覆盖（缺 method/result/limitation 即告警）。
- **信息密度**：基础 Agent 整段塞进文本框；本 Skill 强制一页一主张、单页 ≤6 要点、标题/要点字数上限，并给溢出估算告警，避免「缩字号硬塞」。
- **证据回链**：基础 Agent 生成「看起来像 PPT」但无法核对；本 Skill 每页底部放证据页脚（`location | quote`），每条结论回链页码/图表/公式编号，防张冠李戴与数值改写。
- **讲稿备注**：基础 Agent 备注缺失或重复页面；本 Skill 备注含过渡/强调点/条件限制/被问时定位四要素，且不重复页面文字。
- **渲染一致性**：基础 Agent 交付后版面崩坏无预警；本 Skill 强制产出真实 PDF/PNG 预览并逐页核对，失败如实标 `partial` 而非假装完成。
- **可复跑**：`build_deck.py` 为确定性实现（固定版式/字号/配色），可复跑出同一版式，输出 `validate_report.json` 与 `render_manifest.json` 供他人独立复核。

**验证方式**：`references/build_deck.py` 已本地实测通过（生成 pptx、校验主线覆盖 + 页级 source_ref/quote/confidence + 备注四要素、输出渲染清单），`build`/`result` 产出并校验 result.json（七字段 + evidence 字段 + confidence 枚举），`render` 无 soffice 时降级 render_report `status=degraded`（exit 0）并提示 office_render；详见脚本 `build`/`validate`/`render`/`result` 四个子命令。
