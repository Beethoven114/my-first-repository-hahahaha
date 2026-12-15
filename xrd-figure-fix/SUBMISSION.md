# SUBMISSION — xrd-figure-fix（XRD 图稿自查与修复）

## 好任务

XRD 曲线的数据本身往往没问题，但拼图和标注时极易出错：峰位标签标错一位、样品名两个面板里混淆、PDF 标准卡片编号抄错一位、图例颜色与曲线对不上。这类错误靠人工逐项比对既费时又容易漏，而一旦交付到论文里，就会让读者对整张图的数据产生怀疑。

现有 AI 直接改 SVG 的典型失败是：用正则全局替换，破坏命名空间与属性；把卡片编号 `01-234-9999` 里的 `01` 误当峰位；改标注时把正确的实验曲线 path 也动了；重新导出的 PNG 与 SVG 不一致；修复记录与实际改动对不上。

因此，把「对照 data.json 找标注错误、只改错处、保留曲线、重新导出」做成一个**可被 Agent 调用、确定性、可复跑**的 Skill，是真实、高频、可逐项核验的问题，值得做。

## 好作品

本作品是一个 Skill：`xrd-figure-fix`，由 `SKILL.md`（本体）+ `references/`（修复工作流、质量自检清单）+ 可复跑脚本 `fix_figure.py` 组成。

**调用**：`python fix_figure.py <图稿包目录> <输出目录>`。脚本用 lxml 按 XML 结构逐元素读写 SVG（不破坏命名空间/属性/`<tspan>`），把 data.json 归一为权威模型（样品名/颜色/PDF 编号/峰位），然后按「PDF 卡片编号 → 峰位标签 → 样品名 → 颜色」的顺序逐元素对照修复：只改应改的文本与颜色，**实验曲线 path 的 `d` 属性原样保留**。修复后重新导出 figure.png（优先平台 tools/svg2png.py，兜底内置光栅化），产出 issues.json（逐项问题+修复）与 result.json（evidence/changes/uncertainty 齐全）。

**关键判断规则**：峰位标签用「整段为数字[°][(hkl)]」的严格判定 + 0.5° 容差，接近才修、不接近标待复核不改；卡片编号优先于峰位判定；颜色归一为 `#rrggbb` 后精确比对；归属不到样品的元素不改、标 `fixed=false`。

**适用**：约定双面板模板 XRD 图稿包，data.json 含样品名/颜色/PDF 编号/峰位。**不适用**：无 data.json、无 figure.svg、data.json 解析不出样品（如实 `unable`/`partial`）。

## 好效果

用自备样例实测（本机 Python，lxml + PIL）：构造一个双面板 2 样品图稿包，故意注入 5 处错误——峰位 `18.7°`（应为 18.5°）、PDF `01-234-9999`（应为 01-234-5678）、panel-2 样品名 Sample-A 写成 Sample-B、图例两色互换。运行 `fix_figure.py` 后：5 处错误全部找全并修对，`issues_found=5, issues_fixed=5`，4 条曲线 path 的 `d` 属性逐字节未改（`curve_paths_preserved=4`），正确峰位 `35.2°/43.6°/20.1°/38.4°` 未被误改，figure.png 经 tools/svg2png.py 由修复后 SVG 重新导出，issues.json 与 result.json 数字一致。

仍会失败/受限的情况：SVG 模板与约定差异很大或缺少 `data-sample` 等标识时，归属靠颜色/文本启发式，可能把极少数元素标 `fixed=false`（不改、如实说明）；峰位与 data.json 全部期望峰相差 > 0.5° 的标签按「不接近不改」保守处理；兜底光栅化清晰度低于专业 SVG 渲染器（仅在平台未提供 svg2png.py 且无 cairosvg 时使用）。
