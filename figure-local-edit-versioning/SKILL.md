---
name: figure-local-edit-versioning
description: "当用户需要只修改科研图稿中的某一部分（某对象/某区域）并保护其余内容不变、且要支持连续多轮修改与版本回退时触发：确认底图版本、识别目标对象与保护范围、只改指定元素的颜色/材质/形状/素材、保护区域字节不变、每轮基于指定版本、可 diff 可回退、有版本记录。触发词：局部修改、只改一处、改颜色、改材质、改形状、替换素材、保护区域、连续版本、版本保护、回退、diff、底图版本、local edit、versioning、protected region。"
---

# figure-local-edit-versioning — 局部修改与连续版本保护

只修改科研插图中**指定的那一个对象/区域**，其余内容**字节级不变**；连续多轮修改时**每轮基于指定底图、完整继承前几轮已确认的修改**，且可 diff、可回退、有版本记录。核心标准八个字：**只改指定、护住其余、链式版本、可回可溯**。本 Skill 是方法规则与流程约束，不是预制答案。

---

## 1. 用途与边界

**解决什么**
- 只修改目标对象/区域的**颜色、材质（素材替换）、形状属性（rx/ry/线宽/透明度）、素材**，其余内容不动。
- **确认底图版本**：每轮明确基于哪一版，避免选错底图、丢前几轮成果。
- **保护范围**：列出不允许改动的元素，修改后字节级核对不变。
- **连续版本**：每次只改一处，版本链式推进，可 `--base N` 回退到任意版本重新改。

**不解决什么**
- 不改文字（成组文字/语言版本归 G04）；不改关系语义（归 G02）。
- 不凭空恢复原图中不存在的真实实验细节。

**适用 / 不适用**
- 适用：可编辑矢量图（SVG 优先，元素有 id 可定位）+ 明确目标对象 + 明确修改说明 + 保护范围。
- 不适用（标 `unable`/`partial`）：目标元素无法定位、保护范围未说明、位图无分层且无法精确局部重绘。

---

## 2. 触发条件

满足任一即调用：
1. 用户提供图稿并要求「只改某处 / 换颜色 / 换材质 / 换素材 / 局部修改 / 连续改几轮 / 版本保护 / 回退」。
2. `case.json` + `task.md` 指向图稿材料，任务类型为局部修改与连续版本保护。
3. 出现触发词：局部修改、只改一处、改颜色、改材质、改形状、替换素材、保护区域、连续版本、版本保护、回退、diff、底图版本、local edit、versioning、protected region。

---

## 3. 输入与输出

**输入**
- `/input/case.json`：`case_id`、材料清单、`output_contract`。
- `/input/task.md`：本轮修改说明（基于哪一版、改哪里、怎么改、哪些区域不能动）。
- 材料：原图/底图版本、目标对象说明、修改说明、保护范围、必要时替换素材。**必须读实际文件与版本关系，不得凭标签臆造。**

**输出（写入 `/app/output/`）**
- `result.json`：唯一权威结果（第 5 节结构），含 `case_id` 与 `output_contract` 全部字段。
- `versions/vN/figure.svg`：每轮修改后的图（版本链）。
- `versions.json`：版本链记录（version、base、note、changes）。
- `versions/vN/diff.json`：本轮修改前/后 diff（目标元素 from→to + 保护项核对结果）。
- `修改前后对照`（`changes.md` 或 result.json.changes）：简明修改记录。

**脚本（确定性局部修改 + 版本保护）**
```
python version_edit.py <base.svg> <edit.json> <versions_dir> [--base N] [--case-id <id>]
```
产出 `versions/vN/figure.svg` + `versions.json` + `versions/vN/diff.json` + `result.json` 骨架；保护核对不过退出码 3，不产出新版本。

---

## 4. 工作流程

> 详细规则见 `references/versioning-workflow.md`；可复跑参考实现见 `references/version_edit.py`。

### 第 1 步 — 确认底图版本与修改边界

1. 读 `/input/case.json`、`/input/task.md`，记下 `case_id`、本轮基于哪一版底图、改哪个元素、怎么改、保护哪些区域。
2. 从 `versions.json` 找到对应底图文件（无记录则当前图 = v0）。**每轮显式确定 base**：不指定 `--base` 取最新版；指定 `--base N` 则从第 N 版派生（前 N 版已确认修改完整继承，N 版之后不继承）——版本依赖规则见 `references/versioning-workflow.md` C 节。
3. **只改一个目标、只改指定属性**：颜色（fill/stroke）、材质/素材（替换 `<image>`/`<use>` href）、形状属性（rx/ry/stroke-width/opacity）。
4. **不捏造原图不存在细节**：只落实 `edit` 明确给的修改，不自行「补全/美化」出原图没有的内容。

### 第 2 步 — 定位目标、精确保护范围并快照

1. 按元素 `id` 定位目标；找不到 → `status=unable`，不猜。
2. **保护范围分三类**：`target`（唯一可改，只改指定属性）、`protected`（显式保护，改后逐字节核对）、`其他元素`（未列出者默认同样不得改动）。`protected` 未给时采用「默认保护非目标元素」并在 `limits` 说明——规则见 `references/versioning-workflow.md` B 节。
3. 对保护范围内每个元素**序列化快照**（字节级：颜色/形状/素材/文字/层级全覆盖），供改后比对。

### 第 3 步 — 应用修改（只改目标）

1. 对目标元素应用 `changes` 属性修改，或替换素材 href。
2. 每处改动记录 `from→to→reason`。

### 第 4 步 — 核对保护范围（硬性）

1. 修改后对每个保护元素重新序列化，与快照**逐字节比对**。
2. 任一保护元素发生变化 → **中止**（退出码非 0），不产出新版本，写明是哪个保护项被动。

### 第 5 步 — 落版本、写 diff 与记录

1. 新版本号 = 上一版 +1，写 `versions/vN/figure.svg`；`base` 记本轮底图版本。
2. 写 `versions/vN/diff.json`（目标元素 before/after + protected_verified）；`before` 为 null 表示原无该属性，如实记录。
3. 更新 `versions.json` 版本链；脚本同步产出 `result.json` 骨架（`main_result.diff`、`evidence`、`changes` from→to→reason 与 diff 一致）。写 `/app/output/result.json`：在骨架基础上补 `case_id` 与 `output_contract` 全部字段；`evidence` 每条修改给 `{claim, location(元素 id), quote(属性值), confidence}`；`limits` 记限制。

### 第 6 步 — 回退与续改

- 需要回到第 k 版重改：用 `--base k` 指定底图，新版本从 k 派生，前 k 版内容完整继承。
- 任何版本文件都可作为后续修改的底图，天然支持回退与分叉。

---

## 5. 输出契约（result.json）

```json
{
  "case_id": "来自 case.json 的标识",
  "status": "success | partial | unable | refused",
  "main_result": {
    "version": 2,
    "base_version": 1,
    "figure": "versions/v2/figure.svg 路径",
    "diff": {"target": "node1", "before": {"fill": "#1f77b4"}, "after": {"fill": "#9467bd"}},
    "protected": ["node2", "edge1", "bg"],
    "protected_verified": true
  },
  "evidence": [
    {"claim": "node1 填充色由蓝改紫", "location": "figure.svg 元素 id=node1 · fill", "quote": "#9467bd", "confidence": "high"}
  ],
  "uncertainty": ["保护范围未明确处 / 无法定位元素"],
  "changes": [
    {"from": "#1f77b4", "to": "#9467bd", "reason": "第 2 轮：node1 颜色改紫"}
  ],
  "limits": "部分完成时的限制说明"
}
```

字段要求：`main_result` 放版本号、底图、图路径、diff、保护核对结果；`evidence` 是「结论→定位」映射；`uncertainty` 明确无法判断项；`changes` 记 from→to→reason；`limits` 说明限制。**另须镜像 `output_contract` 全部字段 + `case_id`。**

---

## 6. 异常处理

| 异常 | 识别信号 | 处置方式 |
|---|---|---|
| 目标元素无法定位 | id 不存在 | `status=unable`，写明缺哪个 id，不猜 |
| 保护元素被改动 | 保护项前后字节不一致 | 中止（退出码 3），不产出新版本，写明被动项 |
| 底图版本不存在 | `--base N` 无对应版本 | 报错退出码 2，提示可用版本 |
| 保护范围未说明 | 无 protected 列表 | 采用「默认保护非目标元素」并 `limits` 说明；脚本保证非目标字节不变 |
| 位图无分层 | PNG 且无法精确局部重绘 | 视觉局部重绘，标 `confidence=medium/low`；仍失败 `unable` |
| 材质素材缺失 | 替换素材路径不存在 | 报错，不产出半成品 |
| 版本链中断 | versions.json 缺失但存在版本目录 | 以现有文件重建 v0，`limits` 说明 |
| 修改说明含糊 | 未明确改哪个属性/改成什么 | 只落实明确部分，`uncertainty` 记录未明确项，不脑补细节 |
| 要求凭空恢复细节 | 输入要求改出原图不存在的实验细节 | 拒绝（`refused`/`partial`），说明原图无此细节，不捏造 |

任何失败写清**原因 + 可人工接管位置**；宁可 `partial` 不硬凑 `success`；保护核对不过绝不产出。

---

## 7. 最小示例（示意输出，非正式案例答案）

**示意输入**：`/input/base.svg`（node1 蓝、node2 绿、edge1），第 1 轮改 node2 为红（保护 node1/edge1/bg），第 2 轮基于 v1 改 node1 为紫（保护 node2/edge1/bg）。

**调用方式**：`python version_edit.py base.svg edit1.json /app/output/versions` → `python version_edit.py base.svg edit2.json /app/output/versions` → 写 `result.json`。

**示意输出片段**（节选，仅演示结构，**非正式案例答案**）：

```json
{
  "case_id": "demo-case-000",
  "status": "success",
  "main_result": {
    "version": 2, "base_version": 1,
    "figure": "versions/v2/figure.svg",
    "diff": {"target": "node1", "before": {"fill": "#1f77b4"}, "after": {"fill": "#9467bd"}},
    "protected": ["node2", "edge1", "bg"], "protected_verified": true
  },
  "evidence": [
    {"claim": "node2 在第 1 轮已改为红并在第 2 轮保留", "location": "versions/v2/figure.svg id=node2 · fill", "quote": "#ff0000", "confidence": "high"}
  ],
  "uncertainty": [],
  "changes": [
    {"from": "#1f77b4", "to": "#9467bd", "reason": "第 2 轮：node1 颜色改紫"}
  ],
  "limits": ""
}
```

> 以上均为**示意**，运行时一律以 `/input` 实际图稿与修改说明为准。

---

## 8. 自检清单（提交前逐项自查）

1. ☐ YAML 头部合法，`description` 含触发词；正文含全部 8 章节。
2. ☐ 每轮基于指定底图版本（base 显式），未选错底图；多轮依赖链清晰。
3. ☐ 只改指定目标元素的指定属性（颜色/材质/形状属性/素材），未顺带改其它。
4. ☐ 保护范围精确（target/protected/其他元素三类），改后逐字节核对，被动即中止。
5. ☐ 前几轮已确认修改完整继承（版本链 base 正确）；回退/分叉规则正确。
6. ☐ 版本号递增、versions.json 记录 version/base/note/changes。
7. ☐ diff.json 记录目标元素 before/after（before 为 null 如实记）+ protected_verified。
8. ☐ 支持 `--base N` 回退，任意版本可作后续底图。
9. ☐ `evidence`/`uncertainty`/`changes`/`limits` 齐全，结论可回定位（元素 id/属性）。
10. ☐ 未凭空捏造/恢复原图不存在的实验细节。
11. ☐ 脚本本地实测通过（两轮连续修改、保护核对、diff、版本链、`--base` 回退、产出 result.json）。
12. ☐ `result.json` 含 `output_contract` 全部字段与 `case_id`，产物写入 `/app/output/`。
