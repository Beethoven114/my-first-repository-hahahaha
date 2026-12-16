# 实验装置与技术路线图质量自检清单（references）

交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 如实说明。

## 1. 材料与依据

- [ ] 已读 case.json/task.md 与来源材料，确定图型（apparatus/route）。
- [ ] 部件/步骤/流向提取完整，可回到原文定位。

## 2. 装置结构

- [ ] 部件名称与数量、接口对应与材料一致；同类部件已编号区分。
- [ ] 接口对齐；局部放大标注正确。

## 3. 连接与流向

- [ ] 管路/线路/物料流线型区分正确；方向（正向/回流/双向）与材料一致。
- [ ] 分流/合流/回流/废料出口画清楚，不反向、不断头。
- [ ] 无悬空连接；有则进 `dangling_connections` 并 `partial`。

## 4. 步骤与路线

- [ ] 步骤编号全局 1..N 与正文顺序逐条对照，不错位。
- [ ] 阶段划分、里程碑、阶段间依赖正确；箭头表达推进顺序。

## 5. 来源

- [ ] 每个部件/连接/步骤带 `data-source`，无来源标 `missing`。
- [ ] 数值与单位标注有来源。

## 6. 图例与编码

- [ ] 图例颜色/线型与图形一致；颜色编码含义清楚。

## 7. 可编辑源与导出

- [ ] `figure.svg` 元素带 id、文字为 `<text>`、无位图冒充矢量。
- [ ] PNG/PDF 分辨率/字体嵌入/线宽/画布尺寸符合要求，导出检查实测。

## 8. result.json 一致性

- [ ] `case_id`、`status` 如实、`main_result`（figure/source_mapping/export_check/kind/missing/off_palette/dangling/pass）齐全。
- [ ] `evidence` 逐元素「结论→来源定位」；`uncertainty` 记录缺来源/悬空/冲突；`changes` 记录改动。
- [ ] `source_mapping.json`（含步骤编号对照）与 `result.json` 一致。

## 9. 脚本实测

- [ ] `make_setup.py` 实测通过：装置图与技术路线图均产出合法 SVG 与 JSON；悬空/缺来源分支正确降级。

## 10. 红线

- [ ] 未凭空补齐管路、未反方向、未跳步骤；部件名称与材料一致。
- [ ] 未提交预制答案。
