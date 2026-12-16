# 生物机制图与通路图质量自检清单（references）

交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 如实说明。

## 1. 材料与依据

- [ ] 已读 case.json/task.md 与机制材料，确定实体、相互作用与布局要求。
- [ ] 实体/相互作用提取完整，可回到原文定位或权威命名。

## 2. 实体正确性

- [ ] 基因（斜体）与蛋白、复合物与家族成员、细胞与区室不混用。
- [ ] 同义名/旧名归一，同名异义消歧；无法判定已标 `uncertainty`。

## 3. 相互作用语义

- [ ] 激活/抑制/结合/修饰/转运有可区分箭头与端点样式。
- [ ] 边类型与材料原文一致；未给方向/类型的标 `unknown`，不臆造。
- [ ] 证据强度（high/medium/low）已标注。

## 4. 方向与布局

- [ ] 区室自上而下正确；受体在膜、胞内信号在胞质、转录因子在核。
- [ ] 上下游方向、分支与反馈环走向正确，不颠倒。

## 5. 图例与数据编码

- [ ] 图例列出实际用到的边类型与节点种类；颜色/线宽/形状编码与图面自洽。
- [ ] 数值标注有来源，无来源不标数值。

## 6. 可编辑源与导出

- [ ] `figure.svg` 实体/边带 id、文字为 `<text>`、无位图冒充矢量。
- [ ] PNG/PDF 尺寸/分辨率/字体符合要求，导出检查实测。

## 7. 来源与版本

- [ ] `relation_map.json` 实体/边 id → 类型/证据/来源齐全，`missing`/`unknown_types` 列出。
- [ ] `export_check.json` 离板色/节点数/边数/通过状态如实。

## 8. result.json 一致性

- [ ] `case_id`、`status` 如实、`main_result`（figure/relation_map/export_check/node_count/edge_count/used_edge_types/unknown_types/missing/off_palette/pass）齐全。
- [ ] `evidence` 逐实体/边「结论→来源定位」；`uncertainty` 记录未明确关系/缺来源/歧义；`changes` 记录改动。

## 9. 脚本实测

- [ ] `make_pathway.py` 实测通过：正常通路为 `success`，缺来源/未知类型样例正确降级 `partial`。

## 10. 红线

- [ ] 未臆造机制/实体/相互作用；未把名词平铺成节点随意连线。
- [ ] 未提交预制答案。
