# 生物实验样本计数与误差线质量自检清单（references）

交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 里如实说明。

## 1. 输入与依据

- [ ] 已读 design.json，解析出组别/列名映射/配对/误差线/口径/中心值规则/case_id。
- [ ] 已读 raw.csv，列名识别正确（或 design.json 显式列名对上了）。

## 2. 统计正确性

- [ ] 技术重复先聚合到个体层级（同一 (组别,个体) 取工作尺度均值）。
- [ ] linear 算术均值；log 先 log10 聚合/统计再换回原单位（几何均值）。
- [ ] SD 用 ddof=1；SEM = SD/√n；两者不混淆。
- [ ] 中心值 mean/median 按 design.json 规则。
- [ ] 配对设计：缺失任一条件的个体整体剔除，n 只数保留个体。

## 3. 图与图注一致性

- [ ] 个体点、中心值、误差线、n 标注与 caption.txt、result.json 数字一致。
- [ ] caption.txt 为英文，覆盖样本数/中心值/误差线/口径/配对关系。
- [ ] log 口径 y 轴为对数刻度，误差线为不对称几何误差界。

## 4. 产物正确性

- [ ] figure.svg 文字 `<text>` 可编辑。
- [ ] figure.png 为 600 dpi。
- [ ] 有效数据点完整可见、未被遗漏或错误截断。

## 5. 诚实性与红线

- [ ] 缺失/非法值只跳过不补造，记录在 uncertainty。
- [ ] 配对剔除名单在 uncertainty/limits 如实说明。
- [ ] 未新增显著性检验；未自行选择统计方法。

## 6. result.json 一致性

- [ ] `case_id`、`status` 如实、`main_result`（groups/scale/center_type/errorbar_type/paired/产物）齐全。
- [ ] `evidence` 逐条「结论→定位」；`uncertainty` 记录跳过/剔除/口径说明；`limits` 说明部分完成。
- [ ] 脚本确定性、可复跑；无预制答案、无凭证。
