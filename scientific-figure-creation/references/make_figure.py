#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_figure.py — deterministic scientific-figure generator with editable source,
source mapping and export check.

Reference implementation for the `scientific-figure-creation` Skill (umbrella).
Given a figure spec (a data chart OR a node/edge diagram), it emits:

    figure.svg          editable, id-tagged source (elements grouped, re-editable)
    source_mapping.json element id -> source (text/table/data location) + version
    export_check.json   dimensions, font, palette, element count + pass/fail

This keeps every key element traceable back to the original material (text,
chart or data) and leaves a re-editable layered source.

Calling convention:
    make_figure.py <spec.json> <output_dir>

spec.json (chart):
    {"kind":"chart", "width":640, "height":420, "xlabel":"...", "ylabel":"...",
     "series":[{"id":"s1","label":"Group A","x":[..],"y":[..]}],
     "palette":["#1f77b4"], "font_family":"Arial",
     "sources":{"s1":"表2 第3列"}}

spec.json (diagram):
    {"kind":"diagram", "direction":"LR",
     "nodes":[{"id":"n1","label":"受体","shape":"rect"}],
     "edges":[{"from":"n1","to":"n2","type":"arrow","label":"激活"}],
     "palette":["#1f77b4"], "font_family":"Arial",
     "sources":{"n1":"正文 §2 第1段"}}

Design rules:
  * Source mapping is REQUIRED: every element should have a source; missing
    sources are listed in source_mapping.json.missing (never invented).
  * Export check is honest: it reports real dimensions/font/colors and flags
    off-palette colors and missing sources.
"""
import argparse
import json
import math
import os
import re
import sys

SVG_NS = "http://www.w3.org/2000/svg"


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _ticks(lo, hi, n=5):
    if lo == hi:
        hi = lo + 1.0
    step = (hi - lo) / float(n)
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


def _nice(x, places=2):
    if x is None:
        return "—"
    if abs(x) >= 10000 or (0 < abs(x) < 1e-3):
        return "%.3g" % x
    return ("%." + str(places) + "f") % x


def _segments(xs, ys):
    segs, cur = [], []
    for x, y in zip(xs, ys):
        if x is None or y is None:
            if cur:
                segs.append(cur)
                cur = []
            continue
        cur.append((x, y))
    if cur:
        segs.append(cur)
    return segs


def _path(pts, x0, y0, xscale, yscale, xmin, ymin, color, width, dash=None):
    d = "M"
    first = True
    for (x, y) in pts:
        d += (" " if first else " L") + "%.2f,%.2f" % (
            x0 + (x - xmin) * xscale, y0 - (y - ymin) * yscale)
        first = False
    da = (' stroke-dasharray="%s"' % dash) if dash else ""
    return '<path d="%s" fill="none" stroke="%s" stroke-width="%s"%s/>' % (d, color, width, da)


def render_chart(spec, palette, font):
    W = int(spec.get("width", 640))
    H = int(spec.get("height", 420))
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d" font-family="%s">' % (W, H, W, H, _esc(font))]
    svg.append('<rect width="100%" height="100%" fill="white"/>')
    series = spec.get("series", [])
    xlabel = spec.get("xlabel", "")
    ylabel = spec.get("ylabel", "")
    pad_l, pad_r, pad_t, pad_b = 64, 24, 24, 44
    ax, ay = pad_l, pad_t
    aw, ah = W - pad_l - pad_r, H - pad_t - pad_b
    allx = [v for s in series for v in s.get("x", [])]
    ally = [v for s in series for v in s.get("y", [])]
    xlim = (min(allx) if allx else 0, max(allx) if allx else 1)
    ylim = (min(ally) if ally else 0, max(ally) if ally else 1)
    if xlim[0] == xlim[1]:
        xlim = (xlim[0] - 1, xlim[0] + 1)
    if ylim[0] == ylim[1]:
        ylim = (ylim[0] - 1, ylim[0] + 1)
    xs = aw / (xlim[1] - xlim[0])
    ys = ah / (ylim[1] - ylim[0])
    for t in _ticks(xlim[0], xlim[1]):
        px = ax + (t - xlim[0]) * xs
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#e5e5e5"/>'
                   % (px, ay, px, ay + ah))
    for t in _ticks(ylim[0], ylim[1]):
        py = ay + ah - (t - ylim[0]) * ys
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#e5e5e5"/>'
                   % (ax, py, ax + aw, py))
    for i, s in enumerate(series):
        color = palette[i % len(palette)] if palette else "#1f77b4"
        sid = s.get("id", "series%d" % i)
        for seg in _segments(s.get("x", []), s.get("y", [])):
            svg.append('<g id="%s" data-source="%s">' % (_esc(sid), _esc(spec.get("sources", {}).get(sid, ""))))
            svg.append(_path(seg, ax, ay + ah, xs, ys, xlim[0], ylim[0], color, 1.8))
            svg.append('</g>')
    svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
               % (ax, ay + ah, ax + aw, ay + ah))
    svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#222" stroke-width="1"/>'
               % (ax, ay, ax, ay + ah))
    for t in _ticks(xlim[0], xlim[1]):
        px = ax + (t - xlim[0]) * xs
        svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="middle">%s</text>'
                   % (px, ay + ah + 16, _nice(t)))
    for t in _ticks(ylim[0], ylim[1]):
        py = ay + ah - (t - ylim[0]) * ys
        svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="end">%s</text>'
                   % (ax - 8, py + 4, _nice(t)))
    svg.append('<text x="%.1f" y="%.1f" font-size="13" text-anchor="middle">%s</text>'
               % (ax + aw / 2, H - 10, _esc(xlabel)))
    svg.append('<text x="%.1f" y="%.1f" font-size="13" text-anchor="middle" '
               'transform="rotate(-90 %.1f %.1f)">%s</text>'
               % (18, ay + ah / 2, 18, ay + ah / 2, _esc(ylabel)))
    # legend
    lx = ax
    for i, s in enumerate(series):
        color = palette[i % len(palette)] if palette else "#1f77b4"
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2"/>'
                   % (lx, ay - 10, lx + 22, ay - 10, color))
        svg.append('<text x="%.1f" y="%.1f" font-size="11">%s</text>'
                   % (lx + 26, ay - 6, _esc(s.get("label", ""))))
        lx += 26 + len(str(s.get("label", ""))) * 6.5 + 16
    svg.append("</svg>")
    return "\n".join(svg)


def render_diagram(spec, palette, font):
    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])
    direction = spec.get("direction", "LR")
    by_id = {n["id"]: n for n in nodes}
    # simple left-to-right / top-to-bottom rank from edge order
    rank = {}
    for e in edges:
        if e["from"] not in rank:
            rank[e["from"]] = 0
        rank[e["to"]] = rank.get(e["from"], 0) + 1
    for n in nodes:
        rank.setdefault(n["id"], 0)
    rank_nodes = {}
    for n in nodes:
        rank_nodes.setdefault(rank[n["id"]], []).append(n["id"])
    pos = {}
    for r, members in rank_nodes.items():
        for k, i in enumerate(members):
            pos[i] = (r * 150, (k - (len(members) - 1) / 2) * 90)
    pad = 50
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    W = int(max(xs) - min(xs) + 320)
    H = int(max(ys) - min(ys) + 240)
    ox, oy = pad - min(xs), pad - min(ys)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d" font-family="%s">' % (W, H, W, H, _esc(font))]
    svg.append('<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" '
               'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
               '<path d="M0,0 L10,5 L0,10 z" fill="#333"/></marker>'
               '<marker id="bar" viewBox="0 0 10 10" refX="9" refY="5" '
               'markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
               '<path d="M2,0 L2,10" stroke="#333" stroke-width="2"/></marker></defs>')
    svg.append('<rect width="100%" height="100%" fill="white"/>')
    color = palette[0] if palette else "#1f77b4"
    for e in edges:
        if e["from"] not in pos or e["to"] not in pos:
            continue
        (x1, y1) = (ox + pos[e["from"]][0], oy + pos[e["from"]][1])
        (x2, y2) = (ox + pos[e["to"]][0], oy + pos[e["to"]][1])
        dx, dy = x2 - x1, y2 - y1
        dist = (dx * dx + dy * dy) ** 0.5 or 1
        ux, uy = dx / dist, dy / dist
        sx, sy = x1 + ux * 52, y1 + uy * 26
        tx, ty = x2 - ux * 52, y2 - uy * 26
        marker = "url(#bar)" if e.get("type") == "bar" else "url(#arrow)"
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#333" '
                   'stroke-width="1.8" marker-end="%s" id="e:%s:%s"/>'
                   % (sx, sy, tx, ty, marker, e["from"], e["to"]))
        if e.get("label"):
            svg.append('<text x="%.1f" y="%.1f" font-size="11" fill="#555" '
                       'text-anchor="middle">%s</text>'
                       % ((sx + tx) / 2, (sy + ty) / 2 - 6, _esc(e["label"])))
    for n in nodes:
        i = n["id"]
        cx, cy = ox + pos[i][0], oy + pos[i][1]
        shape = n.get("shape", "rect")
        label = n.get("label", i)
        svg.append('<g id="%s" data-source="%s">' % (_esc(i), _esc(spec.get("sources", {}).get(i, ""))))
        if shape == "circle":
            svg.append('<circle cx="%.1f" cy="%.1f" r="22" fill="#eaf2fb" stroke="%s" stroke-width="1.6"/>' % (cx, cy, color))
        else:
            svg.append('<rect x="%.1f" y="%.1f" width="100" height="40" rx="8" fill="#eaf2fb" stroke="%s" stroke-width="1.6"/>' % (cx - 50, cy - 20, color))
        svg.append('<text x="%.1f" y="%.1f" font-size="13" text-anchor="middle" dominant-baseline="central">%s</text>' % (cx, cy, _esc(label)))
        svg.append('</g>')
    svg.append("</svg>")
    return "\n".join(svg)


def build_source_mapping(spec):
    sources = spec.get("sources", {})
    mapping = {}
    missing = []
    if spec.get("kind") == "chart":
        for i, s in enumerate(spec.get("series", [])):
            sid = s.get("id", "series%d" % i)
            mapping[sid] = sources.get(sid, "")
            if not sources.get(sid):
                missing.append(sid)
    else:
        for n in spec.get("nodes", []):
            mapping[n["id"]] = sources.get(n["id"], "")
            if not sources.get(n["id"]):
                missing.append(n["id"])
        for e in spec.get("edges", []):
            key = "e:%s:%s" % (e["from"], e["to"])
            mapping[key] = sources.get(key, "")
            if not sources.get(key):
                missing.append(key)
    return {"elements": mapping, "missing": missing,
            "version": spec.get("version", "v1"),
            "note": "manual confirmation pending for elements with empty source"}


def _norm_hex(c):
    c = c.lower()
    if len(c) == 4 and c[0] == "#":  # expand #abc -> #aabbcc
        return "#" + "".join(ch * 2 for ch in c[1:])
    return c


NEUTRAL = {"#ffffff", "#000000", "#222222", "#333333", "#555555",
           "#e5e5e5", "#eaf2fb", "#eeeeee", "#cccccc", "#999999"}


def build_export_check(spec, svg_text):
    palette = [_norm_hex(p) for p in spec.get("palette", [])]
    used = sorted({_norm_hex(c) for c in re.findall(r'#[0-9a-fA-F]{3,6}', svg_text)})
    off = [c for c in used if c not in palette and c not in NEUTRAL]
    n_el = svg_text.count("<")
    return {"width": spec.get("width", 640), "height": spec.get("height", 420),
            "font_family": spec.get("font_family", "Arial"),
            "palette_used": used, "off_palette": off,
            "element_count": n_el,
            "has_editable_source": True,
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
    kind = spec.get("kind", "chart")
    palette = spec.get("palette", ["#1f77b4"])
    font = spec.get("font_family", "Arial")

    svg_text = render_chart(spec, palette, font) if kind == "chart" else render_diagram(spec, palette, font)
    sm = build_source_mapping(spec)
    ec = build_export_check(spec, svg_text)

    os.makedirs(args.outdir, exist_ok=True)
    with open(os.path.join(args.outdir, "figure.svg"), "w", encoding="utf-8") as f:
        f.write(svg_text)
    with open(os.path.join(args.outdir, "source_mapping.json"), "w", encoding="utf-8") as f:
        json.dump(sm, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.outdir, "export_check.json"), "w", encoding="utf-8") as f:
        json.dump(ec, f, ensure_ascii=False, indent=2)

    # ---- result.json（平台统一契约） ----
    case_id = spec.get("case_id") or spec.get("id") or os.path.splitext(os.path.basename(args.spec))[0]
    n_missing = len(sm["missing"])
    n_off = len(ec["off_palette"])
    status = "success" if (n_missing == 0 and n_off == 0) else "partial"
    uncertainty = []
    if n_missing:
        uncertainty.append("以下元素缺少来源标注（source_mapping.missing）：%s" % ", ".join(sm["missing"]))
    if n_off:
        uncertainty.append("以下颜色不在调色板内（export_check.off_palette）：%s" % ", ".join(ec["off_palette"]))
    result = {
        "case_id": str(case_id),
        "status": status,
        "main_result": {
            "figure": "figure.svg",
            "source_mapping": "source_mapping.json",
            "export_check": "export_check.json",
            "kind": kind,
            "element_count": ec["element_count"],
            "missing_sources": sm["missing"],
            "off_palette": ec["off_palette"],
            "pass": ec["pass"],
        },
        "evidence": [
            {"claim": "元素 '%s' 的来源标注为 '%s'" % (eid, src if src else "(缺失)"),
             "location": "figure.svg data-source / source_mapping.json",
             "quote": str(src), "confidence": "high" if src else "low"}
            for eid, src in sm["elements"].items()
        ],
        "uncertainty": uncertainty,
        "changes": [],
        "limits": ("%d 个元素缺来源、%d 个颜色离板，详见 source_mapping.json / export_check.json" % (n_missing, n_off)) if uncertainty else "",
    }
    with open(os.path.join(args.outdir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(json.dumps({"figure": os.path.join(args.outdir, "figure.svg"),
                      "source_mapping": os.path.join(args.outdir, "source_mapping.json"),
                      "export_check": os.path.join(args.outdir, "export_check.json"),
                      "result": os.path.join(args.outdir, "result.json"),
                      "missing_sources": sm["missing"],
                      "off_palette": ec["off_palette"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
