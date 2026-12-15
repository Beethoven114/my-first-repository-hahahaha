# 系列图素材与风格统一 · 样式规范（references）

本文件是 `SKILL.md` 第 4 节的展开：定义可复用样式配置与素材对应关系，以及一致性校验规则。

---

## A. style.json 样式配置

```json
{
  "palette": ["#1f77b4", "#0f5a8a", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd"],
  "font": {"family": "Arial", "sizes": [11, 12, 14]},
  "line": {"widths": [1.6, 2.0]},
  "icons": {"enzyme": "rounded_rect", "metabolite": "circle", "pathway": "arrow"},
  "assets": {"cell": "assets/cell.svg", "enzyme": "assets/enzyme.svg"}
}
```

- `palette`：只允许这些 fill/stroke 颜色（背景中性色 white/black/none 恒允许）。
- `font.family`：字体族（如 Arial、DejaVu Sans）；`font.sizes`：允许字号集合。
- `line.widths`：允许线宽集合（节点描边与连线可不同，但都在集合内）。
- `icons`：图标/对象画法映射。
- `assets`：对象 → 素材文件（href 后缀 .svg）。

---

## B. asset_map.json 素材对应关系

```json
{
  "cell": "assets/cell.svg",
  "enzyme": "assets/enzyme.svg",
  "metabolite": "assets/metabolite.svg"
}
```

同一对象在所有图稿、包括新增图，都用同一素材/图标/画法。

---

## C. 一致性校验（style_check.py）

对每张 SVG 提取实际 `fill/stroke` 颜色（含内联 style）、`font-family`/`font-size`、`stroke-width`、`<image>/<use>` href，与 style.json 比对：

| 违规类型 | 判定 |
|---|---|
| off_palette | 颜色不在 palette ∪ 中性色 |
| font_family | 字体族不含允许 family |
| font_size | 字号不在允许集合 |
| stroke_width | 线宽不在允许集合 |
| asset | href 不在 assets 值集合 |

输出 `style_report.json`：逐图 violations + 全局 `pass`。**越界即回到统一步骤修正，不静默。**

---

## D. 保留各图独立内容（红线）

统一只改视觉令牌（画法/图标/配色/字体/线宽/素材），**不改**：各图自己的数据、节点数量、连接关系、布局方向。改动记入 `changes`（from→to→reason）。

---

## E. 新增/替换图稿复用

新图从零绘制时：直接套用 `style.json` 的 palette/font/line/icon 与 `asset_map.json` 的素材映射；绘制后跑 `style_check.py` 验证一致性，未过不改名交付。
