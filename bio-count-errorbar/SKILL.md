---
name: bio-count-errorbar
description: "当用户需要按给定实验设计完成生物实验样本的统计作图与误差线标注时触发：读取 raw.csv 与 design.json（实验组别/独立个体/技术重复/配对关系/误差线类型/线性或对数口径），先把技术重复聚合到个体层级、再计算样本统计，区分 SD 与 SEM，正确区分独立样本与技术重复、正确处理配对设计（缺失任一条件的个体整体剔除），产出 figure.svg、600dpi figure.png、英文 caption.txt 与 result.json。触发词：样本计数、误差线、技术重复、独立样本、SD、SEM、几何均值、配对设计、统计作图、组间比较、bio-count、make_plot。"
---

# bio-count-errorbar — 生物实验样本计数与误差线

把「同一个样本重复测三次 ≠ 三个独立样本」这条核心纪律落到脚本里：按 `design.json` 的实验设计，先把技术重复聚合到个体层级，再算样本数 n 与统计结果，绘制散点 + 中心值 + 误差线，生成与图完全一致的英文图注。核心标准八个字：**先聚重复、再算样本、口径一致、图注相符**。

---

## 1. 用途与边界

**解决什么**
- 读取 `raw.csv`（长表）与 `design.json`（组别/个体/技术重复/配对/误差线/口径/中心值规则）。
- 技术重复先聚合：同一 (组别, 个体) 的技术重复在工作尺度上取均值，得到个体层级值。
- 计算样本统计：有效样本数 n、中心值（均值/中位数）、误差线（SD 或 SEM）。
- 配对设计：缺少任一条件数据的个体整体剔除。
- 产出 `figure.svg`（矢量、文字可编辑）、`figure.png`（600 dpi）、`caption.txt`（英文图注）、`result.json`。

**不解决什么**
- 不新增显著性检验（p 值、t 检验、方差分析等），不推导新的科学结论。
- 不自行选择统计方法——所有汇总规则由 `design.json` 明确提供。
- 不补造缺失数据：缺失/非法值只跳过，绝不插值或捏造。
- 不做「视觉数据点重叠」层面的额外去重（技术重复 vs 独立样本的区分以实验设计为准）。

**适用 / 不适用**
- 适用：长表 raw.csv + design.json，组别数量、技术重复次数、是否配对、误差线类型、线性/对数口径在题目声明范围内变化。
- 不适用（须标 `unable`/`partial`）：raw.csv 无有效数据行、无法识别列名、design.json 缺失、对数口径下原始值 ≤0。

---

## 2. 触发条件

满足任一即调用本 Skill：
1. 用户提供 raw.csv + design.json 并要求「统计作图 / 误差线 / 样本计数 / 组间比较」。
2. `case.json` + `task.md` 指向生物实验统计作图任务。
3. 出现触发词：样本计数、误差线、技术重复、独立样本、SD、SEM、几何均值、配对设计、统计作图、make_plot。

---

## 3. 输入与输出

**输入**
- `raw.csv`：原始实验数据长表，至少含组别、独立个体、测量值列，可选技术重复列、配对列。列名可能有差异，脚本做宽松匹配。**读实际文件，不凭文件名臆造。**
- `design.json`：`groups`（组别顺序，可选）、`errorbar`（SD/SEM）、`scale`（linear/log）、`center`（mean/median）、`paired`（true/false）、可选 `columns`（显式列名映射）与 `pair_column`。

**输出（写入输出目录）**
- `figure.svg`：矢量统计图（文字 `<text>` 可编辑）。
- `figure.png`：600 dpi 位图。
- `caption.txt`：英文图注（样本数、中心值、误差线、口径、配对关系）。
- `result.json`：平台统一结果。

---

## 4. 工作流程

> 详细规则见 `references/stat-workflow.md`；可复跑参考实现见 `make_plot.py`（`python make_plot.py <raw.csv> <design.json> <输出目录>`）。

### 第 1 步 — 读 design.json 与 raw.csv，锁定口径

1. 解析 design.json：组别顺序、误差线类型（SD/SEM）、口径（linear/log）、中心值（mean/median）、是否配对、列名映射。
2. 读 raw.csv（容忍 BOM/多编码），识别组别/个体/技术重复/测量值/配对列（宽松键名；design.json 显式列名优先）。
3. 无法识别必需列 → `unable`，写明缺失列。

### 第 2 步 — 技术重复聚合（先于样本统计）

1. 工作尺度：linear 用原始值；log 先取 `log10(v)`（v≤0 该行跳过并记录）。
2. 同一 (组别, 个体) 的所有技术重复在工作尺度取**均值**，得到个体层级值。
3. 缺失/非法值只跳过，不补造；跳过的行计入 `uncertainty`。

### 第 3 步 — 配对处理与样本统计

1. 配对设计：配对键（默认个体列，可用 `pair_column` 覆盖）必须出现在**所有**组别中，缺失任一组的配对键**整体剔除**（从所有组剔除），并记录剔除名单。
2. 每组的有效样本数 n = 该组个体层级值的个数。
3. 中心值：mean=算术均值（linear）/几何均值（log 口径下取 10^均值）；median=中位数。
4. 误差线：SD = 样本标准差（ddof=1）；SEM = SD/√n。n<2 时 SD 记 0 并标 `uncertainty`。
5. 换回原单位：log 口径下中心 = `10^center_work`，误差界 = `10^(center_work ± error_work)`（几何意义下的不对称误差线）。

### 第 4 步 — 绘图与图注

1. matplotlib（`svg.fonttype='none'`）：个体数据点散点（确定性水平散开）、中心值（红色短横）、误差线（蓝色竖线 + 端帽）、配对连线（灰细线）、样本数 n 标注。
2. log 口径设 `yscale('log')`；轴标签、组别顺序与 design.json 一致。
3. 导出 `figure.svg` 与 `figure.png`（dpi=600）。
4. `caption.txt`（英文）：中心值类型、误差线类型、每组样本数、技术重复聚合说明、口径、配对关系，与图与 result.json 完全一致。

### 第 5 步 — 写 result.json

1. `main_result`：`groups[]`（每组 n/center/center_type/errorbar_type/error_low/error_high/scale）、`scale`、`center_type`、`errorbar_type`、`paired`、产物文件名。
2. `evidence`：每组「结论→定位」映射；`uncertainty`：跳过的行、剔除的个体、对数口径说明；`limits`：配对剔除等部分完成说明。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 design.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "figure_svg": "figure.svg",
    "figure_png": "figure.png",
    "caption": "caption.txt",
    "scale": "linear",
    "center_type": "mean",
    "errorbar_type": "SD",
    "paired": false,
    "groups": [
      {"group": "Control", "n": 3, "center": 21.0, "center_type": "mean",
       "errorbar_type": "SD", "error_low": 11.0, "error_high": 31.0, "scale": "linear"}
    ]
  },
  "evidence": [
    {"claim": "组 Control：n=3，mean=21.0，SD 误差线 [11.0, 31.0]",
     "location": "caption.txt + figure", "quote": "…", "confidence": "high"}
  ],
  "uncertainty": ["对数口径：…"],
  "changes": [],
  "limits": ""
}
```

字段要求：`main_result` 放真正产出；`evidence` 是「结论→定位」映射；`uncertainty` 明确无法判断项；`limits` 说明部分完成限制。**另须镜像 `case.json` 中 `output_contract` 的全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 缺 raw.csv / design.json | 文件不存在 | `unable`，写明缺文件。 |
| 无法识别列名 | 必需列检测失败 | `unable`，提示在 design.json 的 `columns` 显式指定。 |
| 无有效数据行 | agg 为空 | `unable`，写明解析结果。 |
| log 口径出现 ≤0 值 | `v <= 0` | 该行跳过并记录，`uncertainty` 说明。 |
| 配对缺失个体 | 配对键不在所有组 | 整体剔除，`status=partial`，名单写入 `uncertainty`/`limits`。 |
| 某组 n<2 | 离散度无法估计 | SD 记 0，`uncertainty` 说明。 |
| 显式列名对不上 | resolve_column 报错 | `unable`，写明指定列名在表头不存在。 |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`；绝不把技术重复当独立样本、绝不补造数据。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`raw.csv`（组别/个体/技术重复/值）+ `design.json`（groups=["Control","Treat"]，SD，linear，mean，paired=false）。

**调用方式**：`python make_plot.py raw.csv design.json out/` → 产出 figure.svg / figure.png / caption.txt / result.json。

**示意输出片段**（节选，仅演示结构，**非任何正式案例答案**）：

```json
{
  "groups": [
    {"group": "Control", "n": 3, "center": 21.0, "center_type": "mean",
     "errorbar_type": "SD", "error_low": 11.0, "error_high": 31.0, "scale": "linear"}
  ]
}
```

```text
Figure: individual sample values (points), central tendency (red dash) and
standard deviation (SD) error bars (blue). Sample sizes: n=3, n=3. ...
```

> 以上数值均为**示意**，运行时一律以实际 raw.csv 与 design.json 为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 技术重复先聚合到个体层级，再算样本统计（顺序不可颠倒）。
4. ☐ 线性口径算术均值、对数口径几何均值（log10 聚合/统计后换回原单位）实现正确。
5. ☐ SD 与 SEM 区分正确（SEM=SD/√n；SD 用 ddof=1）。
6. ☐ 配对设计缺失任一条件的个体整体剔除，名单写入 uncertainty/limits。
7. ☐ 中心值 mean/median 按 design.json 规则正确。
8. ☐ 图中个体点、中心值、误差线、n 标注与 caption.txt、result.json 数字完全一致。
9. ☐ figure.svg 文字可编辑、figure.png 为 600 dpi。
10. ☐ `result.json` 含 `case_id`、`status` 如实、`evidence`/`uncertainty`/`changes`/`limits` 齐全。
11. ☐ 缺失数据只跳过不补造；脚本确定性、可复跑；无预制答案、无凭证。
