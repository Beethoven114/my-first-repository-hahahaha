---
name: battery-cycle-plot
description: "当用户需要根据电池测试记录（CSV）与作图配置（JSON）生成充放电曲线与循环性能图时触发：识别充电/放电工步与有效循环、按活性物质质量与单位换算比容量、按配置口径计算容量保持率与库仑效率、处理缺失数据并生成 figure.svg 与 result.json。触发词：电池充放电、充放电曲线、循环性能、比容量、容量保持率、库仑效率、库伦效率、mAh/g、容量-电压曲线、循环作图、battery cycle、charge discharge、CE、电池测试作图、plot_cycles。"
---

# battery-cycle-plot — 电池充放电与循环性能作图

把任意一份电池测试记录（CSV）+ 作图配置（JSON）变成**数据与标注严格一致**的充放电曲线图与循环性能图。核心标准八个字：**工步认对、单位算对、口径照配、缺值不补**。本 Skill 是方法规则与流程约束，不是预制答案；拿到任何输入后按下面规则执行。

---

## 1. 用途与边界

**解决什么**
- 从不同测试仪导出的 CSV 中**识别列名变体**（Cycle/CycleIndex/循环、Voltage(V)/Volt、Current(A)/Curr、Capacity(mAh)/Cap(Ah) 等），映射到规范角色。
- 识别**充电/放电工步**（关键词优先，电流符号次之）与**有效循环**。
- 按配置的活性物质质量与单位换算**比容量**（mAh/g，处理 mg/g/kg 与 mAh/Ah）。
- 按配置口径计算**容量保持率**（基准循环/最大容量）与**库仑效率**（放电/充电定义）。
- 处理**缺失数据**（跳过不填、断线不断点、缺失循环如实标注）。
- 生成 `figure.svg`（充放电曲线 + 循环性能双面板）与 `metrics.json`（逐循环指标，与图中数字一致）。

**不解决什么**
- 不补造缺失测量值；不推断 CSV 里没有的指标。
- 不擅自改配置的计算口径（保持率基准、容量类型、库仑效率定义以配置为准）。
- 不保证支持所有厂商私有原始格式（.raw/.res/.xls 专有结构需先转 CSV，转不出则标 `unable`）。

**适用 / 不适用**
- 适用：含 cycle/voltage/capacity 至少三列、可为充放电赋相的 CSV 测试记录 + JSON 作图配置。
- 不适用（标 `unable` 或 `partial`）：缺关键列且无法映射、活性物质质量缺失、配置字段语义矛盾（如同时要求互斥的容量类型）、CSV 无法解析。

---

## 2. 触发条件

满足任一即调用：
1. 用户提供电池测试 CSV + JSON 配置并要求「充放电曲线 / 循环性能 / 比容量 / 容量保持率 / 库仑效率」作图。
2. `case.json` + `task.md` 指向电池测试材料，任务类型为充放电与循环性能作图。
3. 出现触发词：电池充放电、充放电曲线、循环性能、比容量、容量保持率、库仑效率、mAh/g、容量-电压曲线、循环作图、battery cycle、charge/discharge、plot_cycles。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：案例标识（`case_id`）、材料清单、任务约束、`output_contract`（须逐字段镜像到 result.json）。
- `/input/task.md`：本题任务说明与验收点。
- 材料：`<数据.csv>`（电池测试记录）+ `<要求.json>`（作图配置）。**从 case.json 解析真实路径，必须读实际文件，不得凭文件名臆造。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `figure.svg`：充放电曲线（容量-电压）+ 循环性能（比容量/保持率/库仑效率 vs 循环数）。
- `metrics.json`：逐循环指标表 + 汇总，数字与 `figure.svg` 标注一致。
- `figure.png`（可选，不作为必要输出）：由 SVG 导出的预览件。

**脚本接口（固定调用）**
```
python plot_cycles.py <数据.csv> <要求.json> <输出目录>
```
脚本确定性、可复跑、无随机状态；异常分支清晰（缺文件退出码 2、缺列报错、单位不支持报错）。

---

## 4. 工作流程

> 详细规则见 `references/plotting-workflow.md`；可复跑参考实现见 `references/plot_cycles.py`。

### 第 1 步 — 读取输入，锁定配置口径

1. 读 `/input/case.json` 与 `/input/task.md`，记下 `case_id`、材料路径、`output_contract` 字段清单。
2. 读 `<要求.json>`，锁定**不可擅改的口径**：
   - `active_mass`：活性物质质量 + 单位（mg/g/kg）；
   - `capacity_unit`：容量单位（mAh/Ah）；
   - `capacity_type`：采用哪种容量（specific_discharge / specific_charge / discharge / charge）；
   - `retention_base`：保持率基准（first / max / 具体循环号）；
   - `coulombic_efficiency`：库仑效率定义（discharge_over_charge / charge_over_discharge）；
   - `target_cycles`：出图目标循环；`figure_width`：图宽（可选）。
3. 确认 CSV 存在并记录行列数；配置里没有的字段，按本 Skill 默认值处理并在 `result.json.limits` 说明，不猜测语义。

### 第 2 步 — 列名归一与角色映射

1. 列名归一：小写、去 `(单位)`/`[单位]`、去尾注、非字母数字下划线/中文外替换为 `_`。
2. 按同义词表映射到 `cycle / step / voltage / current / capacity / time`（完整同义词见 `references/plotting-workflow.md`）。
3. 先精确命中，再子串回退（如 `charge_capacity` → capacity）；命中冲突时按优先级且每个列只用一次。
4. 缺 `cycle/voltage/capacity` 任一 → `status=unable`，写明缺哪列。

### 第 3 步 — 识别工步与循环

1. **工步识别优先级**：① 配置 `step_type_map` 显式映射 → ② 关键词（**放电关键词先于充电**，因为 "charge" 是 "discharge" 的子串）：放电类 `discharge/dchg/dis/放电/CC_Dchg`，充电类 `charge/chg/cc_cv/cccv/充电` → ③ 电流符号（`current_sign` 默认 `pos_charge`，I>0 为充电）。
2. **循环识别**：按 `cycle` 列整数分组；`cycle` 缺失/非法 → 该行不参与聚合，记录。
3. **有效性**：某循环既无充电又无放电 → 记入 `missing_cycles`，不画、不填。

### 第 4 步 — 单位换算与指标计算

1. **容量归一**：`capacity_unit` 为 Ah 时 ×1000 → mAh；为 mAh 保持。
2. **比容量**：`specific = capacity_mAh / mass_g`；`mass_g` 按 mg÷1000、g×1、kg×1000。质量为 0/负 → 该循环比容量为空并标注。
3. **工步末端容量**：每个 (cycle, phase) 取容量序列，`capacity_accumulation` 控制：`reset`（从 0 起，取 max）/`cumulative`（取 max−min）/`auto`（序列起点接近 0 则 max，否则 max−min）。
4. **容量保持率**：`retention = 所选容量 / 基准容量 × 100%`；基准按 `retention_base`（first=首个有效循环、max=最大、整数=指定循环）。
5. **库仑效率**：按 `coulombic_efficiency` 定义取 `Q_dis/Q_chg` 或 `Q_chg/Q_dis` ×100%；分母为 0/缺失 → CE 为空，不硬算。

### 第 5 步 — 缺失数据处理（硬性红线）

- 数值为空/`NaN`/`NA`/`-` → 跳过该点，**曲线在该处断开，不插值、不连接**。
- 循环缺失 → `missing_cycles` 记录，图中留空，`result.json.uncertainty` 说明。
- **绝不补造测量结果**；缺失率/缺失位置如实写入。

### 第 6 步 — 生成 figure.svg 与 metrics.json，回填证据

1. 用纯 Python 生成 SVG（不依赖 matplotlib），双面板：**(a) 充放电曲线**（x=比容量 mAh/g，y=电压 V，充电虚线/放电实线，图例）；**(b) 循环性能**（左轴比容量、右轴保持率%与库仑效率%，x=循环号）。
2. 写 `metrics.json`：逐循环 `charge/discharge_capacity_mAh`、`specific_*_mAh_g`、`capacity_retention_pct`、`coulombic_efficiency_pct` + 汇总（`active_mass`、`capacity_type`、`retention_base`、`column_map`、`phase_counts`、`missing_cycles`）。
3. **一致性自检（硬性）**：图里每个标注数字都从 `metrics.json` 重算核对，不一致立即修正。
4. 逐条回填 `evidence`：每个关键结论（工步识别、换算、保持率、CE、缺失）都带 `{claim, location, quote, confidence}`，`location` 指到 CSV 行号/列名或 config 字段。

### 第 7 步 — 写 result.json 与产物

按第 5 节模板写 `/app/output/result.json`，`status` 如实；同步产出 `figure.svg`、`metrics.json`。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "figure": "figure.svg 路径",
    "metrics": "metrics.json 路径",
    "summary": {
      "n_cycles": 3,
      "active_mass": {"value": 10.0, "unit": "mg"},
      "capacity_type": "specific_discharge",
      "retention_base": "first",
      "coulombic_efficiency_definition": "discharge_over_charge",
      "missing_cycles": []
    },
    "cycles": [
      {"cycle": 1, "specific_discharge_mAh_g": 190.0,
       "capacity_retention_pct": 100.0, "coulombic_efficiency_pct": 95.0}
    ]
  },
  "evidence": [
    {"claim": "第 2 循环放电容量 1.85 mAh 判为放电末端", "location": "data.csv 第 16-20 行 · 列 Cap(Ah)", "quote": "0.00185", "confidence": "high"}
  ],
  "uncertainty": ["第 3 循环放电某行容量为空，已跳过未插值"],
  "changes": [
    {"from": "Cap(Ah)=0.00185", "to": "1.85 mAh（×1000）", "reason": "capacity_unit=Ah 统一为 mAh"}
  ],
  "limits": "部分完成时的限制说明（如：某列单位未在配置声明，按默认 mAh 处理）"
}
```

字段要求：`main_result` 放真正的作图产出（图路径、逐循环指标、汇总口径）；`evidence` 是「结论→定位」映射；`uncertainty` 明确无法判断/缺失项；`changes` 记录单位换算等改动痕迹；`limits` 说明限制。**另须镜像 case.json 中 `output_contract` 的全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 缺关键列 | cycle/voltage/capacity 任一无法映射 | `status=unable`，写明缺列与已识别列，退出码非 0 |
| 活性物质质量缺失 | config 无 `active_mass` | 比容量全空，`limits` 写「缺质量，仅出绝对容量」，不硬算 |
| 单位不支持 | active_mass.unit 非 mg/g/kg 或 capacity_unit 非 mAh/Ah | `status=unable` 或 `partial`，报不支持单位，不猜测 |
| 工步无法判定 | 无 step 列且无电流列、或电流恒 0 | `uncertainty` 写「无法区分充放电」，仅对可判定部分出图 |
| 缺失测量值 | 单元格空/NaN/NA | 跳过、断线，`uncertainty` 记录位置，不插值不补造 |
| CE 分母为 0 | Q_dis 或 Q_chg 为 0/空 | CE 置空并标注，不写 ∞/0 |
| 配置口径矛盾 | retention_base 与 capacity_type 互斥/非法 | `status=partial`，按配置原样执行并在 `limits` 说明，不擅自改 |
| CSV 无法解析 | 编码/格式错误 | 换编码重试（utf-8-sig/gbk/cp1252），仍失败 `status=unable` |

任何失败都写清**原因 + 可人工接管的位置**；宁可 `partial` 也不硬凑 `success`。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/data.csv`（3 循环，含 Charge/Discharge 工步，列 `Cycle,Step,Voltage(V),Current(A),Capacity(mAh)`）与 `/input/config.json`（active_mass=10mg，capacity_type=specific_discharge，retention_base=first，coulombic_efficiency=discharge_over_charge）。

**调用方式**：Agent 执行 `python plot_cycles.py /input/data.csv /input/config.json /app/output` → 产出 `figure.svg` + `metrics.json` → 写 `result.json`。

**示意输出片段**（节选，仅演示结构，**不是任何正式案例的答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "figure": "figure.svg",
    "summary": {"n_cycles": 3, "active_mass": {"value": 10.0, "unit": "mg"},
                "capacity_type": "specific_discharge", "retention_base": "first",
                "coulombic_efficiency_definition": "discharge_over_charge", "missing_cycles": []},
    "cycles": [
      {"cycle": 1, "specific_discharge_mAh_g": 190.0, "capacity_retention_pct": 100.0, "coulombic_efficiency_pct": 95.0},
      {"cycle": 2, "specific_discharge_mAh_g": 185.0, "capacity_retention_pct": 97.4, "coulombic_efficiency_pct": 94.9}
    ]
  },
  "evidence": [
    {"claim": "第 1 循环放电末端容量 1.9 mAh", "location": "data.csv 第 6-10 行 · 列 Capacity(mAh)", "quote": "1.9", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [],
  "limits": ""
}
```

> 以上 `case_id`、数值均为**示意**，运行时一律以 `/input` 实际材料与配置为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部 `name`/`description` 合法，`description` 含触发词。
2. ☐ 正文含全部 8 个章节。
3. ☐ 列名归一与同义词映射覆盖题面列名变体；缺列时明确报错而非臆造。
4. ☐ 工步识别放电关键词先于充电关键词（避免 "discharge" 被误判为 "charge"）；电流符号约定可配置。
5. ☐ 比容量换算正确处理 mg/g/kg 与 mAh/Ah，且**未对已换算值重复乘单位因子**。
6. ☐ 容量保持率基准、容量类型、库仑效率定义严格取配置，未擅自改口径。
7. ☐ 缺失数据只跳过/断线，未插值、未补造；缺失循环已记录。
8. ☐ `figure.svg` 双面板齐全，图例、坐标、单位与 `metrics.json` 数字一致。
9. ☐ `evidence`/`uncertainty`/`changes`/`limits` 齐全，结论可回到行号/列名/config 字段。
10. ☐ 脚本本地实测通过（样例 CSV+config 跑通，含列名变体/Ah 单位/缺失行）。
11. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。
