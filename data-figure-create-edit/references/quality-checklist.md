# 数据图表质量自检清单（references）

交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 如实说明。

## 1. 材料与依据

- [ ] 已读 case.json/task.md 与源数据文件，确定图型、目标期刊/模板、导出格式。
- [ ] 系列/数值/误差/样本量/显著性提取完整，且可回到字段定位。

## 2. 数据映射

- [ ] 每个图元带 `id`/`data-source`/`data-value`，无来源标 `missing`，不臆造。
- [ ] 数据来自材料真实数值，不插值不补造；空值标缺口。

## 3. 标注正确性

- [ ] 轴名/单位/量级正确；刻度范围覆盖数据。
- [ ] 图例项、配色、线型/标记与系列一一对应。
- [ ] 误差线长度=源数据 yerr，含义（SD/SE/CI）与样本量 n 已注明。
- [ ] 显著性标记与源数据一致，未自行加星。
- [ ] 科学实体命名按原文，不拼错不缩写。

## 4. 可编辑源与导出

- [ ] `figure.svg` 图元带 id、文字为 `<text>`、无位图冒充矢量。
- [ ] PNG/PDF 尺寸/分辨率/字体/色彩空间符合要求，导出检查实测。

## 5. 来源与版本

- [ ] `data_mapping.json` 图元 id → 来源 + 数值齐全，`missing` 列出缺来源图元。
- [ ] `export_check.json` 离板色/图元数/通过状态如实。

## 6. result.json 一致性

- [ ] `case_id`、`status` 如实、`main_result`（figure/data_mapping/export_check/kind/glyph_count/missing/off_palette/pass）齐全。
- [ ] `evidence` 逐图元「结论→来源定位」；`uncertainty` 记录缺来源/空值/无法判断；`changes` 记录改动。
- [ ] `result.json` 与 `data_mapping.json`、`export_check.json` 数字一致。

## 7. 脚本实测

- [ ] `make_chart.py` 实测通过：bar/line/scatter/box/heatmap 五种图型均产出合法 SVG 与 JSON。

## 8. 红线

- [ ] 未编造数据/来源；未给显著性加星；未把位图冒充矢量。
- [ ] 未提交预制答案。
