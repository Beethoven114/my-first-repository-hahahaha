# 规范导出与文件检查工作流（references）

本文件是 `SKILL.md` 第 4 节的展开，供执行时逐条对照。核心：**照要求导、照实文件测、不过就报、不谎报**。

## 1. 要求.json 归一化

`export_artwork.py` 把要求归一为：

```
{
  file_name, format(由扩展名决定), width, height, unit(in|mm|cm),
  dpi, color_mode(RGB|RGBA|L|CMYK), compression(lzw|deflate|jpeg|packbits|none),
  font, font_embedded(bool|None), linewidth, transparent, max_file_size, case_id
}
```

键名宽松匹配（应对字段命名差异）：

| 语义 | 常见键名 |
|---|---|
| 目标文件名 | `file_name`/`filename`/`name`/`output`/`out_file` |
| 物理尺寸 | `size`/`dimensions`/`physical_size`（`[w,h]`）或 `width`/`height` |
| 尺寸单位 | `size_unit`/`unit`/`size_units`/`units`（in/mm/cm） |
| 分辨率 | `dpi`/`resolution`/`res`/`ppi` |
| 颜色模式 | `color_mode`/`colorspace`/`colour`/`color`/`mode` |
| 压缩 | `compression`/`compress`（lzw/deflate/jpeg/packbits/none 别名归一） |
| 字体 | `font`/`font_family`/`fontfamily`（dict 时取 family/embedded） |
| 字体嵌入 | `font_embedded`/`embedded`/`embed_font` |
| 线宽 | `linewidth`/`line_width`/`lw` |
| 文件大小上限 | `max_file_size`/`max_size`/`size_limit`/`file_size_limit` |

单位换算：1 in = 25.4 mm = 2.54 cm；pt → in 除以 72。

## 2. 导出分支

| 格式 | 实现 | 关键点 |
|---|---|---|
| TIFF | Agg 渲染 RGBA → PIL 转目标模式 → 按压缩落盘 | `buffer_rgba()` 尺寸 = size_inches × dpi；dpi 写入 TIFF Resolution 标签 |
| PDF | `PdfPages.savefig`，`pdf.fonttype=42` | TrueType 以 Type42 嵌入，可满足「字体嵌入」要求 |
| EPS | `savefig(format='eps')` | 默认不嵌字体（Type 3），如实报告 |

- CMYK：由 RGB 经 PIL `convert('RGB').convert('CMYK')` 转换，**不做色彩管理承诺**（note 说明）。
- 透明：不要求透明时铺白底；EPS 后端不支持透明（如实报告）。

## 3. 实测读取（不得回读内存对象）

对**落盘后的文件**逐项实测：

| 指标 | TIFF | PDF | EPS |
|---|---|---|---|
| 格式 | 魔数 `II*`/`MM` | `%PDF-` | `%!PS` |
| 物理尺寸 | 像素宽÷dpi 标签 | MediaBox(pt→单位) | HiResBoundingBox/BoundingBox |
| dpi | Resolution 标签 | 矢量（`vector`，dpi 只作用于栅格内容） | 矢量 |
| 颜色模式 | PIL `Image.mode` | `/DeviceRGB|CMYK|Gray` | `setrgbcolor/setcmykcolor/setgray` |
| 压缩 | Compression 标签 | `/FlateDecode|DCTDecode|LZWDecode` | 检测 DCT，否则 none |
| 字体嵌入 | 不适用 | `/FontFile(2|3)` | `%%BeginFont/%%IncludeFont` |
| 文件大小 | `os.path.getsize` | 同左 | 同左 |
| 线宽 | Figure 艺术家 `get_linewidth()` 最小值（矢量格式线宽由图形对象决定） | 同左 | 同左 |

## 4. 预检报告与判定

- 每项写 `{item, required, measured, pass, source, note}`。
- `all_pass = 所有 pass 的 AND`；`status = success(all_pass) / partial(有未达标)`。
- 物理尺寸容差 0.02（相对/绝对）；dpi 容差 0.5；线宽 `measured >= required`。
- **红线**：`measured` 必须是实测值；测不到就标真实 `source` 与 `note`，不编数值。

## 5. 诚实性红线

- 不在报告中声称「已在 Photoshop/Illustrator 等某软件中验证兼容」——没跑过的软件绝不写。
- 对内嵌位图/栅格化输出，不把改 dpi 标签或插值放大谎称为「恢复原生高分辨率细节」。
- 矢量格式的 dpi 检查一律标 `vector`，不与栅格 dpi 混同。

## 6. 可复跑性与回退

- 脚本确定性、无随机成分，相同输入 → 相同输出。
- 要求.json 与作图脚本只读，产物写输出目录。
- 导出/实测任一环节失败 → `unable`，写清失败点与人工接管位置。
