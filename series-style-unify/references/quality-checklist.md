# 系列图素材与风格统一 · 质量自检清单（references）

提交/交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 如实说明。

## 1. 输入与令牌

- [ ] 已读 `/input/case.json`、`/input/task.md`，拿到 `case_id`、图稿清单、指定对象与数量、参考样式。
- [ ] 样式令牌（配色/字体/字号/线宽/图标/素材）已提取并写 style.json，未臆造。

## 2. 素材对应

- [ ] asset_map.json 逐条对应，不重不漏；素材文件存在。

## 3. 统一与保留

- [ ] 同类对象在所有图稿同一画法/图标/配色/字体。
- [ ] 各图独立数据、节点数量、连接关系、布局方向不变。

## 4. 复用

- [ ] 新增/替换图稿沿用 style.json + asset_map.json。

## 5. 校验

- [ ] style_check.py 跑过，`pass=true`；越界项已修正。
- [ ] style_report.json 与 result.json 一致。

## 6. result.json 与产物

- [ ] `result.json` 含 `case_id` 与 `output_contract` 全部字段。
- [ ] `evidence`/`uncertainty`/`changes`/`limits` 齐全。

## 7. 脚本实测

- [ ] `style_check.py` 实测通过：合规图通过、越界图报 off_palette/字体/字号/线宽。

## 8. 红线

- [ ] 未自行创造科学内容。
- [ ] 未改各图独立数据与关系。
- [ ] 未提交预制答案。
