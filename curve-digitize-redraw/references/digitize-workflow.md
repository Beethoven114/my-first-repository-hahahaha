# 曲线数据恢复与重绘工作流（references）

本文件是 `SKILL.md` 第 4 节的展开，供执行时逐条对照。核心：**按 meta 标定换算、按颜色分系、只取图片可辨认的数据、不补精度。**

## 1. meta.json 归一化

`digitize.py` 的解析把 meta 归一为：

```
x_axis = {label, type(linear|log|proportional), min, max, log_base, ticks:[{value,pixel?}]}
y_axis = 同上
series = [{name, color(r,g,b), type(line|bar)}]
plot_area = [x0,y0,x1,y1] 或 None（自动检测）
```

键名宽松匹配（应对字段命名差异）：

| 语义 | 常见键名 |
|---|---|
| 横轴/纵轴 | `x_axis`/`xaxis`/`x`；`y_axis`/`yaxis`/`y` |
| 轴名 | `label`/`name`/`title`/`axis_label` |
| 轴类型 | `type`/`scale`/`axis_type`（linear/log/proportional 等别名） |
| 范围 | `min`/`minimum`/`lower`；`max`/`maximum`/`upper`；`range` |
| 刻度 | `ticks`/`tick`/`tick_values`/`scale`；每项 `{value,pixel}` 或纯数值 |
| 系列 | `series`/`curves`/`samples`/`lines`/`bars` |
| 系列名 | `name`/`label`/`id` |
| 系列颜色 | `color`/`colour`/`stroke`/`hex`/`rgb` |
| 图表类型 | `type`/`chart_type`/`kind`（line/bar） |

颜色归一支持 `#RRGGBB`、`#RGB`、`rgb(r,g,b)`、`rgba(...)` 与常见命名色。

## 2. 坐标框确定

优先级：

1. **显式像素框**：meta 的 `plot_area`/`axes_bbox`/`axis_box`/`plot_box`/`bbox`（`[x0,y0,x1,y1]`，左上/右下）。
2. **自动检测**：灰度 <128 的近黑像素，找「横贯全宽」的横线（row 最长连续段 > 0.5W）与「纵贯全高」的竖线（col > 0.5H），取 min/max 得框；若只有一条横线/竖线（仅下轴/左轴的图），向内容一侧延伸。

> 检测不到时 `unable`，请用 meta 显式给 `plot_area` 或刻度像素位置。

## 3. 坐标标定（AxisCalibration）

每根轴在「工作空间」插值：线性/比例轴直接用数值，对数轴用 `log10(value)`。

| 标定来源 | 输入 | 处理 |
|---|---|---|
| `ticks_with_pixels` | 至少 2 个 `{value,pixel}` | 按 pixel 排序后 np.interp，**最准确、与轴边距无关** |
| `min_max_range` | min/max | 两端映射：x 左=min、右=max；y 顶=max、底=min（**假设 min/max 与坐标框两端一致**） |
| `ticks_evenly_spaced` | 纯值刻度 ≥2 | 沿轴均匀分布（x 从左到右、y 从上到下） |
| `unknown` | 均无 | `unable` |

- **对数轴**：`value(pixel) = log_base ** w(pixel)`；`min/max` 必须 >0。
- **按高度比例轴**：等同线性，默认 `0..1`。
- **精度**：`value_per_pixel = |v(p_hi) - v(p_lo)| / |p_hi - p_lo|`，写入 `estimated_precision`。

## 4. 系列提取

### 4.1 折线（line）

- 对系列颜色生成 RGB 距离掩膜（阈值 70）。
- 逐像素列：取该列颜色像素的竖直段（间隔 ≤3px 合并），取最长段的竖直中位为该列 y。
- 优点：抗线宽、抗图例短横线干扰；>3000 点按列采样。

### 4.2 竖棒（bar）

- 竖棒是「底部锚定」的竖直结构：对每列取间隔 ≤12px 合并后的竖直段，**取下沿最低（最贴近基线）的一段**，其顶部即柱高上沿。
- 底部锚定判据：该段下沿 ≥ 坐标框下沿 − 6px。
- 由此自然排除图例小色块（下沿远高于基线）、叠加线条造成的上部细缝（被合并）。
- 柱子 x 中心 = 柱体 x 范围中点；柱宽由 x 范围像素宽度换算。

> 若竖棒基线不在坐标框下沿（浮空棒），底部锚定会失效——此时请用 meta 显式给出柱顶刻度或像素位置，脚本会如实标 `uncertainty`。

## 5. 重绘 figure.svg

用 matplotlib，`plt.rcParams["svg.fonttype"]="none"`（文字保留为 `<text>`）：

- 轴名、范围、刻度、系列颜色、图例与 meta 对应；对数轴 `set_yscale('log')`；竖棒按恢复柱宽重绘。
- 导出后自检：SVG 中**无 `<image>` 位图**、文字在 `<text>` 内、曲线/柱子在 `<path>`/`<rect>` 内。

## 6. 诚实性红线

- 恢复的是「估读值」，`estimated_precision` 必须如实报告；不把估读写成精确测量。
- 对数/比例轴仅在 meta 给出的刻度范围内反算，范围外**不外推**。
- 系列颜色无法解析、或图内无匹配像素时，**不硬编数据**，标 `partial` + `uncertainty`。
- 严禁把原 PNG/JPG 位图整体嵌入 SVG 冒充矢量重绘。

## 7. 可复跑性与回退

- 脚本确定性：无随机成分，相同输入 → 相同输出。
- 原图与 meta 只读，产物写输出目录。
- 所有标定来源、未提取系列、估读精度进 `result.json`，可复核。
