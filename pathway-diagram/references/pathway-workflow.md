# 生物机制图与通路图工作流（references）

本文件是 `SKILL.md` 第 4 节的展开。核心：**实体画对、语义分明、方向正确、边有出处**。

## 1. 实体与命名规范

| 实体类型 | 画法 | 命名要点 |
|---|---|---|
| 基因 | 椭圆 + 斜体 | 物种前缀按原文；同义名/旧名归一 |
| 蛋白 | 圆角矩形 | 与基因书写区分（如人蛋白大写、鼠首字母大写等按材料） |
| 复合物 | 矩形 + 粗边框 | 标注成员；家族成员区分 |
| 细胞类型 | 圆形 | 不与其他实体混用 |
| 代谢物 | 菱形 | 名称按原文 |

**消歧红线**：同名基因与蛋白、异名同义（旧名/别名）必须归一或标注；无法判定标 `uncertainty`。

## 2. 相互作用语义映射

| 文字表述 | 边类型 | 箭头样式 |
|---|---|---|
| 促进/激活/诱导 | activation | 实心箭头 → |
| 抑制/阻断/负调控 | inhibition | T 形端 ⊣ |
| 结合/相互作用 | binding | 无箭头实线 — |
| 磷酸化/泛素化/甲基化/乙酰化 | modification | 箭头 + P/Ub/Me/Ac 标注 |
| 转运/转位 | transport | 虚线箭头 ⇢ |
| 只说相关、未给方向/类型 | unknown | 灰虚线 + "?"，标 `unknown` |

**证据强度**：high（原文明确）/ medium（有提及但间接）/ low（推测或综述）标注到边。

## 3. 区室与方向布局

- 区室自上而下：胞外 → 膜 → 胞质 → 核（膜受体画在膜带，转录因子画在核带）。
- 方向：受体→胞内→核内；分支与反馈环走向明确，不颠倒。
- 跨膜实体画在膜带上，不得画进胞内。

## 4. 图例与数据编码

- 图例自动列出实际用到的边类型与节点种类。
- 颜色/线宽/节点大小编码表达量/显著性/时间点时，图例、图面、数据三者一致。
- 数值标注必须有来源；无来源不标数值。

## 5. 生成与编辑（make_pathway.py）

- 输入 `spec.json`：`compartments[{id,label}]` + `nodes[{id,label,kind,compartment}]` + `edges[{from,to,type,label,evidence}]` + `sources`。
- 输出 `figure.svg`、`relation_map.json`（实体/边 id→类型/证据/来源 + missing + unknown_types）、`export_check.json`、`result.json`。
- 调用：`python references/make_pathway.py <spec.json> <输出目录>`。
- 编辑：只改应改的（标签/边类型/颜色），`changes` 记录 from→to→reason。

## 6. 来源与版本

- `relation_map.json`：`{elements:{id:{kind/type, source, evidence}}, missing:[...], unknown_types:[...], used_edge_types:[...], version}`。
- 缺来源进 `missing`、类型未明确进 `unknown_types`，`result.json` 标 `partial`。

## 7. 诚实性红线

- 不臆造材料中没有的机制/实体/相互作用。
- 不把名词平铺成节点随意连线。
- 不把同义/异名误画为不同实体。
- 不声称「已在某软件验证」而未实际运行。
- 科学判断保留给 LLM Judge，脚本只做确定性出图、语义标注与关系校验。
