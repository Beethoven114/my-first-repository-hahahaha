# XRD 图稿修复工作流（references）

本文件是 `SKILL.md` 第 4 节的展开，供执行时逐条对照。核心：**data.json 是唯一权威，只改错处，曲线 path 的 d 属性原样保留。**

## 1. data.json 权威模型

`fix_figure.py` 的 `build_model()` 把 data.json 归一为：

```
samples[i] = {
  "name":  样品名（唯一标识）
  "color": 归一化颜色（小写 #rrggbb）
  "pdf":   PDF 卡片编号
  "peaks": [ {"pos": 2θ 数值, "hkl": 可选米勒指数}, ... ]
}
```

键名宽松匹配（应对字段命名差异）：

| 语义 | 常见键名 |
|---|---|
| 样品列表 | `samples` / `sample` / `series` / `curves` / `specimens` / `data` |
| 样品名 | `name` / `label` / `sample` / `sample_name` / `id` / `series` |
| 颜色 | `color` / `colour` / `stroke` / `hex` / `rgb` |
| PDF 编号 | `pdf` / `pdf_card` / `pdf_card_no` / `card` / `card_number` / `jcpds` / `reference` / `ref` |
| 峰位列表 | `peaks` / `peak` / `positions` / `reflections` / `lines` |
| 单个峰位 | `2theta` / `2_theta` / `two_theta` / `position` / `angle` / `theta` / `pos` / `value` |
| 米勒指数 | `hkl` / `index` / `miller` / `indices` |

颜色归一化 `norm_color()` 支持 `#RRGGBB`、`#RGB`、`rgb(r,g,b)`、`rgba(...)` 与常见命名色（red/green/blue/…），统一转小写 `#rrggbb` 后比较。

## 2. SVG 元素归属

每个元素先确定「属于哪个样品」，按优先级：

1. **显式标识**：`data-sample` / `data-series` / `sample` / `series` 属性，或 `class` 里形如 `sample-XXX` / `series-XXX` 的片段。
2. **颜色匹配**：元素的 `stroke`/`fill` 颜色归一后等于某样品的 `color`。
3. **文本匹配**：元素文本内容归一后等于某样品的 `name`。

归属不到样品时**不改**，标 `fixed=false`。

## 3. 文本判定顺序（关键，避免误判）

对每个 `<text>` 按下面顺序判定，命中即处理并 `continue`：

1. **PDF 卡片编号**：class 含 `pdf`/`card`，或文本含 `JCPDS`/`PDF`/`#`，或匹配 `\d{2,3}-\d{3,6}`。
   - 提取编号段 `(\d{2,3}-\d{3,6}(-\d{3,6})?)`，与 data.json `pdf` 比；不一致只替换编号段，保留前缀（如 `JCPDS `）。
2. **峰位标签**：class 含 `peak`，或整段文本匹配 `^\s*\d{1,3}(\.\d{1,4})?\s*°?\s*(\(\s*[^()]*\s*\))?\s*$`。
   - 解析 2θ；与期望峰集合比：相等但 hkl 不符 → 修 hkl；差 ≤ 0.5° → 修数值（保留小数位数）；差 > 0.5° → 不改、标待复核。
3. **样品名**：class 含 `sample`/`legend`/`label`，内容与其所属样品 `name` 不一致 → 改为 `name`。

顺序意义：卡片编号常以数字开头（如 `JCPDS 01-234-9999`），若先判峰位会把 `01` 误当 2θ，因此**卡片编号优先**。

## 4. 颜色修复

对每个带颜色的图形元素（path/rect/line/polyline/polygon/circle/ellipse）：

- 有 `stroke` 且不是 `none`：`stroke` 与样品 `color` 不符 → 改 `stroke`。
- 否则有 `fill` 且不是 `none`：`fill` 与样品 `color` 不符 → 改 `fill`。
- 曲线 path（有 `d`）只改颜色，**`d` 属性绝不改**。

## 5. PNG 重导出

优先级：`tools/svg2png.py <svg> <png>`（图稿包内）→ `cairosvg` → 内置兜底光栅化（用 PIL 画 rect/path(M L C Q Z)/line/text，清晰度有限）。选择的方法写入 `rasterize_method`。

## 6. 可复跑性与回退

- 脚本确定性：无随机成分，相同输入 → 相同输出。
- 原始 figure.svg 不覆盖；修复结果写到输出目录。
- 所有改动进 `changes`（from → to → reason）；未修复项进 `uncertainty`。

## 7. 常见陷阱

- ❌ 用正则全局替换 SVG 文本，破坏命名空间/属性顺序/`<tspan>` → 用 lxml 逐元素改。
- ❌ 把卡片编号 `01-234-9999` 当峰位 `1°` → 卡片编号优先判定。
- ❌ 改峰位数值时把 `20.0°` 写成 `20°` → 保留原小数位数。
- ❌ 因为颜色「看着差不多」就不改 → 以 data.json 为准逐字比对。
- ❌ 改曲线 path 的 `d` → 红线，绝不允许。
