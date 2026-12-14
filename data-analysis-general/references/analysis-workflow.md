# 科研数据分析详细工作流（references）

本文件是 `SKILL.md` 第 4 节的展开：给出数据画像、统计方法选型、图表选型、证据映射的可执行规则与默认口径。运行时一律以 `/input` 的字典、任务与材料为准；本文件提供**默认规则**，与字典/工单冲突时以字典/工单为准并记录。

---

## A. 数据画像字段清单

每列输出：`field`、`inferred_type`（numeric / categorical / coded_categorical / date / text / mixed）、`nunique`、`missing_types`（missing / not_detected / below_lod 各自计数）、`total`、`missing_rate`、数值列另给 `min/max/q1/q3/mean/std/median`，分类列另给 `top_values`（频次前 10）。

**类型判定规则（关键，避免编码型分类被当数值）**：
1. 数值列：非缺失值中可解析为 float 的比例 > 0.5。
2. 编码型分类：整数值但字典标为「状态/等级/物种/类别编码」→ 判 `coded_categorical`，**只做频次与分组，不聚合为数值**。
3. 真值 0 与「未检测」绝不混同：`0/0.0` 是数值 0；`ND/<0.1/空/-999` 是缺失/未检测/低于检出限。

---

## B. 缺失值四分类（只标不填）

| 类别 | 常见写法 | 处置 |
|---|---|---|
| 未检测 | `ND`/`n.d.`/`not detected`/`未检出`/`—` | 标 `not_detected`，不是 0 |
| 低于检出限 | `<0.1`/`≤0.01`/`<LOD`/`<LOQ` | 标 `below_lod`，保留阈值字符串，不把 `<0.1` 当 0.1 |
| 录入缺失 | 空/`-999`/`NA`/`N/A`/`null`/`.`/`·` | 标 `missing` |
| 真值 0 | `0`/`0.0`/`0.00` | 保留为 0 |

硬性规则：不按列均值/中位数填补；仅当字典/工单明确给出填补规则时才填，且填后写 `change_log`。

---

## C. 统计方法选型（方法随结构走）

### C.1 描述统计（数值列，必做）

n、缺失数、mean、std、median、min、q1、q3、max。缺失导致 n 变化必须写明。

### C.2 相关性

| 场景 | 方法 | 说明 |
|---|---|---|
| 连续、近似线性、无强离群点 | Pearson r | 报 r 与 p |
| 非正态 / 有离群点 / 单调关系 | Spearman ρ | 秩相关，报 ρ 与 p |
| 结论 | — | **只写「相关」，不写「因果」** |

### C.3 分组比较

| 组数 | 前提 | 首选 | 前提不满足时降级 |
|---|---|---|---|
| 2 | 正态 + 方差齐 | Student t | Welch t / Mann-Whitney U |
| 2 | 非正态 | Mann-Whitney U | 只报两组描述统计 |
| ≥3 | 正态 + 方差齐 | 单因素 ANOVA | Kruskal-Wallis |
| ≥3 | 非正态 | Kruskal-Wallis | 只报各组描述统计 |

**前置校验**：正态性（Shapiro-Wilk，n<5000）、方差齐性（Levene）、独立性、样本量、多重比较（多组两两比较需校正，如 Bonferroni/Holm）。

**结论口径**：p 值只描述「该假设下的概率」，不写「有差异即有临床意义」；样本内结论不推广到总体。

---

## D. 图表选型（图与数据同源）

| 数据形态 | 结论意图 | 图型 | 要点 |
|---|---|---|---|
| 单数值列 | 看分布 | 直方图 / 箱线图 | 箱线图标注 whisker 口径（1.5·IQR） |
| 两数值列 | 看关系 | 散点图 | 可叠加趋势线但注明 |
| 分类计数 | 看构成 | 柱状图 | y 轴注明是计数还是占比 |
| 分类 × 数值 | 分组比较 | 分组箱线图 / 均值±误差棒 | 误差棒注明 SD/SE/CI |
| 多数值列 | 看相关性 | 相关性热图 / 条形排序 | 标 r 值与显著性 |

**硬性规则**：误差棒注明类型；对数轴/截断轴明确标注；每张图的点/柱能对应到结果表的具体行或统计量；不放大或掩盖差异。

---

## E. 证据映射（逐条可核）

每个关键结论一条 `evidence`：
- `claim`：结论（「col 均值 5.84」）。
- `location`：精确定位（「cleaned.csv 列 col · statistics.json#descriptive[0] · analyze.py#L…」）。
- `quote`：简短原文/原值片段（「5.84」）。
- `confidence`：原生数据且计算可复现 = `high`；经过重排/降级/近似 = `medium`；猜测/存疑 = `low`。

---

## F. 可复跑参考实现（analyze.py）

`references/analyze.py` 是确定性参考实现（固定种子、固定顺序、不随机），CLI：

```
python analyze.py --input table.csv [--target col] [--group col] [--dict rules.json] [--out out_dir]
```

产出：`raw_snapshot.csv`、`cleaned.csv`、`profile.json`、`statistics.json`、`plots/*.svg`（纯 SVG，无重依赖）、`report.md/.json`、`change_log.csv`、`run.log`。脚本内置降级：无 matplotlib 时用纯 SVG 出图；无 scipy 时只报分组描述统计并在结果里标注 `has_scipy=false`。报告的每个数字从 `cleaned.csv` 重算，保证「报告数字 == 结果表」。

---

## G. 数据库查询环节（总课题内）

若材料含 SQLite 数据库：
1. **只读打开**：`sqlite3.connect("file:...?mode=ro", uri=True)`，不修改授权快照。
2. 先 `PRAGMA table_info(<表>)` 或数据字典弄清字段、主键、外键；跨表 JOIN 先核对关联键，避免漏写连接条件导致行数膨胀。
3. 编码型字段按字典解释，不直接聚合；缺失与重复先处理再进入统计。
4. 每条查询记录 SQL + 结果行数 + 状态；失败写 `failed_queries` 与人工接管位置。

详细规则见 `research-db-query` Skill 与 `query_db.py`。
