# 系列图素材与风格统一 · 样式规范（references）

本文件是 `SKILL.md` 第 4 节的展开：定义可复用样式配置与素材对应关系、统一风格的完整规则表、逐元素改动记录、不同图稿数量/待增补内容的处理与一致性校验规则。运行时一律以 `/input` 的对象说明、可用素材与参考样式为准。

---

## A. style.json 样式配置（可复用格式）

```json
{
  "palette": ["#1f77b4", "#0f5a8a", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd"],
  "font": {"family": "Arial", "family_cjk": "Noto Sans SC", "sizes": [11, 12, 14]},
  "line": {"widths": [1.6, 2.0], "axis": 1.0, "grid": 0.5},
  "icons": {"enzyme": "rounded_rect", "metabolite": "circle", "pathway": "arrow"},
  "assets": {"cell": "assets/cell.svg", "enzyme": "assets/enzyme.svg"},
  "legend": {"position": "top_right", "font_size": 11, "frame": false},
  "axis": {"tick_dir": "out", "label_font_size": 11, "unit": "keep"},
  "numbering": {"prefix": "图", "position": "bottom_center", "font_size": 11},
  "figures": ["fig1.svg", "fig2.svg"]
}
```

- `palette`：只允许这些 fill/stroke 颜色（背景中性色 white/black/none/transparent 恒允许）。
- `font.family` / `font.family_cjk`：西文/中文默认字体族，系列内一致；`font.sizes`：允许字号集合（按用途分级，见 B）。
- `line.widths`：节点描边/连线允许线宽；`axis`/`grid`：坐标轴/网格线宽（仅数据图需要）。
- `icons`：对象类别 → 画法；`assets`：对象 → 素材文件（href 后缀 .svg）。
- `legend`/`axis`/`numbering`：图例/坐标轴/编号的统一样式（仅当系列含数据图/多面板时适用）。
- `figures`：本系列全部图稿清单（含新增/替换后的完整集合），用于校验覆盖与复用。

---

## B. 统一风格完整规则表（强制）

| 维度 | 规则 | 越界示例 | 处置 |
|---|---|---|---|
| 字体 family | 全系列同一字体族（西文 `font.family`、中文 `font.family_cjk`）；不得混用 | 图2 用 Times New Roman | 统一到 family |
| 字号 size | 按用途分级并全系列一致：标题≥14、轴/图例/节点标签 11–12、注释 9–10；只用 `font.sizes` 集合 | 图2 节点标签 20 | 改到集合内对应级 |
| 线宽 width | 节点描边/连线用 `line.widths`；坐标轴/网格用 `axis`/`grid`；同类元素同线宽 | 图2 描边 3 | 改到集合内 |
| 配色 palette | 只用 `palette`；**同一对象在所有图中同一颜色**；中性色恒允许 | 图2 用 #00ff00 | 改到 palette 中该对象语义色 |
| 图例 legend | 位置统一（如 top_right）、顺序=图内出现顺序、字号统一、有无边框统一 | 图2 图例在左下 | 统一位置/字号/边框 |
| 坐标 axis | 刻度方向统一（out）、轴标签字号统一、单位写法一致、网格线一致 | 图2 轴标签字号不同 | 统一 |
| 编号 numbering | 每图唯一编号（前缀+序号），位置统一、字号统一；新增图编号接续不重复 | 缺编号/重复编号 | 补或改 |

**红线**：视觉令牌可统一，但每图独立数据、节点数量、连接关系、布局方向、科学含义不变。

---

## C. asset_map.json 素材对应关系

```json
{
  "cell": "assets/cell.svg",
  "enzyme": "assets/enzyme.svg",
  "metabolite": "assets/metabolite.svg"
}
```

同一对象在所有图稿、包括新增图，都用同一素材/图标/画法。逐条对应、不重不漏；素材文件逐一确认存在、可引用。

---

## D. 逐元素改动记录（from→to→reason）

每处风格改动写一条，粒度到「图 + 元素 id + 属性」：

```json
{"figure": "fig2.svg", "element": "n1", "attr": "fill",
 "from": "#00ff00", "to": "#1f77b4",
 "reason": "统一到 style.json palette（该对象语义色）"}
```

汇总进 `result.json.changes`（`from→to→reason`）；`evidence` 给定位（`fig2.svg id=n1 · fill`）。**不逐元素记录的改动视为未完成。**

---

## E. 不同图稿数量 / 待增补内容的处理

1. **图稿数量**：`style.json.figures` 列全系列图清单；逐张跑 `style_check.py` 全覆盖，漏检即 `partial`。
2. **待增补图稿（新增）**：新图从零绘制时直接套用 `style.json` 的 palette/font/line/icon/legend/axis/numbering 与 `asset_map.json` 的素材映射；绘制后加入 `figures` 并跑 `style_check.py`，未过不改名交付；编号接续不重复。
3. **替换图稿**：被替换图从 `figures` 移除、新图加入；替换图沿用同一套令牌，不得另起炉灶；替换导致的编号/图例变化记入 `changes`。
4. **素材缺失 / 对象未定**：asset_map 缺该对象 → 回输入补映射，`status=partial`；对象含义未给定 → 只做无歧义视觉统一，不猜含义，标 `uncertainty`。

---

## F. 一致性校验（style_check.py）

对每张 SVG 提取实际 `fill/stroke` 颜色（含内联 style）、`font-family`/`font-size`、`stroke-width`、`<image>/<use>` href，与 style.json 比对：

| 违规类型 | 判定 |
|---|---|
| off_palette | 颜色不在 palette ∪ 中性色 |
| font_family | 字体族不含允许 family |
| font_size | 字号不在允许集合 |
| stroke_width | 线宽不在允许集合 |
| asset | href 不在 assets 值集合 |

输出 `style_report.json`（逐图 violations + 全局 `pass`）**与 `result.json` 骨架**（status/evidence/uncertainty 与报告一致）。脚本只校验不改图，`changes` 为空；`result.json` 由 agent 补 `case_id` 与 `output_contract` 字段后落 `/app/output/result.json`。**越界即回到统一步骤修正，不静默。** legend/axis/numbering 为生成期规则，由 agent 在统一/绘制时执行并在自检清单核验。

---

## G. 保留各图独立内容（红线）

统一只改视觉令牌（画法/图标/配色/字体/线宽/图例/坐标/编号），**不改**：各图自己的数据、节点数量、连接关系、布局方向、科学含义。改动记入 `changes`（from→to→reason）。
