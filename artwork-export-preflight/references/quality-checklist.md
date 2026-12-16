# 规范导出与文件检查质量自检清单（references）

交付前逐项自查。每一项要么通过，要么在 `preflight.json`/`result.json` 里如实说明。

## 1. 输入与依据

- [ ] 已读要求.json，解析出 file_name/格式/尺寸/dpi/颜色模式/压缩/字体/线宽/大小上限/case_id。
- [ ] 目标格式 ∈ {tiff, pdf, eps}，否则 `unable`。
- [ ] 已用 importlib 加载作图脚本并确认 `make_figure()` 返回 Figure。

## 2. 导出正确性

- [ ] TIFF：尺寸 = size_inches × dpi；dpi 写入 Resolution 标签；颜色模式与压缩符合要求。
- [ ] PDF：`pdf.fonttype=42` 保证 TrueType 嵌入；MediaBox 与要求尺寸一致。
- [ ] EPS：HiResBoundingBox 与要求尺寸一致；不嵌字体如实报告。
- [ ] CMYK 由 RGB 转换已 note 说明；透明/不透明处理正确。

## 3. 实测真实性

- [ ] 所有 `measured` 来自落盘文件的真实读取（魔数/标签/MediaBox/BoundingBox/getsize/艺术家线宽），非内存对象回读、非「预计值」。
- [ ] 物理尺寸、dpi、颜色模式、压缩、字体嵌入、文件大小、线宽逐项有 required/measured/pass。
- [ ] 线宽检查已触发（Figure 艺术家 `get_linewidth()` 最小值 vs 要求）。

## 4. 判定与诚实性

- [ ] `all_pass` 是各 check 的 AND；未达标项 `status=partial` 且逐项写实测值。
- [ ] 未声称「已在某软件验证兼容」；未把改 dpi 标签/插值放大谎称恢复高分辨率。
- [ ] 矢量格式 dpi 标 `vector`，不混同栅格 dpi。

## 5. result.json 一致性

- [ ] `case_id`（来自要求.json）、`status` 如实、`main_result`（output_file/preflight/all_pass/checks_passed/checks_total/measured_summary）齐全。
- [ ] `evidence` 逐条「要求 vs 实测」；`uncertainty` 记录未达标项 note；`limits` 说明未达标数量。
- [ ] 脚本确定性、可复跑；无预制答案、无凭证。
