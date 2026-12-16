# 生物实验样本计数与误差线工作流（references）

本文件是 `SKILL.md` 第 4 节的展开。核心：**先聚重复、再算样本、口径一致、图注相符**。

## 1. 列名识别

`make_plot.py` 用宽松键名自动识别列；design.json 的 `columns`（或 `group_column`/`subject_column` 等）显式覆盖。

| 语义 | 常见键名 |
|---|---|
| 组别 | group/treatment/condition/arm/组别/实验组/处理 |
| 独立个体 | subject/individual/sample/sample_id/id/个体/样本/编号 |
| 技术重复 | replicate/rep/technical_replicate/重复/技术重复 |
| 测量值 | value/measurement/count/result/值/数值/计数/测量值 |
| 配对键 | pair/pairing/pair_id/match/block/配对/对号 |

匹配规则：先精确匹配（归一化表头），再子串匹配（≥3 字符）。归一化把括号/单位/斜杠去掉、非字母数字转下划线、小写。

## 2. design.json 归一化

```
{
  case_id, group_col, subject_col, replicate_col, value_col, pair_col,
  groups(order), paired(bool), errorbar(SD|SEM), scale(linear|log), center(mean|median)
}
```

## 3. 统计口径（严格执行）

### 3.1 技术重复聚合（先做）

- 工作尺度：`w = v`（linear）或 `w = log10(v)`（log，v>0）。
- 同一 (组别, 个体) 的技术重复在工作尺度取**算术均值** → 个体层级值。
- 缺失/非法值跳过；log 口径下 v≤0 跳过并记录。

### 3.2 配对处理

- 配对键 = `pair_column`（若给）否则个体列。
- 只保留出现在**所有组别**中的配对键；缺失任一组的配对键从所有组整体剔除。

### 3.3 样本统计（每组的个体层级值）

- n = 个体层级值个数。
- 中心值：mean → 均值；median → 中位数（工作尺度）。
- SD = `np.std(vals, ddof=1)`；SEM = `SD / sqrt(n)`；n<2 时 SD=0。
- 换回原单位：linear 直接显示；log 下 `center = 10^center_work`，`error_low/high = 10^(center_work ± error_work)`。

## 4. 绘图

- 个体点：确定性水平散开（`(i-(n-1)/2)*0.6/(n-1)`），无随机成分。
- 配对：同一配对键跨组用灰细线连接（按组别顺序）。
- 中心值：红色短横；误差线：蓝色竖线 + 端帽。
- log 口径 `set_yscale('log')`；n 标注在每组数据最高点上方。

## 5. caption.txt 内容

英文，必须覆盖：个体点/中心值/误差线的图面含义、中心值类型、误差线类型、每组样本数、技术重复聚合、口径、配对关系。数字与图、result.json 完全一致。

## 6. 诚实性红线

- 技术重复 ≠ 独立样本：n 只数个体层级，不数技术重复行。
- 缺失数据不补造；跳过行、剔除个体写进 `uncertainty`。
- 不新增显著性检验；统计规则全部来自 design.json。
