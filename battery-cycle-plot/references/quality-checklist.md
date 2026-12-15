# 电池充放电与循环性能作图 · 质量自检清单（references）

提交/交付前逐项自查。每一项要么通过，要么在 `result.json` 的 `limits`/`uncertainty` 里如实说明。

## 1. 输入与配置

- [ ] 已读 `/input/case.json`、`/input/task.md`，拿到 `case_id`、材料真实路径、`output_contract`。
- [ ] 已读 `<要求.json>`，锁定 active_mass、capacity_unit、capacity_type、retention_base、coulombic_efficiency、target_cycles。
- [ ] 未凭文件名臆造 CSV 内容，未擅自改配置口径。

## 2. 列名与工步

- [ ] 列名归一 + 同义词映射正确；缺关键列明确报错。
- [ ] 放电关键词先于充电关键词判断（"discharge" 不误判为 "charge"）。
- [ ] 电流符号约定可配置；工步无法判定的行已标 unknown 且如实说明。

## 3. 单位与指标

- [ ] 容量 mAh/Ah 换算只做一次，未重复乘因子。
- [ ] 活性物质 mg/g/kg → g 换算正确；比容量 = 容量/质量。
- [ ] 容量保持率基准、容量类型、库仑效率定义严格取 config。
- [ ] CE 分母为 0/空时置空，未写 ∞/0。

## 4. 缺失数据

- [ ] 缺失/NaN 只跳过并断线，未插值、未补造。
- [ ] 缺失循环已记录到 `missing_cycles` 与 `uncertainty`。

## 5. 图稿

- [ ] `figure.svg` 双面板齐全（充放电曲线 + 循环性能），图例/坐标/单位正确。
- [ ] 充电虚线、放电实线区分；`g⁻¹` 上标正确。
- [ ] 图中标注数字与 `metrics.json` 一致。

## 6. result.json 与产物

- [ ] `result.json` 含 `case_id` 与 `output_contract` 全部字段。
- [ ] `status` 如实；`evidence` 非空且逐条可回定位（行号/列名/config 字段）。
- [ ] `uncertainty`/`changes`/`limits` 诚实齐全。
- [ ] 产物写入 `/app/output/`（figure.svg、metrics.json）。

## 7. 脚本实测

- [ ] `plot_cycles.py` 本地实测通过：标准列名、列名变体（CycleIndex/Volt/Cap(Ah)）、Ah 单位、缺失行。
- [ ] 缺文件/缺列/单位不支持等异常分支退出码与报错正确。

## 8. 红线（违反即不合格）

- [ ] 未补造缺失测量值。
- [ ] 未擅自改换配置指定的指标口径。
- [ ] 未提交预制答案（正式案例数据由平台提供，本 Skill 只写方法）。
