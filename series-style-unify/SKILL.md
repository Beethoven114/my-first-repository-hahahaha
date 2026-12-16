---
name: series-style-unify
description: "当用户需要把一套多张科研插图统一素材与视觉风格、并在新增或替换图稿时继续沿用已确认风格时触发：提取参考样式令牌（字体/字号/配色/线宽/图标/素材）、建立可复用样式配置与素材对应关系、逐张统一对象画法与图标配色字体、保留各图独立科学内容与节点关系不变、用脚本校验系列图风格一致性、记录改动。触发词：系列图、风格统一、素材复用、样式统一、配色统一、字体统一、线宽、图标、对象画法、参考样式、新增图稿、替换图稿、style unify、asset reuse、consistent style、figure series。"
---

# series-style-unify — 系列图的素材与风格统一

把一套科研插图统一成**同一套对象画法、图标、配色与字体**，同时**逐张保留各自的科学内容与节点关系不变**，并沉淀一份**可复用的样式配置与素材对应关系**供新增/替换图稿继续沿用。核心标准八个字：**令牌定死、素材对应、逐张统一、可检可续**。本 Skill 是方法规则与流程约束，不是预制答案。

---

## 1. 用途与边界

**解决什么**
- 从参考图/样式要求中**提取样式令牌**：字体、字号、配色（调色板）、线宽、图标画法、素材。
- 建立**可复用的样式配置**（style.json）+ **素材对应关系**（object → asset）。
- 逐张把系列图的同类对象画法、图标、配色、字体统一到同一套规则。
- 新增/替换图稿时，**继续沿用已确认的素材与样式规则**。
- 用脚本**校验系列图风格一致性**（配色/字体/字号/线宽/素材越界即报）。

**不解决什么**
- 不自行创造科学内容：对象科学含义、需用素材、参考样式均由输入给定。
- 不把「顶刊风格」「去 AI 味」当作唯一标准。
- 不改各图独立数据、不改节点数量与连接关系（关系语义归 G02）。

**适用 / 不适用**
- 适用：一组已有/待增补图稿 + 对象说明 + 可用素材 + 参考图/明确样式要求。
- 不适用（标 `unable`/`partial`）：素材/样式要求缺失、对象科学含义未给定、图稿不可编辑且无法重绘。

---

## 2. 触发条件

满足任一即调用：
1. 用户提供多张图稿并要求「统一风格 / 统一配色 / 统一字体 / 复用素材 / 新增图沿用样式」。
2. `case.json` + `task.md` 指向系列图材料，任务类型为系列图素材与风格统一。
3. 出现触发词：系列图、风格统一、素材复用、样式统一、配色统一、字体统一、线宽、图标、对象画法、参考样式、新增图稿、style unify、consistent style。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：`case_id`、材料清单、`output_contract`。
- `/input/task.md`：系列图数量、待增补/替换内容、指定对象与数量、参考样式规则。
- 材料：一组图稿、对象说明、可用素材、参考图/样式要求。**必须读实际材料，不得凭文件名臆造。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- 统一后的系列图稿（SVG 优先 + 按需 PNG 预览）。
- `style.json`：可复用样式配置（调色板/字体/字号/线宽/图标/素材）。
- `asset_map.json`：素材对应关系（对象 → 素材）。
- `style_report.json`：风格一致性校验结果。

**脚本（确定性风格校验）**
```
python style_check.py <manifest.json> <输出目录> [--case-id <id>]
```
产出 `style_report.json` + `result.json` 骨架（脚本只校验不改图，`changes` 为空）。

---

## 4. 工作流程

> 详细规则见 `references/style-spec.md`；可复跑校验脚本见 `references/style_check.py`。

### 第 1 步 — 读取输入，提取样式令牌

1. 读 `/input/case.json`、`/input/task.md`，记下 `case_id`、图稿清单、指定对象与数量、参考样式。
2. 从参考图/样式要求提取**样式令牌**，写入 `style.json`（完整规则表见 `references/style-spec.md` B 节）：
   - `palette`：允许的配色集合（hex，不含背景中性色）；
   - `font`：字体族（西文 `family` + 中文 `family_cjk`）+ 允许字号集合（按用途分级）；
   - `line`：允许线宽集合（节点描边/连线；数据图另含坐标轴/网格线宽）；
   - `icons`：图标画法（如 enzyme=rounded_rect、metabolite=circle、pathway=arrow）；
   - `assets`：素材映射（object → asset 文件）；
   - `legend`/`axis`/`numbering`：图例位置/字号/边框、坐标轴刻度/单位、编号前缀/位置/字号（仅当系列含数据图/多面板时适用）；
   - `figures`：本系列全部图稿清单（含新增/替换后的完整集合）。
3. 素材文件逐一确认存在、可引用；素材缺失/对象含义未给定 → 按异常表处置，不硬套。

### 第 2 步 — 建立素材对应关系

1. 把案例指定的对象 → 素材、图标 → 画法写成 `asset_map.json`，逐条对应，不重不漏。
2. 同一对象在**所有图稿**中使用同一素材/图标/画法；新增图也照此映射。

### 第 3 步 — 逐张统一（对象画法 + 图标 + 配色 + 字体 + 图例/坐标/编号）

1. 对每张图：把对象画法统一（同类对象同形状/同线宽）、图标统一、配色只用 `palette` 且**同一对象在所有图中同一颜色**、字体只用 family 与字号集合。
2. 系列含数据图/多面板时，同时统一**图例**（位置/顺序/字号/边框）、**坐标轴**（刻度方向/轴标签字号/单位写法/网格线）、**编号**（前缀+序号、位置、字号，接续不重复）。
3. **逐元素改动记录**：每处改动写 `{figure, element, attr, from, to, reason}`，汇总进 `changes`（from→to→reason）；不逐元素记录的改动视为未完成。
4. **保留各图独立内容**：每张图自己的数据、节点数量、连接关系、布局方向、科学含义不变，只统一视觉令牌。
5. **新增/替换图稿**：新建图沿用 `style.json` + `asset_map.json`，不另起炉灶；替换图从 `figures` 移除旧图、加入新图；图稿数量变化时按 `style-spec.md` E 节处理。

### 第 4 步 — 校验一致性（硬性）

1. 用 `style_check.py` 对全部图稿跑一致性校验：越界配色、字体族/字号不符、线宽不符、素材不符逐条报出（带元素定位）。
2. 任何越界 → 回到第 3 步修正，直到 `style_report.json.pass=true`；漏检任何一张图（`figures` 未全覆盖）→ `status=partial`。
3. 脚本同时产出 `result.json` 骨架（`status`/`evidence`/`uncertainty` 与 `style_report.json` 一致）；用 `--case-id` 传 `case_id`。

### 第 5 步 — 输出与证据回填

1. 写 `style.json`、`asset_map.json`、`style_report.json`、统一后图稿。
2. 写 `/app/output/result.json`：在 `style_check.py` 产出的骨架基础上补 `case_id`、`output_contract` 全部字段、`style.json`/`asset_map.json` 路径与 `changes`；`evidence` 逐条给「结论 → 定位」（style 配置条目/图稿元素 id）；`changes` 记录每张图的逐元素风格改动（from→to→reason）；`uncertainty` 列素材缺失/样式冲突/对象未定项；`limits` 说明限制。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "style_config": "style.json 路径",
    "asset_map": "asset_map.json 路径",
    "style_report": "style_report.json 路径",
    "figures": ["fig1.svg", "fig2.svg"],
    "consistency_pass": true
  },
  "evidence": [
    {"claim": "系列图统一使用调色板 #1f77b4", "location": "style.json palette[0]", "quote": "#1f77b4", "confidence": "high"}
  ],
  "uncertainty": ["素材缺失 / 样式冲突 / 无法定位元素"],
  "changes": [
    {"from": "fig2 字体 Times New Roman", "to": "Arial", "reason": "统一到 style.json font.family"}
  ],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放样式配置/素材映射/校验结果路径与图稿清单；`evidence` 是「结论→定位」映射；`uncertainty` 明确无法判断项；`changes` 记录风格改动；`limits` 说明限制。**另须镜像 `output_contract` 全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 参考样式缺失 | 无参考图/无样式要求 | `status=unable`，写明缺什么，不臆造风格 |
| 素材缺失 | 指定素材文件不存在 | 报错，`uncertainty` 记录，不硬套 |
| 对象含义未给定 | 不知道某对象是什么 | 不猜，标 `uncertainty`，仅做无歧义的视觉统一 |
| 图稿不可编辑 | 位图且无法重绘 | 视觉重绘，标 `confidence=medium/low`；仍失败 `unable` |
| 样式冲突 | 参考图自身配色/字体不统一 | 取多数/权威来源，`limits` 说明裁决依据 |
| 校验越界 | style_report 报 off_palette 等 | 回到第 3 步修正，直到 pass；不静默 |
| 新增图无对应素材 | asset_map 缺该对象 | 回输入补充映射，`status=partial` |
| 图例/坐标/编号未给定 | 系列含数据图/多面板但参考样式缺相应令牌 | 仅统一能确定的部分，`uncertainty` 记录缺失令牌，不臆造 |
| 图稿数量变化 | 新增/替换导致 figures 集合变化 | 更新 `style.json.figures`，逐张重跑 `style_check.py` 全覆盖 |
| 校验覆盖不全 | `figures` 未含全部图稿 | `status=partial`，补全清单后重跑，不静默 |

任何失败写清**原因 + 可人工接管位置**；宁可 `partial` 不硬凑 `success`。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/fig1.svg`、`/input/fig2.svg` + 参考样式（palette=#1f77b4/#0f5a8a/#d62728、字体 Arial、字号 11/12/14、线宽 1.6/2.0），`task.md` 要求统一配色字体线宽。

**调用方式**：Agent 提取 `style.json` → 逐张统一 → 写 `asset_map.json` → 跑 `python style_check.py manifest.json /app/output` → 写 `result.json`。

**示意输出片段**（节选，仅演示结构，**非正式案例答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "style_config": "style.json", "asset_map": "asset_map.json",
    "style_report": "style_report.json", "figures": ["fig1.svg", "fig2.svg"],
    "consistency_pass": true
  },
  "evidence": [
    {"claim": "fig2 越界配色 #00ff00 已改为调色板颜色", "location": "fig2.svg · circle fill", "quote": "#1f77b4", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [
    {"from": "#00ff00", "to": "#1f77b4", "reason": "统一到 style.json palette"}
  ],
  "limits": ""
}
```

> 以上均为**示意**，运行时一律以 `/input` 实际素材与样式要求为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部合法，`description` 含触发词；正文含全部 8 章节。
2. ☐ 样式令牌（配色/字体/字号/线宽/图标/素材/**图例/坐标/编号**）已从参考提取并写 style.json。
3. ☐ 素材对应关系 asset_map.json 逐条对应、不重不漏。
4. ☐ 同类对象在所有图稿使用同一素材/图标/画法，同一对象同色。
5. ☐ 各图独立数据、节点数量、连接关系、布局方向、科学含义不变。
6. ☐ 新增/替换图稿沿用 style.json + asset_map.json；`figures` 清单已更新、全覆盖。
7. ☐ style_check.py 校验通过（pass=true），越界项已修正；逐元素改动已记 changes（from→to→reason）。
8. ☐ `style_report.json` 与 `result.json` 一致；脚本 result.json 骨架已补 case_id + output_contract。
9. ☐ `evidence`/`uncertainty`/`changes`/`limits` 齐全。
10. ☐ 脚本本地实测通过（合规图通过、越界图报 off_palette/字体/字号/线宽、缺图报 partial、产出 result.json）。
11. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。
