# 科研示意图质量自检清单（references）

交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 如实说明。

## 1. 材料与依据

- [ ] 已读 case.json/task.md 与来源材料，确定任务类型（生成/编辑）与图型。
- [ ] 实体/属性/关系抽取完整，可回到原文定位。

## 2. 关系与层级

- [ ] 包含/并列/上下游/因果/时序的图形语法正确；层级深度、箭头方向、分组边界正确。
- [ ] 未把「包含」画成「并列」，未把上下游颠倒。

## 3. 来源

- [ ] 每个关键元素带 `data-source`，无来源标 `missing`，不臆造。
- [ ] 数值/单位标注有来源。

## 4. 图例与数据

- [ ] 图例项、配色、标记形状与数据表分类/数值逐项一致，数目一致。
- [ ] 数据更新后重绘同步。

## 5. 布局

- [ ] 无重叠、文字溢出、引导线交叉；分区/留白/对齐/字号层级合理。

## 6. 编辑正确性

- [ ] 只改应改的元素；`changes` 逐条记录 from→to→reason。
- [ ] 非目标元素字节不变；未命中/失败已记录并降级 `status`。

## 7. 可编辑源与导出

- [ ] `figure.svg` 元素带 id、文字为 `<text>`、无位图冒充矢量。
- [ ] PNG/PDF 分辨率/字体嵌入/线宽/色彩空间符合要求，导出检查实测。

## 8. result.json 一致性

- [ ] `case_id`、`status` 如实、`main_result` 齐全（生成：node_count/edge_count/missing/off_palette/pass；编辑：applied/failed）。
- [ ] `evidence` 逐元素「结论→来源定位」；`uncertainty` 记录缺来源/无法判断；`changes` 记录改动。
- [ ] `source_mapping.json`/`changes.json` 与 `result.json` 一致。

## 9. 脚本实测

- [ ] `make_schematic.py` 实测通过：生成模式产出合法 SVG 与 JSON；编辑模式逐条改文字/颜色/边类型并记录 changes，未命中分支正确降级。

## 10. 红线

- [ ] 未臆造实体/关系/数值/单位；编辑未越界改动。
- [ ] 未提交预制答案。
