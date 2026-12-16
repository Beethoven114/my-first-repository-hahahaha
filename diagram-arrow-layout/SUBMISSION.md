# SUBMISSION — diagram-arrow-layout（关系图的箭头校正与版面重排）

## 好任务

科研论文里的流程图、框架图、机制示意图靠节点和箭头说明关系。改图时，箭头容易连错对象或画反方向；把横版改成竖版时，节点、连线和文字又容易挤在一起互相遮挡。更糟的是，有人为了腾出空间直接删掉节点或关系，破坏了图的科学内容。

现有 AI Agent/工具在这类任务上的典型失败是：凭图猜关系（不读关系清单）、把抑制箭头画成激活箭头、改版式时丢节点丢连线、布局不按层级导致重叠、横竖版转换后箭头方向跟着错。

因此，把「核对关系清单、修正箭头方向与含义、按层级重排、不删减内容」做成一个**可被 Agent 调用、确定性可复跑、关系可逐条核验**的 Skill，是真实、高频、可检查的问题，值得做。

## 好作品

本作品是一个 Skill：`diagram-arrow-layout`，由 `SKILL.md`（本体）+ `references/`（布局规则、质量自检清单、确定性脚本 `relayout.py`）组成。

**关键流程（五步）**：① 读 `/input/case.json` + `/input/task.md`，把节点/关系清单转成规范结构（nodes/edges/direction）；② 校验关系清单 + 逐边核对四要素（from/to/type/label：端点、方向、含义、标注），正确关系以清单为准；③ 拓扑排序定层级，按 LR/TB 重排（去重叠、对齐、留白，画布按包围盒计算无裁剪），横↔竖转换只重排不改关系；④ 画箭头（from→to 方向唯一，激活=三角箭头、抑制=平头，箭头头指向 to）；⑤ 输出 `diagram.svg` + `layout.json` + `checks.json` + `result.json`（脚本产骨架，agent 补 case_id + output_contract）。

**输入**：已有关系图图片 + 节点/关系清单 + 目标版面。**输出**：`/app/output/result.json`（含 `case_id` 与 `output_contract` 全部字段）+ `diagram.svg` + `layout.json` + `checks.json`。

**适用条件**：流程图/框架图/机制图/通路图 + 明确关系清单 + 明确目标版面。**不适用**：关系清单缺失或矛盾、图稿无法定位、目标版面未说明（此时如实标 `unable`/`partial`）。

**关键红线**：不改变关系语义、不删除节点/标签/关系、箭头方向与含义严格按清单。

## 好效果

**相比基础 Agent 的增益（可验证）**：
- **关系来源**：基础 Agent 凭图猜；本 Skill 强制关系清单为唯一正确来源。
- **箭头方向/含义**：基础 Agent 把抑制画成激活；本 Skill 用 bar/arrow marker 区分，方向由 from→to 保证。
- **版面**：基础 Agent 改版式丢元素、重叠；本 Skill 拓扑分层 + 固定间距 + 包围盒画布，无重叠无裁剪。
- **可核验**：基础 Agent 无依据；本 Skill 输出 layout.json（位置/层级）与 checks.json（悬空边/环），逐边可回定位。

**实际验证（本地实测，自备最小样例）**：
- 样例 spec（4 节点 A/B/C/D，3 条边：A→B 激活、B→C 磷酸化、C→D 抑制，direction=LR）：`relayout.py` 正确输出——节点按 A→B→C→D 从左到右分层排列，激活/磷酸化为三角箭头、抑制为平头（⊥），画布无裁剪，`checks.json` 报告 `dangling=0`、`cycle_warning=false`，并产出 `result.json`（`status=success`、evidence 逐边给 from→to/type 定位）。悬空边样例（B→X，X 不在 nodes）正确报 `status=partial` 且 uncertainty 记缺失节点。

**仍会失败/限制**：输入为 PNG 且节点/连线难以定位时依赖视觉定位，置信度降为 medium/low；节点极多或标签极长时需加大间距，仍排不开会如实标 `partial`。
