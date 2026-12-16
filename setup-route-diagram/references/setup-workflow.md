# 实验装置与技术路线图工作流（references）

本文件是 `SKILL.md` 第 4 节的展开。核心：**部件对名、连接对向、步骤对序、路线分明**。

## 1. 装置结构表达

- 从装置清单/装配说明/方法段落抽取部件与接口；同类部件编号区分（泵1/泵2）。
- 接口对齐：相连部件的接口点对齐，避免错位。
- 局部放大：关键单元可用放大框标注。

## 2. 连接与流向

| 连接类型 | 线型 | 说明 |
|---|---|---|
| 管路 pipe | 实线 | 物料/流体的物理连接 |
| 线路 wire | 点线 | 电气/信号连接 |
| 物料流 flow | 虚线 | 物料/能量/信息流向 |

- 方向：正向（箭头在目标端）、回流（箭头在源端）、双向（两端箭头）。
- 分流/合流/回流/废料出口画清楚；**不反向、不断头**。
- 每条连接标注物料/能量/信息标签与来源。

## 3. 步骤顺序表达

- 工艺描述 → 带编号的流程图；主序列、并行支路、循环回流、终止条件明确。
- 步骤编号全局 1..N 按正文顺序，编号与正文可逐条对照，不错位。

## 4. 技术路线表达

- 阶段（phase）：阶段目标、方法手段、输入输出、相互依赖。
- 里程碑（milestone）：产物/数据/结论用菱形旗标注。
- 阶段间箭头表达推进顺序，而非并列罗列。

## 5. 生成与编辑（make_setup.py）

### 5.1 装置图（kind=apparatus）

- 输入 `spec.json`：`components[{id,label,shape,group}]` + `connections[{from,to,kind,direction,label}]` + `sources`。
- 输出 `figure.svg`、`source_mapping.json`、`export_check.json`、`result.json`。
- 悬空连接（端点无部件）进 `dangling_connections`，`result.json` 标 `partial`。

### 5.2 技术路线图（kind=route）

- 输入 `spec.json`：`phases[{id,title,steps[],milestone}]` + `phase_links[{from,to,label}]` + `sources`。
- 步骤全局编号 1..N；`source_mapping.json` 含 `step_numbering` 对照。
- 调用：`python references/make_setup.py <spec.json> <输出目录>`。

## 6. 来源与版本

- `source_mapping.json`：`{elements:{id:source}, missing:[...], step_numbering:{...}, version}`。
- 缺来源进 `missing`、悬空连接进 `dangling_connections`，`result.json` 标 `partial`。

## 7. 诚实性红线

- 不凭空补齐管路连接、不反方向、不跳步骤。
- 部件名称与输入材料一致，不脑补。
- 不声称「已在某软件验证」而未实际运行。
- 科学判断保留给 LLM Judge，脚本只做确定性出图、来源回链与悬空/方向校验。
