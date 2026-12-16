# SUBMISSION — artwork-export-preflight（规范导出与文件检查）

## 好任务

科研图在作图软件里预览正常，导出后却可能边缘文字被裁、特殊符号缺失甚至打不开；物理尺寸、分辨率、颜色模式、字体或线宽不符合要求也会影响交付。传统做法靠人工在 PS/AI 里逐项核对，费时且容易把「我以为是对的」当成「实测是对的」。

现有 AI 直接导出的典型失败是：报告里写「dpi=300」其实是改文件头标签冒充；把内存里的 Figure 属性当成品文件属性回读；声称「已在某软件验证兼容」却没真的跑过；对内嵌位图插值放大谎称「恢复高分辨率细节」。

因此，把「按给定规范导出 + 对真实落盘文件逐项实测 + 诚实产出 required/measured/pass 预检报告」做成一个**可被 Agent 调用、确定性、可复跑**的 Skill，是真实、高频、可逐项核验的问题，值得做。

## 好作品

本作品是一个 Skill：`artwork-export-preflight`，由 `SKILL.md`（本体）+ `references/`（导出工作流、质量自检清单）+ 可复跑脚本 `export_artwork.py` 组成。

**调用**：`python export_artwork.py <要求.json> <作图脚本.py> <输出目录>`。脚本先归一化技术要求（宽松键名，支持 in/mm/cm 单位、RGB/CMYK/L、lzw/deflate/jpeg/packbits/none 压缩、字体嵌入、线宽、大小上限），用 importlib 加载 `make_figure()` 取 Figure 并按规格导出 TIFF/PDF/EPS；随后**对落盘文件逐项实测**（魔数、TIFF Resolution 标签、PDF MediaBox、EPS BoundingBox、PIL mode、压缩标签、`/FontFile` 字体嵌入、`os.path.getsize`、Figure 艺术家 `get_linewidth()`），写 `preflight.json`（每项 required/measured/pass + `all_pass`）与 `result.json`。

**关键判断规则**：measured 只来自真实文件；矢量格式 dpi 标 `vector` 不与栅格 dpi 混同；物理尺寸容差 0.02、dpi 容差 0.5；线宽取 Figure 艺术家最小值且 `>=` 要求；CMYK 由 RGB 转换并 note 说明、不承诺色彩管理；EPS 不嵌字体如实报告。

**适用**：有 `make_figure()` 作图脚本 + 技术要求 JSON，目标 TIFF/PDF/EPS。**不适用**：无 `make_figure()`/返回非 Figure、目标格式非 TIFF/PDF/EPS、要求文件缺失（如实 `unable`）。

## 好效果

用自备样例实测（本机 Python + matplotlib/PIL/numpy）：

- **TIFF**（6in×4in、300dpi、RGB、lzw、线宽 1.5、上限 10MB）：`figure.tiff` 成功导出，实测 6.0in×4.0in、dpi=300.0、mode=RGB、compression=lzw、大小 110230B、线宽最小值 2.0pt，8 项全部 pass，`all_pass=true`。
- **PDF**（85mm×60mm、300dpi、RGB、字体嵌入）：`figure.pdf` 成功导出，实测 85.0mm×60.0mm、MediaBox 解析正确、`/FontFile2` 检测到字体嵌入、颜色模式 RGB，`all_pass=true`。
- **EPS**（6in×4in、RGB）：`figure.eps` 成功导出，实测 6.0in×4.0in、颜色模式 RGB、字体未嵌入（如实 `font_embedded=false`），`all_pass=true`。
- **result.json**：`case_id` 来自要求.json、`status` 如实、evidence/changes/uncertainty/limits 齐全。

仍会失败/受限的情况：EPS 后端不支持透明度（会警告并如实报告）；CMYK 由 RGB 转换、非 ICC 色彩管理；PDF/EPS 矢量格式的 dpi 无法像栅格那样直接读，如实标 `vector`；若作图脚本依赖额外数据文件或非纯 matplotlib，需在输入目录一并提供并保证可导入。
