# SUBMISSION — series-style-unify（系列图的素材与风格统一）

## 好任务

一套论文/汇报里往往有多张插图，但同类对象画法不同、配色不统一、字体不一致；新增或替换一张图时又得重新调视觉细节，很难让整套图保持一致。这些单看都不难，但一旦评审或读者一眼看出「这组图不统一」，整套图的专业性就大打折扣，而人工逐张对齐又极易漏改。

现有 AI Agent/工具在这类任务上的典型失败是：没有可复用的样式配置，每张图临时发挥；改配色时漏掉某张图的某个元素；新增图不沿用旧风格；用自然语言描述「统一」却没有客观校验手段。

因此，把「提取样式令牌、建立素材对应关系、逐张统一、脚本化一致性校验、新增图沿用」做成一个**可被 Agent 调用、可复用、可客观校验**的 Skill，是真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`series-style-unify`，由 `SKILL.md`（本体）+ `references/`（样式规范、质量自检清单、确定性校验脚本 `style_check.py`）组成。

**关键流程（五步）**：① 读 `/input/case.json` + `/input/task.md`，从参考图提取样式令牌写 `style.json`（palette/font/line/icons/assets/**legend/axis/numbering/figures**）；② 建立素材对应关系 `asset_map.json`（对象→素材逐条对应）；③ 逐张统一对象画法/图标/配色/字体（同一对象同色）+ 图例/坐标/编号，保留各图独立数据与关系，逐元素记 `from→to→reason`；④ 用 `style_check.py` 校验全系列一致性（配色/字体/字号/线宽/素材越界即报，缺图报 partial）；⑤ 输出统一图稿 + `style.json` + `asset_map.json` + `style_report.json` + `result.json`（脚本已产骨架，agent 补 case_id + output_contract）。

**输入**：一组图稿 + 对象说明 + 可用素材 + 参考图/样式要求。**输出**：`/app/output/result.json`（含 `case_id` 与 `output_contract` 全部字段）+ 统一图稿 + `style.json` + `asset_map.json` + `style_report.json`。

**适用条件**：一组已有/待增补图稿 + 明确素材与样式要求。**不适用**：素材/样式要求缺失、对象含义未给定、图稿不可编辑（此时如实标 `unable`/`partial`）。

**关键红线**：不自行创造科学内容、不改各图独立数据与关系、不把「顶刊风格」当唯一标准。

## 好效果

**相比基础 Agent 的增益（可验证）**：
- **可复用配置**：基础 Agent 临时发挥；本 Skill 沉淀 `style.json` + `asset_map.json`，新增图直接沿用。
- **客观校验**：基础 Agent 口头说「已统一」；本 Skill 用 `style_check.py` 逐图提取实际颜色/字体/字号/线宽/素材比对，越界即报。
- **不漂移内容**：基础 Agent 改风格带偏数据/关系；本 Skill 明确只改视觉令牌。

**实际验证（本地实测，自备最小样例）**：
- 样例（fig1 合规、fig2 用 `#00ff00`/`#333333` 越界配色、Times New Roman 字体、字号 20、线宽 3）：`style_check.py` 正确报告 fig1 无违规、fig2 四类违规（off_palette、font_family、font_size、stroke_width），全局 `pass=false`；并同步产出 `result.json` 骨架（`status=partial`、evidence 逐条带越界值与定位、uncertainty 列缺图）。按 style.json 修正 fig2 后重跑即 `pass=true`、`status=success`；缺图样例正确报 `partial`。

**仍会失败/限制**：位图无分层时依赖重绘，置信度降为 medium/low；参考图自身样式不统一时需裁决并记录依据。
