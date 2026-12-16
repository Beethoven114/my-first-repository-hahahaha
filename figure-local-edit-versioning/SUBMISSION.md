# SUBMISSION — figure-local-edit-versioning（局部修改与连续版本保护）

## 好任务

改科研插图时，本来只想换一个对象的颜色、材质或形状，其他区域却可能跟着变了；连续改几轮后，还容易选错底图，把前面已经确认的修改弄丢。这些问题单看都小，但在需要多轮迭代的科研图里，一次改错就得推倒重来，且没人能说清「哪一版是对的」。

现有 AI Agent/工具在这类任务上的典型失败是：整图重画导致非目标区域漂移；不确认底图版本，直接在当前图上叠加修改丢前几轮成果；没有保护范围的概念，改一个元素把相邻元素带偏；没有版本记录，出问题无法回退。

因此，把「确认底图版本、只改指定元素、保护区域字节核对、链式版本可回退」做成一个**可被 Agent 调用、确定性可复跑、每轮可审计可回退**的 Skill，是真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`figure-local-edit-versioning`，由 `SKILL.md`（本体）+ `references/`（版本工作流、质量自检清单、确定性脚本 `version_edit.py`）组成。

**关键流程（六步）**：① 读 `/input/case.json` + `/input/task.md`，确认本轮底图版本（base 显式，默认取最新）与修改边界；② 按元素 id 定位目标，精确保护范围（target/protected/其他元素三类）并序列化快照；③ 只改目标元素的颜色/材质/形状属性/素材，不捏造原图不存在细节；④ 改后逐字节核对保护元素，被动即中止（退出码 3）；⑤ 落版本 `vN/figure.svg` + `diff.json`（before/after）+ 更新 `versions.json` + `result.json` 骨架；⑥ 支持 `--base N` 回退/分叉续改，前 N 版修改完整继承。

**输入**：原图/底图版本 + 目标对象 + 修改说明 + 保护范围（必要时替换素材）。**输出**：`/app/output/result.json`（含 `case_id` 与 `output_contract` 全部字段）+ `versions/vN/figure.svg` + `versions.json` + `versions/vN/diff.json`。

**适用条件**：可编辑矢量图（SVG，元素有 id）+ 明确目标 + 明确保护范围。**不适用**：目标无法定位、保护范围未说明、位图无分层（此时如实标 `unable`/`partial`）。

**关键红线**：只改指定处、保护区域字节不变、保护核对不过绝不产出、每轮基于指定底图。

## 好效果

**相比基础 Agent 的增益（可验证）**：
- **局部性**：基础 Agent 整图重画漂移；本 Skill 只改目标元素属性，其余字节不变。
- **底图版本**：基础 Agent 选错底图丢成果；本 Skill 每轮显式 base，版本链锁定。
- **保护范围**：基础 Agent 无保护概念；本 Skill 逐字节核对，被动即中止。
- **可审计回退**：基础 Agent 无记录；本 Skill versions.json + diff.json 全链可查，`--base N` 可回退。

**实际验证（本地实测，自备最小样例）**：
- 样例 SVG（node1 蓝、node2 绿、edge1）：第 1 轮改 node2 为红（保护 node1/edge1/bg），第 2 轮基于 v1 改 node1 为紫（保护 node2/edge1/bg）。实测 `version_edit.py` 正确产出 v0→v1→v2 版本链——v2 中 node2 仍为红（继承 v1）、node1 为紫、edge1/bg 不变；`protected_verified=true` 两轮均通过；diff.json 记录 before/after 与 base_version=1；versions.json 完整记录链；并产出 `result.json`（`changes` 记 `#1f77b4→#9467bd`，evidence 定位 `id=node1 · fill`）。被动样例（target 同时被 protected）正确退出码 3 且不产出新版本；`--base 99` 正确退出码 2。

**仍会失败/限制**：位图无分层时依赖视觉局部重绘，置信度降为 medium/low；保护范围未显式给出时需默认保护非目标元素并在 limits 说明。
