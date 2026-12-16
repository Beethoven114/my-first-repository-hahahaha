# 数据图表生成与编辑工作流（references）

本文件是 `SKILL.md` 第 4 节的展开。核心：**数据可溯、映射正确、标注一致、源可编辑**。

## 1. 源数据提取

从表格/CSV/统计结果中提取，全部要能回到字段定位：

| 类别 | 内容 | 来源定位 |
|---|---|---|
| 系列 | id/label | 表号 + 列名 |
| 数值 | x / y | 表号 + 行列 |
| 误差 | yerr（注明 SD/SE/CI） | 表号 + 误差列 |
| 样本量 | sample_n | 表号 / 方法段落 |
| 显著性 | significance（\*/**/ns） | 统计结果段落 |

**红线**：数值不插值、不补造；空值标缺口；来源以「表号 + 行列/字段名」为准。

## 2. 图型选择与映射规则

- **柱状图（bar）**：分类 x + 数值 y；柱高 ∝ y；多系列分组并排；误差线为上下须、显著性在组间架桥。
- **折线图（line）**：连续 x + y；点连线；断点/空值分段不连。
- **散点图（scatter）**：x + y 点；不连线。
- **箱线图（box）**：每类一组原始值，计算 Q1/Q2(中位)/Q3、须（1.5×IQR 内极值）；须标 Q2 中线。
- **热图（heatmap）**：矩阵 + x/y 标签；色阶连续映射，图元 `h:r{i}:c{j}`。

## 3. 数据映射（图元↔字段）

- 图元 id 规则：系列 `{series_id}.{序号}`；热图 `h:r{行}:c{列}`。
- `data_mapping.json`：`{glyphs: {图元id: {value, source}}, missing: [...], version}`。
- 系列级来源覆盖其全部图元；单点来源覆盖系列级来源。
- 无来源图元进 `missing`，`result.json` 标 `partial`。

## 4. 标注校验（六类检查点）

1. **科学实体**：基因/蛋白/物种/化合物名称按原文，不拼错不缩写。
2. **空间关系**：轴方向、面板布局、分组对齐正确。
3. **数据编码**：柱高/点位置/箱体/色阶与源数值严格一致。
4. **图例标注**：图例项、配色、线型/标记与系列一一对应。
5. **可编辑源文件**：SVG 文字为 `<text>`，图元带 id，无位图冒充矢量。
6. **导出格式**：目标尺寸/分辨率/色彩空间/字体嵌入达标。

## 5. 生成与编辑

### 5.1 生成（make_chart.py）

- 输入 `spec.json`：`kind` + `series[{id,label,x,y,yerr,sample_n,significance}]`（box 用 `boxes[{label,values}]`，heatmap 用 `matrix/xlabels/ylabels/colormap`）+ `palette` + `sources`。
- 输出 `figure.svg`、`data_mapping.json`、`export_check.json`、`result.json`。
- 调用：`python references/make_chart.py <spec.json> <输出目录>`。

### 5.2 编辑

- 只改应改的元素（标签/颜色/数据映射/图例），保留正确结构与数据路径。
- 每处改动记 `changes`：`{from, to, reason}`。
- 不插值、不补造；改动后重新核对图元↔字段映射。

## 6. 导出与检查

- 源文件：SVG（可编辑、可溯源）。
- 导出件：PNG（预览）/PDF（交付）；检查尺寸、分辨率、字体嵌入、色彩空间、透明背景。
- `export_check.json`：实测 width/height/font_family/palette_used/off_palette/glyph_count/pass。

## 7. 诚实性红线

- 不生成式补造材料中没有的数据。
- 不把位图嵌入 SVG 冒充矢量。
- 不自行给显著性加星。
- 不声称「已在某软件验证」而未实际运行。
- 科学判断保留给 LLM Judge，脚本只做确定性出图、来源标注与导出检查。
