# 曲线数据恢复与重绘质量自检清单（references）

交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 里如实说明。

## 1. 输入与依据

- [ ] 已读 meta.json，解析出 case_id、两轴（label/type/min/max 或 ticks）、全部系列（name/color/type）。
- [ ] 已读图片为 RGB 与灰度数组，记录宽高。
- [ ] 坐标框来源明确（显式 plot_area 或自动检测），已记录到 result.json。

## 2. 坐标标定正确性

- [ ] 横轴线性；纵轴按 meta 类型正确走 linear / log / proportional 分支。
- [ ] 对数轴在 log10 工作空间插值后 `log_base ** w` 换回原单位；min/max >0。
- [ ] 按高度比例轴默认 0..1（或 meta 显式范围）。
- [ ] 每像素数值步长已写入 `estimated_precision`，未夸大精度。

## 3. 系列区分与提取

- [ ] 每个系列按 meta 颜色生成掩膜，未用固定默认色替代未知颜色。
- [ ] 折线逐列估读正确（抗线宽/图例干扰），无整列错位。
- [ ] 竖棒「底部锚定 + 合并细缝」，柱心与柱高正确，未被图例色块/叠加线条干扰。
- [ ] 折线 >3000 点时按列采样，未丢整体形状。

## 4. 产物正确性

- [ ] `data.csv` 表头固定 `series,x,y`，数值 6 位有效数字、不扩展精度。
- [ ] `figure.svg` 文字为 `<text>`（可编辑）、数据对象为真实矢量、**无 `<image>` 位图嵌入**。
- [ ] 重绘轴名/范围/刻度/颜色/图例与 meta 一致；对数轴 `yscale('log')`。

## 5. 诚实性与红线

- [ ] 恢复结果明确标注为「估读」，`estimated_precision` 如实；未把估读写成精确测量。
- [ ] 对数/比例轴范围外未做外推。
- [ ] 颜色无法解析或图内无匹配像素的系列标 `partial`/`unable`，未硬编数据。
- [ ] 未把原 PNG/JPG 位图整体嵌入 SVG。

## 6. result.json 一致性

- [ ] `case_id`、`status` 如实、`main_result`（data_csv/figure_svg/series/axes/calibration/estimated_precision）齐全。
- [ ] `evidence` 逐条「结论→定位」；`uncertainty` 记录估读精度与未提取项；`limits` 说明部分完成。
- [ ] 脚本确定性、可复跑；无预制答案、无凭证。
