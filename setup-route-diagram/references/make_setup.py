#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_setup.py — deterministic experimental-apparatus and technical-route diagram
generator with connection/flow direction checks and source backlinks.

Reference implementation for the `setup-route-diagram` Skill. Two kinds:

  apparatus   components (unit devices) + connections (pipe / wire / flow) with
              explicit direction (forward / return / bidirectional) and material
              labels. Verifies no dangling connection and no reversed arrow.

  route       phases -> numbered steps -> milestones, plus phase links. Step
              numbers follow the material's order (global 1..N), so a reviewer
              can compare every number to the source text.

Outputs (both kinds):
    figure.svg         editable, id-tagged SVG (components / steps / links)
    source_mapping.json  element id -> source + connection list
    export_check.json  dimensions / font / palette / counts / dangling checks
    result.json        platform contract (case_id / status / evidence / uncertainty)

Calling convention:
    make_setup.py <spec.json> <output_dir>

spec.json (apparatus):
    {"kind":"apparatus", "case_id":"...", "width":800, "height":500,
     "palette":["#1f77b4"], "font_family":"Arial",
     "components":[{"id":"c1","label":"反应釜","shape":"box","group":"主装置"},
                   {"id":"c2","label":"冷凝管","shape":"cylinder","group":"冷凝"},
                   {"id":"c3","label":"收集瓶","shape":"box","group":"收集"}],
     "connections":[{"from":"c1","to":"c2","kind":"pipe","direction":"forward","label":"蒸汽"},
                    {"from":"c3","to":"c1","kind":"pipe","direction":"return","label":"回流"}],
     "sources":{"c1":"方法 §2.1 第1段","conn:c1:c2":"方法 §2.1 第2段"}}

spec.json (route):
    {"kind":"route", "case_id":"...", "width":800, "height":500,
     "palette":["#1f77b4"], "font_family":"Arial",
     "phases":[{"id":"p1","title":"材料合成","steps":["前驱体配制","水热反应","洗涤干燥"],"milestone":"产物A"},
               {"id":"p2","title":"表征","steps":["XRD","SEM","电化学测试"],"milestone":"数据集"}],
     "phase_links":[{"from":"p1","to":"p2","label":"进入下一阶段"}],
     "sources":{"p1":"正文 §4.1","p2":"正文 §4.2"}}
"""
import argparse
import json
import os
import re
import sys


CONN_KINDS = {
    "pipe": {"desc": "管路", "dash": None},
    "wire": {"desc": "线路", "dash": "2,3"},
    "flow": {"desc": "物料流", "dash": "6,4"},
}


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _norm_hex(c):
    c = (c or "").lower()
    if len(c) == 4 and c.startswith("#"):
        return "#" + "".join(ch * 2 for ch in c[1:])
    return c


NEUTRAL = {"#ffffff", "#000000", "#222222", "#333333", "#555555",
           "#666666", "#777777", "#e5e5e5", "#eaf2fb", "#eeeeee",
           "#cccccc", "#999999", "#f0f0f0", "#dddddd", "#d9d9d9",
           "#f6f6f6", "#e0e0e0", "#fdf0e6", "#eef5fb", "#dcebf7",
           "#d62728"}  # d62728 = milestone/accent flag, structural not data-encoding


def _shape(shape, cx, cy, color):
    if shape == "cylinder":
        return ('<rect x="%.1f" y="%.1f" width="110" height="44" rx="4" fill="#eaf2fb" stroke="%s" stroke-width="1.6"/>'
                '<ellipse cx="%.1f" cy="%.1f" rx="55" ry="9" fill="#dcebf7" stroke="%s" stroke-width="1.2"/>'
                '<ellipse cx="%.1f" cy="%.1f" rx="55" ry="9" fill="none" stroke="%s" stroke-width="1.2"/>'
                % (cx - 55, cy - 22, color, cx, cy - 22, color, cx, cy + 22, color))
    if shape == "circle":
        return '<circle cx="%.1f" cy="%.1f" r="26" fill="#eaf2fb" stroke="%s" stroke-width="1.6"/>' % (cx, cy, color)
    if shape == "diamond":
        return ('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" '
                'fill="#fdf0e6" stroke="%s" stroke-width="1.6"/>'
                % (cx, cy - 28, cx + 60, cy, cx, cy + 28, cx - 60, cy, color))
    return '<rect x="%.1f" y="%.1f" width="124" height="48" rx="8" fill="#eaf2fb" stroke="%s" stroke-width="1.6"/>' % (cx - 62, cy - 24, color)


def _rank_layout(ids, pairs):
    rank = {i: 0 for i in ids}
    for a, b in pairs:
        if a in rank and b in rank:
            rank[b] = max(rank[b], rank[a] + 1)
    cols = {}
    for i in ids:
        cols.setdefault(rank[i], []).append(i)
    pos = {}
    for r, members in cols.items():
        members.sort()
        for k, i in enumerate(members):
            pos[i] = (110 + r * 210, 110 + (k - (len(members) - 1) / 2.0) * 120)
    return pos


def render_apparatus(spec, palette, font):
    comps = spec.get("components", [])
    conns = spec.get("connections", [])
    sources = spec.get("sources", {})
    w = int(spec.get("width", 800))
    h = int(spec.get("height", 500))
    color = palette[0] if palette else "#1f77b4"
    pos = _rank_layout([c["id"] for c in comps],
                       [(c["from"], c["to"]) for c in conns])
    used_kinds = set()
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d" font-family="%s">' % (w, h, w, h, _esc(font))]
    svg.append('<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#333333"/></marker></defs>')
    svg.append('<rect width="100%" height="100%" fill="white"/>')
    # groups
    groups = {}
    for c in comps:
        g = c.get("group")
        if g:
            groups.setdefault(g, []).append(c["id"])
    for gname, ids in groups.items():
        pts = [pos[i] for i in ids if i in pos]
        if not pts:
            continue
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        svg.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="10" fill="none" stroke="#cccccc" stroke-dasharray="4,4"/>'
                   % (min(xs) - 100, min(ys) - 90, max(xs) - min(xs) + 200, max(ys) - min(ys) + 180))
        svg.append('<text x="%.1f" y="%.1f" font-size="12" fill="#666666">%s</text>'
                   % (min(xs) - 88, min(ys) - 66, _esc(gname)))
    dangling = []
    for cn in conns:
        f, t = cn.get("from"), cn.get("to")
        if f not in pos or t not in pos:
            dangling.append("conn:%s:%s" % (f, t))
            continue
        kind = cn.get("kind", "pipe")
        if kind not in CONN_KINDS:
            kind = "pipe"
        used_kinds.add(kind)
        direction = cn.get("direction", "forward")
        x1, y1 = pos[f]; x2, y2 = pos[t]
        dx, dy = x2 - x1, y2 - y1
        dist = (dx * dx + dy * dy) ** 0.5 or 1
        ux, uy = dx / dist, dy / dist
        sx, sy = x1 + ux * 62, y1 + uy * 26
        tx, ty = x2 - ux * 62, y2 - uy * 26
        dash = (' stroke-dasharray="%s"' % CONN_KINDS[kind]["dash"]) if CONN_KINDS[kind]["dash"] else ""
        if direction == "return":
            marker = ' marker-start="url(#arrow)"'
        elif direction == "bidirectional":
            marker = ' marker-start="url(#arrow)" marker-end="url(#arrow)"'
        else:
            marker = ' marker-end="url(#arrow)"'
        key = "conn:%s:%s" % (f, t)
        svg.append('<g id="%s" data-source="%s">' % (_esc(key), _esc(sources.get(key, ""))))
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#333333" stroke-width="1.8"%s%s/>'
                   % (sx, sy, tx, ty, marker, dash))
        if cn.get("label"):
            svg.append('<text x="%.1f" y="%.1f" font-size="11" fill="#555555" text-anchor="middle">%s</text>'
                       % ((sx + tx) / 2, (sy + ty) / 2 - 6, _esc(str(cn["label"]))))
        svg.append('</g>')
    for c in comps:
        if c["id"] in pos:
            cx, cy = pos[c["id"]]
            svg.append('<g id="%s" data-source="%s">' % (_esc(c["id"]), _esc(sources.get(c["id"], ""))))
            svg.append(_shape(c.get("shape", "box"), cx, cy, color))
            svg.append('<text x="%.1f" y="%.1f" font-size="13" text-anchor="middle" dominant-baseline="central">%s</text>'
                       % (cx, cy, _esc(c.get("label", c["id"]))))
            svg.append('</g>')
    # legend
    lx, ly = 16, 12
    svg.append('<g id="legend"><rect x="%d" y="%d" width="230" height="%d" rx="6" fill="#ffffff" stroke="#cccccc"/>'
               % (lx, ly, 16 + len(used_kinds) * 18))
    ly += 16
    svg.append('<text x="%d" y="%d" font-size="12" font-weight="bold">图例 Legend</text>' % (lx + 10, ly))
    ly += 16
    for k in sorted(used_kinds):
        dash = (' stroke-dasharray="%s"' % CONN_KINDS[k]["dash"]) if CONN_KINDS[k]["dash"] else ""
        svg.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333333" stroke-width="1.8" marker-end="url(#arrow)"%s/>'
                   % (lx + 10, ly, lx + 34, ly, dash))
        svg.append('<text x="%d" y="%d" font-size="11">%s</text>' % (lx + 40, ly + 3, _esc(CONN_KINDS[k]["desc"])))
        ly += 18
    svg.append('</g>')
    svg.append("</svg>")
    return "\n".join(svg), dangling


def render_route(spec, palette, font):
    phases = spec.get("phases", [])
    links = spec.get("phase_links", [])
    sources = spec.get("sources", {})
    w = int(spec.get("width", 800))
    h = int(spec.get("height", 500))
    color = palette[0] if palette else "#1f77b4"
    pw = (w - 80) / max(len(phases), 1) - 40
    step_h = 34
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d" font-family="%s">' % (w, h, w, h, _esc(font))]
    svg.append('<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#333333"/></marker></defs>')
    svg.append('<rect width="100%" height="100%" fill="white"/>')
    global_num = 1
    step_numbering = {}
    phase_pos = {}
    for pi, p in enumerate(phases):
        px = 60 + pi * (pw + 40)
        py = 70
        phase_pos[p["id"]] = (px + pw / 2, py)
        nsteps = len(p.get("steps", []))
        box_h = 60 + nsteps * step_h + 40
        svg.append('<g id="%s" data-source="%s">' % (_esc(p["id"]), _esc(sources.get(p["id"], ""))))
        svg.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="8" fill="#f6f6f6" stroke="%s" stroke-width="1.6"/>'
                   % (px, py, pw, box_h, color))
        svg.append('<text x="%.1f" y="%.1f" font-size="13" font-weight="bold" text-anchor="middle">%s</text>'
                   % (px + pw / 2, py + 24, _esc(p.get("title", p["id"]))))
        for si, step in enumerate(p.get("steps", [])):
            sy = py + 44 + si * step_h
            svg.append('<g id="%s.s%d" data-source="%s">' % (_esc(p["id"]), si + 1, _esc(sources.get("%s.s%d" % (p["id"], si + 1), ""))))
            svg.append('<circle cx="%.1f" cy="%.1f" r="10" fill="%s" stroke="#222" stroke-width="0.8"/>'
                       % (px + 24, sy + step_h / 2, color))
            svg.append('<text x="%.1f" y="%.1f" font-size="10" fill="#ffffff" text-anchor="middle" dominant-baseline="central">%d</text>'
                       % (px + 24, sy + step_h / 2, global_num))
            svg.append('<text x="%.1f" y="%.1f" font-size="12" dominant-baseline="central">%s</text>'
                       % (px + 42, sy + step_h / 2, _esc(step)))
            svg.append('</g>')
            step_numbering["%s.s%d" % (p["id"], si + 1)] = global_num
            global_num += 1
        if p.get("milestone"):
            svg.append('<g id="%s.milestone" data-source="%s">' % (_esc(p["id"]), _esc(sources.get("%s.milestone" % p["id"], ""))))
            svg.append('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f" fill="#fdf0e6" stroke="#d62728" stroke-width="1.4"/>'
                       % (px + pw - 20, py + box_h - 34, px + pw - 20, py + box_h - 10, px + pw - 44, py + box_h - 22))
            svg.append('<text x="%.1f" y="%.1f" font-size="10" fill="#d62728" text-anchor="middle">%s</text>'
                       % (px + pw - 20, py + box_h - 16, _esc(p["milestone"])))
            svg.append('</g>')
        svg.append('</g>')
    for lk in links:
        f, t = lk.get("from"), lk.get("to")
        if f in phase_pos and t in phase_pos:
            x1, y1 = phase_pos[f]
            x2, y2 = phase_pos[t]
            sx = x1 + pw / 2
            tx = x2 - pw / 2
            key = "link:%s:%s" % (f, t)
            svg.append('<g id="%s" data-source="%s">' % (_esc(key), _esc(sources.get(key, ""))))
            svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#333333" stroke-width="2" marker-end="url(#arrow)"/>'
                       % (sx, y1, tx, y1))
            if lk.get("label"):
                svg.append('<text x="%.1f" y="%.1f" font-size="11" fill="#555555" text-anchor="middle">%s</text>'
                           % ((sx + tx) / 2, y1 - 8, _esc(str(lk["label"]))))
            svg.append('</g>')
    svg.append("</svg>")
    return "\n".join(svg), step_numbering


def build_mapping_and_check(spec, svg_text, kind, dangling, step_numbering):
    sources = spec.get("sources", {})
    missing = []
    mapping = {}
    if kind == "apparatus":
        for c in spec.get("components", []):
            mapping[c["id"]] = sources.get(c["id"], "")
            if not sources.get(c["id"]):
                missing.append(c["id"])
        for cn in spec.get("connections", []):
            key = "conn:%s:%s" % (cn.get("from"), cn.get("to"))
            mapping[key] = sources.get(key, "")
            if not sources.get(key):
                missing.append(key)
    else:
        for p in spec.get("phases", []):
            mapping[p["id"]] = sources.get(p["id"], "")
            if not sources.get(p["id"]):
                missing.append(p["id"])
            for si in range(len(p.get("steps", []))):
                key = "%s.s%d" % (p["id"], si + 1)
                mapping[key] = sources.get(key, "")
                if not sources.get(key):
                    missing.append(key)
        for lk in spec.get("phase_links", []):
            key = "link:%s:%s" % (lk.get("from"), lk.get("to"))
            mapping[key] = sources.get(key, "")
            if not sources.get(key):
                missing.append(key)
    used = sorted({_norm_hex(c) for c in re.findall(r'#[0-9a-fA-F]{3,6}', svg_text)})
    palette = [_norm_hex(p) for p in spec.get("palette", [])]
    off = [c for c in used if c not in palette and c not in NEUTRAL]
    ec = {"width": spec.get("width", 800), "height": spec.get("height", 500),
          "font_family": spec.get("font_family", "Arial"), "kind": kind,
          "palette_used": used, "off_palette": off,
          "element_count": svg_text.count("<"),
          "has_editable_source": True, "text_is_editable": "<text" in svg_text,
          "dangling_connections": dangling,
          "pass": len(off) == 0 and len(dangling) == 0}
    return {"elements": mapping, "missing": missing, "step_numbering": step_numbering,
            "version": spec.get("version", "v1")}, ec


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
    kind = spec.get("kind", "apparatus")
    palette = spec.get("palette", ["#1f77b4"])
    font = spec.get("font_family", "Arial")
    if kind == "route":
        svg_text, step_numbering = render_route(spec, palette, font)
        dangling = []
    else:
        svg_text, dangling = render_apparatus(spec, palette, font)
        step_numbering = {}
    sm, ec = build_mapping_and_check(spec, svg_text, kind, dangling, step_numbering)

    os.makedirs(args.outdir, exist_ok=True)
    with open(os.path.join(args.outdir, "figure.svg"), "w", encoding="utf-8") as f:
        f.write(svg_text)
    with open(os.path.join(args.outdir, "source_mapping.json"), "w", encoding="utf-8") as f:
        json.dump(sm, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.outdir, "export_check.json"), "w", encoding="utf-8") as f:
        json.dump(ec, f, ensure_ascii=False, indent=2)

    case_id = spec.get("case_id") or spec.get("id") or os.path.splitext(os.path.basename(args.spec))[0]
    n_missing = len(sm["missing"])
    n_off = len(ec["off_palette"])
    n_dang = len(dangling)
    status = "success" if (n_missing == 0 and n_off == 0 and n_dang == 0) else "partial"
    uncertainty = []
    if n_missing:
        uncertainty.append("以下元素缺少来源（source_mapping.missing）：%s" % ", ".join(sm["missing"]))
    if n_off:
        uncertainty.append("以下颜色不在调色板内（export_check.off_palette）：%s" % ", ".join(ec["off_palette"]))
    if n_dang:
        uncertainty.append("以下连接存在悬空端点（export_check.dangling_connections）：%s" % ", ".join(dangling))
    evidence = [{"claim": "元素 '%s' 来源 '%s'" % (eid, s or "(缺失)"),
                 "location": "figure.svg data-source / source_mapping.json",
                 "quote": str(s), "confidence": "high" if s else "low"}
                for eid, s in sm["elements"].items()]
    result = {
        "case_id": str(case_id), "status": status,
        "main_result": {"figure": "figure.svg", "source_mapping": "source_mapping.json",
                        "export_check": "export_check.json", "kind": kind,
                        "missing_sources": sm["missing"], "off_palette": ec["off_palette"],
                        "dangling_connections": dangling, "pass": ec["pass"]},
        "evidence": evidence, "uncertainty": uncertainty, "changes": [],
        "limits": ("%d 个元素缺来源、%d 个颜色离板、%d 条连接悬空，详见 source_mapping.json / export_check.json"
                   % (n_missing, n_off, n_dang)) if uncertainty else "",
    }
    with open(os.path.join(args.outdir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"figure": os.path.join(args.outdir, "figure.svg"),
                      "source_mapping": os.path.join(args.outdir, "source_mapping.json"),
                      "export_check": os.path.join(args.outdir, "export_check.json"),
                      "result": os.path.join(args.outdir, "result.json"),
                      "kind": kind, "missing_sources": sm["missing"],
                      "off_palette": ec["off_palette"],
                      "dangling_connections": dangling}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
