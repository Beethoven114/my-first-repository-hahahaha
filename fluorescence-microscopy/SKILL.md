---
name: fluorescence-microscopy
description: "当用户需要把多样品、多通道的 16 位荧光显微图拼成组图并标注比例尺时触发：读取 figure.json 与多页 16 位灰度 TIFF，从 OME-XML 或同名 JSON 元数据解析物理像素尺寸/位深/通道，核对样品与通道对应，统一同一通道在不同样品间的灰度显示范围，按给定颜色做伪彩与多通道合成 Merge，按物理像素尺寸换算并绘制比例尺，产出 figure.svg/figure.pdf（图像保留位图、文字可编辑）、300dpi figure.png、figure_info.json 与 result.json。触发词：荧光显微、组图、Merge、伪彩、通道合成、比例尺、16 位 TIFF、物理像素尺寸、DAPI、GFP、microscopy、scale bar。"
---

# fluorescence-microscopy — 荧光显微组图与比例尺

把多样品、多通道的 16 位荧光显微图拼成组图：按给定颜色伪彩、合成 Merge、统一显示范围、按物理像素尺寸画比例尺。核心标准八个字：**通道对齐、范围统一、比例准确、不改图像**。

---

## 1. 用途与边界

**解决什么**
- 读取 `figure.json`（样品、通道、颜色、Merge、比例尺长度、显示范围）与多页 16 位灰度 TIFF。
- 从 OME-XML 或同名 JSON 解析物理像素尺寸、位深、通道信息（单位换算 nm/µm/mm→µm）。
- 核对样品 × 通道对应，按通道给定颜色做伪彩，多通道加性合成 Merge。
- 同一通道在不同样品间使用**统一**灰度显示范围。
- 按物理像素尺寸换算比例尺长度（长度 µm / 像素尺寸 = 像素数）并绘制。
- 产出 `figure.svg`/`figure.pdf`（显微图像保留位图、文字可编辑）、`figure.png`（300 dpi）、`figure_info.json`、`result.json`。

**不解决什么**
- 不做细胞计数、图像分割、病理诊断等额外图像分析。
- 不用生图模型重绘或篡改真实显微结构；不做非等比拉伸或裁剪视野。
- 不自行决定通道配色（颜色以 figure.json 为准）。

**适用 / 不适用**
- 适用：多样品多通道 16 位灰度 TIFF + figure.json + OME-XML/JSON 元数据。
- 不适用（须标 `unable`/`partial`）：缺 figure.json、无有效图像、元数据缺失（物理像素尺寸缺失则比例尺无法准确换算，标 `partial`）。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供荧光显微 TIFF + figure.json 并要求「组图 / Merge / 伪彩 / 比例尺」。
2. `case.json` + `task.md` 指向荧光显微组图任务。
3. 出现触发词：荧光显微、组图、Merge、伪彩、通道合成、比例尺、16 位 TIFF、DAPI、GFP、microscopy、scale bar。

---

## 3. 输入与输出

**输入（输入目录）**
- `figure.json`：`samples`（name→file，多页 TIFF 页序=通道顺序；或 `images` 显式映射）、`channels`（name→color）、`merge`、`scale_bar_um`、可选 `display_range`、`metadata`。
- 多页 16 位灰度 TIFF（每个样品一个多页文件，或显式 `images` 映射到 file+page）。
- 元数据：OME-XML 或同名 JSON（`physical_size_x/y`、`unit`、`bit_depth`）。**读实际文件，不凭文件名臆造。**

**输出（写入输出目录）**
- `figure.svg` / `figure.pdf`：显微图像保留为位图（`<image>`），文字（样品名/通道名/比例尺数值）为可编辑 `<text>`。
- `figure.png`：300 dpi 位图组图。
- `figure_info.json`：像素尺寸、位深、显示范围、比例尺、各图像宽高等实测信息。
- `result.json`：平台统一结果。

---

## 4. 工作流程

> 详细规则见 `references/microscopy-workflow.md`；可复跑参考实现见 `make_figure.py`（`python make_figure.py <输入目录> <输出目录>`）。

### 第 1 步 — 读 figure.json 与元数据

1. 解析 figure.json：样品、通道（名+颜色）、Merge、比例尺长度、显示范围、布局。
2. 定位并解析元数据（spec.metadata_file 优先，否则同名 JSON、`*.json`、`*.ome.xml`）：物理像素尺寸（x/y）、单位、位深。
3. 单位换算 nm/µm/mm → µm（1nm=0.001µm，1mm=1000µm）。

### 第 2 步 — 读 TIFF，核对样品×通道

1. 用 PIL 逐页读 16 位 TIFF（`I;16`→uint16 numpy），记录每页宽高与 dtype/位深。
2. 页序 = 通道顺序（或按 `images` 显式映射），把每页归到 (样品, 通道)。
3. 页数不足/文件缺失 → `unable`；位深从 dtype 推断，与元数据交叉核对。

### 第 3 步 — 统一显示范围（同通道跨样品一致）

1. 每个通道收集**所有样品**的像素值，计算统一 [vmin, vmax]。
2. figure.json 显式 `display_range[channel]` 优先；否则用全局 0.5%–99.5% 分位数（抗热像素）。
3. 伪彩：把强度线性映射到 [0,1] × 通道颜色 → RGB；Merge = 各通道 RGB 加性叠加后裁剪到 255。

### 第 4 步 — 组图与比例尺

1. matplotlib 网格：行=样品，列=通道（+Merge 列）。`imshow` 以物理单位 extent 显示，`aspect='equal'` **保持完整视野与原始纵横比，不裁剪、不非等比拉伸**。
2. 比例尺：长度 = `scale_bar_um / 物理像素尺寸`，在数据坐标（µm）中画等长横条 + 数值，每样品画在第一个面板。
3. 导出 `figure.svg`（文字 `<text>` 可编辑、图像 `<image>` 位图）、`figure.pdf`、`figure.png`（dpi=300）。

### 第 5 步 — 写 figure_info.json 与 result.json

1. `figure_info.json`：物理像素尺寸（含单位与 µm）、位深、比例尺、每通道显示范围、各图像宽高/dtype。
2. `result.json`：`main_result`（产物/样品/通道/显示范围/比例尺/位深）；`evidence` 逐通道「范围统一」与「比例尺长度」；`uncertainty` 记录元数据缺失/位深推断等。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 figure.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "figure_svg": "figure.svg",
    "figure_pdf": "figure.pdf",
    "figure_png": "figure.png",
    "info": "figure_info.json",
    "samples": ["Sample_A", "Sample_B"],
    "channels": ["DAPI", "GFP"],
    "merge": true,
    "display_range": {"DAPI": [0.0, 56149.0], "GFP": [0.0, 49983.0]},
    "scale_bar_um": 10.0,
    "bit_depth": 16
  },
  "evidence": [
    {"claim": "通道 DAPI 显示范围统一为 [0, 56149]（跨样品一致）",
     "location": "figure_info.json display_range", "quote": "[0.0, 56149.0]", "confidence": "high"},
    {"claim": "比例尺 10 um = 100.000 像素", "location": "figure_info.json scale_bar_um",
     "quote": "10.0", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [],
  "limits": ""
}
```

字段要求：`main_result` 放真正产出；`evidence` 是「结论→定位」映射；`uncertainty` 明确无法判断项；`limits` 说明部分完成限制。**另须镜像 `case.json` 中 `output_contract` 的全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 缺 figure.json | 文件不存在 | `unable`，写明缺文件。 |
| 缺 TIFF/页数不足 | 打开报错或页 < 通道数 | `unable`，写明样品与页数。 |
| 无有效图像 | 未读到任何通道 | `unable`，写明解析结果。 |
| 元数据缺失 | 未解析出物理像素尺寸 | `partial`，比例尺无法准确换算，`uncertainty` 说明。 |
| 单位无法识别 | unit 非 nm/µm/mm | 按 µm 兜底并 `uncertainty` 说明。 |
| 位深缺失 | 元数据无 SignificantBits | 从 TIFF dtype 推断并 `uncertainty` 说明。 |
| 非方形像素 | size_x ≠ size_y | 用物理 extent 保持真实纵横比，`figure_info.json` 记录 x/y。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`；**绝不裁剪视野、绝不非等比拉伸、绝不生成式篡改图像**。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：输入目录含 `figure.json`（2 样品 × DAPI/GFP，merge，scale_bar_um=10）+ `sample_a.tif`/`sample_b.tif`（多页 16 位灰度）+ `metadata.json`（0.1µm/pixel，16bit）。

**调用方式**：`python make_figure.py 输入目录 输出目录` → 产出 figure.svg / figure.pdf / figure.png / figure_info.json / result.json。

**示意输出片段**（节选，仅演示结构，**非任何正式案例答案**）：

```json
{
  "display_range": {"DAPI": [0.0, 56149.0], "GFP": [0.0, 49983.0]},
  "scale_bar_um": 10.0,
  "physical_pixel_size": {"x": 0.1, "y": 0.1, "unit": "um", "x_um": 0.1, "y_um": 0.1}
}
```

> 以上数值均为**示意**，运行时一律以实际 TIFF 与元数据为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 样品 × 通道对应正确，页序/显式映射无误。
4. ☐ 物理像素尺寸与位深从 OME-XML/JSON 正确解析，单位换算正确。
5. ☐ 同一通道跨样品显示范围统一（显式或全局分位数），无「同通道不同亮度」。
6. ☐ 伪彩与 Merge 按 figure.json 颜色正确合成。
7. ☐ 比例尺长度 = scale_bar_um / 物理像素尺寸，数值与绘制一致。
8. ☐ 完整视野与原始纵横比保留（不裁剪、不非等比拉伸）。
9. ☐ figure.svg/figure.pdf 图像保留位图、文字可编辑；figure.png 为 300 dpi。
10. ☐ `figure_info.json` 与导出文件、result.json 数字一致；无生成式伪造。
11. ☐ `result.json` 含 `case_id`、`status` 如实、`evidence`/`uncertainty`/`changes`/`limits` 齐全；脚本确定性、可复跑；无凭证。
