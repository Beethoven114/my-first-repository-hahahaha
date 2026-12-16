# SUBMISSION — fluorescence-microscopy（荧光显微组图与比例尺）

## 好任务

荧光显微图常要把多个样品的不同通道与 Merge 排在一起比较。通道顺序弄混、同一通道在不同样品用了不同亮度范围、比例尺没按实际像素尺寸计算，都会让荧光强弱和结构大小的比较失去依据。这些错误靠人工逐图核对既费时又极易漏。

现有 AI 直接处理的典型失败是：通道顺序读反；同一通道不同样品各用各的 auto-scale 亮度；比例尺随手画个「差不多长」；为凑版面裁剪视野或非等比拉伸；甚至用生图模型「补全」没拍到的区域。

因此，把「读 16 位 TIFF + 元数据、统一显示范围、伪彩与 Merge、按物理像素尺寸画比例尺」做成一个**可被 Agent 调用、确定性、可复跑**的 Skill，是真实、高频、可逐项核验的问题，值得做。

## 好作品

本作品是一个 Skill：`fluorescence-microscopy`，由 `SKILL.md`（本体）+ `references/`（组图工作流、质量自检清单）+ 可复跑脚本 `make_figure.py` 组成。

**调用**：`python make_figure.py <输入目录> <输出目录>`。脚本先读 `figure.json`（样品/通道/颜色/Merge/比例尺/显示范围），用 PIL 逐页读多页 16 位灰度 TIFF（页序=通道顺序，或显式 `images` 映射），从 OME-XML 或同名 JSON 解析物理像素尺寸与位深（nm/µm/mm→µm 换算）；然后**每通道跨所有样品计算统一显示范围**（显式优先，否则 0.5–99.5 分位数），按给定颜色伪彩、加性合成 Merge；用 matplotlib 以物理单位 extent + `aspect='equal'` 组图（**不裁剪、不非等比拉伸**），比例尺长度 = `scale_bar_um / 物理像素尺寸`；导出 `figure.svg`/`figure.pdf`（图像 `<image>` 位图、文字 `<text>` 可编辑）、`figure.png`(300dpi)，写 `figure_info.json` 与 `result.json`。

**关键判断规则**：同通道跨样品统一显示范围；比例尺严格按物理像素尺寸换算；物理 extent 保持真实纵横比；位深元数据优先、缺失则从 dtype 推断并如实标注。

**适用**：多样品多通道 16 位灰度 TIFF + figure.json + OME-XML/JSON 元数据。**不适用**：缺 figure.json、无有效图像、物理像素尺寸缺失（比例尺无法准确换算，如实 `partial`）。

## 好效果

用自备样例实测（本机 Python + numpy/PIL/matplotlib/lxml）：

- 构造 2 样品 × 2 通道（DAPI 核亮点、GFP 胞质环）的多页 16 位 TIFF（128×128，uint16）+ 元数据（0.1µm/pixel，16bit），运行后：`figure.svg` 含 6 个 `<image>`（2 样品 × DAPI/GFP/Merge）与 7 个 `<text>`（文字可编辑）；`figure.png` 为 300dpi（2340×1560，alpha 全 255）；`figure_info.json` 正确记录像素尺寸 0.1µm、位深 16、每通道统一显示范围。
- **显示范围统一**：DAPI 与 GFP 分别按全局分位数得到统一 [0, 56149] / [0, 49983]，跨样品一致。
- **比例尺准确**：10µm ÷ 0.1µm/px = 100 像素，绘制与 `figure_info.json` 记录一致。
- **OME-XML 路径**：用最小 OME-XML（`PhysicalSizeX/Y=0.1`、`PhysicalSizeXUnit=µm`、`SignificantBits=16`）替换 JSON 元数据，正确解析出 0.1µm、16bit。

仍会失败/受限的情况：物理像素尺寸缺失时比例尺无法准确换算（`partial` 并提示）；单位无法识别按 µm 兜底并说明；多页 TIFF 若页序与通道顺序不一致且未给 `images` 显式映射，会按默认页序归因（需 figure.json 显式映射）；非方形像素用物理 extent 保持真实纵横比。
