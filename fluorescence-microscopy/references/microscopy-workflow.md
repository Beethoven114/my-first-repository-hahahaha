# 荧光显微组图与比例尺工作流（references）

本文件是 `SKILL.md` 第 4 节的展开。核心：**通道对齐、范围统一、比例准确、不改图像**。

## 1. figure.json 归一化

```
{
  case_id, samples:[{name, file|files}], channels:[{name, color}],
  images?（显式 {sample,channel,file,page} 映射）, merge(bool),
  scale_bar_um, display_range?{channel:[min,max]}, metadata?, layout_columns?
}
```

## 2. TIFF 读取

- 用 PIL 逐页 `seek(i)` 读多页 16 位灰度 TIFF；`np.asarray` 得 uint16。
- 位深从 dtype 推断（uint16→16，uint8→8），与元数据交叉核对。
- 默认页序 = 通道顺序；显式 `images` 映射优先（file+page）。

## 3. 元数据解析

| 来源 | 关键字段 |
|---|---|
| OME-XML | `Pixels@PhysicalSizeX/Y`、`PhysicalSizeXUnit`、`SignificantBits` |
| JSON | `physical_size_x/y`、`unit`、`bit_depth` |

单位换算：nm/1000、µm×1、mm×1000 → µm。查找顺序：`spec.metadata` → 同名 `.json`/`.ome.xml` → 目录内 `*.json`（非 figure.json）/`*.ome.xml`。

## 4. 显示范围与伪彩

- 每通道跨**所有样品**收集像素，计算统一 [vmin, vmax]：显式 `display_range` 优先，否则 0.5%–99.5% 分位数。
- 伪彩：`clip((v-vmin)/(vmax-vmin)) × color` → RGB uint8。
- Merge：各通道 RGB **加性叠加**后 `clip(0,255)`。

## 5. 组图与比例尺

- 网格：行=样品、列=通道（+Merge）。
- `imshow(extent=[0, W·px_x, H·px_y, 0], aspect='equal')`：用物理单位保持真实纵横比；**不裁剪、不非等比拉伸**。
- 比例尺：数据坐标（µm）画横条，长度 = `scale_bar_um`，即 `scale_bar_um / px_x_um` 像素；数值标注 `%.6g um`。
- 非方形像素用物理 extent 正确处理（`figure_info.json` 记录 x/y 两项）。

## 6. 输出

- `figure.svg`/`figure.pdf`：`imshow` 使图像以 `<image>` 位图嵌入，文字（样品名/通道名/比例尺）为 `<text>`。
- `figure.png`：dpi=300。
- `figure_info.json`：像素尺寸/位深/显示范围/比例尺/各图像宽高/dtype/元数据来源。

## 7. 诚实性红线

- 不裁剪视野、不非等比拉伸；仅允许等比缩放。
- 同通道跨样品显示范围必须一致。
- 比例尺按物理像素尺寸换算，不「估计一个差不多长度」。
- 严禁生成式重绘/篡改真实显微结构；元数据缺失时如实 `partial`。
