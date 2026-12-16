#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_pathway.py — deterministic biological mechanism / pathway diagram generator
with explicit interaction semantics, compartment-aware layout and source backlinks.

Reference implementation for the `pathway-diagram` Skill. Given a pathway spec,
it emits:

    figure.svg         editable, id-tagged SVG (nodes + edges + auto legend)
    relation_map.json  node id / edge id -> kind, type, source + evidence
    export_check.json  dimensions / font / palette / element count / pass
    result.json        platform contract (case_id / status / evidence / uncertainty)

Interaction semantics are explicit and distinct:
    activation      -> filled arrowhead
    inhibition      -> T-bar head
    binding         -> plain line (no arrowhead)
    modification    -> arrowhead + modification label (P / Ub / Me / Ac ...)
    transport       -> dashed arrowhead
    unknown         -> dotted gray line + "?", flagged in relation_map (never silent)

Nodes carry a kind (gene / protein / complex / cell / metabolite) and a compartment
(extracellular / membrane / cytoplasm / nucleus). Layout stacks compartments
top-to-bottom so receptor -> intracellular -> nuclear direction is conveyed by
position, not just by arrows. Every node and edge carries data-source back to the
original material; missing sources are reported, never invented.

Calling convention:
    make_pathway.py <spec.json> <output_dir>

spec.json:
    {"case_id":"...", "title":"...", "width":800, "height":560,
     "font_family":"Arial",
     "compartments":[{"id":"mem","label":"Membrane"},{"id":"cyto","label":"Cytoplasm"},
                     {"id":"nuc","label":"Nucleus"}],
     "nodes":[{"id":"n1","label":"EGFR","kind":"protein","compartment":"mem"},
              {"id":"n2","label":"RAS","kind":"protein","compartment":"cyto"},
              {"id":"n3","label":"ERK","kind":"protein","compartment":"cyto"},
              {"id":"n4","label":"MYC","kind":"gene","compartment":"nuc"}],
     "edges":[{"from":"n1","to":"n2","type":"activation","label":"phosphorylates",
               "evidence":"high"},
              {"from":"n3","to":"n4","type":"activation","label":"","evidence":"medium"}],
     "palette":["#1f77b4"],
     "sources":{"n1":"正文 §2.1 第1段","e:n1:n2":"正文 §2.1 第2段"}}
"""
import argparse
import json
import os
import re
import sys


EDGE_TYPES = {
    "activation":   {"desc": "激活",   "marker": "arrow", "dash": None},
    "inhibition":   {"desc": "抑制",   "marker": "bar",   "dash": None},
    "binding":      {"desc": "结合",   "marker": None,    "dash": None},
    "modification": {"desc": "修饰",   "marker": "arrow", "dash": None},
    "transport":    {"desc": "转运",   "marker": "arrow", "dash": "6,4"},
    "unknown":      {"desc": "未明确", "marker": "dot",   "dash": "2,4"},
}

NODE_KINDS = {
    "gene":      {"desc": "基因", "shape": "ellipse", "italic": True},
    "protein":   {"desc": "蛋白", "shape": "rect",    "italic": False},
    "complex":   {"desc": "复合物", "shape": "rect",   "italic": False, "bold_border": True},
    "cell":      {"desc": "细胞", "shape": "circle",  "italic": False},
    "metabolite":{"desc": "代谢物", "shape": "diamond", "italic": False},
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
           "#f6f6f6", "#e0e0e0", "#fdf0e6"}


def _layout(spec):
    """Deterministic compartment-stacked layout. Returns {node_id: (cx, cy)}."""
    comps = spec.get("compartments", [])
    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])
    if not comps:
        comps = [{"id": n.get("compartment", "default"), "label": n.get("compartment", "")}
                 for n in nodes]
        seen = []
        comps = [c for c in comps if not (c["id"] in seen or seen.append(c["id"]))]
    comp_by_node = {n["id"]: n.get("compartment", comps[0]["id"] if comps else "default")
                    for n in nodes}
    # simple topological rank from edge order
    rank = {n["id"]: 0 for n in nodes}
    for e in edges:
        if e["from"] in rank and e["to"] in rank:
            rank[e["to"]] = max(rank[e["to"]], rank[e["from"]] + 1)
    pos = {}
    band_h = 120
    pad_top = 70
    for ci, comp in enumerate(comps):
        members = [n for n in nodes if comp_by_node[n["id"]] == comp["id"]]
        members.sort(key=lambda n: (rank[n["id"]], n["id"]))
        cy = pad_top + ci * band_h + band_h / 2
        if not members:
            continue
        span = 200
        x0 = 110 + (len(members) - 1) * span / 2.0
        for k, n in enumerate(members):
            pos[n["id"]] = (x0 + span * (k - (len(members) - 1) / 2.0), cy)
    return pos, comps


def _node_svg(n, cx, cy, color):
    kind = n.get("kind", "protein")
    kd = NODE_KINDS.get(kind, NODE_KINDS["protein"])
    label = n.get("label", n.get("id"))
    italic = ' font-style="italic"' if kd.get("italic") else ""
    stroke_w = 2.2 if kd.get("bold_border") else 1.6
    gid = n.get("id")
    src = n.get("data-source", "")
    out = ['<g id="%s" data-source="%s">' % (_esc(gid), _esc(src))]
    shape = kd["shape"]
    if shape == "ellipse":
        out.append('<ellipse cx="%.1f" cy="%.1f" rx="52" ry="22" fill="#eaf2fb" stroke="%s" stroke-width="%s"/>'
                   % (cx, cy, color, stroke_w))
    elif shape == "circle":
        out.append('<circle cx="%.1f" cy="%.1f" r="24" fill="#eaf2fb" stroke="%s" stroke-width="%s"/>'
                   % (cx, cy, color, stroke_w))
    elif shape == "diamond":
        out.append('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" '
                   'fill="#fdf0e6" stroke="%s" stroke-width="%s"/>'
                   % (cx, cy - 22, cx + 50, cy, cx, cy + 22, cx - 50, cy, color, stroke_w))
    else:
        out.append('<rect x="%.1f" y="%.1f" width="104" height="40" rx="8" fill="#eaf2fb" stroke="%s" stroke-width="%s"/>'
                   % (cx - 52, cy - 20, color, stroke_w))
    out.append('<text x="%.1f" y="%.1f" font-size="13" text-anchor="middle" dominant-baseline="central"%s>%s</text>'
               % (cx, cy, italic, _esc(label)))
    out.append('</g>')
    return "\n".join(out)


def _edge_svg(e, p1, p2, used_types):
    etype = e.get("type", "unknown")
    if etype not in EDGE_TYPES:
        etype = "unknown"
    used_types.add(etype)
    cfg = EDGE_TYPES[etype]
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    dist = (dx * dx + dy * dy) ** 0.5 or 1
    ux, uy = dx / dist, dy / dist
    # node half-extent estimate for trimming
    sx, sy = x1 + ux * 52, y1 + uy * 24
    tx, ty = x2 - ux * 52, y2 - uy * 24
    color = "#333333"
    if etype == "unknown":
        color = "#999999"
    marker = ""
    if cfg["marker"] == "arrow":
        marker = ' marker-end="url(#arrow)"'
    elif cfg["marker"] == "bar":
        marker = ' marker-end="url(#bar)"'
    elif cfg["marker"] == "dot":
        marker = ' marker-end="url(#dot)"'
    dash = (' stroke-dasharray="%s"' % cfg["dash"]) if cfg["dash"] else ""
    eid = "e:%s:%s" % (e["from"], e["to"])
    src = e.get("data-source", "")
    out = ['<g id="%s" data-source="%s">' % (_esc(eid), _esc(src))]
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.8"%s%s/>'
               % (sx, sy, tx, ty, color, marker, dash))
    label = e.get("label", "")
    if etype == "unknown":
        label = label or "?"
    if label:
        out.append('<text x="%.1f" y="%.1f" font-size="11" fill="#555555" text-anchor="middle">%s</text>'
                   % ((sx + tx) / 2, (sy + ty) / 2 - 6, _esc(str(label))))
    out.append('</g>')
    return "\n".join(out)


def _legend_svg(used_types, used_kinds, x, y):
    out = ['<g id="legend">']
    lx, ly = x, y
    out.append('<rect x="%.1f" y="%.1f" width="260" height="%d" rx="6" fill="#ffffff" stroke="#cccccc"/>'
               % (lx, ly, 16 + len(used_types) * 18 + len(used_kinds) * 18))
    row = ly + 16
    out.append('<text x="%.1f" y="%.1f" font-size="12" font-weight="bold">图例 Legend</text>'
               % (lx + 10, row))
    row += 16
    for t in sorted(used_types):
        cfg = EDGE_TYPES[t]
        out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#333333" stroke-width="1.8"%s%s/>'
                   % (lx + 10, row, lx + 34, row,
                      (' marker-end="url(#%s)"' % cfg["marker"]) if cfg["marker"] in ("arrow", "bar", "dot") else "",
                      (' stroke-dasharray="%s"' % cfg["dash"]) if cfg["dash"] else ""))
        out.append('<text x="%.1f" y="%.1f" font-size="11">%s</text>' % (lx + 40, row + 3, _esc(cfg["desc"])))
        row += 18
    for k in sorted(used_kinds):
        kd = NODE_KINDS.get(k, NODE_KINDS["protein"])
        out.append('<text x="%.1f" y="%.1f" font-size="11">□ %s</text>' % (lx + 10, row + 3, _esc(kd["desc"])))
        row += 18
    out.append('</g>')
    return "\n".join(out)


def build_relation_map(spec, used_types):
    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])
    sources = spec.get("sources", {})
    mapping = {}
    missing = []
    unknown = []
    for n in nodes:
        nid = n["id"]
        src = sources.get(nid, "")
        mapping[nid] = {"kind": n.get("kind", "protein"),
                        "compartment": n.get("compartment", ""),
                        "source": src}
        if not src:
            missing.append(nid)
    for e in edges:
        etype = e.get("type", "unknown")
        if etype not in EDGE_TYPES:
            etype = "unknown"
            unknown.append("e:%s:%s" % (e["from"], e["to"]))
        key = "e:%s:%s" % (e["from"], e["to"])
        src = sources.get(key, "")
        mapping[key] = {"type": etype,
                        "label": e.get("label", ""),
                        "evidence": e.get("evidence", ""),
                        "source": src}
        if not src:
            missing.append(key)
    return {"elements": mapping, "missing": missing,
            "unknown_types": unknown,
            "used_edge_types": sorted(used_types),
            "version": spec.get("version", "v1")}


def build_export_check(spec, svg_text, n_el):
    palette = [_norm_hex(p) for p in spec.get("palette", [])]
    used = sorted({_norm_hex(c) for c in re.findall(r'#[0-9a-fA-F]{3,6}', svg_text)})
    off = [c for c in used if c not in palette and c not in NEUTRAL]
    return {"width": spec.get("width", 800), "height": spec.get("height", 560),
            "font_family": spec.get("font_family", "Arial"),
            "palette_used": used, "off_palette": off,
            "node_count": len(spec.get("nodes", [])),
            "edge_count": len(spec.get("edges", [])),
            "element_count": n_el,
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

    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])
    by_id = {n["id"]: n for n in nodes}
    # attach per-element data-source for easier rendering
    sources = spec.get("sources", {})
    for n in nodes:
        n["data-source"] = sources.get(n["id"], "")
    for e in edges:
        e["data-source"] = sources.get("e:%s:%s" % (e["from"], e["to"]), "")

    w = int(spec.get("width", 800))
    h = int(spec.get("height", 560))
    font = spec.get("font_family", "Arial")
    palette = spec.get("palette", ["#1f77b4"])
    color = palette[0] if palette else "#1f77b4"

    pos, comps = _layout(spec)
    used_types = set()
    used_kinds = set(n.get("kind", "protein") for n in nodes)

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d" font-family="%s">' % (w, h, w, h, _esc(font))]
    svg.append('<defs>'
               '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#333333"/></marker>'
               '<marker id="bar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M1,1 L1,9" stroke="#333333" stroke-width="2"/></marker>'
               '<marker id="dot" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><circle cx="4" cy="5" r="2.5" fill="#999999"/></marker>'
               '</defs>')
    svg.append('<rect width="100%" height="100%" fill="white"/>')
    # compartment bands
    for ci, comp in enumerate(comps):
        y = 70 + ci * 120
        svg.append('<rect x="40" y="%.1f" width="%d" height="112" fill="none" stroke="#dddddd" stroke-dasharray="3,3"/>'
                   % (y, w - 80))
        svg.append('<text x="48" y="%.1f" font-size="12" fill="#666666">%s</text>'
                   % (y + 14, _esc(comp.get("label", comp.get("id", "")))))
    for n in nodes:
        if n["id"] in pos:
            svg.append(_node_svg(n, pos[n["id"]][0], pos[n["id"]][1], color))
    for e in edges:
        if e["from"] in pos and e["to"] in pos:
            svg.append(_edge_svg(e, pos[e["from"]], pos[e["to"]], used_types))
    svg.append(_legend_svg(used_types, used_kinds, w - 280, 12))
    svg.append("</svg>")
    svg_text = "\n".join(svg)

    rm = build_relation_map(spec, used_types)
    n_el = svg_text.count("<")
    ec = build_export_check(spec, svg_text, n_el)

    os.makedirs(args.outdir, exist_ok=True)
    with open(os.path.join(args.outdir, "figure.svg"), "w", encoding="utf-8") as f:
        f.write(svg_text)
    with open(os.path.join(args.outdir, "relation_map.json"), "w", encoding="utf-8") as f:
        json.dump(rm, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.outdir, "export_check.json"), "w", encoding="utf-8") as f:
        json.dump(ec, f, ensure_ascii=False, indent=2)

    case_id = spec.get("case_id") or spec.get("id") or os.path.splitext(os.path.basename(args.spec))[0]
    n_missing = len(rm["missing"])
    n_off = len(ec["off_palette"])
    n_unknown = len(rm["unknown_types"])
    status = "success" if (n_missing == 0 and n_off == 0 and n_unknown == 0) else "partial"
    uncertainty = []
    if n_missing:
        uncertainty.append("以下实体/边缺少来源（relation_map.missing）：%s" % ", ".join(rm["missing"]))
    if n_off:
        uncertainty.append("以下颜色不在调色板内（export_check.off_palette）：%s" % ", ".join(ec["off_palette"]))
    if n_unknown:
        uncertainty.append("以下边的相互作用类型未明确（relation_map.unknown_types）：%s" % ", ".join(rm["unknown_types"]))
    evidence = []
    for n in nodes:
        evidence.append({"claim": "实体 '%s'（%s）来源 '%s'" % (n["id"], n.get("kind", "protein"),
             sources.get(n["id"], "") or "(缺失)"),
             "location": "figure.svg data-source / relation_map.json",
             "quote": str(sources.get(n["id"], "")), "confidence": "high" if sources.get(n["id"]) else "low"})
    for e in edges:
        key = "e:%s:%s" % (e["from"], e["to"])
        evidence.append({"claim": "边 '%s→%s' 类型 '%s' 来源 '%s'" % (e["from"], e["to"], e.get("type", "unknown"),
             sources.get(key, "") or "(缺失)"),
             "location": "figure.svg data-source / relation_map.json",
             "quote": str(sources.get(key, "")), "confidence": "high" if sources.get(key) else "low"})
    result = {
        "case_id": str(case_id),
        "status": status,
        "main_result": {
            "figure": "figure.svg",
            "relation_map": "relation_map.json",
            "export_check": "export_check.json",
            "node_count": len(nodes),
            "edge_count": len(edges),
            "used_edge_types": rm["used_edge_types"],
            "unknown_types": rm["unknown_types"],
            "missing_sources": rm["missing"],
            "off_palette": ec["off_palette"],
            "pass": ec["pass"],
        },
        "evidence": evidence,
        "uncertainty": uncertainty,
        "changes": [],
        "limits": ("%d 个实体/边缺来源、%d 条边类型未明确、%d 个颜色离板，详见 relation_map.json / export_check.json"
                   % (n_missing, n_unknown, n_off)) if uncertainty else "",
    }
    with open(os.path.join(args.outdir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({"figure": os.path.join(args.outdir, "figure.svg"),
                      "relation_map": os.path.join(args.outdir, "relation_map.json"),
                      "export_check": os.path.join(args.outdir, "export_check.json"),
                      "result": os.path.join(args.outdir, "result.json"),
                      "node_count": len(nodes), "edge_count": len(edges),
                      "missing_sources": rm["missing"],
                      "unknown_types": rm["unknown_types"],
                      "off_palette": ec["off_palette"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
