#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fix_figure.py — XRD 图稿自查与修复（约定双面板模板）

用法:
    python fix_figure.py <图稿包目录> <输出目录>

输入（图稿包目录内）:
    figure.svg        约定双面板模板的 XRD 矢量图（可能含标注错误）
    figure.png        与 figure.svg 对应的位图（仅作对照，不直接改）
    data.json         给定数据（样品名、颜色、PDF 卡片编号、峰位等，是修复的唯一依据）
    tools/svg2png.py  （可选）平台提供的 svg -> png 转换工具

输出（输出目录内）:
    figure.svg        修复后的矢量图（只改应改的文本/颜色，实验曲线 path 的 d 属性原样保留）
    figure.png        由修复后 figure.svg 重新导出的位图
    issues.json       逐元素的问题与修复报告
    result.json       平台统一约定的结果文件

设计原则:
    1. data.json 是唯一权威：每一项修改都严格以 data.json 为依据，绝不凭猜测改动。
    2. 只修错、保留正确：实验曲线数据（path 的 d 属性）、数据位置、正确标注一律不动。
    3. 确定性、可复跑：相同输入必然得到相同输出；异常分支明确写 issues.json。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

# lxml 用于按 XML 结构精确读写 SVG，避免正则破坏命名空间与属性顺序。
from lxml import etree

SVG_NS = "http://www.w3.org/2000/svg"


def q(tag):
    """返回带命名空间限定的标签名。"""
    return "{%s}%s" % (SVG_NS, tag)


def local_tag(el):
    """返回元素的本地标签名；注释/处理指令等非元素节点返回 None。"""
    if not isinstance(el.tag, str):
        return None
    return etree.QName(el).localname


# --------------------------------------------------------------------------
# 颜色归一化
# --------------------------------------------------------------------------
def _hex_to_rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def _rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(c)) for c in rgb)


NAMED_COLORS = {
    "red": "#ff0000", "green": "#008000", "blue": "#0000ff", "black": "#000000",
    "white": "#ffffff", "orange": "#ffa500", "purple": "#800080", "yellow": "#ffff00",
    "cyan": "#00ffff", "magenta": "#ff00ff", "gray": "#808080", "grey": "#808080",
    "brown": "#a52a2a", "pink": "#ffc0cb", "lime": "#00ff00", "navy": "#000080",
    "teal": "#008080", "olive": "#808000", "maroon": "#800000", "gold": "#ffd700",
}


def norm_color(c):
    """把任意颜色写法归一为小写 #rrggbb；无法识别时返回原始字符串的小写。"""
    if c is None:
        return None
    s = str(c).strip()
    low = s.lower()
    if low in NAMED_COLORS:
        return NAMED_COLORS[low]
    if s.startswith("#"):
        rgb = _hex_to_rgb(s)
        return _rgb_to_hex(rgb) if rgb else low
    m = re.match(r"^\s*rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)", low)
    if m:
        rgb = tuple(float(m.group(i)) for i in (1, 2, 3))
        if all(0 <= v <= 1 for v in rgb):
            rgb = tuple(v * 255 for v in rgb)
        return _rgb_to_hex(rgb)
    return low


def colors_close(a, b):
    """两种颜色写法是否表示同一颜色。"""
    na, nb = norm_color(a), norm_color(b)
    if na is None or nb is None:
        return a == b
    return na == nb


# --------------------------------------------------------------------------
# data.json 读取（宽松键名，避免字段命名差异导致失败）
# --------------------------------------------------------------------------
def _pick(d, keys, default=None):
    for k in keys:
        if isinstance(d, dict) and k in d and d[k] not in (None, ""):
            return d[k]
    return default


def _find_samples(data):
    """从 data.json 中定位样品列表。返回 list[dict]。"""
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return []
    for key in ("samples", "sample", "series", "curves", "specimens", "data"):
        v = data.get(key)
        if isinstance(v, list):
            # 若列表里是样品对象，直接返回；否则继续向下找
            if v and isinstance(v[0], dict) and any(
                    k in v[0] for k in ("name", "label", "id", "color", "colour", "peaks", "pdf")):
                return v
        elif isinstance(v, dict):
            sub = _find_samples(v)
            if sub:
                return sub
    return []


def _sample_name(s):
    return _pick(s, ("name", "label", "sample", "sample_name", "id", "series"))


def _sample_color(s):
    return _pick(s, ("color", "colour", "stroke", "hex", "rgb"))


def _sample_pdf(s):
    return _pick(s, ("pdf", "pdf_card", "pdf_card_no", "card", "card_number",
                     "card_no", "jcpds", "jcpds_no", "reference", "ref"))


def _sample_peaks(s):
    peaks = _pick(s, ("peaks", "peak", "positions", "reflections", "lines"), [])
    if isinstance(peaks, dict):
        peaks = [peaks]
    if not isinstance(peaks, list):
        return []
    out = []
    for p in peaks:
        if isinstance(p, dict):
            pos = _pick(p, ("2theta", "2_theta", "two_theta", "position", "angle",
                            "theta", "pos", "d_value", "value"))
            hkl = _pick(p, ("hkl", "index", "miller", "indices"))
            out.append({"pos": pos, "hkl": hkl})
        elif isinstance(p, (int, float)):
            out.append({"pos": p, "hkl": None})
    return out


def build_model(data):
    """把 data.json 归一为模型：sample -> {name,color,pdf,peaks:[{pos,hkl}]}。"""
    samples = []
    for s in _find_samples(data):
        if not isinstance(s, dict):
            continue
        name = _sample_name(s)
        if name is None:
            continue
        samples.append({
            "name": str(name),
            "color": norm_color(_sample_color(s)),
            "pdf": _sample_pdf(s),
            "peaks": _sample_peaks(s),
        })
    return samples


# --------------------------------------------------------------------------
# 峰值标签解析
# --------------------------------------------------------------------------
PEAK_RE = re.compile(
    r"(?P<num>\d{1,3}(?:\.\d{1,4})?)"
    r"(?:\s*°|\s*deg|\s*degree)?"
    r"(?:\s*[\(\（]\s*(?P<hkl>[^\)\）]+)\s*[\)\）])?"
)


def parse_peak_text(text):
    """从一段文本中解析 2theta 数值与可选的 (hkl) 索引。"""
    if text is None:
        return None
    s = str(text).strip()
    m = PEAK_RE.search(s)
    if not m:
        return None
    try:
        num = float(m.group("num"))
    except ValueError:
        return None
    return {"pos": num, "hkl": (m.group("hkl") or "").strip()}


def norm_hkl(s):
    return re.sub(r"\s+", "", (s or "")).lower()


BARE_PEAK_RE = re.compile(
    r"^\s*\d{1,3}(?:\.\d{1,4})?\s*°?\s*(?:\(\s*[^()]*\s*\))?\s*$"
)


def is_bare_peak(text):
    """整段文本就是「数字[°][(hkl)]」时判为峰位标签，排除 'JCPDS 01-234-9999' 这类卡片编号。"""
    return bool(BARE_PEAK_RE.match(str(text or "")))


def set_text(el, text):
    """替换元素文本内容（清除 tspan 等子节点），保留元素属性。"""
    for child in list(el):
        el.remove(child)
    el.text = text


# --------------------------------------------------------------------------
# SVG 解析
# --------------------------------------------------------------------------
def parse_svg(path):
    parser = etree.XMLParser(remove_blank_text=False)
    tree = etree.parse(path, parser)
    return tree


def elem_sample_id(elem):
    """元素显式声明的样品标识（data-sample / data-series / id / class）。"""
    for attr in ("data-sample", "data-series", "sample", "series"):
        if elem.get(attr):
            return elem.get(attr)
    cls = elem.get("class") or ""
    m = re.search(r"(?:sample|series)-([\w\-\.]+)", cls)
    if m:
        return m.group(1)
    return None


def elem_text(elem):
    return "".join(elem.itertext()).strip()


# --------------------------------------------------------------------------
# 内置最小 SVG -> PNG 光栅化（仅当平台未提供 tools/svg2png.py 时兜底）
# --------------------------------------------------------------------------
def _parse_viewbox(root):
    vb = root.get("viewBox")
    if vb:
        parts = [float(x) for x in re.split(r"[,\s]+", vb.strip()) if x]
        if len(parts) == 4:
            return parts  # minx, miny, w, h
    w = root.get("width")
    h = root.get("height")
    if w and h:
        def _num(x):
            m = re.match(r"([\d.]+)", str(x))
            return float(m.group(1)) if m else 800.0
        return [0, 0, _num(w), _num(h)]
    return [0, 0, 800, 600]


def _iter_curve_paths(root):
    for el in root.iter():
        tag = local_tag(el)
        if tag in ("path", "polyline", "line"):
            yield el


def rasterize_svg_fallback(svg_path, png_path):
    """尽力而为的光栅化：绘制 rect/path(M L C Q Z)/line/text。清晰度有限，仅兜底。"""
    from PIL import Image, ImageDraw, ImageFont
    tree = parse_svg(svg_path)
    root = tree.getroot()
    _, _, w, h = _parse_viewbox(root)
    scale = 2.0
    W, H = int(w * scale), int(h * scale)
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 12)
    except Exception:
        font = ImageFont.load_default()

    def pt(x, y):
        return (x * scale, y * scale)

    def draw_path(d_attr, stroke, width):
        stroke = stroke or "black"
        cmds = re.findall(r"[MLCZHVQ][^MLCZHVQ]*", d_attr.strip())
        cur = (0, 0)
        start = (0, 0)
        pts = []
        for c in cmds:
            op = c[0].upper()
            args = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", c[1:])]
            if op == "M":
                for i in range(0, len(args) - 1, 2):
                    cur = pt(args[i], args[i + 1]); start = cur; pts.append(cur)
            elif op == "L":
                for i in range(0, len(args) - 1, 2):
                    cur = pt(args[i], args[i + 1]); pts.append(cur)
            elif op == "C":
                # 用二次近似画三次贝塞尔（采样）
                p0 = cur
                for i in range(0, len(args) - 5, 6):
                    p1 = pt(args[i], args[i + 1]); p2 = pt(args[i + 2], args[i + 3])
                    p3 = pt(args[i + 4], args[i + 5])
                    for t in range(1, 21):
                        tt = t / 20.0
                        x = (1 - tt) ** 3 * p0[0] + 3 * (1 - tt) ** 2 * tt * p1[0] + \
                            3 * (1 - tt) * tt ** 2 * p2[0] + tt ** 3 * p3[0]
                        y = (1 - tt) ** 3 * p0[1] + 3 * (1 - tt) ** 2 * tt * p1[1] + \
                            3 * (1 - tt) * tt ** 2 * p2[1] + tt ** 3 * p3[1]
                        pts.append((x, y))
                    cur = p3
            elif op == "Q":
                p0 = cur
                for i in range(0, len(args) - 3, 4):
                    p1 = pt(args[i], args[i + 1]); p2 = pt(args[i + 2], args[i + 3])
                    for t in range(1, 21):
                        tt = t / 20.0
                        x = (1 - tt) ** 2 * p0[0] + 2 * (1 - tt) * tt * p1[0] + tt ** 2 * p2[0]
                        y = (1 - tt) ** 2 * p0[1] + 2 * (1 - tt) * tt * p1[1] + tt ** 2 * p2[1]
                        pts.append((x, y))
                    cur = p2
            elif op == "Z":
                pts.append(start)
        if len(pts) >= 2:
            d.line(pts, fill=stroke, width=max(1, int(width * scale)))

    for el in _iter_curve_paths(root):
        tag = etree.QName(el).localname
        stroke = el.get("stroke") or "black"
        sw = float(el.get("stroke-width") or 1)
        if tag == "line":
            x1 = float(el.get("x1") or 0); y1 = float(el.get("y1") or 0)
            x2 = float(el.get("x2") or 0); y2 = float(el.get("y2") or 0)
            d.line([pt(x1, y1), pt(x2, y2)], fill=stroke, width=max(1, int(sw * scale)))
        else:
            dd = el.get("d")
            if dd:
                draw_path(dd, stroke, sw)

    for el in root.iter():
        tag = local_tag(el)
        if tag == "rect":
            x = float(el.get("x") or 0); y = float(el.get("y") or 0)
            rw = float(el.get("width") or 0); rh = float(el.get("height") or 0)
            fill = el.get("fill")
            if fill and fill != "none":
                d.rectangle([pt(x, y), pt(x + rw, y + rh)], fill=fill)
        elif tag == "text":
            x = float(el.get("x") or 0); y = float(el.get("y") or 0)
            txt = elem_text(el)
            if txt:
                d.text(pt(x, y), txt, fill=el.get("fill") or "black", font=font)

    img.save(png_path, "PNG")


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def load_data_json(input_dir):
    p = os.path.join(input_dir, "data.json")
    if not os.path.exists(p):
        raise FileNotFoundError("缺少 data.json：%s" % p)
    with open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def find_case_id(data, input_dir):
    if isinstance(data, dict):
        cid = _pick(data, ("case_id", "id", "sample_id", "figure_id"))
        if cid:
            return str(cid)
    return os.path.basename(os.path.normpath(input_dir))


def svg2png(svg_path, png_path, input_dir, issues):
    """优先用平台提供的 tools/svg2png.py；否则用内置兜底光栅化。"""
    tool = os.path.join(input_dir, "tools", "svg2png.py")
    method = None
    if os.path.exists(tool):
        try:
            py = sys.executable
            subprocess.run([py, tool, svg_path, png_path], check=True,
                           capture_output=True, text=True, timeout=120)
            method = "tools/svg2png.py"
        except Exception as e:
            issues.append({
                "element_type": "rasterize", "sample": None, "location": "figure.png",
                "expected": "png 导出成功", "found": "tools/svg2png.py 失败：%s" % e,
                "fixed": False, "note": "退回内置兜底光栅化"})
    if method is None:
        try:
            import cairosvg  # noqa: F401
            import cairosvg as cs
            cs.svg2png(url=svg_path, write_to=png_path)
            method = "cairosvg"
        except Exception:
            try:
                rasterize_svg_fallback(svg_path, png_path)
                method = "builtin-fallback"
            except Exception as e:
                issues.append({
                    "element_type": "rasterize", "sample": None, "location": "figure.png",
                    "expected": "png 导出成功", "found": "兜底光栅化失败：%s" % e,
                    "fixed": False, "note": "请人工用 SVG 编辑器导出 PNG"})
                method = "failed"
    if method == "failed":
        # 至少复制原图占位，保证产物存在（在 issues 中已如实说明）
        src = os.path.join(input_dir, "figure.png")
        if os.path.exists(src):
            shutil.copyfile(src, png_path)
    return method


def collect_elements(root):
    """遍历 SVG，收集 text 元素与带颜色的图形元素。"""
    texts = []
    shapes = []
    for el in root.iter():
        tag = local_tag(el)
        if tag == "text":
            texts.append(el)
        elif tag in ("path", "rect", "line", "polyline", "polygon", "circle", "ellipse"):
            shapes.append(el)
    return texts, shapes


def match_sample_for_element(elem, model):
    """给元素匹配样品：优先显式 data-sample；其次按颜色；再次按就近文本。"""
    sid = elem_sample_id(elem)
    if sid:
        for s in model:
            if s["name"] == sid or norm_hkl(sid) == norm_hkl(s["name"]):
                return s
    # 颜色匹配
    color = elem.get("fill") or elem.get("stroke")
    nc = norm_color(color)
    if nc:
        for s in model:
            if s["color"] and norm_color(s["color"]) == nc:
                return s
    return None


def main():
    ap = argparse.ArgumentParser(description="XRD 图稿自查与修复")
    ap.add_argument("input_dir")
    ap.add_argument("output_dir")
    args = ap.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    issues = []
    changes = []

    data = load_data_json(args.input_dir)
    model = build_model(data)
    case_id = find_case_id(data, args.input_dir)
    if not model:
        with open(os.path.join(args.output_dir, "result.json"), "w", encoding="utf-8") as f:
            json.dump({"case_id": case_id, "status": "unable",
                       "main_result": {"samples": [], "fixed_count": 0},
                       "evidence": [], "uncertainty": ["data.json 中未解析到任何样品"],
                       "changes": [], "limits": "无法从 data.json 解析样品，需人工确认 data.json 结构。"},
                      f, ensure_ascii=False, indent=2)
        print("unable: no samples parsed from data.json")
        return 2

    svg_path = os.path.join(args.input_dir, "figure.svg")
    if not os.path.exists(svg_path):
        raise FileNotFoundError("缺少 figure.svg：%s" % svg_path)

    tree = parse_svg(svg_path)
    root = tree.getroot()
    texts, shapes = collect_elements(root)

    # 按样品建立期望值集合
    by_name = {s["name"]: s for s in model}
    peak_by_sample = {}
    for s in model:
        peak_by_sample[s["name"]] = [p for p in s["peaks"] if p.get("pos") is not None]

    def _fmt_num(value, sample_text):
        """按原文本中小数位数格式化期望峰位，避免 20.0 被写成 20。"""
        m = re.search(r"(\d{1,3}(?:\.\d+)?)", sample_text)
        if m and "." in m.group(1):
            decimals = len(m.group(1).split(".")[1])
            return ("%%.%df" % decimals) % float(value)
        return "%g" % float(value)

    # ---- 1. 峰位标签 / 样品名 / PDF 卡片编号（文本类） ----
    for el in texts:
        text = elem_text(el)
        if not text:
            continue
        parent = el.getparent()
        loc = (parent.get("id") if parent is not None else None) or \
              (parent.get("class") if parent is not None else None) or "(未分组)"
        cls = el.get("class") or ""

        s = match_sample_for_element(el, model)
        # 若元素无显式样品标识，尝试用文本内容匹配样品名
        if s is None:
            for cand in model:
                if norm_hkl(text) == norm_hkl(cand["name"]):
                    s = cand
                    break

        # 1b. PDF 卡片编号（优先于峰位判定，避免 "JCPDS 01-234-9999" 被当峰位）
        is_pdf = ("pdf" in cls.lower() or "card" in cls.lower()
                  or "jcpds" in text.lower() or "pdf" in text.lower()
                  or bool(re.search(r"\d{2,3}\s*-\s*\d{3,6}", text)))
        if is_pdf:
            if s is not None and s.get("pdf"):
                expected_pdf = str(s["pdf"])
                m = re.search(r"(\d{2,3}\s*-\s*\d{3,6}(?:\s*-\s*\d{3,6})?)", text)
                if m and m.group(1).replace(" ", "") != expected_pdf.replace(" ", ""):
                    new_text = text.replace(m.group(1), expected_pdf)
                    set_text(el, new_text)
                    issues.append({"element_type": "pdf_card", "sample": s["name"],
                                   "location": loc, "expected": expected_pdf, "found": text,
                                   "fixed": True, "note": "PDF 卡片编号与 data.json 不符，已修正"})
                    changes.append({"from": text, "to": new_text, "reason": "PDF 卡片编号不符"})
            continue

        # 1a. 峰位标签（严格判定：整段文本为「数字[°][(hkl)]」）
        pk = parse_peak_text(text)
        is_peak = ("peak" in cls.lower()) or is_bare_peak(text)
        if is_peak and pk is not None:
            if s is not None:
                expected_peaks = peak_by_sample.get(s["name"], [])
                if expected_peaks:
                    best = min(expected_peaks, key=lambda p: abs(float(p["pos"]) - pk["pos"]))
                    if abs(float(best["pos"]) - pk["pos"]) < 1e-6:
                        if best.get("hkl") and pk["hkl"] and \
                                norm_hkl(best["hkl"]) != norm_hkl(pk["hkl"]):
                            new_text = _fmt_num(best["pos"], text) + " (%s)" % best["hkl"]
                            set_text(el, new_text)
                            issues.append({"element_type": "peak_label_hkl", "sample": s["name"],
                                           "location": loc, "expected": "%s (%s)" % (best["pos"], best["hkl"]),
                                           "found": text, "fixed": True, "note": "峰位正确，仅 (hkl) 索引修正"})
                            changes.append({"from": text, "to": new_text, "reason": "hkl 索引与 data.json 不符"})
                    elif abs(float(best["pos"]) - pk["pos"]) <= 1.5:
                        new_text = text.replace(re.search(r"(\d{1,3}(?:\.\d+)?)", text).group(1),
                                                _fmt_num(best["pos"], text), 1)
                        set_text(el, new_text)
                        issues.append({"element_type": "peak_label", "sample": s["name"],
                                       "location": loc, "expected": str(best["pos"]),
                                       "found": text, "fixed": True, "note": "峰位标签与 data.json 不符，已修正"})
                        changes.append({"from": text, "to": new_text, "reason": "峰位与 data.json 不符"})
                    else:
                        issues.append({"element_type": "peak_label", "sample": s["name"],
                                       "location": loc, "expected": "data.json 无此峰",
                                       "found": text, "fixed": False,
                                       "note": "数值与 data.json 所有峰都不接近，保留原样并标记待人工复核"})
            continue

        # 1c. 样品名（仅样品名/图例类文本；内容与所属样品名不一致时修正）
        if ("sample" in cls.lower() or "legend" in cls.lower() or "label" in cls.lower()) \
                and s is not None:
            if norm_hkl(text) != norm_hkl(s["name"]):
                new_text = s["name"]
                set_text(el, new_text)
                issues.append({"element_type": "sample_name", "sample": s["name"],
                               "location": loc, "expected": s["name"], "found": text,
                               "fixed": True, "note": "样品名与 data.json 不符，已修正"})
                changes.append({"from": text, "to": new_text, "reason": "样品名不符"})

    # ---- 2. 图例颜色 / 曲线颜色（图形类） ----
    curve_paths_unchanged = 0
    for el in shapes:
        s = match_sample_for_element(el, model)
        if s is None or s["color"] is None:
            continue
        # 曲线 path 是实验数据：仅允许改 stroke 颜色，d 属性绝不改。
        is_curve = etree.QName(el).localname in ("path", "polyline", "line") and el.get("d")
        changed_attr = None
        for attr in ("stroke", "fill"):
            val = el.get(attr)
            if val and val != "none" and not colors_close(val, s["color"]):
                # 只有当元素语义上是「着色元素」时才改：stroke 有值改 stroke；无 stroke 且是面状元素改 fill
                el.set(attr, s["color"])
                changed_attr = attr
                break
        if changed_attr:
            loc = (el.getparent().get("id") if el.getparent() is not None else None) or "(未分组)"
            etype = "curve_color" if is_curve else "legend_color"
            issues.append({"element_type": etype, "sample": s["name"],
                           "location": loc, "expected": s["color"], "found": val,
                           "fixed": True, "note": "%s 与 data.json 颜色不符，已修正" % changed_attr})
            changes.append({"from": "%s=%s" % (changed_attr, val),
                            "to": "%s=%s" % (changed_attr, s["color"]),
                            "reason": "颜色与 data.json 不符"})
        if is_curve:
            curve_paths_unchanged += 1

    # ---- 3. 写修复后的 SVG ----
    out_svg = os.path.join(args.output_dir, "figure.svg")
    tree.write(out_svg, encoding="utf-8", xml_declaration=True)

    # ---- 4. 重新导出 PNG ----
    out_png = os.path.join(args.output_dir, "figure.png")
    raster_method = svg2png(out_svg, out_png, args.input_dir, issues)

    fixed = [i for i in issues if i.get("fixed")]
    unfixed = [i for i in issues if not i.get("fixed")]

    # ---- 5. issues.json ----
    issues_doc = {
        "case_id": case_id,
        "template": "double-panel XRD",
        "total_text_elements": len(texts),
        "total_shape_elements": len(shapes),
        "issues_found": len(issues),
        "issues_fixed": len(fixed),
        "curve_paths_preserved": curve_paths_unchanged,
        "rasterize_method": raster_method,
        "issues": issues,
    }
    with open(os.path.join(args.output_dir, "issues.json"), "w", encoding="utf-8") as f:
        json.dump(issues_doc, f, ensure_ascii=False, indent=2)

    # ---- 6. result.json ----
    status = "success" if not unfixed else "partial"
    result = {
        "case_id": case_id,
        "status": status,
        "main_result": {
            "figure_svg": "figure.svg",
            "figure_png": "figure.png",
            "issues_report": "issues.json",
            "samples": [{"name": s["name"], "color": s["color"], "pdf_card": s["pdf"],
                         "peak_count": len(s["peaks"])} for s in model],
            "issues_found": len(issues),
            "issues_fixed": len(fixed),
            "curve_paths_preserved": curve_paths_unchanged,
            "rasterize_method": raster_method,
        },
        "evidence": [
            {"claim": i["element_type"] + " 由 '" + str(i["found"]) + "' 修正为 '" + str(i["expected"]) + "'",
             "location": str(i["location"]), "quote": str(i["found"]), "confidence": "high"}
            for i in fixed
        ],
        "uncertainty": [i["note"] for i in unfixed] or [],
        "changes": changes,
        "limits": ("有 %d 项未能自动修复，已标记待人工复核。" % len(unfixed)) if unfixed else "",
    }
    with open(os.path.join(args.output_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(json.dumps({"case_id": case_id, "status": status,
                      "issues_found": len(issues), "issues_fixed": len(fixed),
                      "rasterize_method": raster_method}, ensure_ascii=False))
    return 0 if status == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
