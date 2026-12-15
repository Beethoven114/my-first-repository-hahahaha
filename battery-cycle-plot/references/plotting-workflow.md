# 电池充放电与循环性能作图 · 详细工作流（references）

本文件是 `SKILL.md` 第 4 节的展开：给出列名同义词表、单位换算表、指标口径与配置字段定义。运行时一律以 `/input` 的 CSV 与 config 为准；本文件提供**默认规则**，config 与之冲突时以 config 为准并记录到 `changes`/`limits`。

---

## A. 列名同义词表（归一化后命中）

归一化步骤：小写 → 去 `(单位)`/`[单位]` → 去尾注 → 非 `[a-z0-9_中文]` 替换为 `_` → 去首尾 `_`。

| 角色 | 同义词（归一化后） |
|---|---|
| cycle | cycle, cycle_index, cycleindex, cyclenumber, cycle_number, cyc, cyc_index, cycindex, 循环, 循环序号, 循环号 |
| step | step, step_index, stepindex, stepnumber, step_number, steptype, step_type, stepname, step_name, 工步, 工步序号, 工步类型 |
| voltage | voltage, voltage_v, volt, vol, 电压, 电位, 端电压 |
| current | current, current_a, curr, amp, 电流 |
| capacity | capacity, capacity_mah, capacity_ah, cap, cap_mah, cap_ah, chargecapacity, dischargecapacity, 容量, 充电容量, 放电容量 |
| time | time, test_time, testtime, timestamp, time_s, 时间, 测试时间 |

命中顺序：① 精确全等（同义词表逐项）→ ② 子串回退（长度 ≥3 的关键词）。每个原始列只映射到一个角色，已用列不再复用。

---

## B. 工步识别决策树

```
某行工步
├─ config.step_type_map 命中该值（原串或小写）→ 按其映射归一为 charge/discharge
├─ 含放电关键词（discharge/dchg/discharging/dis/dch/恒流放电/放电）→ discharge
│    （必须先于充电判断，因为 "charge" 是 "discharge" 的子串）
├─ 含充电关键词（charge/chg/cc_chg/ccchg/cc_cv/cccv/charging/恒流充电/恒压充电/充电）→ charge
├─ 有电流列且 config.current_sign 约定（默认 pos_charge：I>0 充电，I<0 放电）
└─ 无法判定 → 记 unknown，该行不参与该相聚合
```

`step_type_map` 示例：`{"CC_Chg": "charge", "CC_Dchg": "discharge", "1": "charge", "2": "discharge"}`。

---

## C. 单位换算表

### C.1 容量 → mAh

| 原单位 | 因子 |
|---|---|
| mAh | ×1 |
| Ah | ×1000 |

### C.2 活性物质质量 → g

| 原单位 | 因子 |
|---|---|
| mg / 毫克 | ÷1000 |
| g / 克 | ×1 |
| kg / 千克 | ×1000 |

比容量 `specific(mAh/g) = capacity_mAh / mass_g`。**换算只在容量读入时做一次**，后续不得重复乘因子（这是最常见错误：`mAh/g` 变 `mAh/g ×1000`）。

### C.3 工步末端容量（capacity_accumulation）

| 模式 | 规则 |
|---|---|
| reset | 序列从 0 起累计，末端 = max |
| cumulative | 序列跨步累计，末端 = max − min |
| auto | 序列起点 min 接近 0（`min < 0.5×(max−min)`）→ max；否则 → max−min |

---

## D. 指标口径（严格取 config，不擅自改）

| 指标 | config 字段 | 规则 |
|---|---|---|
| 采用容量类型 | `capacity_type` | `specific_discharge`/`specific_charge`（比容量 mAh/g）/`discharge`/`charge`（绝对容量 mAh） |
| 容量保持率基准 | `retention_base` | `first`=首个有效循环、`max`=所选容量最大值、整数=指定循环号 |
| 保持率 | — | `所选容量 / 基准容量 × 100%` |
| 库仑效率定义 | `coulombic_efficiency` | `discharge_over_charge`=Q_dis/Q_chg、`charge_over_discharge`=Q_chg/Q_dis |
| 库仑效率 | — | 按定义 ×100%；分母为 0/空 → 空值（不写 ∞） |
| 目标循环 | `target_cycles` | 数组或 `"all"`；只画存在于数据中的循环 |

---

## E. 缺失数据处理（红线）

| 情形 | 处置 |
|---|---|
| 单元格空 / NaN / NA / n/a / - / null | 该点跳过，曲线在此**断开**（不插值、不连桥） |
| 某循环全无有效充/放数据 | 记入 `missing_cycles`，图中留空，`uncertainty` 说明 |
| 比容量分母（质量）缺失/≤0 | 该循环比容量为空，绝对容量仍可给出 |

**绝不补造测量结果、绝不按相邻循环插值。**

---

## F. figure.svg 结构约定

- 双面板：(a) 充放电曲线（x=比容量 mAh/g，y=电压 V）；(b) 循环性能（x=循环号，左轴比容量 mAh/g，右轴保持率 % 与库仑效率 %）。
- 充电曲线虚线、放电曲线实线，图例区分；坐标轴带刻度与单位；`g⁻¹` 用 Unicode 上标。
- 图宽由 config `figure_width`（若提供）控制；默认 980×780。

---

## G. 一致性自检（硬性）

1. `metrics.json` 每个数值从 CSV 重算，`figure.svg` 的标注与 `metrics.json` 相同来源。
2. `phase_counts`（charge/discharge/unknown 行数）与 CSV 行数对账。
3. `missing_cycles` 与图中断点位置对账。
4. 任何「配置默认值兜底」都写进 `limits`，不静默。
