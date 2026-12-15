---
name: xrd-figure-fix
description: "当用户需要对约定双面板模板的 XRD（X 射线衍射）图稿包进行自查与修复时触发：对照给定 data.json 找出并修正峰位标签标错、样品名混淆、PDF 标准卡片编号写错、图例颜色与曲线对不上等标注错误，只修错、保留正确的实验曲线与数据位置，重新导出与矢量图一致的位图，并产出逐项问题清单。触发词：XRD 图稿修复、XRD 自查、衍射峰标注、峰位标签、PDF 卡片编号、JCPDS 编号、图例颜色、双面板 XRD、图稿拼图检查、fix_figure。"
---

# xrd-figure-fix — XRD 图稿自查与修复

把约定双面板模板的 XRD 图稿包（figure.svg + figure.png + data.json + tools/svg2png.py）自查一遍，**对照给定 data.json** 找出并修正标注错误，产出修复后的矢量图、重新导出的位图、逐项问题清单与 result.json。核心标准八个字：**依据数据、只改错处、曲线不动、可核可复跑**。

---

## 1. 用途与边界

**解决什么**
- 对照 data.json 检查并修正四类常见标注错误：**峰位标签**（2θ 数值标错）、**样品名**（混淆/写错）、**PDF 标准卡片编号**（JCPDS 编号写错）、**图例颜色与曲线颜色**（颜色对不上或与 data.json 不符）。
- 输出修复后的 `figure.svg`（矢量）与重新导出的 `figure.png`（位图），两者内容一致。
- 产出逐项问题清单 `issues.json`（每个元素：问题类型、样品、定位、期望值、原值、是否修复、说明）与平台统一的 `result.json`。
- 保证**原本正确的实验曲线 path 数据（d 属性）、数据位置、正确标注一律不动**。

**不解决什么**
- 不自动识别未知物相、不做晶体结构分析、不作出新的材料学结论。
- 不重画曲线、不插值、不「美化」曲线数据。
- 不扩展到任意科研图的通用修复——只处理约定的 XRD 双面板模板（样品数量、峰位、坐标刻度、标准卡片数据、单/双栏版面在题目声明范围内变化）。

**适用 / 不适用**
- 适用：约定双面板模板的 XRD 图稿包，且 data.json 给出样品名、颜色、PDF 卡片编号与峰位。
- 不适用（须标 `unable` 或 `partial`）：data.json 缺失或无法解析出样品；figure.svg 缺失；无 SVG 结构可读（不是 XML）。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供 XRD 图稿包（figure.svg/figure.png/data.json）并要求「自查 / 修复 / 核对标注 / 找错误」。
2. `case.json` + `task.md` 指向 XRD 图稿材料，任务类型为图稿自查与修复。
3. 出现触发词：XRD 图稿修复、峰位标签、PDF 卡片编号、JCPDS、图例颜色、双面板 XRD、衍射峰标注、fix_figure。

---

## 3. 输入与输出

**输入**
- 图稿包目录，通常含：`figure.svg`、`figure.png`、`data.json`、`tools/svg2png.py`（可选）。**从实际目录读取，不得凭文件名臆造内容。**
- `data.json` 是修复的**唯一权威**：至少包含样品（`samples`）及每样品的 `name`（样品名）、`color`（颜色，支持 `#RRGGBB`/`rgb()`/命名色）、`pdf`（PDF 卡片编号）、`peaks`（峰位列表，每项含 `2theta` 与可选 `hkl`）。字段命名可能有差异，脚本对常见别名做了宽松匹配（`name/label/sample/id`、`color/colour/stroke`、`pdf/pdf_card/card/jcpds`、`peaks/positions/reflections`）。

**输出（写入输出目录）**
- `figure.svg`：修复后的矢量图（文本/颜色已修正，曲线 path 的 `d` 原样保留）。
- `figure.png`：由修复后 SVG 重新导出的位图（优先用 `tools/svg2png.py`，无则内置兜底光栅化）。
- `issues.json`：逐元素问题清单（见第 5 节）。
- `result.json`：平台统一结果（`case_id`、`status`、`main_result`、`evidence`、`uncertainty`、`changes`、`limits`）。

---

## 4. 工作流程

> 详细规则见 `references/fix-workflow.md`；可复跑参考实现见 `fix_figure.py`（`python fix_figure.py <图稿包目录> <输出目录>`）。这里给主干与硬性规则。

### 第 1 步 — 读取输入，锁定 data.json 权威

1. 读 `data.json`，解析出样品列表：每个样品的 `name`、`color`（归一为小写 `#rrggbb`）、`pdf` 编号、`peaks`（2θ + 可选 hkl）。
2. 若 data.json 无法解析出任何样品 → `status=unable`，`limits` 写明原因，**不臆造**。
3. 读 `figure.svg` 为 XML 树（lxml，保留命名空间与属性），找出全部 `<text>` 元素与带颜色的图形元素（path/rect/line/polyline/polygon/circle/ellipse）。

### 第 2 步 — 逐元素对照并修复（只改错处）

对每个元素，先确定它属于哪个样品：优先取元素上的 `data-sample`/`data-series`/`id`/`class` 标识；其次按颜色匹配 data.json；再次按文本内容匹配样品名。

**A. PDF 卡片编号（优先判定，避免被当峰位）**
- 元素 class 含 `pdf`/`card`，或文本含 `JCPDS`/`PDF`/`#`，或匹配 `\d{2,3}-\d{3,6}` 卡片模式 → 判为卡片编号。
- 提取文本中的编号段，与 data.json 的 `pdf` 比对；不一致 → 只替换编号段，保留前后缀（如 `JCPDS 01-234-5678` 的前缀）。

**B. 峰位标签（严格判定）**
- 整段文本为「数字 + 可选 `°` + 可选 `(hkl)`」且不是卡片编号 → 判为峰位标签。
- 解析出 2θ 数值，与该样品 data.json 的峰位集合比：
  - 数值相等（差 < 1e-6）但 hkl 与 data.json 不符 → 只修 hkl。
  - 数值差 ≤ 0.5°（最接近的期望峰）→ 判定峰位标错，替换数值，**保留原小数位数与 `°`/hkl 后缀格式**。
  - 与所有期望峰都相差 > 0.5° → **不改**，写进 `issues` 标 `fixed=false`（待人工复核），诚实说明。

**C. 样品名**
- 元素 class 含 `sample`/`legend`/`label`，且其内容与其所属样品的 `name` 不一致 → 修正为 data.json 的 `name`。

**D. 图例 / 曲线颜色**
- 着色元素（有 `stroke` 或 `fill`）的颜色与 data.json 该样品 `color` 不一致 → 修正为 data.json 颜色；曲线 path 只允许改 `stroke`，**`d` 属性绝不改**。

**硬性红线**：任何改动都必须能指回 data.json 的对应字段；data.json 没有的项**不改、不猜**，写进 `uncertainty`。

### 第 3 步 — 写修复后的 SVG 并重新导出 PNG

1. 用 lxml 写出 `figure.svg`（UTF-8，保留 XML 声明与命名空间）。
2. 重新导出 `figure.png`：优先调用图稿包里的 `tools/svg2png.py <svg> <png>`；没有则依次尝试 `cairosvg`、内置兜底光栅化。**PNG 必须由修复后的 SVG 导出**，保证两者一致；用哪种方式记录到 `issues.json` 的 `rasterize_method`。

### 第 4 步 — 逐项回填证据、写 issues.json 与 result.json

1. `issues.json` 记每个元素的问题：`element_type`（peak_label / peak_label_hkl / pdf_card / sample_name / curve_color / legend_color）、`sample`、`location`（父级 `id`/`class`）、`expected`、`found`、`fixed`、`note`；另记 `curve_paths_preserved`（未改动的曲线 path 数）与 `rasterize_method`。
2. `result.json`：`status` 如实（有未修复项写 `partial`）；`evidence` 逐条映射「结论→定位→原文片段→confidence」；`changes` 记录 `from→to→reason`；`uncertainty`/`limits` 诚实写未修复项与限制。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 data.json 的 case_id，或图稿包目录名",
  "status": "success | partial | unable | refused",
  "main_result": {
    "figure_svg": "figure.svg",
    "figure_png": "figure.png",
    "issues_report": "issues.json",
    "samples": [{"name": "Sample-A", "color": "#d62728", "pdf_card": "01-234-5678", "peak_count": 3}],
    "issues_found": 5,
    "issues_fixed": 5,
    "curve_paths_preserved": 4,
    "rasterize_method": "tools/svg2png.py"
  },
  "evidence": [
    {"claim": "峰位标签由 18.7° 修正为 18.5°", "location": "panel-1", "quote": "18.7°", "confidence": "high"}
  ],
  "uncertainty": ["数值与 data.json 所有峰都不接近的标签，保留原样待人工复核"],
  "changes": [
    {"from": "18.7°", "to": "18.5°", "reason": "峰位与 data.json 不符"},
    {"from": "fill=#1f77b4", "to": "fill=#d62728", "reason": "颜色与 data.json 不符"}
  ],
  "limits": "有未修复项时的说明"
}
```

**issues.json 结构**（脚本直接产出）：顶层含 `case_id`、`template`、`total_text_elements`、`total_shape_elements`、`issues_found`、`issues_fixed`、`curve_paths_preserved`、`rasterize_method`，以及 `issues` 数组（每条见第 4 步）。

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 缺 data.json | 图稿包内无 data.json | `status=unable`，`limits` 写「缺少 data.json，无法确定修复依据」。 |
| data.json 解析不出样品 | `build_model` 返回空 | `status=unable`，`limits` 写明 data.json 结构，请人工确认字段。 |
| 缺 figure.svg | 图稿包内无 figure.svg | 抛错并说明缺文件，不臆造。 |
| SVG 非 XML/损坏 | lxml 解析报错 | `status=unable`，`limits` 写解析失败点。 |
| 峰位与 data.json 都不接近 | 标签数值与期望峰差 > 0.5° | **不改**，标 `fixed=false`，写进 `uncertainty`。 |
| 元素无法归属样品 | 无 data-sample 且颜色/文本都不匹配 | 不改，标 `fixed=false`，`note` 说明无法归属。 |
| tools/svg2png.py 调用失败 | subprocess 抛错 | 记录到 issues，退回 cairosvg / 内置兜底光栅化；仍失败则复制原图并在 issues 如实说明。 |
| 颜色无法归一 | 无法识别的颜色串 | 按原串小写比对；仍无法判断则标 `uncertainty`。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`；**绝不改实验曲线数据与正确标注**。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：图稿包含 figure.svg（双面板，2 个样品，其中峰位 `18.7°`、PDF 编号 `01-234-9999`、图例两色互换为错）+ data.json（Sample-A 峰位 18.5/35.2/43.6，颜色 `#d62728`，PDF `01-234-5678`；Sample-B 颜色 `#1f77b4`，PDF `02-345-6789`）。

**调用方式**：`python fix_figure.py <图稿包目录> <输出目录>` → 产出 figure.svg / figure.png / issues.json / result.json。

**示意输出片段**（节选，仅演示结构，**非任何正式案例答案**）：

```json
{
  "case_id": "xrd-demo-001",
  "status": "success",
  "main_result": {
    "samples": [{"name": "Sample-A", "color": "#d62728", "pdf_card": "01-234-5678", "peak_count": 3}],
    "issues_found": 5,
    "issues_fixed": 5,
    "curve_paths_preserved": 4,
    "rasterize_method": "tools/svg2png.py"
  },
  "evidence": [
    {"claim": "峰位标签由 18.7° 修正为 18.5°", "location": "panel-1", "quote": "18.7°", "confidence": "high"}
  ],
  "changes": [
    {"from": "18.7°", "to": "18.5°", "reason": "峰位与 data.json 不符"}
  ]
}
```

> 以上 `case_id`、峰位、颜色均为**示意**，运行时一律以实际图稿包与 data.json 为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 每一项修改都能指回 data.json 的具体字段（name/color/pdf/peaks），无凭空改动。
4. ☐ 四类错误（峰位标签 / 样品名 / PDF 卡片编号 / 图例与曲线颜色）均已覆盖检查。
5. ☐ 实验曲线 path 的 `d` 属性与正确标注、数据位置原样保留，未被误改。
6. ☐ 峰位判定容差（0.5°）与「不接近即不改」分支正确，未把卡片编号误判为峰位。
7. ☐ figure.png 由修复后的 figure.svg 重新导出，两者内容一致；`rasterize_method` 如实记录。
8. ☐ `issues.json` 逐项给出问题类型/样品/定位/期望/原值/是否修复，数字与 result.json 一致。
9. ☐ `result.json` 含 `case_id`、`status` 如实、`evidence`/`uncertainty`/`changes`/`limits` 齐全。
10. ☐ 未修复项诚实标 `partial` 并说明人工接管位置，无「无法判断写成事实」。
11. ☐ 无预制答案；脚本确定性、可复跑、异常分支清楚。
