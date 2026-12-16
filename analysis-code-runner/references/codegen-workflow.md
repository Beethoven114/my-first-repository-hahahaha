# 科研分析代码生成与执行详细工作流（references）

本文件是 `SKILL.md` 第 4 节的展开：给出代码生成、环境、运行、验证、错误处理的判定规则与 spec 结构。运行时一律以 `/input` 的数据字典与任务为准；本文件提供**默认规则**，字典/任务与之冲突时以输入为准并记录。

---

## A. 数据字典读取与字段映射

1. 每个字段至少记：**语义、类型（连续/有序/分类/日期）、单位、取值范围（物理上下限）、主键/外键、是否必填**。
2. 字段角色决定代码写法：数值列可做 describe/groupby 聚合；分类列做分组键；编码型字段**绝不当数值**算均值。
3. 字典缺失的字段语义标「字典未定义」，代码里 `assert`/校验先于计算，不猜语义硬算。

---

## B. 确定性代码生成规则（硬性）

| 规则 | 做法 | 反例（禁止） |
|---|---|---|
| 字段对齐 | 列名逐字来自字典，先 `if col not in df.columns: raise` | 写死猜测列名、静默跑错 |
| 无硬编码路径 | 路径经参数传入，相对路径相对 spec 所在目录 | 写死 `C:\Users\...` 绝对路径 |
| 固定 seed | 随机处 `np.random.seed(seed)`，seed 记 provenance | 不设 seed、隔天重跑变数字 |
| 口径显式 | 缺失/去重/检验口径写进注释与 rules | 隐式 `df.mean()` 把缺失当 0 |
| 确定性 | 固定操作顺序与排序键，不用时间戳当数据 | 依赖 dict 遍历顺序、当前时间 |
| 依赖声明 | 记录包名+版本；缺包用替代实现或标 unable | 假装已装、崩溃后换段代码重试 |

---

## C. 统计口径与易错点

1. **缺失值**：只标不填（除非字典/工单明确填补规则）；`<LOD`/`ND` 不当 0；`mean` 前先 `dropna` 并记录有效 n。
2. **去重**：分组统计前按真实主键去重，去重口径记 `changes`；不去重就分组是静默错误。
3. **t 检验**：两组方差不等用 Welch（不假定等方差）；正态性未检验时**写明「正态性未检验，结论需谨慎」**，不硬报 p 值。
4. **汇总类型**：`mean±SD`（对称/近似正态）vs `median[IQR]`（偏态）决定下游统计与选图；不混用。
5. **单位**：先统一单位再比较（`1 mg/L = 1 μg/mL`），换算记 `unit_map`。

---

## D. 环境与可复现记录（provenance）

每次执行必须记录：
- Python / pandas / numpy 版本；
- 随机种子 seed；
- 输入文件 SHA-256、行数、列数、编码；
- 执行顺序、每步结果（成功/失败 + 受影响条数）、退出码；
- 依赖缺失清单与替代方案（如 scipy 缺失 → numpy 手写 Welch/相关）。

复现判据：**同一输入 + 同一 seed + 同一依赖版本 → 同一结果**；换机重跑数字不一致即复现失败。

---

## E. 结果验证（识别「跑通了但算错了」）

| 校验 | 做法 |
|---|---|
| 字典对照 | 字段存在、类型正确、值在物理范围内 |
| 行数对照 | `rows_eq`；分组计数之和 == 总行数（去重前后写清） |
| 金标准对照 | `stat_eq` 比均值/中位数/sd/计数，超 tolerance 报 issue |
| 重算自检 | `check` 从源数据重算关键数字，与已产出结果比对 |
| 图表/查询 | 图数据与源一致；查询条件不漏字段（行数偏多即漏条件信号） |

静默错误专项清单：缺失当 0、重复未去重分组、t 检验前提未查、查询漏字段、单位不一致比较、编码型字段当数值。

---

## F. 错误处理矩阵

| 异常 | 识别 | 处置 |
|---|---|---|
| 缺列 | `col not in df.columns` | 报错 exit 2，列明缺失列，转人工补字典/改代码 |
| 类型不符 | dtype 与字典不符 | 报 issue；可安全转换则转换记 `changes`，否则 skip/终止 |
| 依赖缺失 | ModuleNotFoundError | 记录缺失包，用替代实现或 `unable`，不假装已装 |
| 查询为空 | groupby/过滤空 | 报「查询为空」，检查过滤条件；不把空当 0 |
| 数值溢出/除零 | inf/nan/除零警告 | 标 `uncertainty` + 位置，不静默替换 |
| 样本量不足 | n<2 | 标 `partial`，写「无法检验」，不硬报 p |
| 金标准不符 | stat_eq 超差 | 回查口径（去重/缺失/单位），以源数据重算为准 |

---

## G. analysis_spec.json 字段（脚本输入）

```json
{
  "case_id": "…",
  "seed": 42,
  "inputs": [{"name": "data", "path": "data.csv"},
             {"name": "dictionary", "path": "dictionary.json"}],
  "dictionary": {
    "sepal_length": {"role": "continuous", "unit": "cm", "range": [0, 20]},
    "species": {"role": "categorical"}
  },
  "steps": [
    {"op": "summarize", "columns": ["a"], "save": "summary.csv"},
    {"op": "group_stats", "by": "g", "value": "v", "agg": ["mean", "sd", "count"], "save": "g.csv"},
    {"op": "correlate", "columns": ["a", "b"], "save": "corr.csv"},
    {"op": "compare_groups", "group": "g", "a": "A", "b": "B", "value": "v", "test": "welch", "save": "cmp.json"}
  ],
  "checks": [
    {"type": "rows_eq", "expect": 150},
    {"type": "columns_present", "columns": ["a", "g"]},
    {"type": "dtype_numeric", "column": "a"},
    {"type": "null_count_eq", "column": "a", "expect": 0},
    {"type": "range", "column": "a", "min": 0, "max": 100},
    {"type": "stat_eq", "by": "g", "value": "a", "stat": "mean", "group": "A", "expect": 5.0, "tolerance": 0.01}
  ]
}
```

`run` 执行 steps + checks + 写 provenance；`check` 只重跑校验（重算 + 金标准）；`generate` 生成独立确定性 `analysis.py`。
