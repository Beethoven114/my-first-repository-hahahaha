# SUBMISSION — multistep-analysis（多步骤科研数据分析编排）

## 好任务

科研人员交给 Agent 的往往不是一道干净的编程题，而是「一批原始表格 + 一句需求」：这份实验记录里缺失值和重复记录怎么处理，几个分组之间有没有差异，结果画成什么图，最后给我一份能放进组会的说明。这类任务的真实形态是**多步骤编排**——导入、核对字段、清洗、统计、作图、写报告，每一步都依赖上一步的产物；任何一步口径走偏，后面的数字和图形就整体失真。

现有 AI Agent/工具在这条链上的典型失败是：任务边界不清（不知道读到哪张表、算到哪一列）；输入输出不固定（换一份同结构的数据就跑不动）；过程不可复核（只剩结论和截图）；关键证据缺失（清洗掉多少行、按什么规则筛的、异常值怎么定的都说不清）；失败后无法定位（只能从头再来）。结果就是科研人员还得自己重做一遍。

把「多步骤编排 + 每步入账 + 端到端一致性核对」做成一个**可被 Agent 调用、可独立复跑、可追溯每一口径**的 Skill，是一个真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`multistep-analysis`，由 `SKILL.md`（本体）+ `references/`（`step-ledger.md` 步骤账本规则、`consistency-checklist.md` 一致性自检、`pipeline.py` 确定性参考脚本）组成。

**关键流程**：① 读输入、定边界、建步骤账本；② 六段逐步执行、每步入账（`1_import` 导入 → `2_field_check` 字段核对 → `3_clean` 清洗 → `4_stats` 统计 → `5_plot` 作图 → `6_report` 报告）；③ 端到端一致性核对（数字回填 + 版本漂移）；④ 诚实标注 + 写 `result.json`。

**核心机制（创新点）**：
- **步骤账本**：每步固定 `input/rules/result/version/status` 五字段；`input.version` 必须等于上一步 `result.version`，等于即口径连续，不等即漂移并定位是哪一步。
- **口径锁定**：清洗阈值、统计方法、聚合层级、误差表示在执行**前**写死，执行中不悄悄改。
- **端到端一致性**：报告每个数字从 `cleaned.csv`/`statistics.json` 重算比对；版本漂移显式标出，不静默忽略。
- **两级证据链**：结论 → 计算（statistics.json 条目）→ 数据行（行号/列名）。
- **区分数据问题与分析改变**：缺失/离群/字段缺失写 `uncertainty`/`limits`；某步改口径写 `changes`。

**输入**：`/input/case.json`、`/input/task.md` 及材料（CSV/TSV/Excel、数据字典、可选 SQLite）。
**输出**：`/app/output/result.json` + `ledger.json` + `consistency.json` + `artifacts/`（raw_snapshot / field_map / cleaned / statistics / plots / report / change_log）。

**适用条件**：原始表格多、字段口径易混、需「导入→清洗→统计→出图→报告」一条龙且要求可复算的场景；UCI 类快照（Concrete/Iris/Wine）等结构化数据。**不适用**：文件损坏、空表、关键列/分组字段缺失且无法确定（如实标 `unable`/`partial`）。

## 好效果

**相比基础 Agent 的增益（可验证）**：
- **每步入账**：基础 Agent 只给结论和截图；本 Skill 每步记录输入/规则/结果/版本，失败可定位到具体步骤而非从头再来。
- **口径锁定**：基础 Agent 中途悄悄改清洗阈值/统计方法；本 Skill 执行前写死规则，改了走 `changes`。
- **端到端一致**：基础 Agent 报告数字与图形可能对不上（正确的图、错误的数）；本 Skill 报告数字从数据/统计重算一致，版本漂移显式标出。
- **可复算**：基础 Agent 换份同结构数据就跑不动；本 Skill 附确定性脚本 `pipeline.py`，记录哈希与版本，可复跑、可追溯。

**验证方式**：`references/pipeline.py` 为确定性参考实现（固定种子、固定顺序、纯 SVG 出图），已在本地用合成数据实测通过：六步入账完整、`input.version` 与上一步 `result.version` 对齐、`consistency.json` 显示 `report_matches_data=true` 且 `drift=[]`（无漂移）；构造漂移时会显式出现在 `drift` 中。
