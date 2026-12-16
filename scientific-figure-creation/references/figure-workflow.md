# 科研绘图工作流（references）

本文件是 `SKILL.md` 第 4 节的展开。核心：**图型选对、标注有据、源可编辑、元素可溯**。

## 1. 材料提取

从材料中提取四类信息，全部要能回到原文定位：

| 类别 | 示例 | 来源定位 |
|---|---|---|
| 实体 | 装置部件、流程节点、通路蛋白、数据系列 | 正文段落/表格行 |
| 关系 | 连接、流向、激活/抑制、数据映射 | 正文段落/图例 |
| 数据 | 表格列、序列数值 | 表号 + 行列 |
| 图面约束 | 尺寸、字体、调色板、标注位置 | task.md/case.json |

## 2. 图型选择与标注规则

- **装置示意图**：部件 + 连接；每个部件命名并标来源；箭头表流向。
- **流程图**：步骤节点 + 顺序/条件边；节点表动作、边表顺序，编号可溯。
- **通路图/机制图**：蛋白/分子节点 + 激活(arrow)/抑制(bar)边；边类型与来源必须一致。
- **数据图**：轴名/单位、系列颜色与图例、数据点与原文表格严格对应。

**硬性红线**：每个关键元素都必须有 `data-source` 来源定位；无来源标 `missing`，不得臆造。

## 3. 生成与编辑

### 3.1 生成（make_figure.py）

- 输入 spec.json：
  - `kind=chart`：`series[{id,label,x[],y[]}]` + `xlabel/ylabel` + `palette` + `sources{id:定位}`。
  - `kind=diagram`：`nodes[{id,label,shape}]` + `edges[{from,to,type,label}]` + `sources`。
- 输出 `figure.svg`（元素带 `id`/`data-source`）、`source_mapping.json`、`export_check.json`、`result.json`。
- 调用：`python references/make_figure.py <spec.json> <输出目录>`。

### 3.2 编辑

- 只改应改的元素（文本/颜色/边类型/数据映射），保留正确结构与数据路径。
- 每次改动记 `changes`：`{from, to, reason}`。
- 数据图编辑不插值、不补造缺失数据。

## 4. 可编辑源与导出

- 源文件：SVG，元素带 `id`（可分组重编辑），文字为 `<text>`。
- 导出件：PNG（预览）/PDF（交付）；检查尺寸、分辨率、字体、调色板。
- `export_check.json`：实测 width/height/font_family/palette_used/off_palette/element_count/pass。

## 5. 来源与版本

- `source_mapping.json`：`{elements: {id: source}, missing: [...], version, note}`。
- 缺来源的元素在 `missing` 列出，`result.json` 标 `partial`。

## 6. 诚实性红线

- 不生成式补充材料中没有的结构/数据。
- 不把位图嵌入 SVG 冒充矢量。
- 不声称「已在某软件验证」而未实际运行。
- 科学判断保留给 LLM Judge，脚本只做确定性图稿生成与来源/导出检查。
