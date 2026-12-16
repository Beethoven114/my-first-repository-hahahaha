#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
digitize.py — 曲线图片的数据恢复与可编辑重绘（二维折线图 / 竖棒图）

用法:
    python digitize.py <图片> <meta.json> <输出目录>

输入:
    图片          PNG / JPG 曲线图片（二维折线图或竖棒图，横轴线性）。
    meta.json     坐标刻度、轴类型、轴名称、各系列名称/颜色/图表类型。
    输出目录      产物落盘目录（不存在会自动创建）。

输出:
    data.csv       表头固定为 `series,x,y`，每行一个恢复点。
    figure.svg     可编辑重绘矢量图（文字为 <text> 可编辑、数据对象为真实矢量）。
    result.json    平台统一约定结果（含 case_id / status / evidence / uncertainty）。

设计原则:
    1. 只恢复图片中「视觉上能辨认」的数据，不找回实验已丢失的精度。
    2. 坐标标定优先使用 meta.json 显式给出的刻度/像素位置；无则按坐标框自动检测。
    3. 系列按 meta 颜色区分；对数轴在 log10 空间反算后换回原单位；不谎报精度。
"""
import argparse
import csv
import json
import os
import re
import sys

import numpy as np
from PIL import Image

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
plt.rcParams["svg.fonttype"] = "none"  # 让 SVG 文字保留为可编辑 <text>


# --------------------------------------------------------------------------
# 通用工具
# --------------------------------------------------------------------------
def _pick(d, keys, default=None):
    if isinstance(d, dict):
        for k in keys:
            if k in d and d[k] not in (None, ""):
                return d[k]
    return default


def _hex_to_rgb(h):
    h = str(h).strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


NAMED_COLORS = {
    "red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255),
    "black": (0, 0, 0), "white": (255, 255, 255), "orange": (255, 165, 0),
    "purple": (128, 0, 128), "yellow": (255, 255, 0), "cyan": (0, 255, 255),
    "magenta": (255, 0, 255), "gray": (128, 128, 128), "grey": (128, 128, 128),
    "brown": (165, 42, 42), "pink": (255, 192, 203), "lime": (0, 255, 0),
    "navy": (0, 0, 128), "teal": (0, 128, 128), "olive": (128, 128, 0),
    "maroon": (128, 0, 0), "gold": (255, 215, 0), "crimson": (220, 20, 60),
    "darkred": (139, 0, 0), "darkblue": (0, 0, 139), "darkgreen": (0, 100, 0),
    "lightgray": (211, 211, 211), "lightgrey": (211, 211, 211),
}


def norm_color_rgb(c):
    """把任意颜色写法归一为 (r,g,b) 元组；无法识别时返回 None。"""
    if c is None:
        return None
    s = str(c).strip()
    low = s.lower()
    if low in NAMED_COLORS:
        return NAMED_COLORS[low]
    if s.startswith("#"):
        return _hex_to_rgb(s)
    m = re.match(r"^\s*rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)", low)
    if m:
        rgb = tuple(float(m.group(i)) for i in (1, 2, 3))
        if all(0 <= v <= 1 for v in rgb):
            rgb = tuple(int(round(v * 255)) for v in rgb)
        return tuple(int(round(v)) for v in rgb)
    return None


# --------------------------------------------------------------------------
# meta.json 解析（宽松键名）
# --------------------------------------------------------------------------
def _parse_axis(d, default_label):
    """解析单轴描述，返回归一化 dict。"""
    ax = {"label": _pick(d, ("label", "name", "title", "axis_label"), default_label),
          "type": str(_pick(d, ("type", "scale", "axis_type"), "linear")).lower(),
          "min": None, "max": None, "log_base": 10.0, "ticks": []}
    if ax["type"] in ("log", "log10", "logarithmic"):
        ax["type"] = "log"
    elif ax["type"] in ("prop", "proportion", "proportional", "relative", "height_ratio"):
        ax["type"] = "proportional"
    else:
        ax["type"] = "linear"

    lo = _pick(d, ("min", "minimum", "lower", "lo"))
    hi = _pick(d, ("max", "maximum", "upper", "hi"))
    rng = _pick(d, ("range", "value_range", "limits"))
    if lo is None and isinstance(rng, (list, tuple)) and len(rng) >= 2:
        lo, hi = rng[0], rng[1]
    ax["min"] = float(lo) if lo is not None else None
    ax["max"] = float(hi) if hi is not None else None
    if ax["type"] == "proportional" and ax["min"] is None and ax["max"] is None:
        ax["min"], ax["max"] = 0.0, 1.0  # 按坐标框高度比例：默认 0..1
    lb = _pick(d, ("log_base", "base"))
    if lb is not None:
        ax["log_base"] = float(lb)

    # 刻度：优先「值+像素/位置」；也接受纯值列表（假设沿坐标框均匀分布）。
    ticks = _pick(d, ("ticks", "tick", "tick_values", "tick_labels", "scale"))
    if isinstance(ticks, dict):
        # 形如 {"values":[...], "pixels":[...]} 或 {"0":pixel, ...}
        vals = ticks.get("values") or ticks.get("value")
        pxs = ticks.get("pixels") or ticks.get("pixel") or ticks.get("positions")
        if vals and pxs and len(vals) == len(pxs):
            ticks = [{"value": v, "pixel": p} for v, p in zip(vals, pxs)]
        elif vals:
            ticks = [{"value": v} for v in vals]
        else:
            ticks = [{"value": k, "pixel": v} for k, v in ticks.items()
                     if str(k).replace(".", "").replace("-", "").replace("e", "").isdigit()]
    ax["ticks"] = _parse_ticks(ticks)
    return ax


def _parse_ticks(ticks):
    out = []
    if not ticks:
        return out
    if not isinstance(ticks, (list, tuple)):
        return out
    for t in ticks:
        if isinstance(t, dict):
            v = _pick(t, ("value", "val", "label", "tick"))
            p = _pick(t, ("pixel", "px", "position", "pos", "coord"))
            try:
                v = float(v)
            except (TypeError, ValueError):
                continue
            try:
                p = float(p) if p is not None else None
            except (TypeError, ValueError):
                p = None
            out.append({"value": v, "pixel": p})
        elif isinstance(t, (int, float)):
            out.append({"value": float(t), "pixel": None})
    return out


def _parse_series(data):
    """从 meta.json 定位并归一化系列列表。"""
    series = _pick(data, ("series", "curves", "samples", "lines", "bars", "data_series"))
    if series is None and isinstance(data, dict):
        # 也许直接是 {"series": [...]} 或 data 嵌套
        series = data.get("series")
    if not isinstance(series, list):
        return []
    out = []
    for s in series:
        if not isinstance(s, dict):
            continue
        name = _pick(s, ("name", "label", "id", "series"))
        if name is None:
            continue
        typ = str(_pick(s, ("type", "chart_type", "kind", "plot_type"), "line")).lower()
        if typ in ("bar", "bars", "column", "vertical_bar", "vertical"):
            typ = "bar"
        else:
            typ = "line"
        out.append({"name": str(name),
                    "color": norm_color_rgb(_pick(s, ("color", "colour", "stroke", "hex", "rgb"))),
                    "type": typ})
    return out


# --------------------------------------------------------------------------
# 坐标框检测（兜底）
# --------------------------------------------------------------------------
def _longest_run(mask_row):
    """一维布尔数组最长连续 True 长度。"""
    best = cur = 0
    for v in mask_row:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def detect_plot_area(gray):
    """按近黑像素的长线段检测坐标框 [x0,y0,x1,y1]（左上/右下）。检测不到返回 None。"""
    dark = gray < 128
    H, W = dark.shape
    row_run = np.array([_longest_run(dark[i]) for i in range(H)])
    col_run = np.array([_longest_run(dark[:, j]) for j in range(W)])
    h_cand = np.where(row_run > 0.5 * W)[0]
    v_cand = np.where(col_run > 0.5 * H)[0]
    if len(h_cand) == 0 or len(v_cand) == 0:
        return None
    y0, y1 = int(h_cand.min()), int(h_cand.max())
    x0, x1 = int(v_cand.min()), int(v_cand.max())
    if y0 == y1:  # 只有一条横线（通常为底轴）：向上找内容上沿
        rows = np.where(dark[:, x0:x1 + 1].any(axis=1))[0]
        y0 = int(rows.min()) if len(rows) else 0
    if x0 == x1:  # 只有一条竖线（通常为左轴）：向右找内容右沿
        cols = np.where(dark[y0:y1 + 1, :].any(axis=0))[0]
        x1 = int(cols.max()) if len(cols) else W - 1
    if x1 <= x0 or y1 <= y0:
        return None
    return [x0, y0, x1, y1]


# --------------------------------------------------------------------------
# 坐标标定
# --------------------------------------------------------------------------
class AxisCalibration:
    def __init__(self, axis, lo, hi, log_base):
        self.label = axis["label"]
        self.type = axis["type"]
        self.log_base = log_base
        self.min = axis["min"] if axis["min"] is not None else lo
        self.max = axis["max"] if axis["max"] is not None else hi
        self.ticks = axis["ticks"]
        self._px = []
        self._wv = []

    def _w(self, v):
        return np.log10(v) if self.type == "log" else float(v)

    def finalize(self, p_lo, p_hi, v_lo, v_hi):
        """p_lo/p_hi 为该轴在像素坐标上的两端；v_lo/v_hi 为两端对应的数值（工作空间）。
        x 轴：p_lo=左=v_lo(min)、p_hi=右=v_hi(max)；y 轴：p_lo=顶=v_lo(max)、p_hi=底=v_hi(min)。"""
        pts = [(t["pixel"], self._w(t["value"])) for t in self.ticks if t["pixel"] is not None]
        if len(pts) >= 2:
            pts.sort()
            self._px = [p for p, _ in pts]
            self._wv = [w for _, w in pts]
            self.source = "ticks_with_pixels"
            return
        if v_lo is not None and v_hi is not None:
            self._px = [p_lo, p_hi]
            self._wv = [self._w(v_lo), self._w(v_hi)]
            self.source = "min_max_range"
            return
        # 只有值列表：假设沿坐标框均匀分布，且值按「轴起点→终点」顺序给出
        # （x 轴从左到右，y 轴从上到下）。
        vals = [t["value"] for t in self.ticks]
        if len(vals) >= 2:
            self._px = list(np.linspace(p_lo, p_hi, len(vals)))
            self._wv = [self._w(v) for v in vals]
            self.source = "ticks_evenly_spaced"
            return
        self.source = "unknown"

    def value(self, pixel):
        if self.source == "unknown":
            return None
        w = float(np.interp(pixel, self._px, self._wv))
        return (self.log_base ** w) if self.type == "log" else w

    def value_range(self):
        """返回 (最小值, 最大值)，按数值排序（与像素顺序无关，避免 y 轴上下颠倒）。"""
        if self._px:
            vals = [self.value(p) for p in self._px]
            vals = [v for v in vals if v is not None]
            if vals:
                return (min(vals), max(vals))
        return (self.min, self.max)


# --------------------------------------------------------------------------
# 系列提取
# --------------------------------------------------------------------------
def _color_distance_mask(img_rgb, target, tol):
    d = np.sqrt(((img_rgb.astype(np.float32) - np.array(target, dtype=np.float32)) ** 2).sum(axis=2))
    return d < tol


def _runs(mask_row):
    """返回一维布尔数组里连续 True 段的 (start, end) 闭区间列表。"""
    out = []
    n = len(mask_row)
    i = 0
    while i < n:
        if not mask_row[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and mask_row[j + 1]:
            j += 1
        out.append((i, j))
        i = j + 1
    return out


def _merged_runs(mask_row, gap):
    """把间隔 ≤ gap 像素的相邻 True 段合并（用于跨越其它系列线条造成的细缝）。"""
    runs = _runs(mask_row)
    if not runs:
        return []
    merged = [list(runs[0])]
    for s, e in runs[1:]:
        if s - merged[-1][1] <= gap:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    return [(s, e) for s, e in merged]


def extract_line(mask, x0, x1, y0, y1):
    pts = []
    region = mask[y0:y1 + 1, :]
    for px in range(x0, x1 + 1):
        runs = _merged_runs(region[:, px], gap=3)
        if not runs:
            continue
        best = max(runs, key=lambda r: r[1] - r[0] + 1)
        py = y0 + int(round((best[0] + best[1]) / 2.0))
        pts.append((px, py))
    return pts


def extract_bars(mask, x0, x1, y0, y1, gap_px=2):
    """竖棒：柱子为「底部锚定」的竖直结构，顶部取该结构最上沿。
    通过合并细缝跨越叠加的线条，通过底部锚定排除图例小色块。"""
    region = mask[y0:y1 + 1, :]
    Hr = region.shape[0]
    Wr = region.shape[1]
    col_top = {}
    col_is_bar = np.zeros(Wr, dtype=bool)
    for px in range(Wr):
        runs = _merged_runs(region[:, px], gap=12)
        if not runs:
            continue
        # 柱子 run = 下沿最低的那段（叠加线条产生的上部小段/图例块自然被忽略）
        best = max(runs, key=lambda r: r[1])
        if best[1] >= Hr - 6:  # 底部锚定（标准竖棒图基线=坐标框下沿）
            col_top[px] = best[0]
            col_is_bar[px] = True
    bars = []
    i = 0
    while i < Wr:
        if not col_is_bar[i]:
            i += 1
            continue
        j = i
        while j + 1 < Wr and col_is_bar[j + 1]:
            j += 1
        tops = [col_top[px] for px in range(i, j + 1)]
        top_py = y0 + int(min(tops))
        cx = int(round((i + j) / 2.0))
        bars.append((cx, top_py, (j - i + 1)))
        i = j + 1
    return bars


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def load_meta(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def main():
    ap = argparse.ArgumentParser(description="曲线图片数据恢复与可编辑重绘")
    ap.add_argument("image_path")
    ap.add_argument("meta_path")
    ap.add_argument("out_dir")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    meta = load_meta(args.meta_path)
    case_id = _pick(meta, ("case_id", "id"), os.path.splitext(os.path.basename(args.meta_path))[0])

    img = Image.open(args.image_path)
    img_rgb = np.asarray(img.convert("RGB"))
    gray = np.asarray(img.convert("L"))
    H, W = gray.shape

    series = _parse_series(meta)
    x_axis = _parse_axis(_pick(meta, ("x_axis", "xaxis", "x"), {}) or {}, "x")
    y_axis = _parse_axis(_pick(meta, ("y_axis", "yaxis", "y"), {}) or {}, "y")

    # 坐标框：优先 meta 显式像素范围
    pa = _pick(meta, ("plot_area", "axes_bbox", "axis_box", "plot_box", "bbox", "axes_area"))
    plot_area_source = "explicit"
    if pa is not None:
        try:
            pa = [int(round(float(v))) for v in pa[:4]]
        except (TypeError, ValueError):
            pa = None
    if pa is None:
        pa = detect_plot_area(gray)
        plot_area_source = "auto"
    if pa is None:
        _write_unable(args.out_dir, case_id, "无法确定坐标框：meta.json 未给 plot_area 且自动检测失败")
        print("unable: cannot determine plot area")
        return 2
    x0, y0, x1, y1 = pa

    # 标定（x 轴左=min、右=max；y 轴顶=max、底=min）
    x_cal = AxisCalibration(x_axis, None, None, x_axis["log_base"])
    x_cal.finalize(x0, x1, x_axis["min"], x_axis["max"])
    y_cal = AxisCalibration(y_axis, None, None, y_axis["log_base"])
    y_cal.finalize(y0, y1, y_axis["max"], y_axis["min"])
    if x_cal.source == "unknown" or y_cal.source == "unknown":
        _write_unable(args.out_dir, case_id,
                      "坐标标定信息不足：横轴/纵轴需给出 min,max 或至少两个刻度（值或值+像素）")
        print("unable: insufficient calibration")
        return 2

    # 估算每像素精度（用于诚实报告）
    def _per_pixel(cal, p_lo, p_hi):
        if not cal._px or len(cal._px) < 2:
            return None
        v0 = cal.value(cal._px[0]); v1 = cal.value(cal._px[-1])
        return abs((v1 - v0) / (cal._px[-1] - cal._px[0]))

    x_ppx = _per_pixel(x_cal, x0, x1)
    y_ppx = _per_pixel(y_cal, y0, y1)

    rows = []
    series_out = []
    uncertainties = []
    for s in series:
        color = s["color"]
        pts_data = []
        if color is not None:
            mask = _color_distance_mask(img_rgb, color, tol=70)
            if s["type"] == "bar":
                bars = extract_bars(mask, x0, x1, y0, y1)
                for (cx, top_py, wpx) in bars:
                    xv = x_cal.value(cx)
                    yv = y_cal.value(top_py)
                    if xv is None or yv is None:
                        continue
                    xw = abs(x_cal.value(min(cx + wpx, x1)) - x_cal.value(max(cx - wpx, x0)))
                    pts_data.append({"x": xv, "y": yv, "w": xw})
            else:
                pts = extract_line(mask, x0, x1, y0, y1)
                if len(pts) > 3000:  # 采样，控制体量
                    pts = pts[:: max(1, len(pts) // 3000)]
                for (px, py) in pts:
                    xv = x_cal.value(px)
                    yv = y_cal.value(py)
                    if xv is None or yv is None:
                        continue
                    pts_data.append({"x": xv, "y": yv, "w": None})
        else:
            uncertainties.append("系列 '%s' 颜色无法解析，未提取数据" % s["name"])

        xs = [p["x"] for p in pts_data]
        ys = [p["y"] for p in pts_data]
        for p in pts_data:
            rows.append({"series": s["name"], "x": p["x"], "y": p["y"]})
        series_out.append({
            "name": s["name"], "color": "#%02x%02x%02x" % color if color else None,
            "type": s["type"], "points": len(pts_data),
            "x_min": min(xs) if xs else None, "x_max": max(xs) if xs else None,
            "y_min": min(ys) if ys else None, "y_max": max(ys) if ys else None,
            "bar_widths_data": ([p["w"] for p in pts_data if p["w"] is not None] if s["type"] == "bar" else None),
        })

    if not rows:
        _write_unable(args.out_dir, case_id, "未从图片中恢复到任何数据点（颜色/坐标框可能不匹配）")
        print("unable: no data recovered")
        return 2

    # 写 data.csv（表头固定 series,x,y）
    with open(os.path.join(args.out_dir, "data.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["series", "x", "y"])
        for r in rows:
            w.writerow([r["series"], _fmt(r["x"]), _fmt(r["y"])])

    # 重绘 figure.svg（文字可编辑、矢量数据对象）
    draw_figure(x_cal, y_cal, series_out, args.out_dir)

    # result.json
    status = "success" if not uncertainties else "partial"
    result = {
        "case_id": str(case_id),
        "status": status,
        "main_result": {
            "data_csv": "data.csv",
            "figure_svg": "figure.svg",
            "series": series_out,
            "axes": {
                "x": {"label": x_cal.label, "type": x_cal.type,
                      "min": x_cal.value_range()[0], "max": x_cal.value_range()[1]},
                "y": {"label": y_cal.label, "type": y_cal.type,
                      "min": y_cal.value_range()[0], "max": y_cal.value_range()[1]},
            },
            "calibration": {"plot_area_source": plot_area_source,
                            "x_source": x_cal.source, "y_source": y_cal.source},
            "estimated_precision": {"x_value_per_pixel": _fmt(x_ppx), "y_value_per_pixel": _fmt(y_ppx)},
        },
        "evidence": [
            {"claim": "坐标框像素范围", "location": "plot_area",
             "quote": "[%d,%d,%d,%d]" % (x0, y0, x1, y1),
             "confidence": "high" if plot_area_source == "explicit" else "medium"},
        ] + [
            {"claim": "系列 '%s' 恢复 %d 点" % (s["name"], s["points"]),
             "location": "data.csv", "quote": s["name"], "confidence": "high"}
            for s in series_out
        ],
        "uncertainty": uncertainties + [
            "恢复精度受限于图片分辨率（每像素约 %s / %s 的数值步长），不等同于找回原始测量精度" % (
                _fmt(x_ppx), _fmt(y_ppx)),
            "对数轴/比例轴反算仅对 meta 给出的刻度范围有效；范围外不做外推",
        ],
        "changes": [],
        "limits": "" if not uncertainties else "部分系列未能提取，详见 uncertainty",
    }
    with open(os.path.join(args.out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(json.dumps({"case_id": str(case_id), "status": status,
                      "series": len(series_out), "points": len(rows),
                      "calibration": {"x": x_cal.source, "y": y_cal.source}},
                     ensure_ascii=False))
    return 0 if status == "success" else 1


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return ("%.6g" % v)
    return str(v)


def draw_figure(x_cal, y_cal, series_out, out_dir):
    """用 matplotlib 重绘，输出 figure.svg（svg.fonttype='none' 保证文字可编辑）。"""
    fig, ax = plt.subplots(figsize=(6.4, 4.6), dpi=100)
    for s in series_out:
        color = s["color"] or "#1f77b4"
        if s["type"] == "bar":
            # 用恢复的柱子宽度重绘（缺省按相邻中心距 0.8）
            data = _load_series_points(out_dir, s["name"])
            if data:
                xs = [d["x"] for d in data]
                ys = [d["y"] for d in data]
                widths = s.get("bar_widths_data") or []
                if widths and len(widths) == len(xs):
                    w = np.array(widths)
                else:
                    med = float(np.median(np.diff(np.sort(xs)))) if len(xs) > 1 else 1.0
                    w = np.full(len(xs), med * 0.8)
                ax.bar(xs, ys, width=w, color=color, label=s["name"], alpha=0.85)
        else:
            data = _load_series_points(out_dir, s["name"])
            if data:
                xs = [d["x"] for d in data]
                ys = [d["y"] for d in data]
                ax.plot(xs, ys, color=color, label=s["name"], lw=1.6)
    xr = x_cal.value_range()
    yr = y_cal.value_range()
    if xr[0] is not None and xr[1] is not None:
        ax.set_xlim(min(xr), max(xr))
    if yr[0] is not None and yr[1] is not None:
        lo, hi = min(yr), max(yr)
        if y_cal.type == "log" and lo > 0:
            ax.set_yscale("log")
            ax.set_ylim(lo, hi)
        else:
            ax.set_ylim(lo, hi)
    ax.set_xlabel(x_cal.label or "x")
    ax.set_ylabel(y_cal.label or "y")
    if series_out:
        ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "figure.svg"), format="svg")
    plt.close(fig)


def _load_series_points(out_dir, name):
    pts = []
    p = os.path.join(out_dir, "data.csv")
    if not os.path.exists(p):
        return pts
    with open(p, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["series"] == name:
                try:
                    pts.append({"x": float(row["x"]), "y": float(row["y"])})
                except (TypeError, ValueError):
                    continue
    return pts


def _write_unable(out_dir, case_id, reason):
    result = {"case_id": str(case_id), "status": "unable",
              "main_result": {"data_csv": None, "figure_svg": None, "series": []},
              "evidence": [], "uncertainty": [reason], "changes": [], "limits": reason}
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    sys.exit(main())
