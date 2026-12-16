---
name: curve-digitize-redraw
description: "当用户需要从 PNG/JPG 曲线图片中恢复可辨认的数据并重绘为可编辑矢量图时触发：结合 meta.json 的坐标刻度/轴类型/轴名称/系列颜色与图表类型，完成像素到数值的坐标标定（横轴线性；纵轴线性/对数/按坐标框高度比例），按颜色区分系列，提取折线或竖棒数据，导出固定表头 data.csv（series,x,y）、文字可编辑且数据对象为真实矢量的 figure.svg，以及 result.json。触发词：曲线数据恢复、曲线数字化、digitize、图片转数据、折线图提取、竖棒图提取、对数轴反算、坐标标定、可编辑重绘、估读、曲线还原。"
---

# curve-digitize-redraw — 曲线图片的数据恢复与可编辑重绘

把只剩 PNG/JPG 的二维折线图或竖棒图，结合配套 `meta.json`，恢复出**图片中视觉上能辨认**的数据，重绘成文字可编辑、数据对象为真实矢量的 SVG。核心标准八个字：**按标定换算、按颜色分系、只取可辨、不补精度**。

> 恢复结果是对图片的**估读**，不等于找回实验当年已丢失的原始测量记录；严禁把原 PNG/JPG 位图整体嵌入 SVG 冒充矢量重绘。

---

## 1. 用途与边界

**解决什么**
- 读取 PNG/JPG 曲线图片与 `meta.json`（坐标刻度、轴类型、轴名称、各系列名称/颜色/图表类型）。
- 完成横轴（线性）与纵轴（线性 / 对数 / 按坐标框高度比例）的像素→数值标定。
- 按 `meta.json` 颜色区分系列，提取折线（逐列估读）或竖棒（底部锚定取上沿）数据。
- 导出 `data.csv`（表头固定 `series,x,y`）、`figure.svg`（`<text>` 可编辑、曲线/柱子为真实矢量）、`result.json`。

**不解决什么**
- 不找回实验已丢失的原始测量精度，只恢复图片中可辨认的数值，并如实报告估读精度。
- 不处理任意自然照片、概念插画、复杂工程图纸、散点图（仅散点无连线）、水平棒图、三维图、饼图。
- 不对坐标范围之外做外推；不做数据插值/平滑/「美化」。
- 不把原 PNG/JPG 位图整体嵌入 SVG；重绘图必须是真实矢量数据对象。

**适用 / 不适用**
- 适用：二维折线图或竖棒图，横轴线性，纵轴线性/对数/按坐标框高度比例，系列可由颜色区分。
- 不适用（须标 `unable` 或 `partial`）：meta.json 缺失或坐标标定信息不足；图片损坏无法读取；系列颜色无法解析且无法区分系列；坐标框无法确定。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供曲线图片 + `meta.json` 并要求「恢复数据 / 数字化 / 重绘 / 提取曲线 / digitize」。
2. `case.json` + `task.md` 指向曲线图片数据恢复任务。
3. 出现触发词：曲线数据恢复、曲线数字化、图片转数据、对数轴反算、坐标标定、可编辑重绘、估读、digitize。

---

## 3. 输入与输出

**输入**
- `图片`：PNG 或 JPG 的二维折线图/竖棒图。
- `meta.json`：坐标刻度、轴类型、轴名称、各系列名称/颜色/图表类型。字段命名可能有差异，脚本做宽松匹配。**读实际文件，不凭文件名臆造。**

**输出（写入输出目录）**
- `data.csv`：表头固定 `series,x,y`，每行一个恢复点（折线逐列估读、竖棒为柱心 x 与柱高 y）。
- `figure.svg`：重绘矢量图，文字为 `<text>`（可编辑），曲线/柱子为真实 `<path>`/`<rect>` 矢量图元，不嵌入位图。
- `result.json`：平台统一结果（`case_id`、`status`、`main_result`、`evidence`、`uncertainty`、`changes`、`limits`）。

---

## 4. 工作流程

> 详细规则见 `references/digitize-workflow.md`；可复跑参考实现见 `digitize.py`（`python digitize.py <图片> <meta.json> <输出目录>`）。

### 第 1 步 — 读取输入，解析 meta 与坐标框

1. 读 `meta.json`，解析：`case_id`、`x_axis`/`y_axis`（label、type∈{linear,log,proportional}、min/max 或 ticks）、`series`（name、color、type∈{line,bar}）、可选显式 `plot_area`（像素框）。
2. 读图片为 RGB 数组与灰度图。
3. 确定坐标框：优先 meta 显式 `plot_area`/`axes_bbox`；否则按近黑长线段自动检测坐标框（见 workflow）。检测不到 → `unable`。

### 第 2 步 — 坐标标定（像素→数值）

1. 每根轴建立 `AxisCalibration`：
   - 优先「刻度+像素位置」（`ticks: [{value, pixel}]`），np.interp 插值，最准确、与轴边距无关。
   - 其次 `min/max`（按坐标框两端映射，**假设 min/max 与坐标框两端一致**）。
   - 再次「纯值刻度」（假设沿轴均匀分布，x 从左到右、y 从上到下）。
2. **对数轴**：在 `log10` 工作空间插值，再 `10**w` 换回原单位；`min/max` 必须 >0，否则标 `uncertainty`。
3. **按坐标框高度比例**：等同线性，默认 `0..1`（高度占比），meta 可给显式范围。
4. 估算每像素数值步长，写入 `estimated_precision`（诚实报告估读精度）。

### 第 3 步 — 按颜色区分并提取系列

1. 每个系列按 `meta` 颜色生成 RGB 距离掩膜（容差约 70）。
2. **折线**：逐像素列取该系列像素的竖直中位（用合并细缝后的最长竖段，抗线宽与图例干扰）。
3. **竖棒**：柱子为「底部锚定」的竖直结构；合并细缝（跨越叠加线条），取下沿最低段的顶部为柱高，忽略图例小色块与顶部杂线。
4. 像素坐标经第 2 步标定换算为数据坐标；折线超 3000 点时按列采样。

### 第 4 步 — 写 data.csv 与 figure.svg

1. `data.csv`：表头 `series,x,y`，数值用 6 位有效数字（不扩展精度）。
2. `figure.svg`：用 matplotlib（`svg.fonttype='none'`）重绘，轴名/范围/刻度/系列颜色/图例与 meta 对应；对数轴设 `yscale('log')`；竖棒用恢复的柱宽。**确认 SVG 无 `<image>` 位图、文字为 `<text>`。**

### 第 5 步 — 写 result.json（证据/不确定性/限制）

1. `status`：全部系列成功提取 → `success`；有系列因颜色/标定问题未提取 → `partial`。
2. `main_result`：`data_csv`/`figure_svg`/`series`（每系列点数与范围）/`axes`/`calibration`（来源）/`estimated_precision`。
3. `evidence`：坐标框、每系列点数等「结论→定位」映射；`uncertainty`：估读精度、对数轴范围外不外推、未能提取的系列；`limits`：部分完成说明。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 meta.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "data_csv": "data.csv",
    "figure_svg": "figure.svg",
    "series": [
      {"name": "Sample A", "color": "#d62728", "type": "line", "points": 928,
       "x_min": 0.0, "x_max": 10.0, "y_min": 20.26, "y_max": 81.85}
    ],
    "axes": {
      "x": {"label": "Time (s)", "type": "linear", "min": 0.0, "max": 10.0},
      "y": {"label": "Response", "type": "linear", "min": 0.0, "max": 100.0}
    },
    "calibration": {"plot_area_source": "auto", "x_source": "min_max_range", "y_source": "min_max_range"},
    "estimated_precision": {"x_value_per_pixel": "0.0107", "y_value_per_pixel": "0.162"}
  },
  "evidence": [
    {"claim": "坐标框像素范围", "location": "plot_area", "quote": "[149,95,1080,712]", "confidence": "medium"}
  ],
  "uncertainty": ["恢复精度受限于图片分辨率，不等同于找回原始测量精度"],
  "changes": [],
  "limits": ""
}
```

字段要求：`main_result` 放真正产出（数据表、SVG、系列统计、轴、标定来源、估读精度）；`evidence` 是「结论→定位」映射；`uncertainty` 明确无法判断项；`limits` 说明部分完成限制。**另须镜像 `case.json` 中 `output_contract` 的全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 缺 meta.json | 文件不存在 | `unable`，写明缺文件。 |
| 缺图片/图片损坏 | 打开报错 | `unable`，写明图片路径与错误。 |
| 坐标框无法确定 | 无 plot_area 且自动检测失败 | `unable`，请用 meta 显式给 plot_area 或刻度像素位置。 |
| 标定信息不足 | 轴无 min/max 且刻度 <2 | `unable`，写明需给 min/max 或至少两个刻度。 |
| 对数轴 min/max ≤0 | log 轴给非正值 | 标 `uncertainty`，`limits` 说明，不外推。 |
| 系列颜色无法解析 | norm_color 返回 None | 该系列不提取，标 `partial` + `uncertainty`。 |
| 某系列颜色在图内无像素 | 掩膜为空 | 该系列 0 点，标 `partial`，`uncertainty` 说明可能颜色不符。 |
| 图像有轴边距 | 数据不贴坐标框两端 | 用刻度+像素位置标定最准确；min/max 标定按坐标框假设，标 `uncertainty`。 |
| 未恢复任何数据 | rows 为空 | `unable`，写明颜色/坐标框可能不匹配。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`；绝不把「估读」写成「精确测量」。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`curve.png`（折线 + 竖棒）+ `meta.json`（x 线性 0..10，y 线性 0..100，系列 Alpha=#d62728 折线、Beta=#1f77b4 竖棒）。

**调用方式**：`python digitize.py curve.png meta.json out/` → 产出 `data.csv` + `figure.svg` + `result.json`。

**示意输出片段**（节选，仅演示结构，**非任何正式案例答案**）：

```csv
series,x,y
Alpha,0,20.26
Alpha,0.0107,20.33
Beta,1,39.9
Beta,2,54.9
```

> 以上数值均为**示意**，运行时一律以实际图片与 meta.json 为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 坐标标定覆盖线性/对数/按高度比例三种纵轴，对数轴在 log10 空间反算后换回原单位。
4. ☐ 系列按 meta 颜色区分，折线与竖棒提取路径分别实测。
5. ☐ 竖棒提取「底部锚定 + 合并细缝」，不被图例色块/叠加线条干扰。
6. ☐ `data.csv` 表头固定 `series,x,y`，数值不扩展精度、不谎报精度。
7. ☐ `figure.svg` 文字为 `<text>`（可编辑）、数据对象为真实矢量、无 `<image>` 位图嵌入。
8. ☐ 重绘轴名/范围/刻度/颜色/图例与 meta 对应。
9. ☐ `result.json` 含 `case_id`、`status` 如实、`evidence`/`uncertainty`/`changes`/`limits` 齐全，估读精度如实写入。
10. ☐ 未恢复项诚实标 `partial`/`unable` 并说明人工接管位置。
11. ☐ 脚本确定性、可复跑；无预制答案、无凭证。
