# SUBMISSION — ppt-generation-editing（学术 PPT 生成与编辑）

## 好任务

科研人员几乎每隔一段时间就要把同一份研究材料「翻译」成幻灯片：组会汇报、开题与中期、答辩、项目评审、基金申请。这一步的难点不在于把论文段落复制进页面，而在于取舍与重排——哪些结果值得单独占一页、方法要压到几条、一页放几个要点听众才跟得上。

现有 AI Agent/工具在这个场景里的失败相当集中：把论文摘要或段落整段塞进文本框，页面被压满；关键数字从正文抄错或按印象取整；图表位置放占位图或凭空生成的曲线；改一页时顺手改坏母版和后面所有页；导出后字体被替换、文字溢出、图片被裁掉；多轮迭代之后无法回到上一版，也说不清哪一版是交付版。

因此，把「页面生成、内容编辑、图表插入、演示稿迭代」做成一个**可被 Agent 调用、可独立复跑、可逐页核对、可回退**的 Skill，是一个真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`ppt-generation-editing`，由 `SKILL.md`（本体）+ `references/`（详细工作流、质量自检清单、确定性参考脚本 `build_deck.py`）组成。

**关键流程**：① 读材料与起始稿，判定任务（整稿生成/单页/编辑/插图/迭代）；② **页面生成**（页序规划 + 一页一主张 + 信息密度上限）；③ **内容编辑**（压缩/扩写/换受众/换语言，术语符号与论文一致，每次改动写 `change_log`）；④ **图表插入与核对**（可重绘 vs 只引原图，编号与正文引用一致）；⑤ **版本迭代与回退**（新版本 `deck.vNNN.json` + 逐页 diff，可回到任意版本）；⑥ 生成可编辑 pptx + **真实渲染 PDF/PNG 预览**并逐页核对；⑦ 写 result.json。

**输入**：`/input/case.json`、`/input/task.md`、论文/数据表/图表图片、起始演示稿 `.pptx`、可选模板。
**输出**：`/app/output/result.json`（含 `case_id` 与 `output_contract` 全部字段）+ `slides.pptx` + `slides.pdf` + `page_*.png` + `deck.json`/`deck.v*.json` + `change_log.json` + `speaker_notes.md` + `evidence_map.json` + `validate_report.json`。

**适用条件**：组会/开题/答辩/评审等场景的演示稿生成与多轮编辑。**不适用**：材料缺失、论文位图无法取数、模板槽位不足且无替代、渲染工具不可用（如实标 `unable`/`partial`）。

**关键红线**：一页一主张；改留有痕（from→to→reason）；可回退；不编造缺失数据；「无法判断」不写成事实。

## 好效果

**相比基础 Agent 的增益（可验证）**：
- **一页一主张**：基础 Agent 整段塞入、页面压满；本 Skill 强制内容页一句 claim，脚本校验「缺 claim 即失败」。
- **编辑精准**：基础 Agent 改一页改坏母版/全册；本 Skill 只改当前页/字段 + 每次改动写 `change_log`，编辑后重开校验全册未变。
- **图表核对**：基础 Agent 放占位图或凭空生成曲线；本 Skill 区分可重绘/只引原图，编号与正文引用一致，防张冠李戴。
- **版本迭代**：基础 Agent 多轮后无法回退、说不清交付版；本 Skill 保留历史版本 + 逐页 diff，可回到任意版本。
- **渲染一致性**：基础 Agent 交付后版面崩坏无预警；本 Skill 强制真实 PDF/PNG 预览并逐页核对，失败如实标 `partial`。
- **可复跑**：`build_deck.py` 确定性实现，支持 build/edit/validate/render，输出 `validate_report.json` 与 `change_log.json` 供他人复跑核对。

**验证方式**：`references/build_deck.py` 已本地实测通过（生成 pptx、检测「内容页缺 claim」与「缺 source_ref/quote/confidence」、应用编辑操作并输出 change_log 与 v2 版本），`build`/`result` 产出并校验 result.json（七字段 + evidence 字段 + confidence 枚举），`render` 无 soffice 时降级 render_report `status=degraded`（exit 0）；详见脚本 `build`/`edit`/`validate`/`render`/`result` 五个子命令。
