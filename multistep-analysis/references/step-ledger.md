# 步骤账本与口径锁定规则（references）

本文件是 `SKILL.md` 第 4 节的展开：步骤账本条目 schema、六段规则、口径锁定与版本漂移核对的可执行规则。运行时一律以 `/input` 的字典、任务与材料为准。

---

## A. 步骤账本条目 schema

每步一条记录，字段固定：

```json
{
  "step_id": "3_clean",
  "name": "清洗与异常处理",
  "input":  {"artifact": "field_map.json", "version": "<sha256>"},
  "rules":  {"missing": "mark_only", "outlier": "iqr_flag", "dedupe": "primary_key"},
  "result": {"artifact": "cleaned.csv", "version": "<sha256>", "rows": 1029, "outliers_flagged": 1},
  "status": "success | failed | degraded"
}
```

**硬性规则**：
1. `input.version` 必须等于「上一步 `result.version`」，等于即「口径连续」；不等于即「漂移」，必须标出并定位。
2. `rules` 在执行**前**写死（清洗阈值、统计方法、聚合层级、误差表示），执行中不改；改了就走 `changes` 记录。
3. `result` 记录产物路径 + 内容哈希（版本）+ 关键计数（行数、标志条数、字段数）。
4. `status` 三态：`success`（正常）、`degraded`（降级完成，如无 scipy 只报描述统计）、`failed`（失败，记 error）。

---

## B. 六段规则（每段 input → 规则 → result）

### 1_import 数据导入
- 读表：编码探测（utf-8-sig / utf-8 / gbk / cp1252 / latin-1）、分隔符探测（`\t` vs `,`）、全字符串读入（避免自动类型误判）。
- 记录：行数、列数、列名清单、输入文件 SHA-256；写 `raw_snapshot.csv`（可回退）。

### 2_field_check 字段核对
- 每列判类型：数值 / 分类 / 编码型分类 / 日期 / 文本 / 混合。判数值：非缺失值可解析为 float 比例 > 0.5。
- **编码型分类（整数但语义是类别）不聚合为数值**。
- 统计每列缺失形态（missing / not_detected / below_lod 计数）、nunique、单位是否一致。
- 输出 `field_map.json`。

### 3_clean 清洗与异常处理
- 缺失**只标不填**（仅字典/工单明确允许时才填，填后留痕）。
- 异常值：物理上下限优先，否则 IQR（`<Q1−1.5·IQR` 或 `>Q3+1.5·IQR`）标注；保留/剔除/盖帽每条给理由。
- 去重按真实主键 + 近似键归一化；明确保留哪条。
- 记录「清洗掉多少行、按什么规则、异常值怎么定」；写 `cleaned.csv` + `change_log.csv`。

### 4_stats 统计分析
- 描述统计（n/missing/mean/std/median/min/q1/q3/max）+ 分组比较。
- 先校验前提（正态性/方差齐性/独立性/样本量/多重比较）；不满足降级（Welch→Mann-Whitney，ANOVA→Kruskal-Wallis，或只报分组描述统计）。
- 口径写进规则与报告。

### 5_plot 作图
- 选图按形态 + 意图（分布→直方图/箱线图；关系→散点图；分类计数→柱状图；分类×数值→分组箱线图）。
- 误差表示与底层数据一致，注明 SD/SE/CI；对数轴/截断轴明确标注。
- 输出 `plots/*.svg` + `plot_manifest.json`。

### 6_report 报告生成
- 正文数字、表格、图形**同源**：从 `statistics.json`/`plot_manifest.json` 回填，不手写数字。
- 保留口径说明（清洗规则、统计方法、样本量、显著性水平）。

---

## C. 端到端一致性核对

1. **数字回填核对**：报告每个数字从 `cleaned.csv`（数据）与 `statistics.json`（计算）重算，逐条比对；不一致立即修正报告。
2. **版本漂移核对**：逐条比对「每步 input.version」与「上一步 result.version」；不一致标出漂移区间（哪两步之间断了），不静默忽略。
3. **结论回定位**：报告数字 → 统计量（statistics.json 条目）→ 数据行（cleaned.csv 行号/列名），两级证据链。

输出 `consistency.json`：

```json
{
  "report_matches_data": true,
  "checks": [{"check": "report_mean == cleaned_table_mean", "field": "col",
              "report_value": 1.2, "recomputed_value": 1.2, "match": true}],
  "drift": []
}
```

---

## D. 可复跑参考实现（pipeline.py）

`references/pipeline.py` 是确定性参考实现（固定种子、固定顺序、纯 SVG 出图），CLI：

```
python pipeline.py --input table.csv [--group col] [--value col] [--out out_dir]
```

产出：`ledger.json`（六步入账）、`consistency.json`（数字回填核对 + 版本漂移核对）、`artifacts/`（raw_snapshot / field_map / cleaned / statistics / plots / report / change_log）。内置降级：无 matplotlib 用纯 SVG；无 scipy 只报分组描述统计并如实标注。每一步的 `input.version` 与上一步 `result.version` 对齐，漂移会显式出现在 `consistency.drift`。

---

## E. 区分「数据问题」与「分析改变」

- **原始数据问题**（缺失、离群、单位冲突、字段缺失、字典未定义）→ 写 `uncertainty`/`limits`，不归因于分析。
- **分析步骤改变**（某步改了清洗阈值、换了统计方法、调整了聚合层级）→ 写 `changes`（from/to/reason + 哪一步）。
- 结论若同时受两者影响，分开说明，不混为一谈。
