# 关系图箭头校正与版面重排 · 质量自检清单（references）

提交/交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 如实说明。

## 1. 输入与清单

- [ ] 已读 `/input/case.json`、`/input/task.md`，拿到 `case_id`、节点/关系清单、目标版面、允许修改范围。
- [ ] 正确关系以清单为准，未凭图臆造、未自行发现机制。

## 2. 箭头与连线（逐边四要素）

- [ ] 逐边核对 from/to/type/label：连接端点命中节点、方向 from→to 不画反。
- [ ] 每条边箭头头指向 to、尾在 from。
- [ ] 抑制（bar）与激活/普通（arrow）箭头区分正确；双向=两条反向边。
- [ ] 连接端点正确，连线不穿过无关节点。

## 3. 版面

- [ ] 横版 LR / 竖版 TB 符合目标版面；同层节点中心对齐。
- [ ] 去重叠、留白（同层 ≥88px、层间 ≥140px）；节点/标签/连线清楚可读。
- [ ] 节点宽按标签估计，未截断文字；画布无裁剪。

## 4. 内容完整

- [ ] 节点、标签、关系内容完整保留（数量与清单一致）；未删节点/标签/关系腾空间。
- [ ] 关系语义未改变（from→to、type、label 一致）。

## 5. 校验与记录

- [ ] 悬空边、重复 id、环已校验并记录（悬空边/重复节点 → partial，环 → cycle_warning）。
- [ ] 图与清单不一致处已修正并记入 `changes`；布局改动也记录。
- [ ] `diagram.svg`/`layout.json`/`checks.json` 与 `result.json` 一致。

## 6. result.json 与产物

- [ ] `result.json` 含 `case_id` 与 `output_contract` 全部字段。
- [ ] `status` 如实；`evidence` 非空且逐边可回定位（spec edges[i]）。
- [ ] `uncertainty`/`changes`/`limits` 诚实齐全。

## 7. 脚本实测

- [ ] `relayout.py` 实测通过：箭头方向、抑制平头、LR/TB 布局、无裁剪、悬空边报 partial、产出 result.json。

## 8. 红线

- [ ] 未捏造或删除关系/节点/标签。
- [ ] 未提交预制答案。
