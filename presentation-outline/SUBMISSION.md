# SUBMISSION — presentation-outline（学术汇报内容组织）

## 好任务

科研人员几乎每隔一段时间就要把同一份研究材料「翻译」成可讲的汇报：组会要讲清方法与进度，答辩要讲清创新点与边界，评审要讲清结论与证据强度；听众、时长、页数、模板、图表和问答压力共同约束着「哪些内容上页、按什么顺序讲、每页留一句什么话」。这一步的难点不在于把论文段落复制进页面，而在于取舍与重排。

现有 AI Agent 在这个环节的典型失败是：把摘要和 Results 逐段搬成页面，页数与讲述时长脱节，图表与页内结论不对应，公式和引用编号错位，讲解备注缺失或与页面重复，导出后字体、配色不合规，被追问时没有任何准备。

因此，把「主线提取 → 页级主张 → 图表引用与证据回链 → 讲稿备注 → 听众/时长/页数适配 → 问答准备 → 可编辑演示与渲染预览」做成一个**可被 Agent 调用、可独立复跑、可逐页核对**的 Skill，是真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`presentation-outline`，由 `SKILL.md`（本体）+ `references/`（详细工作流、质量自检清单、确定性脚本 `build_outline.py`）组成。

**关键流程（五步）**：① 读 `/input/case.json` + `/input/task.md`，锁定主线与听众/时长/页数边界；② 提取问题/方法/结果/限制四要素，按叙事弧（problem→method→result→limitation→conclusion）设计页级主张（一页一主张、单页 ≤6 要点）；③ 逐页挂证据（source_ref/quote/confidence 三字段）、写四要素讲稿备注、备机制/数据/对照/局限四类问答；④ 用 `build_outline.py` 生成可编辑 pptx + 脚本校验 + 真实渲染 PDF/PNG 预览；⑤ 写 result.json 与全部产物。

**输入**：`/input/case.json`、`/input/task.md`、论文/材料、（可选）模板。
**输出**：`/app/output/result.json`（含 `case_id` 与 `output_contract` 全部字段）+ `slides.pptx` + `slides.pdf` + `page_*.png` + `outline.json` + `speaker_notes.md` + `evidence_map.json` + `qa_prep.md` + `validate_report.json`。

**适用条件**：有明确论文/材料的组会、开题/中期、答辩、评审、基金等汇报场景。**不适用**：材料缺失/加密无法打开、材料与任务领域严重不符、渲染工具不可用（此时如实标 `unable`/`partial`）。

**关键红线**：不编造缺失的数据/图表/数值；「无法判断」不写成事实；可编辑演示产物必须同时给出真实渲染的 PDF/PNG 预览；问答答案不超出原材料。

## 好效果

**相比基础 Agent 的增益（可验证）**：
- **主线**：基础 Agent 按论文章节顺序贴段落；本 Skill 强制「问题→方法→结果→限制→结论」叙事弧，脚本校验主线四要素与叙事顺序（缺即告警）。
- **页级主张**：基础 Agent 整段塞进文本框；本 Skill 一页一主张、单页 ≤6 要点、标题/要点字数上限 + 溢出估算，听众画像（defense/expert/general）决定要点上限。
- **证据回链**：基础 Agent 生成「看起来像 PPT」但无法核对；本 Skill 每页 source_ref/quote/confidence 三字段 + 证据页脚，防张冠李戴与数值改写。
- **讲稿备注**：基础 Agent 备注缺失或重复页面；本 Skill 备注四要素（过渡/强调/条件/被问）且不重复页面。
- **问答准备**：基础 Agent 被追问无准备；本 Skill 预判机制/数据/对照/局限四类追问，每条绑定来源+备用页+口径一致的回答要点，脚本校验四类覆盖。
- **渲染一致性**：基础 Agent 交付后版面崩坏无预警；本 Skill 强制真实 PDF/PNG 预览并逐页核对，失败如实标 `partial`。
- **可复跑**：`build_outline.py` 确定性复跑同一大纲，输出 `validate_report.json` 供他人独立复核。

**验证方式**：`references/build_outline.py` 已本地实测通过——`build` 生成可编辑 pptx + 校验主线四要素/页级 source_ref/备注四要素/问答四类覆盖/听众时长预算；负例（缺主线、缺来源、问答缺来源/备用页）均正确报 issue 且 `status=partial`；`result` 产出并校验 result.json（七字段 + evidence + confidence 枚举）；`render` 无 soffice 时降级 `status=degraded`（exit 0）。详见脚本 `build`/`validate`/`render`/`result` 四个子命令。
