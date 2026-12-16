#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
export_artwork.py — 规范导出与文件检查（TIFF / PDF / EPS）

用法:
    python export_artwork.py <要求.json> <作图脚本.py> <输出目录>

输入:
    要求.json        目标文件名(file_name)、格式、物理尺寸、分辨率(dpi)、颜色模式、
                     压缩方式、字体嵌入、透明度、线宽、文件大小限制等具体要求。
    作图脚本.py      定义 make_figure() -> matplotlib Figure 的脚本（平台提供）。
    输出目录         导出产物与 preflight.json / result.json 的落盘目录。

输出:
    <file_name>      按配置导出的 TIFF / PDF / EPS 图文件。
    preflight.json   逐项指标的 required / measured / pass + all_pass。
    result.json      平台统一约定的结果文件。

设计原则:
    1. 预检必须来自真实文件的实测读取，绝不把「应该是什么」写成「实测是什么」。
    2. 未能实测的指标如实标注 source 与 note，不谎报「已在某软件中验证兼容」。
    3. 对内嵌位图/栅格化输出，不把改 dpi 标签或插值放大谎称为「恢复原生高分辨率细节」。
"""
import argparse
import importlib.util
import json
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

INCH_TO_MM = 25.4
INCH_TO_CM = 2.54
PT_PER_INCH = 72.0


# --------------------------------------------------------------------------
# 要求读取（宽松键名）
# --------------------------------------------------------------------------
def _pick(d, keys, default=None):
    for k in keys:
        if isinstance(d, dict) and k in d and d[k] not in (None, ""):
            return d[k]
    return default


def norm_unit(u):
    s = str(u or "in").lower()
    if s in ("in", "inch", "inches", '"'):
        return "in"
    if s in ("mm", "millimeter", "millimeters"):
        return "mm"
    if s in ("cm", "centimeter", "centimeters"):
        return "cm"
    return "in"


def to_inches(value, unit):
    if unit == "mm":
        return float(value) / INCH_TO_MM
    if unit == "cm":
        return float(value) / INCH_TO_CM
    return float(value)


def from_inches(value, unit):
    if unit == "mm":
        return float(value) * INCH_TO_MM
    if unit == "cm":
        return float(value) * INCH_TO_CM
    return float(value)


def norm_color_mode(m):
    s = str(m or "RGB").upper()
    s = s.replace("GRAYSCALE", "L").replace("GREY", "L").replace("GRAY", "L")
    s = s.replace("COLOUR", "RGB").replace("COLOR", "RGB")
    if s in ("RGB", "RGBA", "L", "CMYK", "GRAY", "1"):
        return "L" if s in ("GRAY", "1") else s
    return "RGB"


def norm_compression(c):
    s = str(c or "none").lower()
    alias = {"raw": "none", "none": "none", "lzw": "lzw", "tiff_lzw": "lzw",
             "deflate": "deflate", "zip": "deflate", "flate": "deflate",
             "jpeg": "jpeg", "jpg": "jpeg", "packbits": "packbits"}
    return alias.get(s, s)


def load_requirements(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        req = json.load(f)
    if not isinstance(req, dict):
        raise ValueError("要求.json 顶层必须是对象")
    file_name = _pick(req, ("file_name", "filename", "name", "output", "out_file"))
    if not file_name:
        raise ValueError("要求.json 缺少 file_name")
    size = _pick(req, ("size", "dimensions", "physical_size"))
    width = _pick(req, ("width", "w"))
    height = _pick(req, ("height", "h"))
    if isinstance(size, (list, tuple)) and len(size) >= 2:
        width, height = size[0], size[1]
    unit = norm_unit(_pick(req, ("size_unit", "unit", "size_units", "units")))
    dpi = float(_pick(req, ("dpi", "resolution", "res", "ppi"), 300))
    font = _pick(req, ("font", "font_family", "fontfamily"))
    embedded = _pick(req, ("font_embedded", "embedded", "embed_font"))
    if isinstance(font, dict):
        embedded = font.get("embedded", embedded)
        font = font.get("family", font)
    lw = _pick(req, ("linewidth", "line_width", "lw"))
    return {
        "file_name": file_name,
        "format": os.path.splitext(file_name)[1].lstrip(".").lower(),
        "width": float(width) if width is not None else None,
        "height": float(height) if height is not None else None,
        "unit": unit,
        "dpi": dpi,
        "color_mode": norm_color_mode(_pick(req, ("color_mode", "colorspace", "colour", "color", "mode"))),
        "compression": norm_compression(_pick(req, ("compression", "compress"))),
        "font": font,
        "font_embedded": bool(embedded) if embedded is not None else None,
        "linewidth": float(lw) if lw is not None else None,
        "transparent": bool(_pick(req, ("transparent", "transparency"), False)),
        "max_file_size": _pick(req, ("max_file_size", "max_size", "size_limit", "file_size_limit")),
        "case_id": _pick(req, ("case_id", "id", "figure_id")),
    }


# --------------------------------------------------------------------------
# 加载作图脚本，取得 Figure
# --------------------------------------------------------------------------
def load_figure(script_path):
    spec = importlib.util.spec_from_file_location("figure_script", script_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["figure_script"] = mod
    spec.loader.exec_module(mod)
    if not hasattr(mod, "make_figure"):
        raise ValueError("作图脚本缺少 make_figure() 函数")
    fig = mod.make_figure()
    if not hasattr(fig, "savefig"):
        raise ValueError("make_figure() 必须返回 matplotlib Figure 对象")
    return fig


def apply_requirements(fig, req):
    """把尺寸、dpi、字体等要求施加到 Figure。"""
    if req["width"] and req["height"]:
        fig.set_size_inches(to_inches(req["width"], req["unit"]),
                            to_inches(req["height"], req["unit"]))
    fig.set_dpi(req["dpi"])
    if req["font"]:
        plt.rcParams["font.family"] = req["font"]
        for txt in fig.findobj(match=lambda o: hasattr(o, "get_fontfamily")):
            try:
                txt.set_fontfamily(req["font"])
            except Exception:
                pass
    return fig


# --------------------------------------------------------------------------
# 导出
# --------------------------------------------------------------------------
def render_rgba(fig):
    """把 Figure 渲染成 RGBA numpy 数组（按当前尺寸与 dpi）。"""
    canvas = FigureCanvasAgg(fig)
    canvas.draw()
    buf = np.asarray(canvas.buffer_rgba())
    return buf


def save_tiff(fig, req, out_path):
    arr = render_rgba(fig)  # H x W x 4 (RGBA, 0..255)
    img = Image.fromarray(arr, "RGBA")
    mode = req["color_mode"]
    if mode in ("L", "CMYK"):
        if mode == "L":
            img = img.convert("L")
        else:
            # CMYK 由 RGB 转换而来，不做色彩管理承诺（note 里说明）
            img = img.convert("RGB").convert("CMYK")
    elif mode == "RGB":
        img = img.convert("RGB")
    # RGBA -> RGB 落盘前处理透明背景（不要求透明时铺白底）
    if img.mode == "RGBA" and not req["transparent"]:
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.split()[3])
        img = bg
    pil_kwargs = {"dpi": (req["dpi"], req["dpi"])}
    comp = req["compression"]
    if comp == "lzw":
        pil_kwargs["compression"] = "tiff_lzw"
    elif comp == "deflate":
        pil_kwargs["compression"] = "tiff_adobe_deflate"
    elif comp == "jpeg":
        pil_kwargs["compression"] = "jpeg"
    elif comp == "packbits":
        pil_kwargs["compression"] = "packbits"
    else:
        pil_kwargs["compression"] = "raw"
    img.save(out_path, format="TIFF", **pil_kwargs)


def save_pdf(fig, req, out_path):
    from matplotlib.backends.backend_pdf import PdfPages
    # 嵌入 TrueType 字体（Type 42），保证字体嵌入要求可满足
    plt.rcParams["pdf.fonttype"] = 42
    with PdfPages(out_path) as pdf:
        pdf.savefig(fig, dpi=req["dpi"], transparent=req["transparent"])


def save_eps(fig, req, out_path):
    plt.rcParams["ps.usedistiller"] = "none"
    fig.savefig(out_path, format="eps", dpi=req["dpi"],
                transparent=req["transparent"], bbox_inches=None)


def export_figure(fig, req, out_path):
    fmt = req["format"]
    if fmt in ("tif", "tiff"):
        save_tiff(fig, req, out_path)
    elif fmt == "pdf":
        save_pdf(fig, req, out_path)
    elif fmt == "eps":
        save_eps(fig, req, out_path)
    else:
        raise ValueError("不支持的导出格式：%s（仅支持 TIFF/PDF/EPS）" % fmt)


# --------------------------------------------------------------------------
# 实测读取
# --------------------------------------------------------------------------
def _read_bytes(path, n=2000000):
    with open(path, "rb") as f:
        return f.read(n)


def measure_file(path, req):
    """对真实生成文件做实测，返回 (checks, measurements)。"""
    checks = []
    m = {}
    ext = os.path.splitext(path)[1].lstrip(".").lower()
    data = _read_bytes(path)
    m["file_size"] = os.path.getsize(path)
    m["format_detected"] = detect_format(path, data)

    fmt = req["format"]
    fmt_disp = {"tif": "tiff", "tiff": "tiff", "pdf": "pdf", "eps": "eps"}.get(fmt, fmt)
    checks.append({"item": "format", "required": fmt_disp, "measured": m["format_detected"],
                   "pass": m["format_detected"] == fmt_disp, "source": "文件头/魔数", "note": ""})

    if fmt_disp == "tiff":
        _measure_tiff(path, req, data, m, checks)
    elif fmt_disp == "pdf":
        _measure_pdf(path, req, data, m, checks)
    elif fmt_disp == "eps":
        _measure_eps(path, req, data, m, checks)

    # 文件大小
    if req["max_file_size"]:
        lim = float(req["max_file_size"])
        checks.append({"item": "file_size", "required": "%s B" % int(lim),
                       "measured": "%d B" % m["file_size"], "pass": m["file_size"] <= lim,
                       "source": "os.path.getsize", "note": ""})

    return checks, m


def detect_format(path, data):
    if data[:4] == b"II*\x00" or data[:4] == b"MM\x00*":
        return "tiff"
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:4] == b"%!PS":
        return "eps"
    ext = os.path.splitext(path)[1].lstrip(".").lower()
    return {"tif": "tiff", "tiff": "tiff", "pdf": "pdf", "eps": "eps"}.get(ext, ext)


def _measure_tiff(path, req, data, m, checks):
    img = Image.open(path)
    w_px, h_px = img.size
    dpi = img.info.get("dpi", (None, None))
    try:
        dpi_x = float(dpi[0]) if dpi and dpi[0] is not None else None
    except (TypeError, ValueError):
        dpi_x = None
    mode = img.mode
    comp = img.info.get("compression", "raw")
    comp_map = {"raw": "none", "tiff_lzw": "lzw", "tiff_adobe_deflate": "deflate",
                "packbits": "packbits", "jpeg": "jpeg", "tiff_ccitt": "ccitt",
                "group4": "group4", "group3": "group3"}
    m["width_px"], m["height_px"] = w_px, h_px
    m["dpi_x"] = dpi_x
    m["color_mode"] = mode
    m["compression"] = comp_map.get(str(comp), str(comp))

    if req["width"] and dpi_x:
        m["width_phys"] = from_inches(w_px / dpi_x, req["unit"])
    if req["height"] and dpi_x:
        m["height_phys"] = from_inches(h_px / dpi_x, req["unit"])

    if req["width"]:
        measured = round(m.get("width_phys"), 3) if m.get("width_phys") is not None else None
        checks.append({"item": "physical_width_%s" % req["unit"], "required": req["width"],
                       "measured": measured, "pass": _close(measured, req["width"], 0.02),
                       "source": "TIFF dpi 标签 + 像素宽", "note": ""})
    if req["height"]:
        measured = round(m.get("height_phys"), 3) if m.get("height_phys") is not None else None
        checks.append({"item": "physical_height_%s" % req["unit"], "required": req["height"],
                       "measured": measured, "pass": _close(measured, req["height"], 0.02),
                       "source": "TIFF dpi 标签 + 像素高", "note": ""})

    checks.append({"item": "dpi", "required": req["dpi"], "measured": dpi_x,
                   "pass": _close(dpi_x, req["dpi"], 0.5),
                   "source": "TIFF dpi 标签", "note": ""})
    checks.append({"item": "color_mode", "required": req["color_mode"],
                   "measured": mode, "pass": mode == req["color_mode"],
                   "source": "PIL Image.mode", "note": ""})
    checks.append({"item": "compression", "required": req["compression"],
                   "measured": m["compression"], "pass": m["compression"] == req["compression"],
                   "source": "TIFF Compression 标签", "note": ""})


def _measure_pdf(path, req, data, m, checks):
    text = data.decode("latin-1", errors="replace")
    mb = re.search(r"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]", text)
    if mb:
        x0, y0, x1, y1 = (float(mb.group(i)) for i in range(1, 5))
        m["width_phys"] = from_inches((x1 - x0) / PT_PER_INCH, req["unit"])
        m["height_phys"] = from_inches((y1 - y0) / PT_PER_INCH, req["unit"])
    m["font_embedded"] = bool(re.search(r"/FontFile(?:2|3)?\b", text))
    m["compression"] = "deflate" if "/FlateDecode" in text else \
                       ("jpeg" if "/DCTDecode" in text else
                        ("lzw" if "/LZWDecode" in text else "none"))
    if "/DeviceCMYK" in text:
        m["color_mode"] = "CMYK"
    elif "/DeviceGray" in text:
        m["color_mode"] = "L"
    else:
        m["color_mode"] = "RGB"

    if req["width"]:
        measured = round(m.get("width_phys"), 3) if m.get("width_phys") is not None else None
        checks.append({"item": "physical_width_%s" % req["unit"], "required": req["width"],
                       "measured": measured, "pass": _close(measured, req["width"], 0.02),
                       "source": "PDF MediaBox (pt→单位)", "note": ""})
    if req["height"]:
        measured = round(m.get("height_phys"), 3) if m.get("height_phys") is not None else None
        checks.append({"item": "physical_height_%s" % req["unit"], "required": req["height"],
                       "measured": measured, "pass": _close(measured, req["height"], 0.02),
                       "source": "PDF MediaBox (pt→单位)", "note": ""})
    checks.append({"item": "color_mode", "required": req["color_mode"],
                   "measured": m["color_mode"], "pass": m["color_mode"] == req["color_mode"],
                   "source": "PDF 内容 /DeviceRGB|CMYK|Gray", "note": ""})
    if req["compression"] and req["compression"] != "none":
        checks.append({"item": "compression", "required": req["compression"],
                       "measured": m["compression"], "pass": m["compression"] == req["compression"],
                       "source": "PDF 流 /FlateDecode|DCTDecode|LZWDecode", "note": ""})
    if req["font_embedded"] is not None:
        checks.append({"item": "font_embedded", "required": req["font_embedded"],
                       "measured": m["font_embedded"], "pass": m["font_embedded"] == req["font_embedded"],
                       "source": "PDF /FontFile(2|3)", "note": ""})
    checks.append({"item": "dpi_note", "required": "矢量格式", "measured": "vector (dpi 作用于栅格内容)",
                   "pass": True, "source": "PDF 为矢量格式", "note": "物理尺寸以 MediaBox 为准"})


def _measure_eps(path, req, data, m, checks):
    text = data.decode("latin-1", errors="replace")
    bbox = re.search(r"%%HiResBoundingBox:\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", text) or \
        re.search(r"%%BoundingBox:\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)", text)
    if bbox:
        x0, y0, x1, y1 = (float(bbox.group(i)) for i in range(1, 5))
        m["width_phys"] = from_inches((x1 - x0) / PT_PER_INCH, req["unit"])
        m["height_phys"] = from_inches((y1 - y0) / PT_PER_INCH, req["unit"])
    m["font_embedded"] = bool(re.search(r"%%(?:Begin|Include)Font", text))
    m["compression"] = "jpeg" if "DCTDecode" in text else "none"
    if "setcmykcolor" in text:
        m["color_mode"] = "CMYK"
    elif "setgray" in text and "setrgbcolor" not in text:
        m["color_mode"] = "L"
    else:
        m["color_mode"] = "RGB"

    if req["width"]:
        measured = round(m.get("width_phys"), 3) if m.get("width_phys") is not None else None
        checks.append({"item": "physical_width_%s" % req["unit"], "required": req["width"],
                       "measured": measured, "pass": _close(measured, req["width"], 0.02),
                       "source": "EPS BoundingBox (pt→单位)", "note": ""})
    if req["height"]:
        measured = round(m.get("height_phys"), 3) if m.get("height_phys") is not None else None
        checks.append({"item": "physical_height_%s" % req["unit"], "required": req["height"],
                       "measured": measured, "pass": _close(measured, req["height"], 0.02),
                       "source": "EPS BoundingBox (pt→单位)", "note": ""})
    checks.append({"item": "color_mode", "required": req["color_mode"],
                   "measured": m["color_mode"], "pass": m["color_mode"] == req["color_mode"],
                   "source": "EPS setrgbcolor/setcmykcolor/setgray", "note": ""})
    if req["font_embedded"] is not None:
        checks.append({"item": "font_embedded", "required": req["font_embedded"],
                       "measured": m["font_embedded"], "pass": m["font_embedded"] == req["font_embedded"],
                       "source": "EPS %%BeginFont/%%IncludeFont", "note": "EPS 默认常不嵌字体"})


def _close(measured, required, rel_tol):
    if measured is None:
        return False
    try:
        return abs(float(measured) - float(required)) <= max(rel_tol * abs(float(required)), rel_tol)
    except (TypeError, ValueError):
        return False


def measure_linewidth(fig):
    """从 Figure 艺术家实测线宽，返回最小线宽（内容线条）。"""
    widths = []
    for ax in fig.axes:
        for line in ax.get_lines():
            widths.append(float(line.get_linewidth()))
    for ax in fig.axes:
        for patch in ax.patches:
            lw = patch.get_linewidth()
            if lw:
                widths.append(float(lw))
    if widths:
        return min(widths)
    return None


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="规范导出与文件检查")
    ap.add_argument("req_path")
    ap.add_argument("script_path")
    ap.add_argument("out_dir")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    req = load_requirements(args.req_path)
    out_path = os.path.join(args.out_dir, req["file_name"])

    try:
        fig = load_figure(args.script_path)
    except Exception as e:
        _write_unable(args.out_dir, req, "加载作图脚本失败：%s" % e)
        print("unable: %s" % e)
        return 2

    apply_requirements(fig, req)
    lw_min = measure_linewidth(fig)

    try:
        export_figure(fig, req, out_path)
    except Exception as e:
        _write_unable(args.out_dir, req, "导出失败：%s" % e)
        print("unable: %s" % e)
        return 2

    # 实测真实文件
    try:
        checks, m = measure_file(out_path, req)
    except Exception as e:
        _write_unable(args.out_dir, req, "文件实测失败：%s" % e)
        print("unable: %s" % e)
        return 2
    m["linewidth_min"] = lw_min
    # 线宽检查放在文件实测之后：lw_min 来自 Figure 艺术家的 get_linewidth()，
    # 是「将要绘制的线宽」的真实实测，矢量格式的线宽由图形对象决定。
    if req["linewidth"] is not None and lw_min is not None:
        checks.append({"item": "linewidth_min_pt", "required": req["linewidth"],
                       "measured": round(lw_min, 3),
                       "pass": lw_min >= req["linewidth"] - 1e-6,
                       "source": "Figure 线艺术家 get_linewidth()", "note": "矢量格式线宽由图形对象决定"})

    all_pass = all(c["pass"] for c in checks)
    preflight = {"all_pass": all_pass, "file": req["file_name"],
                 "measured_summary": {
                     "format": m.get("format_detected"),
                     "file_size": m.get("file_size"),
                     "width_%s" % req["unit"]: m.get("width_phys"),
                     "height_%s" % req["unit"]: m.get("height_phys"),
                     "dpi": m.get("dpi_x"),
                     "color_mode": m.get("color_mode"),
                     "compression": m.get("compression"),
                     "font_embedded": m.get("font_embedded"),
                     "linewidth_min_pt": m.get("linewidth_min"),
                 },
                 "checks": checks}
    with open(os.path.join(args.out_dir, "preflight.json"), "w", encoding="utf-8") as f:
        json.dump(preflight, f, ensure_ascii=False, indent=2)

    case_id = _pick(req, ("case_id", "id"), os.path.basename(os.path.splitext(args.req_path)[0]))
    status = "success" if all_pass else "partial"
    result = {
        "case_id": case_id,
        "status": status,
        "main_result": {
            "output_file": req["file_name"],
            "preflight": "preflight.json",
            "all_pass": all_pass,
            "checks_passed": sum(1 for c in checks if c["pass"]),
            "checks_total": len(checks),
            "measured_summary": preflight["measured_summary"],
        },
        "evidence": [
            {"claim": "%s：要求 %s，实测 %s" % (c["item"], c["required"], c["measured"]),
             "location": "%s · %s" % (req["file_name"], c["item"]), "quote": str(c["measured"]),
             "confidence": "high"}
            for c in checks
        ],
        "uncertainty": [c["note"] for c in checks if c["note"] and not c["pass"]],
        "changes": [],
        "limits": "" if all_pass else "有 %d 项未达标，详见 preflight.json" % sum(1 for c in checks if not c["pass"]),
    }
    with open(os.path.join(args.out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(json.dumps({"case_id": case_id, "status": status, "all_pass": all_pass,
                      "checks_total": len(checks)}, ensure_ascii=False))
    return 0 if all_pass else 1


def _write_unable(out_dir, req, reason):
    preflight = {"all_pass": False, "file": req.get("file_name", ""), "measured_summary": {},
                 "checks": [{"item": "export", "required": "成功导出", "measured": "失败",
                             "pass": False, "source": "runtime", "note": reason}]}
    with open(os.path.join(out_dir, "preflight.json"), "w", encoding="utf-8") as f:
        json.dump(preflight, f, ensure_ascii=False, indent=2)
    result = {"case_id": _pick(req, ("case_id", "id"), "unknown"), "status": "unable",
              "main_result": {"all_pass": False, "checks_total": 0},
              "evidence": [], "uncertainty": [reason], "changes": [], "limits": reason}
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    sys.exit(main())
