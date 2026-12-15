# SUBMISSION — battery-cycle-plot（电池充放电与循环性能作图）

## 好任务

不同电池测试仪的导出记录，列名、单位和容量计数方式往往不一样：有的叫 `Cycle` 有的叫 `CycleIndex`，电压可能写成 `Voltage(V)` 或 `Volt`，容量可能以 mAh 或 Ah 记录，工步可能写 `Charge/Discharge` 或 `CC_Chg/CC_Dchg`。直接套同一段作图代码，极易把「放电」认成「充电」（因为 "charge" 是 "discharge" 的子串）、把 mAh/g 重复乘 1000、把容量保持率基准或库仑效率定义搞错，导致图里的数据和标注对不上。

现有 AI Agent/工具在这类任务上的典型失败是：不读配置口径，擅自决定保持率基准与 CE 定义；列名写死，换一个测试仪就崩；单位换算重复叠加；遇到缺失值按相邻点插值补造；生成的图与结果表数字对不上。

因此，把「工步识别、单位换算、按配置口径算指标、缺失处理、出图」做成一个**可被 Agent 调用、确定性可复跑、数据与标注严格一致**的 Skill，是真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`battery-cycle-plot`，由 `SKILL.md`（本体）+ `references/`（作图工作流、质量自检清单、可复跑脚本 `plot_cycles.py`）组成。

**关键流程（七步）**：① 读 `/input/case.json` + `/input/task.md`，锁定 config 口径（活性物质质量/单位、容量类型、保持率基准、CE 定义、目标循环）；② 列名归一 + 同义词映射（覆盖 Cycle/CycleIndex/循环、Volt/Voltage、Cap(Ah)/Capacity(mAh) 等变体）；③ 工步识别（step_type_map → 关键词，**放电先于充电** → 电流符号）；④ 单位换算（Ah→mAh、mg/g/kg→g，**只换算一次**）；⑤ 按配置口径算比容量、容量保持率、库仑效率；⑥ 缺失数据跳过断线、缺失循环记录、不补造；⑦ 生成 `figure.svg`（双面板）+ `metrics.json`（数字与图一致）+ `result.json`。

**输入**：`<数据.csv>` + `<要求.json>`（脚本固定调用 `plot_cycles.py <数据.csv> <要求.json> <输出目录>`）。
**输出**：`/app/output/result.json`（含 `case_id` 与 `output_contract` 全部字段）+ `figure.svg` + `metrics.json`。

**适用条件**：含 cycle/voltage/capacity 的 CSV 测试记录 + 明确质量的 JSON 配置。**不适用**：缺关键列无法映射、质量缺失且要求比容量、私有原始格式无法转 CSV（此时如实标 `unable`/`partial`）。

**关键红线**：不补造缺失测量、不改配置口径、不把 "discharge" 误判为 "charge"、不重复乘单位因子。

## 好效果

**相比基础 Agent 的增益（可验证）**：
- **工步识别**：基础 Agent 常把 "discharge" 当 "charge"；本 Skill 明确放电关键词优先，并支持 step_type_map 与电流符号两种回退。
- **单位换算**：基础 Agent 容易 mAh/g 重复 ×1000；本 Skill 规定换算只在读入时做一次，实测 `Cap(Ah)=0.00185 → 1.85 mAh` 正确。
- **指标口径**：基础 Agent 自行决定保持率基准与 CE 定义；本 Skill 严格取 config，四个口径字段全部可配置。
- **缺失处理**：基础 Agent 按相邻点插值；本 Skill 跳过断线、缺失循环记录、绝不补造。
- **一致性**：`figure.svg` 与 `metrics.json` 同源，数字逐条自检一致。

**实际验证（本地实测，自备最小样例）**：
- 样例 1（标准列 `Cycle,Step,Voltage(V),Current(A),Capacity(mAh)`，活性物 10 mg）：正确产出 3 循环指标——比容量 200/195/190（充电）、190/185/180（放电）mAh/g，保持率 100%/97.4%/94.7%，CE 95%/94.9%/94.7%，充放电曲线方向与电压轴正确。
- 样例 2（变体列 `CycleIndex,StepType,Volt(V),Curr(A),Cap(Ah)`，活性物 0.01 g，含 1 个缺失容量行）：正确识别 CC_Chg/CC_Dchg，Ah→mAh 换算正确，缺失行跳过未插值，第 3 循环放电容量 1.7 mAh 正确。
- 缺文件退出码 2、缺关键列/不支持单位报错，异常分支清晰。

**仍会失败/限制**：容量列含义（累计/增量）高度依赖 `capacity_accumulation` 配置，未声明时用 auto 启发式，极特殊格式可能需人工确认；不保证所有厂商私有原始格式。
