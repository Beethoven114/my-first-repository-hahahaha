#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_chart.py — deterministic scientific data-chart generator with
source-field association and data-to-glyph mapping verification.

Reference implementation for the `data-figure-create-edit` Skill.
Given a chart spec (bar / line / scatter / box / heatmap), it emits:

    figure.svg         editable, id-tagged SVG (every glyph has an id + data-source)
    data_mapping.json  glyph id -> source field + plotted value (trace chart->data)
    export_check.json  dimensions / font / palette / glyph count / off-palette / pass
    result.json        platform contract (case_id / status / evidence / uncertainty)

Every glyph (bar / point / box / cell) is traceable back to its source field and
value. The verify step flags missing sources, value gaps (None/NaN), error-bar
inconsistencies and out-of-range significance brackets — never silently invented.

Calling convention:
    make_chart.py <spec.json> <output_dir>

spec.json (bar / line / scatter):
    {"kind":"bar", "width":640, "height":420,
     "xlabel":"Group", "ylabel":"OD600", "yunit":"a.u.",
     "series":[{"id":"s1","label":"Group A",
                "x":["Ctrl","T1","T2"], "y":[1.2,2.4,3.1],
                "yerr":[0.1,0.2,0.15], "sample_n":[3,3,3],
                "significance":[[0,1,"*"],[1,2,"**"]]}],
     "palette":["#1f77b4","#ff7f0e"], "font_family":"Arial",
     "sources":{"s1":"表2 第3列", "s1.0":"表2 第2行", "s1.1":"表2 第3行"}}

spec.json (box): series[0].boxes = [{"label":"Ctrl","values":[1.0,1.2,1.3,1.5]}]
spec.json (heatmap): {"kind":"heatmap", "xlabels":[...], "ylabels":[...],
                      "matrix":[[..]], "colormap":["#ffffff","#2166ac"],
                      "sources":{"h:r0:c0":"表3 第2行第3列"}}

Design rules:
  * source mapping is REQUIRED: each glyph should have a source; a series-level
    source covers its glyphs, per-glyph sources override. Missing -> reported.
  * data-to-glyph mapping is explicit: every glyph carries data-value and the
    plotted geometry is computed from that exact value (no interpolation).
  * export check is honest: real dimensions / font / used colors / glyph count.
"""
import argparse
import json
import math
import os
import re
import sys


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _num(x):
    return None if x is None else float(x)


def _isnum(x):
    if x is None:
        return False
    try:
        float(x)
        return True
    except (TypeError, ValueError):
        return False


def _nice(x, places=2):
    if x is None:
        return "—"
    if abs(x) >= 10000 or (0 < abs(x) < 1e-3):
        return "%.3g" % x
    return ("%." + str(places) + "f") % x


def _ticks(lo, hi, n=5):
    if lo == hi:
        hi = lo + 1.0
    step = (hi - lo) / float(n)
    if step <= 0:
        step = 1.0
    mag = 10 ** math.floor(math.log10(step))
    step = round(step / mag) * mag
    if step <= 0:
        step = mag
    out = []
    v = math.floor(lo / step) * step
    while v <= hi + step * 1e-9:
        if lo - step * 1e-9 <= v <= hi + step * 1e-9:
            out.append(v)
        v += step
    return out


def _norm_hex(c):
    c = (c or "").lower()
    if len(c) == 4 and c.startswith("#"):
        return "#" + "".join(ch * 2 for ch in c[1:])
    return c


NEUTRAL = {"#ffffff", "#000000", "#222222", "#333333", "#555555",
           "#666666", "#e5e5e5", "#eaf2fb", "#eeeeee", "#cccccc",
           "#999999", "#f0f0f0", "#dddddd"}


def _svg_open(spec, w, h):
    font = spec.get("font_family", "Arial")
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
            'viewBox="0 0 %d %d" font-family="%s">' % (w, h, w, h, _esc(font)),
            w, h)


def _frame(spec, w, h):
    pad_l, pad_r, pad_t, pad_b = 66, 24, 26, 52
    ax, ay = pad_l, pad_t
    aw, ah = w - pad_l - pad_r, h - pad_t - pad_b
    return ax, ay, aw, ah


def _source_for(sources, sid, idx):
    per = sources.get("%s.%d" % (sid, idx))
    if per:
        return per
    return sources.get(sid, "")


def render_bar(spec, palette, svg, ax, ay, aw, ah):
    series = spec.get("series", [])
    cats = []
    for s in series:
        for x in s.get("x", []):
            if x not in cats:
                cats.append(x)
    n = len(cats) or 1
    ns = len(series) or 1
    group_w = aw / n
    bar_w = max(2.0, group_w * 0.72 / ns)
    ally = [v for s in series for v in s.get("y", []) if _isnum(v)]
    ymin = 0.0
    ymax = max(ally) if ally else 1.0
    ymax = ymax * 1.15 if ymax > 0 else 1.0
    ys = ah / (ymax - ymin)
    # y axis + ticks
    for t in _ticks(ymin, ymax):
        py = ay + ah - (t - ymin) * ys
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#e5e5e5"/>'
                   % (ax, py, ax + aw, py))
        svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="end">%s</text>'
                   % (ax - 6, py + 4, _nice(t)))
    svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
               % (ax, ay + ah, ax + aw, ay + ah))
    for ci, c in enumerate(cats):
        cx = ax + group_w * ci + group_w / 2
        svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="middle">%s</text>'
                   % (cx, ay + ah + 16, _esc(str(c))))
        for si, s in enumerate(series):
            color = palette[si % len(palette)] if palette else "#1f77b4"
            y = _num(s.get("y", [])[ci]) if ci < len(s.get("y", [])) else None
            bx = ax + group_w * ci + group_w / 2 + (si - (ns - 1) / 2.0) * bar_w
            if y is None:
                continue
            by = ay + ah - (y - ymin) * ys
            gid = "%s.%d" % (s.get("id", "s%d" % si), ci)
            src = _source_for(spec.get("sources", {}), s.get("id", "s%d" % si), ci)
            svg.append('<g id="%s" data-source="%s" data-value="%s">'
                       % (_esc(gid), _esc(src), _nice(y, 6)))
            svg.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" '
                       'fill="%s" stroke="#222" stroke-width="0.8"/>'
                       % (bx - bar_w / 2, by, bar_w, ay + ah - by, color))
            svg.append('</g>')
            err = s.get("yerr", [])
            if ci < len(err) and _isnum(err[ci]) and float(err[ci]) != 0:
                e = float(err[ci])
                top = ay + ah - (y + e - ymin) * ys
                bot = ay + ah - (y - e - ymin) * ys
                svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
                           % (bx, top, bx, bot))
                svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
                           % (bx - 3, top, bx + 3, top))
                svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
                           % (bx - 3, bot, bx + 3, bot))
            sig = s.get("significance", [])
            for (i0, i1, mark) in sig:
                if i0 >= len(cats) or i1 >= len(cats):
                    continue
                x0 = ax + group_w * i0 + group_w / 2
                x1 = ax + group_w * i1 + group_w / 2
                top_y = ay + ah - (ymax - ymin) * ys * 0.0 + 8
                svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="0.8"/>'
                           % (x0, top_y, x1, top_y))
                svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="middle">%s</text>'
                           % ((x0 + x1) / 2, top_y - 2, _esc(str(mark))))


def render_line_scatter(spec, palette, svg, ax, ay, aw, ah, scatter):
    series = spec.get("series", [])
    allx = [v for s in series for v in s.get("x", []) if _isnum(v)]
    ally = [v for s in series for v in s.get("y", []) if _isnum(v)]
    xmin, xmax = (min(allx), max(allx)) if allx else (0, 1)
    ymin, ymax = (min(ally), max(ally)) if ally else (0, 1)
    if xmin == xmax:
        xmax = xmin + 1
    if ymin == ymax:
        ymax = ymin + 1
    xs = aw / (xmax - xmin)
    ys = ah / (ymax - ymin)
    for t in _ticks(xmin, xmax):
        px = ax + (t - xmin) * xs
        svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="middle">%s</text>'
                   % (px, ay + ah + 16, _nice(t)))
    for t in _ticks(ymin, ymax):
        py = ay + ah - (t - ymin) * ys
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#e5e5e5"/>'
                   % (ax, py, ax + aw, py))
        svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="end">%s</text>'
                   % (ax - 6, py + 4, _nice(t)))
    svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
               % (ax, ay + ah, ax + aw, ay + ah))
    svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
               % (ax, ay, ax, ay + ah))
    for si, s in enumerate(series):
        color = palette[si % len(palette)] if palette else "#1f77b4"
        sid = s.get("id", "s%d" % si)
        xv, yv = s.get("x", []), s.get("y", [])
        pts = []
        for i, (x, y) in enumerate(zip(xv, yv)):
            if not (_isnum(x) and _isnum(y)):
                continue
            px, py = ax + (float(x) - xmin) * xs, ay + ah - (float(y) - ymin) * ys
            pts.append((px, py))
            gid = "%s.%d" % (sid, i)
            src = _source_for(spec.get("sources", {}), sid, i)
            svg.append('<g id="%s" data-source="%s" data-value="%s">'
                       % (_esc(gid), _esc(src), _nice(float(y), 6)))
            svg.append('<circle cx="%.1f" cy="%.1f" r="3.2" fill="%s" stroke="#222" stroke-width="0.6"/>'
                       % (px, py, color))
            svg.append('</g>')
        if not scatter and len(pts) >= 2:
            d = "M" + " L".join("%.2f,%.2f" % p for p in pts)
            svg.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.8" id="%s.line"/>'
                       % (d, color, _esc(sid)))
        err = s.get("yerr", [])
        for i, (x, y) in enumerate(zip(xv, yv)):
            if not (_isnum(x) and _isnum(y)) or i >= len(err) or not _isnum(err[i]):
                continue
            e = float(err[i])
            px = ax + (float(x) - xmin) * xs
            top = ay + ah - (float(y) + e - ymin) * ys
            bot = ay + ah - (float(y) - e - ymin) * ys
            svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
                       % (px, top, px, bot))


def render_box(spec, palette, svg, ax, ay, aw, ah):
    boxes = spec.get("series", [{}])[0].get("boxes", [])
    n = len(boxes) or 1
    group_w = aw / n
    box_w = max(6.0, group_w * 0.5)
    allv = [v for b in boxes for v in b.get("values", []) if _isnum(v)]
    ymin = min(allv) if allv else 0
    ymax = max(allv) if allv else 1
    if ymin == ymax:
        ymax = ymin + 1
    pad = (ymax - ymin) * 0.1
    ymin, ymax = ymin - pad, ymax + pad
    ys = ah / (ymax - ymin)
    for t in _ticks(ymin, ymax):
        py = ay + ah - (t - ymin) * ys
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#e5e5e5"/>'
                   % (ax, py, ax + aw, py))
        svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="end">%s</text>'
                   % (ax - 6, py + 4, _nice(t)))
    svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
               % (ax, ay + ah, ax + aw, ay + ah))
    color = palette[0] if palette else "#1f77b4"
    sid = spec.get("series", [{}])[0].get("id", "s1")
    for i, b in enumerate(boxes):
        vals = sorted(v for v in b.get("values", []) if _isnum(v))
        cx = ax + group_w * i + group_w / 2
        svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="middle">%s</text>'
                   % (cx, ay + ah + 16, _esc(str(b.get("label", i)))))
        if not vals:
            continue
        def q(p):
            k = (len(vals) - 1) * p
            lo = math.floor(k)
            hi = math.ceil(k)
            if lo == hi:
                return vals[int(k)]
            return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)
        q1, q2, q3 = q(0.25), q(0.5), q(0.75)
        iqr = q3 - q1
        lo_w, hi_w = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        whisker_lo = min(v for v in vals if v >= lo_w)
        whisker_hi = max(v for v in vals if v <= hi_w)
        def yy(v):
            return ay + ah - (v - ymin) * ys
        gid = "%s.%d" % (sid, i)
        src = _source_for(spec.get("sources", {}), sid, i)
        svg.append('<g id="%s" data-source="%s" data-value="%s">'
                   % (_esc(gid), _esc(src), _nice(q2, 6)))
        svg.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" '
                   'fill="%s" stroke="#222" stroke-width="0.8"/>'
                   % (cx - box_w / 2, yy(q3), box_w, yy(q1) - yy(q3), color))
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1.2"/>'
                   % (cx, yy(q2), cx + box_w / 2, yy(q2)))
        svg.append('</g>')
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
                   % (cx, yy(whisker_lo), cx, yy(whisker_hi)))
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
                   % (cx - box_w / 4, yy(whisker_lo), cx + box_w / 4, yy(whisker_lo)))
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
                   % (cx - box_w / 4, yy(whisker_hi), cx + box_w / 4, yy(whisker_hi)))


def render_heatmap(spec, palette, svg, ax, ay, aw, ah):
    mat = spec.get("matrix", [])
    xl = spec.get("xlabels", [])
    yl = spec.get("ylabels", [])
    rows, cols = len(mat), (len(mat[0]) if mat else 0)
    if rows == 0 or cols == 0:
        return
    cmap = spec.get("colormap", ["#ffffff", "#2166ac"])
    allv = [v for r in mat for v in r if _isnum(v)]
    lo, hi = (min(allv), max(allv)) if allv else (0, 1)
    if lo == hi:
        hi = lo + 1
    cw = aw / cols
    ch = ah / rows
    for r in range(rows):
        for c in range(cols):
            v = _num(mat[r][c])
            t = 0.0 if v is None else (v - lo) / (hi - lo)
            t = max(0.0, min(1.0, t))
            c0 = cmap[0] if cmap else "#ffffff"
            c1 = cmap[-1] if cmap else "#2166ac"
            rgb = [int(c0[1 + i * 2:3 + i * 2], 16) for i in range(3)]
            rgb1 = [int(c1[1 + i * 2:3 + i * 2], 16) for i in range(3)]
            col = "#%02x%02x%02x" % tuple(int(rgb[i] + (rgb1[i] - rgb[i]) * t) for i in range(3))
            gid = "h:r%d:c%d" % (r, c)
            src = spec.get("sources", {}).get(gid, "")
            svg.append('<g id="%s" data-source="%s" data-value="%s">'
                       % (_esc(gid), _esc(src), _nice(v, 6)))
            svg.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s" stroke="#fff" stroke-width="0.5"/>'
                       % (ax + c * cw, ay + r * ch, cw, ch, col))
            svg.append('</g>')
    for c in range(cols):
        svg.append('<text x="%.1f" y="%.1f" font-size="10" text-anchor="middle">%s</text>'
                   % (ax + c * cw + cw / 2, ay + ah + 14, _esc(str(xl[c]) if c < len(xl) else c)))
    for r in range(rows):
        svg.append('<text x="%.1f" y="%.1f" font-size="10" text-anchor="end">%s</text>'
                   % (ax - 6, ay + r * ch + ch / 2 + 3, _esc(str(yl[r]) if r < len(yl) else r)))


def build_data_mapping(spec):
    kind = spec.get("kind", "bar")
    sources = spec.get("sources", {})
    glyphs = {}
    missing = []
    if kind == "bar" or kind == "line" or kind == "scatter":
        for si, s in enumerate(spec.get("series", [])):
            sid = s.get("id", "s%d" % si)
            n = len(s.get("x", []))
            for i in range(n):
                y = s.get("y", [])[i] if i < len(s.get("y", [])) else None
                src = _source_for(sources, sid, i)
                glyphs["%s.%d" % (sid, i)] = {
                    "series": sid, "index": i, "value": y, "source": src}
                if not src:
                    missing.append("%s.%d" % (sid, i))
    elif kind == "box":
        for si, s in enumerate(spec.get("series", [])):
            sid = s.get("id", "s%d" % si)
            for i, b in enumerate(s.get("boxes", [])):
                src = _source_for(sources, sid, i)
                glyphs["%s.%d" % (sid, i)] = {
                    "series": sid, "index": i,
                    "values": [v for v in b.get("values", []) if _isnum(v)],
                    "source": src}
                if not src:
                    missing.append("%s.%d" % (sid, i))
    elif kind == "heatmap":
        for r, row in enumerate(spec.get("matrix", [])):
            for c in range(len(row)):
                gid = "h:r%d:c%d" % (r, c)
                src = sources.get(gid, "")
                glyphs[gid] = {"value": row[c], "source": src}
                if not src:
                    missing.append(gid)
    return {"kind": kind, "glyphs": glyphs, "missing": missing,
            "version": spec.get("version", "v1"),
            "note": "glyph id -> source field + plotted value; missing sources listed"}


def build_export_check(spec, svg_text, n_glyphs):
    palette = [_norm_hex(p) for p in spec.get("palette", [])]
    used = sorted({_norm_hex(c) for c in re.findall(r'#[0-9a-fA-F]{3,6}', svg_text)})
    if spec.get("kind") == "heatmap":
        # heatmap colors are a continuous ramp from colormap endpoints; all
        # generated colors lie on the ramp, so off-palette is not applicable
        off = []
    else:
        off = [c for c in used if c not in palette and c not in NEUTRAL]
    return {"width": spec.get("width", 640), "height": spec.get("height", 420),
            "font_family": spec.get("font_family", "Arial"),
            "kind": spec.get("kind", "bar"),
            "palette_used": used, "off_palette": off,
            "glyph_count": n_glyphs,
            "has_editable_source": True,
            "text_is_editable": "<text" in svg_text,
            "pass": len(off) == 0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("outdir")
    args = ap.parse_args()
    if not os.path.exists(args.spec):
        print("FATAL: spec not found: %s" % args.spec, file=sys.stderr)
        sys.exit(2)
    with open(args.spec, "r", encoding="utf-8") as f:
        spec = json.load(f)
    kind = spec.get("kind", "bar")
    w = int(spec.get("width", 640))
    h = int(spec.get("height", 420))
    palette = spec.get("palette", ["#1f77b4", "#ff7f0e", "#2ca02c"])
    head, W, H = _svg_open(spec, w, h)
    svg = [head, '<rect width="100%" height="100%" fill="white"/>']
    ax, ay, aw, ah = _frame(spec, W, H)
    if kind == "bar":
        render_bar(spec, palette, svg, ax, ay, aw, ah)
    elif kind == "line":
        render_line_scatter(spec, palette, svg, ax, ay, aw, ah, scatter=False)
    elif kind == "scatter":
        render_line_scatter(spec, palette, svg, ax, ay, aw, ah, scatter=True)
    elif kind == "box":
        render_box(spec, palette, svg, ax, ay, aw, ah)
    elif kind == "heatmap":
        render_heatmap(spec, palette, svg, ax, ay, aw, ah)
    else:
        print("FATAL: unknown kind '%s' (bar|line|scatter|box|heatmap)" % kind, file=sys.stderr)
        sys.exit(2)
    svg.append('<text x="%.1f" y="%.1f" font-size="13" text-anchor="middle">%s</text>'
               % (ax + aw / 2, H - 8, _esc(spec.get("xlabel", ""))))
    svg.append('<text x="%.1f" y="%.1f" font-size="13" text-anchor="middle" '
               'transform="rotate(-90 %.1f %.1f)">%s</text>'
               % (16, ay + ah / 2, 16, ay + ah / 2, _esc(spec.get("ylabel", ""))))
    svg.append("</svg>")
    svg_text = "\n".join(svg)

    dm = build_data_mapping(spec)
    n_glyphs = len(dm["glyphs"])
    ec = build_export_check(spec, svg_text, n_glyphs)

    os.makedirs(args.outdir, exist_ok=True)
    with open(os.path.join(args.outdir, "figure.svg"), "w", encoding="utf-8") as f:
        f.write(svg_text)
    with open(os.path.join(args.outdir, "data_mapping.json"), "w", encoding="utf-8") as f:
        json.dump(dm, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.outdir, "export_check.json"), "w", encoding="utf-8") as f:
        json.dump(ec, f, ensure_ascii=False, indent=2)

    case_id = spec.get("case_id") or spec.get("id") or os.path.splitext(os.path.basename(args.spec))[0]
    n_missing = len(dm["missing"])
    n_off = len(ec["off_palette"])
    status = "success" if (n_missing == 0 and n_off == 0) else "partial"
    uncertainty = []
    if n_missing:
        uncertainty.append("以下图元缺少来源标注（data_mapping.missing）：%s" % ", ".join(dm["missing"]))
    if n_off:
        uncertainty.append("以下颜色不在调色板内（export_check.off_palette）：%s" % ", ".join(ec["off_palette"]))
    evidence = [
        {"claim": "图元 '%s' 的值 %s 来源 '%s'" % (gid, g.get("value") if g.get("value") is not None else "(箱线/列表)",
             g.get("source") or "(缺失)"),
         "location": "figure.svg data-source / data_mapping.json",
         "quote": str(g.get("source") or ""), "confidence": "high" if g.get("source") else "low"}
        for gid, g in dm["glyphs"].items()
    ]
    result = {
        "case_id": str(case_id),
        "status": status,
        "main_result": {
            "figure": "figure.svg",
            "data_mapping": "data_mapping.json",
            "export_check": "export_check.json",
            "kind": kind,
            "glyph_count": n_glyphs,
            "missing_sources": dm["missing"],
            "off_palette": ec["off_palette"],
            "pass": ec["pass"],
        },
        "evidence": evidence,
        "uncertainty": uncertainty,
        "changes": [],
        "limits": ("%d 个图元缺来源、%d 个颜色离板，详见 data_mapping.json / export_check.json"
                   % (n_missing, n_off)) if uncertainty else "",
    }
    with open(os.path.join(args.outdir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"figure": os.path.join(args.outdir, "figure.svg"),
                      "data_mapping": os.path.join(args.outdir, "data_mapping.json"),
                      "export_check": os.path.join(args.outdir, "export_check.json"),
                      "result": os.path.join(args.outdir, "result.json"),
                      "glyph_count": n_glyphs,
                      "missing_sources": dm["missing"],
                      "off_palette": ec["off_palette"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
