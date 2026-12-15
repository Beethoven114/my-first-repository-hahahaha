# XRD 图稿修复质量自检清单（references）

提交/交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 里如实说明。

## 1. 输入与依据

- [ ] 已读 data.json 并解析出全部样品（name/color/pdf/peaks）。
- [ ] 已读 figure.svg 为 XML，收集全部 text 与着色图形元素。
- [ ] case_id 取自 data.json 或图稿包目录名，已记录。

## 2. 修复正确性（对照 data.json）

- [ ] 峰位标签：标错的数值已改、格式（小数位/°/hkl）保留；正确峰位未被误改。
- [ ] 样品名：混淆/写错处已改；正确处未动。
- [ ] PDF 卡片编号：写错处只替换编号段、保留前缀；正确处未动。
- [ ] 图例/曲线颜色：不符 data.json 处已改；曲线 path 只改颜色。

## 3. 保留原则（红线）

- [ ] 所有曲线 path 的 `d` 属性逐字节未改（用 diff 核对）。
- [ ] 正确标注、数据位置、坐标刻度未动。
- [ ] 未对 data.json 未定义的内容做任何猜测性修改。

## 4. 判定边界

- [ ] 峰位容差 0.5°；「不接近」项标 `fixed=false` 且进 `uncertainty`。
- [ ] 卡片编号优先于峰位判定，未把 `01-234-9999` 当峰位。
- [ ] 归属不到样品的元素标 `fixed=false`，未硬改。

## 5. PNG 一致性

- [ ] figure.png 由修复后的 figure.svg 重新导出（非复制原图）。
- [ ] `rasterize_method` 如实记录（tools/svg2png.py / cairosvg / builtin-fallback）。
- [ ] 导出失败时 issues 里如实说明，未谎称成功。

## 6. 产物与一致性

- [ ] issues.json 逐项含 element_type/sample/location/expected/found/fixed/note。
- [ ] issues_found/issues_fixed/curve_paths_preserved 与 result.json 一致。
- [ ] result.json 含 case_id、status 如实、evidence/uncertainty/changes/limits 齐全。
- [ ] 所有改动在 changes 里 from→to→reason；未修复项在 uncertainty 里说明。

## 7. 红线（违反即不合格）

- [ ] 未改实验曲线数据（d 属性）。
- [ ] 未改正确标注与数据位置。
- [ ] 未把「无法判断」写成事实；未提交预制答案。
