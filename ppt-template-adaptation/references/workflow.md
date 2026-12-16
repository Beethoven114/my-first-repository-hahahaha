# 学术 PPT 模板与格式适配详细工作流（references）

本文件是 `SKILL.md` 第 4 节的展开：给出模板套用、版式约束、字体颜色、图表适配、批量一致性、导出渲染的可执行规则与模板。运行时一律以 `/input` 实际模板与源稿为准；本文件提供**默认规则**。

---

## A. 模板结构解析（真继承的前提）

### A.1 解析清单

用 `python-pptx` 打开目标模板，记录：
1. **母版**：`slide_masters`（每个 master 的 partname）。
2. **版式**：`slide_layouts`（每个 layout 的 name + 占位符 idx/type/尺寸/位置）。
3. **占位符类型**（`PP_PLACEHOLDER_TYPE` 枚举）：TITLE(1)/BODY(2)/CENTER_TITLE(3)/SUBTITLE(4)/OBJECT(7)/DATE(16)/FOOTER(15)/SLIDE_NUMBER(13) 等。
4. **主题字体/主题色**：从模板主题读取。

**占位符类型决策表（内容 → 目标占位符，写错 = 没真继承）**：

| 内容 | 占位符类型 |
|---|---|
| 页标题 | TITLE / CENTER_TITLE |
| 副标题 / 作者 / 单位 | SUBTITLE |
| 正文要点 / 段落 | BODY |
| 图表 / 表格 | OBJECT（或 PICTURE/TABLE） |
| 页脚（来源回链/单位） | FOOTER |
| 页码 | SLIDE_NUMBER |
| 日期 | DATE |

硬性规则：**不解析占位符就套模板 = 没继承**；「真继承」的判据是「适配后每页的 `slide.slide_layout` 属于目标模板的母版，内容写在目标占位符里」。

### A.2 版式选择映射

| 源稿页角色 | 目标版式 |
|---|---|
| 标题页 | Title Slide |
| 分节页 | Section Header |
| 内容页（单栏） | Title and Content / Title Only |
| 内容页（双栏） | Two Content |
| 无正文 | Title Only / Blank |

---

## B. 版式约束与溢出边界

### B.1 字号层级阶梯（默认，可被 policy 覆盖）

| 层级 | 字号 | 用途 |
|---|---|---|
| 标题 | 28 | 页标题 |
| 小节标题 | 24 | 分节 |
| 主张 | 20 | 一句主张 |
| 正文 | 18 | 要点 |
| 图注 | 12 | 图表题注 |
| 页脚 | 9 | 页码/来源回链 |

### B.2 溢出判定与处置

1. 估算文本渲染高度（行数 × 行高）vs 占位符高度；超 105% 判溢出。
2. 处置顺序：① 拆页 → ② 删非必要要点 → ③ 改短语。**禁止缩字号到不可读硬塞。**
3. 标题过长：截断到主张句或分两级；多图并排按容器等比缩放；大表只上关键行。

---

## C. 字体颜色规则

1. **中英搭配**：中文用模板声明中文字体（宋体/雅黑），西文用模板声明西文字体（Times/Arial）；不混用导致回退。
2. **字号层级**：标题 > 小节 > 主张 > 正文 > 图注 > 页脚，全册一致。
3. **颜色**：主题色/强调色取自模板主题；正文深色、强调色只用于关键结论；对比度足够（浅底深字或深底浅字）。
4. **字体缺失回退**：声明字体不可用 → 换可用字体，`limits` 记录替换与影响页。

---

## D. 图表适配规则

1. **等比缩放**：`scale = min(容器宽/原宽, 容器高/原高)` 作为缩放比，不拉伸变形；超出容器则居中裁切。
2. **可读性**：缩放后坐标轴刻度、图例、标注仍可读；不可读则保留原图尺寸或拆页。
3. **编号一致**：图表编号与正文引用一致；图注 `caption` + `source_ref`（图/表编号+页码）。
4. **矢量/位图混排**：矢量可缩放无损；位图只标「原图引用」，不重绘、不猜测数据。

---

## E. 批量一致性校验

1. **全册单母版**：所有页 `slide_layout.slide_master` 相同（脚本校验）。
2. **字体/颜色一致**：标题字体、正文字体、强调色全册一致（脚本校验）。
3. **页脚/页码/标题位置/留白一致**：逐页核对位置坐标。
4. 批量处理后再校验文件完整性（可打开、页数正确、无损坏）。

---

## F. 导出渲染一致（横切关注点）

1. 必出真实预览：`office_render` 逐页 PNG + `office_convert` 出 PDF（或 soffice）。
2. 逐页核对：pptx 与导出页序一致、字体替换、图片丢失、项目符号、备注错位、溢出/裁切。
3. 导出差异写进 `changes`/`limits`；渲染失败 → `partial` + `limits`「视觉检查未完成」。
4. **render 降级（明确不误报）**：`adapt_template.py render` 无 soffice 时写 `render_report.json` `{status: degraded, degraded: true, reason}` 并 exit 0，提示改用 `office_render`+`office_convert`；仅 soffice 存在但转换失败才 exit 1（`status=failed`）。

---

## G. policy.json 结构（脚本输入）

```json
{
  "title": {"font": "Microsoft YaHei", "size": 28, "color": "1F4E79"},
  "body":  {"font": "Microsoft YaHei", "size": 18, "color": "222222"},
  "footer":{"font": "Microsoft YaHei", "size": 9,  "color": "666666"}
}
```

`adapt_template.py adapt` 应用 policy 到占位符文本；`validate` 校验单母版、字体一致、溢出，输出 `validate_report.json`。

---

## H. 适配不破坏主线/页结构/讲解/证据（六类要素补齐）

模板适配只改版式，不改内容事实；但仍须保证六类要素在适配后成立：

1. **主线保留**：源稿的 问题/方法/结果/限制 页一个都不能丢；若源稿无明确主线（只是段落堆叠），先标 `uncertainty`「源稿无主线，仅做版式迁移」，不臆造主线。**页内数字/单位/方法名逐字保留**——版式适配只改字号/位置/颜色/缩放，不触碰这些事实；任何触碰记为 `changes`。
2. **页结构保留**：适配不破坏「一页一主张」；溢出优先拆页/删非必要要点/改短语，**不缩字号硬塞**；单页 ≤6 要点、标题 ≤60 字、要点 ≤96 字。
3. **讲解备注保留**：源稿讲稿备注必须原样带入适配稿；缺失标 `uncertainty`；备注不与页面 bullets 重复（源稿若重复，记录但不改事实）。
4. **证据回链保留**：每页页脚放证据回链「location | quote」；源稿无证据时适配稿页脚留「来源回链占位」，由上游补齐，不编造页码。
5. **图表区分**：示意图/位图只标「原图引用」不当实验数据；图表编号与正文引用一致。

---

## I. 听众/时长/固定页数 + 全来源与不确定（隐藏案例关键）

1. **固定页数**：模板适配默认 1:1 页映射（源稿 N 页 → 适配稿 N 页），页数天然保留；若 case.json 指定**不同**的精确页数，按「必选页→合并同 role/移 backup→保留优先级」处理，丢主线即失败。
2. **按听众取舍**：适配时若需因空间删内容，按听众画像决定删什么（导师/评审保方法与边界、同行保技术细节、普通听众删术语）；单页要点上限：导师/评审 5、同行 6、普通听众 4。
3. **全来源**：除 title/hook 外每个内容页至少一条 `source_ref`；页脚证据回链非空。
4. **页级不确定**：`uncertainty` 按「页号+事项」记录；low/medium 结论页面显式标「[未验证]/[OCR 不确定]」。

---

## J. result.json 脚本产出与校验（第二轮）

`adapt_template.py adapt` 与 `adapt_template.py result` 均产出并校验 `result.json`：

1. **七字段**：`case_id`（`--meta meta.json`）、`status`（success/partial/unable/refused）、`main_result`（adapted_file/template/渲染/batch_check）、`evidence`/`uncertainty`/`changes`/`limits`（来自 `--meta meta.json`）。
2. **status 推导**：无页=unable；`validate` 有 issues（多母版/溢出）或 render 降级=partial；否则 success。
3. **output_contract 镜像**：`meta.json` 提供 `output_contract` 时其字段名 `setdefault` 进 result.json。
4. **check_result 校验**：七字段齐全、status/confidence 枚举、case_id 非空、evidence 逐条 claim/location/quote/confidence、uncertainty/changes 为 list、limits 为 string。
