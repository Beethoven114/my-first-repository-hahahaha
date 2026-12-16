# 科研示意图生成与编辑工作流（references）

本文件是 `SKILL.md` 第 4 节的展开。核心：**实体可溯、关系对路、布局清楚、只改应改**。

## 1. 实体与关系抽取

从文字/数据表/草图中抽取，全部可回原文：

| 类别 | 内容 | 来源定位 |
|---|---|---|
| 实体 | 装置部件/流程节点/概念对象 | 正文段落/表格行 |
| 属性 | 名称/数值/单位 | 正文/表格字段 |
| 关系 | 包含/并列/上下游/因果/时序/流向 | 正文段落/箭头描述 |

**红线**：实体与关系只能来自材料；材料没有的实体/浓度/时间点/单位不进图。

## 2. 结构关系与图形语法

| 关系 | 图形语法 | 箭头样式 |
|---|---|---|
| 流向 flow | 箭头 | 实心箭头 → |
| 因果 causal | 箭头（虚线） | 虚线箭头 ⇢ |
| 包含 contain | 分组容器 + 菱形端 | ◇─ |
| 时序 temporal | 箭头（点线）+ 编号 | 点线箭头 ⇢ |
| 并列 parallel | 无箭头实线 | — |

- 层级：包含用分组容器框住成员；上下游/因果从左到右或从上到下；时序按编号顺序。
- 分组边界清晰，避免「包含画成并列」「上下游颠倒」。

## 3. 空间布局与图面规范

- 分区、留白、对齐、字号层级；元素避让，避免重叠与文字溢出。
- 引导线不交叉；小尺寸印刷下可读。
- 分组背景框用虚线区分，不遮挡实体标签。

## 4. 图例与数据映射

- 图例项、配色、标记形状与数据表分类/数值严格对应，数目一致。
- 数据更新后重绘：同一 spec 重新运行脚本即同步。
- 数值与单位标注必须有来源。

## 5. 生成与编辑（make_schematic.py）

### 5.1 生成

- 输入 `spec.json`：`mode:"generate"` + `nodes[{id,label,shape,group}]` + `edges[{from,to,type,label}]` + `sources`。
- 输出 `figure.svg`、`source_mapping.json`、`export_check.json`、`result.json`。
- 调用：`python references/make_schematic.py <spec.json> <输出目录>`。

### 5.2 编辑（只改应改的）

- 输入 `spec.json`：`mode:"edit"` + `input_svg` + `edits[]`。
- 编辑操作：`set_text`（改文字）、`set_stroke`/`set_fill`（改颜色）、`set_edge_type`（改边类型）、`remove`（删除元素）。
- 输出 `figure_edited.svg` + `changes.json`（每处 from→to→reason + status）。
- **非目标元素字节不变**；未命中/失败在 `changes` 标 `not_found` 等，`result.json` 标 `partial`。

## 6. 来源与版本

- `source_mapping.json`：`{elements:{id:source}, missing:[...], version}`。
- 缺来源进 `missing`，`result.json` 标 `partial`。

## 7. 诚实性红线

- 不臆造实体/关系/数值/单位。
- 不把「机制图」当「配图」生成。
- 编辑不改应改之外的内容；改动全记录。
- 不声称「已在某软件验证」而未实际运行。
- 科学判断保留给 LLM Judge，脚本只做确定性出图、来源标注、定向编辑与导出检查。
