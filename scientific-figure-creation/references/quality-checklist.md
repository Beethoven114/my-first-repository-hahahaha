# 科研绘图质量自检清单（references）

交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 里如实说明。

## 1. 材料与依据

- [ ] 已读 case.json/task.md 与材料，确定任务类型（生成/编辑）与图型。
- [ ] 实体/关系/数据/约束提取完整，且可回到原文定位。

## 2. 图型与标注

- [ ] 图型选择正确（装置示意/流程/通路/数据图）。
- [ ] 每个关键元素有 `data-source`；无来源标 `missing`，不臆造。

## 3. 生成与编辑正确性

- [ ] 数据图数据来自材料真实数据，不插值不补造。
- [ ] 通路图边类型（激活/抑制）与材料一致。
- [ ] 编辑只改应改的，`changes` 记录 from→to→reason 齐全。

## 4. 可编辑源与导出

- [ ] `figure.svg` 元素带 `id`、文字为 `<text>`、无位图冒充矢量。
- [ ] 导出件 PNG/PDF 尺寸/分辨率/字体符合要求，导出检查实测。

## 5. 来源与版本

- [ ] `source_mapping.json` 元素 id → 来源 + 版本齐全，`missing` 列出缺来源元素。
- [ ] `export_check.json` 离板色/元素数/通过状态如实。

## 6. result.json 一致性

- [ ] `case_id`、`status` 如实、`main_result`（figure/source_mapping/export_check/kind/missing/off_palette/pass）齐全。
- [ ] `evidence` 逐条「结论→来源定位」；`uncertainty` 记录缺来源/无法判断；`limits` 说明部分完成。
- [ ] 脚本确定性、可复跑；无预制答案、无凭证。
