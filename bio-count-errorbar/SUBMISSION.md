# SUBMISSION — bio-count-errorbar（生物实验样本计数与误差线）

## 好任务

同一个生物样本重复测三次，并不等于有三个独立样本；把技术重复当独立样本、配对关系处理不当，或没说清误差线含义，都会让散点、样本数、均值和图注互相矛盾。这类错误靠人工逐列核对既费时又易漏，且一旦图注里的 n 和图里的点对不上，整张图的统计可信度就崩塌。

现有 AI 直接处理的典型失败是：把技术重复行数当样本数 n；配对设计缺数据的个体没整体剔除；SD 和 SEM 混用；对数口径按算术平均算（应为几何均值）；图注与图、与统计数字对不上。

因此，把「技术重复先聚合、配对整体剔除、SD/SEM 区分、线性/对数口径正确、图与图注一致」做成一个**可被 Agent 调用、确定性、可复跑**的 Skill，是真实、高频、可逐项核验的问题，值得做。

## 好作品

本作品是一个 Skill：`bio-count-errorbar`，由 `SKILL.md`（本体）+ `references/`（统计工作流、质量自检清单）+ 可复跑脚本 `make_plot.py` 组成。

**调用**：`python make_plot.py <raw.csv> <design.json> <输出目录>`。脚本先解析 design.json（列名映射/组别顺序/配对/误差线/口径/中心值规则，宽松键名），读 raw.csv（多编码/BOM 容忍）识别组别/个体/技术重复/测量值/配对列，然后**技术重复在工作尺度聚合到个体层级**，再做配对整体剔除与样本统计（中心值 mean/median、SD ddof=1 或 SEM、log 口径先 log10 再换回原单位），最后用 matplotlib 绘制个体散点 + 中心值 + 误差线 + 配对连线 + n 标注，导出 `figure.svg`/`figure.png`(600dpi)、生成英文 `caption.txt`、写 `result.json`。

**关键判断规则**：技术重复先于样本统计（顺序不可颠倒）；n 只数个体层级；配对键必须在所有组出现否则整体剔除；SD 与 SEM 严格区分；线性=算术均值、对数=几何均值（误差界为 `10^(log均值±log误差)`）。

**适用**：长表 raw.csv + design.json，组别数/技术重复次数/是否配对/误差线类型/口径在题目声明范围内变化。**不适用**：无有效数据行、列名无法识别、design.json 缺失、log 口径原始值 ≤0（如实 `unable`/`partial`）。

## 好效果

用自备样例实测（本机 Python + numpy/pandas/matplotlib）：

- **线性 + SD（未配对）**：Control 组 3 个个体各 3 个技术重复（10/11/12、20/21/22、30/31/32）→ 技术重复聚合得 [11,21,31]，n=3、mean=21、SD=10；Treat 组得 n=3、mean=26、SD=10，图、caption、result.json 三处数字一致。
- **对数 + SEM（几何均值）**：Low 组原始值 10/100/1000 的个体 → log10 聚合后几何均值 100.03、SEM 误差界 [26.5, 377.0]（即 `10^(2.000±0.576)`），对数反算正确。
- **配对 + 缺失数据**：Before/After 四只个体，S4 缺 After → 整体剔除，n=3/n=3，`status=partial`，剔除名单写入 uncertainty，caption 注明「1 key excluded」。
- **产物**：figure.svg（`svg.fonttype='none'`，文字可编辑）、figure.png（600dpi）、caption.txt、result.json 均产出。

仍会失败/受限的情况：若 CSV 列名与常见别名差异大且 design.json 未显式指定列名，会 `unable` 并提示补齐；n<2 的组离散度无法估计（SD 记 0 并说明）；对数口径仅对正值成立（≤0 行跳过并记录）。
