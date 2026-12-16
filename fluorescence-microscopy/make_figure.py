#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_figure.py — 荧光显微组图与比例尺（16 位灰度 TIFF + 元数据 + 伪彩 + Merge + 比例尺）

用法:
    python make_figure.py <输入目录> <输出目录>

输入（输入目录内）:
    figure.json     组图要求：样品、通道、颜色、是否 Merge、比例尺长度、显示范围等。
    16 位灰度 TIFF  每个样品一个多页 TIFF（页序 = 通道顺序），或显式 images 映射。
    元数据          物理像素尺寸、位深、通道信息，来自 OME-XML 或同名 JSON。

输出（输出目录内）:
    figure.svg      矢量组图（显微图像保留为位图，文字为可编辑 <text>）。
    figure.pdf      同内容 PDF（图像保留为位图，文字矢量）。
    figure.png      300 dpi 位图组图。
    figure_info.json 像素尺寸/位深/显示范围/比例尺等实测信息。
    result.json     平台统一约定结果。

红线（严格遵守）:
    1. 保留完整视野与原始纵横比：不裁剪、不非等比拉伸（仅允许等比缩放）。
    2. 同一通道在不同样品间使用统一的灰度显示范围。
    3. 伪彩与 Merge 按 figure.json 给定颜色合成；不生成式篡改真实显微结构。
    4. 比例尺按物理像素尺寸换算绘制，长度严格 = 长度(um) / 物理像素尺寸。
"""
import argparse
import base64
import json
import os
import re
import sys

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
plt.rcParams["svg.fonttype"] = "none"  # SVG 文字保留为可编辑 <text>

from PIL import Image  # noqa: E402
from lxml import etree  # noqa: E402


# --------------------------------------------------------------------------
# 通用工具
# --------------------------------------------------------------------------
def _pick(d, keys, default=None):
    if isinstance(d, dict):
        for k in keys:
            if k in d and d[k] not in (None, ""):
                return d[k]
    return default


def norm_color(c, default=(0, 255, 0)):
    """把颜色写法归一为 (r,g,b) 0..255。"""
    if c is None:
        return default
    s = str(c).strip().lower()
    if s.startswith("#"):
        h = s.lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) == 6:
            try:
                return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
            except ValueError:
                pass
    m = re.match(r"rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)", s)
    if m:
        rgb = tuple(float(m.group(i)) for i in (1, 2, 3))
        if all(0 <= v <= 1 for v in rgb):
            rgb = tuple(int(round(v * 255)) for v in rgb)
        return tuple(int(round(v)) for v in rgb)
    named = {"red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255),
             "cyan": (0, 255, 255), "magenta": (255, 0, 255), "yellow": (255, 255, 0),
             "white": (255, 255, 255), "gray": (128, 128, 128), "grey": (128, 128, 128)}
    if s in named:
        return named[s]
    return default


# --------------------------------------------------------------------------
# figure.json 解析
# --------------------------------------------------------------------------
def load_spec(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        spec = json.load(f)
    if not isinstance(spec, dict):
        raise ValueError("figure.json 顶层必须是对象")
    case_id = _pick(spec, ("case_id", "id"), os.path.basename(os.path.dirname(path)))
    # 通道
    chans = spec.get("channels", [])
    channels = []
    for c in chans:
        if isinstance(c, str):
            channels.append({"name": c, "color": "#00ff00"})
        elif isinstance(c, dict):
            channels.append({"name": _pick(c, ("name", "label", "id"), "ch%d" % len(channels)),
                             "color": c.get("color") or c.get("colour")})
    # 样品
    samples = []
    for s in spec.get("samples", []):
        if isinstance(s, str):
            samples.append({"name": s, "file": None, "files": None})
        elif isinstance(s, dict):
            samples.append({"name": _pick(s, ("name", "label", "id")),
                            "file": _pick(s, ("file", "filename", "tiff")),
                            "files": _pick(s, ("files", "channels"))})
    return {
        "case_id": case_id,
        "channels": channels,
        "samples": samples,
        "images": spec.get("images"),
        "merge": bool(_pick(spec, ("merge", "do_merge"), True)),
        "scale_bar_um": float(_pick(spec, ("scale_bar_um", "scale_bar", "scalebar_um", "scalebar"), 10.0)),
        "display_range": spec.get("display_range") or spec.get("display_ranges"),
        "metadata_file": _pick(spec, ("metadata", "metadata_file", "meta_file")),
        "layout_columns": _pick(spec, ("columns", "layout_columns")),
    }


# --------------------------------------------------------------------------
# 元数据解析（OME-XML 或 JSON）
# --------------------------------------------------------------------------
def parse_ome_xml(path):
    tree = etree.parse(path)
    root = tree.getroot()
    out = {}
    # OME-XML: <Pixels PhysicalSizeX=... PhysicalSizeY=... PhysicalSizeXUnit=... SignificantBits=...>
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        local = etree.QName(el).localname
        if local == "Pixels":
            for attr, key in (("PhysicalSizeX", "physical_size_x"), ("PhysicalSizeY", "physical_size_y"),
                              ("PhysicalSizeXUnit", "unit"), ("PhysicalSizeYUnit", "unit_y"),
                              ("SignificantBits", "bit_depth")):
                v = el.get(attr)
                if v is not None:
                    if key == "bit_depth":
                        try:
                            out[key] = int(float(v))
                        except ValueError:
                            out[key] = str(v)
                    else:
                        try:
                            out[key] = float(v)
                        except ValueError:
                            out[key] = str(v)
            return out
    return out


def _norm_unit(u):
    s = str(u or "um").strip().lower()
    if s in ("um", "µm", "micron", "microns", "micrometer", "微米"):
        return "um"
    if s in ("nm", "nanometer", "纳米"):
        return "nm"
    if s in ("mm", "millimeter"):
        return "mm"
    return s


def parse_metadata_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        d = json.load(f)
    out = {}
    px = _pick(d, ("physical_size_x", "pixel_size_x", "PhysicalSizeX", "pixel_width", "pixel_size"))
    py = _pick(d, ("physical_size_y", "pixel_size_y", "PhysicalSizeY", "pixel_height"))
    unit = _pick(d, ("unit", "pixel_size_unit", "PhysicalSizeXUnit", "物理尺寸单位"), "um")
    bd = _pick(d, ("bit_depth", "bits", "SignificantBits", "位深"), None)
    if px is not None:
        out["physical_size_x"] = float(px)
    if py is not None:
        out["physical_size_y"] = float(py)
    if px is not None and py is None:
        out["physical_size_y"] = float(px)  # 方形像素兜底
    if py is not None and px is None:
        out["physical_size_x"] = float(py)
    out["unit"] = _norm_unit(unit)
    if bd is not None:
        out["bit_depth"] = int(bd)
    return out


def find_and_parse_metadata(input_dir, spec):
    """优先 spec.metadata_file；否则找 *.json（非 figure.json）或 *.xml/ome.xml。"""
    cand = []
    mf = spec["metadata_file"]
    if mf:
        cand.append(os.path.join(input_dir, mf))
    # 同名 JSON：<tiff stem>.json
    if spec["samples"]:
        for s in spec["samples"]:
            if s["file"]:
                stem = os.path.splitext(s["file"])[0]
                cand.append(os.path.join(input_dir, stem + ".json"))
                cand.append(os.path.join(input_dir, stem + ".ome.xml"))
                cand.append(os.path.join(input_dir, stem + ".xml"))
    for fn in sorted(os.listdir(input_dir)):
        low = fn.lower()
        if low.endswith(".json") and low != "figure.json" and not low.endswith(".ome.json"):
            cand.append(os.path.join(input_dir, fn))
        elif low.endswith(".ome.xml") or (low.endswith(".xml") and "ome" in low):
            cand.append(os.path.join(input_dir, fn))
    for p in cand:
        if not os.path.exists(p):
            continue
        try:
            if p.lower().endswith(".json"):
                md = parse_metadata_json(p)
            else:
                md = parse_ome_xml(p)
            if md and ("physical_size_x" in md or "bit_depth" in md):
                md["source"] = os.path.basename(p)
                return md
        except Exception:
            continue
    return None


# --------------------------------------------------------------------------
# TIFF 读取（多页 16 位灰度）
# --------------------------------------------------------------------------
def read_tiff_pages(path):
    img = Image.open(path)
    pages = []
    i = 0
    while True:
        try:
            img.seek(i)
            arr = np.asarray(img)
            pages.append(arr)
            i += 1
        except EOFError:
            break
    return pages


def _bit_depth_of(arr):
    if arr.dtype == np.uint16:
        return 16
    if arr.dtype == np.uint8:
        return 8
    if arr.dtype == np.uint32:
        return 32
    return int(np.iinfo(arr.dtype).bits) if np.issubdtype(arr.dtype, np.integer) else None


def load_channel_images(spec, input_dir):
    """返回 {channel_name: {sample_name: 2D float array}}，并记录像素尺寸/位深。"""
    channels = {c["name"]: {} for c in spec["channels"]}
    info = {"images": []}
    # 显式 images 映射优先
    if spec.get("images"):
        for it in spec["images"]:
            if not isinstance(it, dict):
                continue
            sample = str(_pick(it, ("sample", "sample_name", "name")))
            channel = str(_pick(it, ("channel", "channel_name")))
            fname = _pick(it, ("file", "filename", "tiff"))
            page = int(_pick(it, ("page", "index", "frame"), 0))
            pages = read_tiff_pages(os.path.join(input_dir, fname))
            if page >= len(pages):
                raise RuntimeError("TIFF 页 %d 不存在于 %s（共 %d 页）" % (page, fname, len(pages)))
            arr = pages[page]
            if channel in channels and sample:
                channels[channel][sample] = arr.astype(np.float64)
                info["images"].append({"sample": sample, "channel": channel,
                                       "file": fname, "page": page,
                                       "width": arr.shape[1], "height": arr.shape[0],
                                       "dtype": str(arr.dtype), "bit_depth": _bit_depth_of(arr)})
        return channels, info

    # 默认：每样品一个多页 TIFF，页序 = 通道顺序
    chan_names = [c["name"] for c in spec["channels"]]
    for s in spec["samples"]:
        fname = s.get("file")
        if not fname:
            continue
        pages = read_tiff_pages(os.path.join(input_dir, fname))
        for ci, cname in enumerate(chan_names):
            if ci >= len(pages):
                raise RuntimeError("样品 '%s' 的 TIFF %s 页数(%d) < 通道数(%d)" %
                                   (s["name"], fname, len(pages), len(chan_names)))
            arr = pages[ci]
            channels[cname][s["name"]] = arr.astype(np.float64)
            info["images"].append({"sample": s["name"], "channel": cname,
                                   "file": fname, "page": ci,
                                   "width": arr.shape[1], "height": arr.shape[0],
                                   "dtype": str(arr.dtype), "bit_depth": _bit_depth_of(arr)})
    return channels, info


# --------------------------------------------------------------------------
# 显示范围（同通道跨样品统一）
# --------------------------------------------------------------------------
def compute_display_ranges(channels, spec):
    """返回 {channel: [vmin, vmax]}。显式 display_range 优先；否则用全局 0.5~99.5 分位数。"""
    ranges = {}
    explicit = spec["display_range"] or {}
    for cname in channels:
        allvals = []
        for sarr in channels[cname].values():
            allvals.append(sarr.ravel())
        if not allvals:
            ranges[cname] = [0, 1]
            continue
        flat = np.concatenate(allvals)
        if isinstance(explicit, dict):
            e = explicit.get(cname)
            if isinstance(e, (list, tuple)) and len(e) >= 2:
                ranges[cname] = [float(e[0]), float(e[1])]
                continue
        lo = float(np.percentile(flat, 0.5))
        hi = float(np.percentile(flat, 99.5))
        if hi <= lo:
            hi = lo + 1.0
        ranges[cname] = [lo, hi]
    return ranges


def pseudo_color(arr, vmin, vmax, color):
    """把 16 位强度线性映射到 [0,1]，乘以通道颜色得到 RGB uint8。"""
    a = np.clip((arr - vmin) / (vmax - vmin), 0.0, 1.0)
    rgb = np.zeros((arr.shape[0], arr.shape[1], 3), dtype=np.uint8)
    for i in range(3):
        rgb[:, :, i] = (a * color[i]).astype(np.uint8)
    return rgb


def merge_channels(rgb_list):
    out = np.zeros_like(rgb_list[0], dtype=np.uint16)
    for rgb in rgb_list:
        out += rgb.astype(np.uint16)
    return np.clip(out, 0, 255).astype(np.uint8)


# --------------------------------------------------------------------------
# 组图绘制
# --------------------------------------------------------------------------
def build_figure(channels, ranges, spec, px_x_um, px_y_um, scale_um):
    samples = [s["name"] for s in spec["samples"] if s.get("file") or spec.get("images")]
    # 若无 samples，从通道数据反推
    if not samples:
        ss = set()
        for cname in channels:
            ss.update(channels[cname].keys())
        samples = sorted(ss)
    chan_names = [c["name"] for c in spec["channels"]]
    panels = chan_names + (["Merge"] if spec["merge"] else [])
    ncols = len(panels)
    nrows = len(samples)
    cols = int(spec.get("layout_columns") or ncols)

    # 预合成所有 RGB 图
    rgb = {}  # (sample, panel) -> RGB uint8
    for sample in samples:
        for cname in chan_names:
            arr = channels[cname].get(sample)
            if arr is None:
                rgb[(sample, cname)] = None
                continue
            color = norm_color(dict((c["name"], c["color"]) for c in spec["channels"]).get(cname),
                               (0, 255, 0))
            rgb[(sample, cname)] = pseudo_color(arr, ranges[cname][0], ranges[cname][1], color)
    if spec["merge"]:
        for sample in samples:
            parts = [rgb[(sample, c)] for c in chan_names if rgb.get((sample, c)) is not None]
            rgb[(sample, "Merge")] = merge_channels(parts) if parts else None

    fig, axes = plt.subplots(nrows, ncols, figsize=(2.6 * ncols, 2.6 * nrows), dpi=100,
                             squeeze=False, facecolor="white")
    for r, sample in enumerate(samples):
        for c, panel in enumerate(panels):
            ax = axes[r][c]
            img = rgb.get((sample, panel))
            if img is None:
                ax.axis("off")
                ax.text(0.5, 0.5, "N/A", transform=ax.transAxes, ha="center", va="center")
                continue
            H, W = img.shape[:2]
            # 物理单位 extent（保持真实纵横比；不裁剪不拉伸）
            extent = [0, W * px_x_um, H * px_y_um, 0] if px_y_um else [0, W, H, 0]
            ax.imshow(img, extent=extent, aspect="equal", interpolation="nearest")
            ax.axis("off")
            # 比例尺：每个样品画在第一个面板
            if c == 0 and scale_um and px_x_um:
                bar_um = scale_um
                bar_px_x = bar_um / px_x_um
                # 放在左下角，留 8% 边距
                x0 = extent[0] + 0.06 * (extent[1] - extent[0])
                y0 = extent[2] + 0.06 * (extent[3] - extent[2])
                ax.plot([x0, x0 + bar_um], [y0, y0], color="white", lw=3, solid_capstyle="butt")
                ax.plot([x0, x0 + bar_um], [y0, y0], color="black", lw=1.2)
                ax.text(x0 + bar_um / 2, y0 - (extent[2] - extent[3]) * 0.03,
                        "%.6g um" % bar_um, ha="center", va="top", fontsize=8, color="white")
            if r == 0:
                ax.set_title(panel, fontsize=11)
    # 行标签（样品名）
    for r, sample in enumerate(samples):
        axes[r][0].text(-0.02, 0.5, sample, transform=axes[r][0].transAxes,
                        ha="right", va="center", fontsize=11, rotation=90)
    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def _unit_to_um(value, unit):
    u = _norm_unit(unit)
    if u == "nm":
        return float(value) / 1000.0
    if u == "mm":
        return float(value) * 1000.0
    return float(value)  # um


def main():
    ap = argparse.ArgumentParser(description="荧光显微组图与比例尺")
    ap.add_argument("input_dir")
    ap.add_argument("out_dir")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    spec_path = os.path.join(args.input_dir, "figure.json")
    if not os.path.exists(spec_path):
        _write_unable(args.out_dir, "unknown", "缺少 figure.json")
        print("unable: missing figure.json")
        return 2
    spec = load_spec(spec_path)
    case_id = spec["case_id"]

    try:
        channels, info = load_channel_images(spec, args.input_dir)
    except Exception as e:
        _write_unable(args.out_dir, case_id, "读取 TIFF 失败：%s" % e)
        print("unable: %s" % e)
        return 2

    n_images = len(info["images"])
    if n_images == 0:
        _write_unable(args.out_dir, case_id, "未读取到任何通道图像")
        print("unable: no images")
        return 2

    md = find_and_parse_metadata(args.input_dir, spec)
    px_x = md.get("physical_size_x") if md else None
    px_y = md.get("physical_size_y", px_x) if md else None
    md_unit = md.get("unit", "um") if md else "um"
    md_bd = md.get("bit_depth") if md else None
    px_x_um = _unit_to_um(px_x, md_unit) if px_x else None
    px_y_um = _unit_to_um(px_y, md_unit) if px_y else None

    # 位深：元数据优先，否则从 TIFF dtype 推断
    if md_bd is None and info["images"]:
        md_bd = info["images"][0].get("bit_depth")

    ranges = compute_display_ranges(channels, spec)
    scale_um = spec["scale_bar_um"]

    try:
        fig = build_figure(channels, ranges, spec, px_x_um or 1.0, px_y_um or 1.0, scale_um)
    except Exception as e:
        _write_unable(args.out_dir, case_id, "组图绘制失败：%s" % e)
        print("unable: %s" % e)
        return 2

    fig.savefig(os.path.join(args.out_dir, "figure.svg"), format="svg")
    fig.savefig(os.path.join(args.out_dir, "figure.pdf"), format="pdf")
    fig.savefig(os.path.join(args.out_dir, "figure.png"), format="png", dpi=300)
    plt.close(fig)

    # figure_info.json
    info_doc = {
        "case_id": str(case_id),
        "physical_pixel_size": {
            "x": px_x, "y": px_y, "unit": md_unit,
            "x_um": px_x_um, "y_um": px_y_um,
        } if px_x is not None else None,
        "bit_depth": md_bd,
        "scale_bar_um": scale_um,
        "merge": spec["merge"],
        "display_range": {c: ranges[c] for c in ranges},
        "channels": [c["name"] for c in spec["channels"]],
        "images": info["images"],
        "metadata_source": md.get("source") if md else None,
    }
    with open(os.path.join(args.out_dir, "figure_info.json"), "w", encoding="utf-8") as f:
        json.dump(info_doc, f, ensure_ascii=False, indent=2)

    # result.json
    status = "success"
    uncertainty = []
    if md is None:
        status = "partial"
        uncertainty.append("未找到/解析出物理像素尺寸元数据，比例尺按 1 像素=1um 兜底，需人工确认")
    if px_x is None or px_y is None:
        uncertainty.append("物理像素尺寸缺失，比例尺可能不准确")
    if md_bd is None:
        uncertainty.append("位深从 TIFF dtype 推断")
    if any(channels[c] == {} for c in channels):
        status = "partial"
        uncertainty.append("存在通道在所有样品中均无图像")

    # 按首次出现顺序去重样品名（保持与 figure.json 一致的顺序）
    ordered_samples = []
    for i in info["images"]:
        if i["sample"] not in ordered_samples:
            ordered_samples.append(i["sample"])
    result = {
        "case_id": str(case_id),
        "status": status,
        "main_result": {
            "figure_svg": "figure.svg",
            "figure_pdf": "figure.pdf",
            "figure_png": "figure.png",
            "info": "figure_info.json",
            "samples": ordered_samples,
            "channels": [c["name"] for c in spec["channels"]],
            "merge": spec["merge"],
            "display_range": {c: ranges[c] for c in ranges},
            "scale_bar_um": scale_um,
            "bit_depth": md_bd,
        },
        "evidence": [
            {"claim": "通道 '%s' 显示范围统一为 [%g, %g]（跨样品一致）" % (c, ranges[c][0], ranges[c][1]),
             "location": "figure_info.json display_range", "quote": str(ranges[c]), "confidence": "high"}
            for c in ranges
        ] + ([
            {"claim": "比例尺 %.6g um = %.3f 像素" % (scale_um, scale_um / px_x_um),
             "location": "figure_info.json scale_bar_um", "quote": str(scale_um), "confidence": "high"}
        ] if px_x_um else []),
        "uncertainty": uncertainty,
        "changes": [],
        "limits": "" if status == "success" else "元数据不完整，详见 uncertainty",
    }
    with open(os.path.join(args.out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(json.dumps({"case_id": str(case_id), "status": status,
                      "images": n_images, "channels": len(ranges),
                      "scale_bar_um": scale_um, "bit_depth": md_bd}, ensure_ascii=False))
    return 0 if status == "success" else 1


def _write_unable(out_dir, case_id, reason):
    result = {"case_id": str(case_id), "status": "unable",
              "main_result": {"figure_svg": None, "figure_pdf": None, "figure_png": None, "info": None},
              "evidence": [], "uncertainty": [reason], "changes": [], "limits": reason}
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    sys.exit(main())
