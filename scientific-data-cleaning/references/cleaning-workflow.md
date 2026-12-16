# 数据清洗详细工作流（references）

本文件是 `SKILL.md` 第 4 节的展开：给出每一步可执行的判定规则、常用映射表与字段级规则模板。运行时一律以 `/input` 的字典、QC 规则与工单为准；本文件提供**默认规则**，工单与之冲突时以工单为准并记录。

---

## A. 编码/存储故障修复映射表

### A.1 常见 mojibake（UTF-8 字节被按 Latin-1 / Windows-1252 错读）

| 错串 | 正确字符 | 错串 | 正确字符 |
|---|---|---|---|
| `Â±` | `±` | `â‰¤` | `≤` |
| `Â°` | `°` | `â‰¥` | `≥` |
| `Âµ` / `Ã‚µ` | `µ` | `â‰ˆ` | `≈` |
| `Î¼` | `μ` | `âˆ†` | `Δ` |
| `Î±` / `Î²` / `Î³` / `Î´` | `α` / `β` / `γ` / `δ` | `Ã—` | `×` |
| `Î»` | `λ` | `Ã·` | `÷` |
| `Ã©` | `é` | `Ã¨` | `è` |
| `Ã¤` / `Ã¶` / `Ã¼` | `ä` / `ö` / `ü` | `Ã…` | `Å` |
| `â€“` | `–` | `â€™` | `’` |
| `â€”` | `—` | `â€œ` / `â€` | `“` / `”` |
| `Â ` | 普通空格 | `ï¼Œ` 等 | 全角标点（见 A.3） |

修复规则：**先探测**（统计错串出现频次）→ **逐条替换**（最长匹配优先，如 `Ã‚µ` 先于 `Âµ`）→ **记录映射**到 `change_log`。若出现 `�`（U+FFFD）且无唯一还原，保留原串 + `uncertainty`。

### A.2 BOM / 换行 / 空白

- BOM：`EF BB BF`（UTF-8）、`FF FE`/`FE FF`（UTF-16 LE/BE）→ 去除并记录原编码。
- 换行：`\r\n`、`\r` → `\n`。
- 空白：U+200B（零宽空格）、U+FEFF（零宽不换行）→ 删除；U+00A0（NBSP）→ 普通空格；多个连续空格在**文本字段**中保留语义（不塌缩），仅在**键归一化**时塌缩。

### A.3 全角/半角

- 全角字母 `Ａ–Ｚａ–ｚ`、全角数字 `０–９`、全角标点 `（ ） ： ， ； ． 「 」` → 半角。
- **例外**：字典确认的化学式、人名、专业名词中的全角符号不转换；转换项记入 `change_log`。

### A.4 标点规范

- 数值负号 → ASCII `-`（U+002D）；范围（`3–5`）→ en-dash `–`；破折 → em-dash `—`。
- `±`、`×`、`·`、`℃`、`°`、`μ`、`α`、`β` 保留 Unicode，不 ASCII 化。
- 智能引号 `‘’“”` → 按上下文归一直引号，映射记入 `change_log`。

---

## B. 数值与文本解析规则

| 输入形态 | 解析 | 保留 |
|---|---|---|
| `1234` | 整数 | 原串 |
| `12.34` | 浮点 | 原串 |
| `1,234`（千分位）| 1234（字典确认为千分位） | 原串 |
| `1,5`（小数逗号）| 1.5（字典确认为小数逗号） | 原串 |
| `1.2e-3` | 0.0012 | 原串 |
| `12.5 mg/L` | value=12.5, unit=mg/L | 原串 |
| `3–5` | range_min=3, range_max=5 | 原串 |
| `12.3 ± 1.2` | summary_type=mean_sd, mean=12.3, sd=1.2 | 原串 |
| `12.3 (SD 1.2)` | summary_type=mean_sd, mean=12.3, sd=1.2 | 原串 |
| `median 8 [IQR 6–10]` | summary_type=median_iqr, median=8, q1=6, q3=10 | 原串 |
| `median [IQR]` | summary_type=median_iqr, median + [q1, q3] | 原串 |
| `45 (12.5%)` | summary_type=n_pct, n=45, pct=12.5 | 原串 |
| `45/360 (12.5%)` | summary_type=n_pct, n=45, N=360, pct=12.5 | 原串 |
| `45%` | percentage=45（口径记入报告） | 原串 |
| `-999`/`-9999`/`NA`/`N/A`/`null`/`None` | 录入缺失 | 原串 |
| `<0.1`/`≤0.01`/`<LOD`/`<LOQ` | 低于检出限（保留阈值） | 原串 |
| `ND`/`n.d.`/`未检出`/`not detected` | 未检测 | 原串 |
| `0`/`0.0`/`0.00` | 真值 0 | 原串 |

硬性规则：**数值解析不丢原串**；`<0.1` 不写成 `0.1`；`±` 不丢弃符号；单位拆列不并入数值。

---

## C. 缺失值判定决策树

```
单元格值（去首尾空白后）
├─ 空 / 纯空白 / `-999` / `-9999` / `NA` / `N/A` / `null` / `None` / `.` / `·`
│    → missing_type = "missing"（录入缺失）
├─ 匹配 `^<|^≤|LOD|LOQ|DL|检出限`（如 `<0.1`、`≤0.01`、`<LOD`）
│    → missing_type = "below_lod"（低于检出限），保留阈值字符串
├─ 匹配 `ND|n\.d\.|not detected|未检出|未检测|—`（且字段为检测/浓度类）
│    → missing_type = "not_detected"（未检测）
├─ 匹配 `^0(\.0+)?$`
│    → 真值 0，**不标缺失**
└─ 其他 → 正常值
```

报告口径：缺失率 =（missing + not_detected + below_lod 条数）/ 总行数；三类分别计数，不合并成一锅。

---

## D. 异常值判定规则

1. **物理上下限**（来自字典/QC）：值 < 下界 或 > 上界 → 直接判异常。
2. **分布诊断**（仅提示）：
   - IQR：`< Q1 − 1.5·IQR` 或 `> Q3 + 1.5·IQR`；
   - z-score：`|z| > 3`（需先排除缺失与非数值）。
3. **裁决**：
   - 保留：字典/QC 明示为有效极值，或原文有对应说明 → `flag=kept_outlier` + 证据定位；
   - 剔除：量纲错、加样失误、转录错位（有证据）→ `removed` + 证据；
   - 盖帽：仅工单明确要求 winsorize → `capped` + 上下界 + 条数。
4. 每类计数进入报告；剔除/盖帽进 `change_log`。

---

## E. 重复记录判定与保留规则

1. **主键来源**：字典 `primary_key`（样品编号/受试者标识/时间戳/批次/访视）。
2. **键归一化**（用于比较，不覆盖原值）：
   - 小写化、去首尾空白、塌缩连续空白；
   - 单位写法归一：`mg/L`、`mg·L⁻¹`、`mgL-1`、`mg L^-1` → `mg/l`；
   - 编号格式归一：`A-01`、`A01`、`A 01` → `a01`（去连字符/空格/前导零）。
3. **同值不同单位（判重关键）**：`1 mg/L = 1 μg/mL`（数值 1:1）；`1 μg/L = 0.001 mg/L`。先换算到统一单位再比较数值，避免「量纲写法不同」误判为两条。
4. **精确重复**：归一化主键全等 → 一组；**近似重复**：原串不同但归一化后全等 → 同一组并注明「近似重复」。
5. **保留规则**：非缺失字段最多者优先；并列取最早时间戳；仍并列取首行。保留/剔除行号与依据进 `change_log` 与报告。

---

## F. 单位换算表（示例，运行时以字典为准）

| 原单位 | 目标单位 | 因子 | 说明 |
|---|---|---|---|
| g/L | mg/L | ×1000 | |
| mg/L | μg/L | ×1000 | |
| mg/L | μg/mL | ×1 | **易错：1 mg/L = 1 μg/mL** |
| μg/mL | mg/L | ×1 | 同上，互为 1:1 |
| μg/L | mg/L | ×0.001 | |
| μg/mL | μg/L | ×1000 | |
| mg/dL | mg/L | ×10 | |
| mmol/L | μmol/L | ×1000 | |
| % | ‰ | ×10 | |
| kg | g | ×1000 | |

转换规则：新值 = 原值 × 因子；因子与来源记入 `unit_map`；原始值 + 原单位**始终保留**；有效位按来源精度控制，不扩展、不截断（四舍五入 round-half-up）。

---

## G. 字段级规则模板（外置为 rules.json）

```json
{
  "input_sha256": {"table.csv": "<sha256>", "dictionary.yaml": "<sha256>"},
  "seed": 0,
  "fields": {
    "sample_id": {
      "role": "primary_key",
      "normalize": ["lower", "strip", "collapse_space", "drop_separators"],
      "missing": "missing"
    },
    "conc": {
      "physical_range": [0, 1000],
      "unit": "mg/L",
      "unit_aliases": {"mg/L": 1.0, "μg/mL": 1.0, "μg/L": 0.001},
      "outlier_method": ["iqr"],
      "rounding": 2,
      "missing_handling": "mark_only"
    },
    "pct": {"physical_range": [0, 100], "outlier_method": ["iqr"], "rounding": 1}
  },
  "workorder": ["fix_encoding", "parse_values", "classify_missing", "flag_outliers", "dedupe", "convert_units", "build_report"]
}
```

运行日志 `run.log` 记录：输入文件哈希、pandas 版本、随机种子、执行顺序、每步耗时与结果计数，保证可复跑。

---

## H. 数据质量报告字段清单（逐字段）

每个字段输出：`field`、`dtype`、`total`、`missing`、`not_detected`、`below_lod`、`missing_rate`、`outliers_kept`、`outliers_removed`、`outliers_capped`、`unit_converted`、`notes`。全表汇总另列：`rows_before`、`rows_after`、`duplicate_groups`、`duplicate_rows_removed`、`unit_conversions_total`。

**一致性自检**：报告每个计数都从 `cleaned.csv` 重算，用脚本（`clean.py` 的 `--check` 模式）比对，不一致即修正；禁止手写模糊数字。

---

## I. 已发表汇总表转录件解析（mean±SD / median[IQR] / n(%)）

已发表汇总表转录件是「每行一个指标/分组、结果列为汇总统计量」的转录数据。解析规则：

1. 逐单元格判定 `summary_type`，**只判定不重写**：原串保留，语义拆进 `summary_components.csv`（`mean/sd`、`median/q1/q3`、`n/N/pct` 各自成列）。
2. `mean±SD` 暗示近似正态/对称分布；`median[IQR]` 暗示偏态/非正态；`n(%)` 是计数/比例。**这些类型决定下游统计假设与图表选型，不据此补算总体统计量。**
3. 编码/存储故障先于解析修复：`Â±`→`±` 之后再拆 mean/sd，否则 `12.3 Â± 1.2` 拆不出。
4. 易错：`<0.1` 是「低于检出限」不是 `0.1`；`±5%` 无前置数值不是 mean±SD，保留原串标 `uncertainty`；`n(%)` 的 `%` 与「百分数指标」区分（前者是计数占比，后者本身就是百分数）。
5. 一个字段混多种 `summary_type` 时：逐单元格分别记，字段级报告按类型计数（`summary_mean_sd`/`summary_median_iqr`/`summary_n_pct`），不强行统一。

---

## J. 四类下游依赖记录（统计假设 / 图表选择 / 数据库字段 / 代码运行）

| 类别 | 清洗阶段做什么 | 记录到哪 |
|---|---|---|
| 统计假设 | 记 `summary_type` + 样本量 n + 缺失/未检测/低于检出限条数；不补算总体统计量 | rules.json `fields.<col>.summary_type`、report 计数 |
| 图表选择 | 记变量角色（连续/有序/分类/比例/计数）与 `summary_type`；mean±SD→误差棒图，median[IQR]→箱线图，n(%)→柱状/构成图 | rules.json `fields.<col>.role` |
| 数据库字段 | 记源字段名↔展示列名映射、字段类型（INT/REAL/TEXT/DATE/编码型）、主键/外键；编码型不当数值 | rules.json `db_fields` |
| 代码运行 | `clean.py` 确定性执行；记版本/输入哈希/输出哈希/退出码/顺序；`--check` 重算比对 | run.log、`python clean.py --check` |

---

## K. 清洗工单逐条执行与逐指标 unit/QC

1. **工单来源**：`case.json`/字典的 `workorder` 字段是显式步骤清单（如 `["fix_encoding","classify_missing","classify_summary","flag_outliers","dedupe","convert_units","build_report"]`）。
2. **逐条执行**：按工单顺序依次执行；每步完成写日志 `workorder step <name> done (计数)`；工单未列的步骤按默认顺序补在末尾；工单与默认顺序冲突时**以工单为准并记录差异**。
3. **逐指标 unit/QC**：`fields.<col>.unit`（目标单位）+ `unit_aliases`（换算别名）+ `physical_range`（物理上下限）+ `rounding`（有效位）。每个指标的换算因子、QC 范围在执行前从字典读入，执行中不临时改；改了走 `change_log`。
4. **规则外置可复跑**：字典/工单是唯一规则来源，脚本不内置「这个指标该是什么单位/范围」的假设；换一份字典即可复跑同一流程。
