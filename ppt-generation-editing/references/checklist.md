# 学术 PPT 生成与编辑质量自检清单（references）

提交/交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 里如实说明。

## 1. 页面生成

- [ ] 已锁定主线四要素（问题/方法/结果/限制），结果挂图/表+数字，限制缺失已标 `uncertainty`。
- [ ] 页序规划完成，每页有叙事角色（title/problem/method/result/limitation/conclusion）。
- [ ] **一页一主张**：内容页每页一句 claim，脚本校验无「内容页缺 claim」。
- [ ] 单页 ≤6 要点、标题 ≤60 字、要点 ≤96 字，未缩字号硬塞。
- [ ] 主结论与支撑细节已区分，术语符号与论文一致。
- [ ] 已按听众/时长/固定页数选页（听众要点上限、精确页数按必选页→合并/移 backup 处理，未丢主线）。
- [ ] 每页备注四要素（过渡/强调点/条件限制/被问时定位），结构化对象逐字段非空或字符串含四要素，未重复页面 bullets。
- [ ] 除 title/hook/backup 外每个内容页**三字段齐备** `source_ref`+`source_quote`+`source_confidence`，缺来源页标「[无来源]」；不确定按「页号+事项」记录。

## 2. 内容编辑

- [ ] 压缩/扩写/换受众/换语言未改结论，数值/单位/方法名未变；每处表达改写已记 `changes`（from→to→reason）。
- [ ] 每次编辑有 `change_log`（from→to→reason），新版本 `deck.vNNN.json` 已生成。
- [ ] 只改当前页/字段，未改坏母版/全册；编辑后重开校验全册未变。

## 3. 图表与引用

- [ ] 图表编号在论文里真实存在，图注与正文引用一致，无张冠李戴。
- [ ] 可重绘/只引原图已区分；缺失图标 `uncertainty`，无占位图、无凭空生成。

## 4. 版本与回退

- [ ] 历史版本保留，可回到任意版本；回退后重生成 + 重渲染。
- [ ] 交付版明确标注，历史版本未删。

## 5. 渲染与产物

- [ ] 可编辑 pptx 已生成；**已产出真实渲染 PDF/PNG 预览**并逐页核对。
- [ ] 渲染核对写进 `render_check`；失败已标 `partial` + `limits`。

## 6. result.json

- [ ] `result.json` 含 `case_id` 与 `output_contract` 全部字段。
- [ ] `status` 如实；`evidence` 非空且逐条可回定位。
- [ ] `changes` 汇总编辑痕迹（from→to→reason）；`uncertainty`/`limits` 诚实齐全。
- [ ] `build`/`result` 子命令已产出 `result.json` 且 `check_result` 校验通过（七字段 + evidence 字段 + confidence 枚举）。
- [ ] 渲染降级已明确：无 soffice 时 render_report `status=degraded`（exit 0）+ 提示 office_render。
- [ ] 未覆盖原文件，历史版本可回退。

## 7. 红线（违反即不合格）

- [ ] 未编造缺失的数据/图表/数值；「无法判断」未写成事实。
- [ ] 未提交预制答案（正式案例数据由平台提供，本 Skill 只写方法）。
- [ ] 可编辑幻灯片产物已同时给出真实渲染的 PDF/PNG 预览。
