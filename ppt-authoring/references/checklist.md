# 学术汇报演示稿制作质量自检清单（references）

提交/交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 里如实说明。

## 1. 输入与主线

- [ ] 已读 `/input/case.json`、`/input/task.md`，拿到 `case_id`、材料真实路径、听众/时长/页数约束、`output_contract`。
- [ ] 已通读材料，提取四要素（问题/方法/结果/限制），未凭文件名/标签臆造内容。
- [ ] 主线与论文自身贡献一致，未按论文章节顺序搬运。

## 2. 页级主张与信息分层

- [ ] 一页一主张；页序按叙事弧（问题→方法→结果→限制→结论）。
- [ ] 单页 ≤6 要点、标题 ≤60 字、要点 ≤96 字；未靠缩字号硬塞。
- [ ] 主结论与支撑细节已区分，次要内容进备注或备份页。
- [ ] 已按听众画像选页（导师/评审≤5 要点、同行≤6、普通听众≤4）；时长映射页数预算。
- [ ] case.json 给「精确页数」时按「必选页→合并/移 backup→保留优先级」处理，未丢主线；固定页数下溢出靠删要点/改短语/移备注，未拆页破坏页数。

## 3. 图表与证据

- [ ] 每张图/表有 caption + source_ref（图/表编号 + 页码）；正文引用与图注编号一致。
- [ ] 数值/单位/方法名/结论表述与原文一致，未取整、未换单位、未改写事实。
- [ ] 示意图/位图只标「原图引用」，未当实验数据、未凭空生成曲线。
- [ ] 每页有证据回链（evidence 非空），`location` 精确到页码/图表/公式编号，`quote` 为原文片段。
- [ ] 全来源：除 title/hook/backup 外每个内容页**三字段齐备** `source_ref`（页码/图表/章节）+ `source_quote`（原文 quote）+ `source_confidence`（high|medium|low）；缺来源页已标「[无来源]」未臆造。
- [ ] 数值/单位/方法名与原文逐字一致（不取整/不换单位/不改写），每处表达改写已记 `changes`（from→to→reason）。
- [ ] 不确定按「页号+事项」记录（页级），low/medium 结论在页面显式标注，不只写全局。

## 4. 讲稿备注

- [ ] 每页备注存在，含过渡/强调点/条件限制/被问时定位四要素（结构化对象逐字段非空或字符串含四要素）。
- [ ] 备注未把页面 bullets 逐条重复。

## 5. 模板与渲染

- [ ] 优先用模板母版/版式/占位符，主题字体/主题色保留。
- [ ] 已产出**真实渲染的 PDF/PNG 预览**，逐页核对溢出/裁切/字体替换/页序一致。
- [ ] 渲染核对结果写进 `render_check`；失败已标 `partial` + `limits`。

## 6. result.json 与产物

- [ ] `result.json` 含 `case_id` 与 `output_contract` 全部字段。
- [ ] `status` 如实（不全写 `partial`）；`evidence` 非空且逐条可回定位。
- [ ] `uncertainty`/`changes`/`limits` 诚实齐全，`changes` 记录 from→to→reason。
- [ ] 产物齐全：`slides.pptx`、`deck.json`、`speaker_notes.md`、`evidence_map.json`、渲染件、`validate_report.json`。
- [ ] `build`/`result` 子命令已产出 `result.json` 且 `check_result` 校验通过（七字段 + evidence 字段 + confidence 枚举）。
- [ ] 渲染降级已明确：无 soffice 时 render_report `status=degraded`（exit 0）+ 提示 office_render，未把降级当失败。
- [ ] 未覆盖原文件，源文件与旧稿保留可回退。

## 7. 红线（违反即不合格）

- [ ] 未编造缺失的数据/图表/数值；「无法判断」未写成事实。
- [ ] 未提交预制答案（正式案例数据由平台提供，本 Skill 只写方法）。
- [ ] 可编辑 Office/幻灯片产物已同时给出真实渲染的 PDF/PNG 预览。
