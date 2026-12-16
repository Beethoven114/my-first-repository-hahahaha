---
name: artwork-export-preflight
description: "当用户需要按给定技术规范导出科研图稿（TIFF/PDF/EPS）并检查实际生成文件是否达标时触发：读取技术要求（格式/物理尺寸/分辨率 dpi/颜色模式/压缩方式/字体嵌入/线宽/文件大小），调用已有 make_figure() 作图脚本导出目标格式，再真实读取文件逐项实测并产出 required/measured/pass 的预检报告。触发词：规范导出、导出检查、preflight、预检、TIFF、PDF、EPS、分辨率 dpi、颜色模式 CMYK、压缩方式、字体嵌入、线宽、图稿交付、export_artwork。"
---

# artwork-export-preflight — 规范导出与文件检查

按给定规范导出科研图稿（TIFF / PDF / EPS），并**真实读取生成的文件**逐项检查，产出 `preflight.json`（每项 required / measured / pass + all_pass）与 `result.json`。核心标准八个字：**照要求导、照实文件测、不过就报、不谎报**。

---

## 1. 用途与边界

**解决什么**
- 读取技术要求配置（file_name、格式、物理尺寸、分辨率 dpi、颜色模式、压缩方式、字体嵌入、透明度、线宽、文件大小限制）。
- 调用平台提供的 `make_figure() -> matplotlib Figure` 作图脚本，按规格导出 TIFF / PDF / EPS。
- 对**真实生成的文件**逐项实测：格式（魔数）、物理尺寸（TIFF dpi 标签 / PDF MediaBox / EPS BoundingBox）、分辨率 dpi、颜色模式、压缩方式、字体是否嵌入、文件大小、线宽。
- 产出 `preflight.json`（每项 required/measured/pass + all_pass）与 `result.json`。

**不解决什么**
- 不新增科学数据分析、不重新设计科研内容（从已有 make_figure() 进入）。
- 不做图像内容审阅（是否「好看」、曲线含义），只做文件属性与导出完整性检查。
- 不承诺「已在某外部软件（Photoshop/Illustrator/…）中验证兼容」——**没跑过的软件绝不在报告里声称验证过**。
- 对内嵌位图/栅格化输出，不把改 dpi 标签或插值放大谎称为「恢复原生高分辨率细节」。

**适用 / 不适用**
- 适用：有 `make_figure()` 作图脚本 + 技术要求 JSON，目标为 TIFF/PDF/EPS。
- 不适用（须标 `unable` 或 `partial`）：作图脚本缺失 `make_figure()` 或返回非 Figure；目标格式不是 TIFF/PDF/EPS；要求文件缺失。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供技术要求 JSON + 作图脚本并要求「导出 / 检查 / 预检 / preflight / 交付」。
2. `case.json` + `task.md` 指向导出与文件检查任务。
3. 出现触发词：规范导出、导出检查、preflight、预检、TIFF、PDF、EPS、分辨率、dpi、颜色模式、CMYK、压缩、字体嵌入、线宽、图稿交付、export_artwork。

---

## 3. 输入与输出

**输入**
- 技术要求 JSON（要求.json）：`file_name`（决定目标格式）、`width`/`height` 与 `size_unit`（in/mm/cm）、`dpi`、`color_mode`（RGB/CMYK/L）、`compression`（lzw/deflate/jpeg/none/packbits）、`font_embedded`、`transparent`、`linewidth`、`max_file_size`。字段命名可能有差异，脚本对常见别名做了宽松匹配。**读实际文件，不凭文件名臆造。**
- 作图脚本（.py）：定义 `make_figure()`，返回 matplotlib Figure 对象（平台提供）。

**输出（写入输出目录）**
- 按 `file_name` 命名的图文件（.tiff/.pdf/.eps）。
- `preflight.json`：`all_pass` + `checks[]`（每项 item/required/measured/pass/source/note）+ `measured_summary`。
- `result.json`：平台统一结果。

---

## 4. 工作流程

> 详细规则见 `references/export-workflow.md`；可复跑参考实现见 `export_artwork.py`（`python export_artwork.py <要求.json> <作图脚本.py> <输出目录>`）。

### 第 1 步 — 读要求，锁定目标

1. 读要求.json，解析：目标文件格式（由 file_name 扩展名决定）、物理尺寸（归一为英寸）、dpi、颜色模式、压缩、字体嵌入、线宽、文件大小上限。
2. 校验目标格式 ∈ {tiff, pdf, eps}，否则 `unable`。

### 第 2 步 — 加载作图脚本并施加要求

1. 用 importlib 加载作图脚本，调用 `make_figure()` 取 Figure；缺函数/返回非 Figure → `unable`。
2. 施加要求：`set_size_inches`（按单位换算）、`set_dpi`、设置字体 family；线宽在测量阶段核对（不改动作者原始设计，只在预检中如实报告）。

### 第 3 步 — 导出目标格式

- **TIFF**：用 Agg 渲染成 RGBA 数组 → PIL 转目标颜色模式（RGB/L/CMYK）→ 按目标压缩（lzw/deflate/jpeg/packbits/none）与 dpi 标签落盘。
- **PDF**：`pdf.fonttype=42`（TrueType 以 Type42 嵌入）→ `PdfPages.savefig`，支持透明背景。
- **EPS**：`savefig(format='eps')`；EPS 默认不嵌字体（如实报告）。

### 第 4 步 — 真实文件实测（核心）

对**落盘后的文件**逐项实测（不是回读内存对象）：
- 格式：魔数（`II*`/`MM`=TIFF、`%PDF-`=PDF、`%!PS`=EPS）。
- 物理尺寸：TIFF 用像素宽 ÷ dpi 标签；PDF 用 MediaBox(pt→单位)；EPS 用 HiResBoundingBox/BoundingBox。
- dpi：TIFF 读 dpi 标签；PDF/EPS 为矢量，如实记 `vector`（dpi 只作用于栅格内容）。
- 颜色模式：TIFF 读 PIL mode；PDF 找 `/DeviceRGB|CMYK|Gray`；EPS 找 `setrgbcolor/setcmykcolor/setgray`。
- 压缩：TIFF 读 Compression 标签；PDF 找 `/FlateDecode|DCTDecode|LZWDecode`；EPS 检测 DCT。
- 字体嵌入：PDF 找 `/FontFile(2|3)`；EPS 找 `%%BeginFont/%%IncludeFont`。
- 文件大小：`os.path.getsize`。
- 线宽：从 Figure 的 Line2D/patches 艺术家 `get_linewidth()` 实测最小值（矢量格式线宽由图形对象决定，如实标注 source）。

### 第 5 步 — 写 preflight.json 与 result.json

1. 每项写 `{item, required, measured, pass, source, note}`；`all_pass = 所有 pass 的 AND`。
2. `result.json`：`status` = `success`(all_pass) / `partial`(有未达标)；`evidence` 逐项「要求 vs 实测」；`uncertainty` 记录未达标项的说明；`limits` 说明未达标数量。
3. **红线**：measured 必须是实测值，绝不写「应该/预计」；测不到就标 `source` 为真实来源并 `note` 说明，不编数值。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自要求.json 的 case_id，或要求文件名",
  "status": "success | partial | unable | refused",
  "main_result": {
    "output_file": "figure.tiff",
    "preflight": "preflight.json",
    "all_pass": true,
    "checks_passed": 7,
    "checks_total": 7,
    "measured_summary": {"format": "tiff", "width_in": 6.0, "dpi": 300.0, "color_mode": "RGB", "compression": "lzw", "font_embedded": null, "linewidth_min_pt": 1.5}
  },
  "evidence": [
    {"claim": "dpi：要求 300，实测 300.0", "location": "figure.tiff · dpi", "quote": "300.0", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [],
  "limits": ""
}
```

**preflight.json 结构**：`{ "all_pass": bool, "file": "…", "measured_summary": {…}, "checks": [ {"item","required","measured","pass","source","note"}, … ] }`。

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 缺要求.json | 文件不存在 | `unable`，写明缺文件。 |
| 目标格式不支持 | file_name 非 tiff/pdf/eps | `unable`，写明仅支持 TIFF/PDF/EPS。 |
| 作图脚本缺 make_figure() | 加载后无该属性 | `unable`，写明缺函数。 |
| make_figure() 返回非 Figure | 无 savefig 属性 | `unable`，写明返回类型。 |
| 导出抛异常 | savefig/render 报错 | `unable`，写明失败点与人工接管位置。 |
| 文件实测抛异常 | 打开/解析报错 | `unable`，写明实测失败点。 |
| 指标未达标 | 某 check pass=false | `status=partial`，`all_pass=false`，逐项写实测值。 |
| 测不到某指标 | 如 EPS 线宽/字体 | 标真实 source 与 note，不编数值。 |
| 输入含 UTF-8 BOM | json 解析报 BOM 错 | 用 `utf-8-sig` 读取，兼容 BOM。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：要求.json（file_name=figure.tiff, 6in×4in, 300dpi, RGB, lzw, 线宽 1.5, 上限 10MB）+ 作图脚本 make_figure.py（返回含 sin/cos 曲线的 Figure）。

**调用方式**：`python export_artwork.py 要求.json make_figure.py 输出目录` → 产出 figure.tiff + preflight.json + result.json。

**示意输出片段**（节选，仅演示结构，**非任何正式案例答案**）：

```json
{
  "all_pass": true,
  "file": "figure.tiff",
  "checks": [
    {"item": "format", "required": "tiff", "measured": "tiff", "pass": true, "source": "文件头/魔数"},
    {"item": "dpi", "required": 300.0, "measured": 300.0, "pass": true, "source": "TIFF dpi 标签"},
    {"item": "color_mode", "required": "RGB", "measured": "RGB", "pass": true, "source": "PIL Image.mode"},
    {"item": "compression", "required": "lzw", "measured": "lzw", "pass": true, "source": "TIFF Compression 标签"}
  ]
}
```

> 以上数值均为**示意**，运行时一律以实际要求与实际文件实测为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 三种格式（TIFF/PDF/EPS）导出分支均实现并实测。
4. ☐ 物理尺寸/dpi/颜色模式/压缩/字体嵌入/文件大小/线宽逐项有 required/measured/pass。
5. ☐ measured 全部来自真实文件实测（魔数/标签/MediaBox/BoundingBox/getsize/艺术家线宽），无「预计值」冒充实测。
6. ☐ 未声称「已在某软件验证兼容」；未把改 dpi 标签/插值放大谎称恢复高分辨率。
7. ☐ 单位换算正确（in↔mm↔cm，1in=25.4mm=2.54cm；pt→in 除以 72）。
8. ☐ CMYK/灰度/透明等要求的实现方式与限制如实说明（如 PDF CMYK 由 RGB 转换、EPS 不嵌字体）。
9. ☐ `all_pass` 是各 check 的 AND；`status` 如实（未达标写 partial）。
10. ☐ `result.json` 含 `case_id`、`status`、`evidence`/`uncertainty`/`changes`/`limits` 齐全。
11. ☐ 脚本确定性、可复跑，异常分支清楚；无预制答案、无凭证。
