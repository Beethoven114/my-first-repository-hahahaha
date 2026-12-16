# 学术汇报内容组织质量自检清单（references）

提交/交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 如实说明。

## 1. 输入与主线

- [ ] 已读 `/input/case.json`、`/input/task.md`，拿到 `case_id`、材料真实路径、听众/时长/页数约束、`output_contract`。
- [ ] 已通读材料，提取四要素（问题/方法/结果/限制），未凭文件名/标签臆造内容。
- [ ] 主线与论文自身贡献一致，未按论文章节顺序搬运。

## 2. 页级主张与讲解顺序

- [ ] 一页一主张；页序按叙事弧（problem→method→result→limitation→conclusion）。
- [ ] 单页 ≤6 要点、标题 ≤60 字、要点 ≤96 字；未靠缩字号硬塞。
- [ ] 主结论与支撑细节已区分，次要内容进备注/备份页。
- [ ] 已按听众画像选页（defense≤5、expert≤6、general≤4）；时长映射页数预算。
- [ ] 固定页数按「必选页→合并/移 backup→保留优先级」处理，未丢主线。

## 3. 图表与证据

- [ ] 每张图/表有 caption + source_ref；正文引用与图注编号一致。
- [ ] 数值/单位/方法名与原文逐字一致，未取整、未换单位、未改写事实。
- [ ] 示意图/位图只标「原图引用」，未当实验数据、未凭空生成。
- [ ] 每页证据回链（evidence 非空），`location` 精确到页码/图表/公式编号。
- [ ] 内容页 source_ref/quote/confidence 三字段齐备；缺来源页标「[无来源]」。
- [ ] 不确定按「页号+事项」记录；low/medium 结论页面显式标注。

## 4. 讲稿备注

- [ ] 每页备注存在，含过渡/强调/条件限制/被问时四要素（结构化对象逐字段非空）。
- [ ] 备注未把页面 bullets 逐条重复。

## 5. 问答准备

- [ ] 覆盖机制/数据/对照/局限四类追问。
- [ ] 每条绑定来源位置 + 备用页 + 口径一致的回答要点。
- [ ] 答案未超出原材料，超出部分标 low。

## 6. 演示与渲染

- [ ] 可编辑 pptx 已生成；讲稿备注与证据页脚写入。
- [ ] 已产出**真实渲染的 PDF/PNG 预览**，逐页核对溢出/裁切/字体替换/页序一致。
- [ ] 渲染失败已标 `partial` + `limits`「视觉检查未完成」。

## 7. result.json 与产物

- [ ] `result.json` 含 `case_id` 与 `output_contract` 全部字段。
- [ ] `status` 如实；`evidence` 非空且逐条可回定位；`uncertainty`/`changes`/`limits` 诚实齐全。
- [ ] 产物齐全：`slides.pptx` + `outline.json` + `speaker_notes.md` + `evidence_map.json` + `qa_prep.md` + 渲染件 + `validate_report.json`。
- [ ] `build`/`result` 产出 `result.json` 且 `check_result` 通过。
- [ ] 未覆盖原文件，源文件与旧稿保留可回退。

## 8. 红线（违反即不合格）

- [ ] 未编造缺失的数据/图表/数值；「无法判断」未写成事实。
- [ ] 未提交预制答案（正式案例数据由平台提供，本 Skill 只写方法）。
- [ ] 可编辑演示产物已同时给出真实渲染的 PDF/PNG 预览。
