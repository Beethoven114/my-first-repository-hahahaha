#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_schematic.py — deterministic scientific schematic generator AND targeted
editor with change records (only change what must change).

Reference implementation for the `schematic-diagram` Skill.

Two modes:

  generate   build an editable relationship schematic from a spec:
             entities (nodes) + structural relations (flow / causal / contain /
             temporal / parallel) + optional group containers + auto legend,
             every node/edge carrying data-source back to the source material.

  edit       apply a list of targeted edits to an existing SVG (the generator's
             output structure): change a label, change a fill/stroke, change an
             edge type, or remove an element — and NOTHING else. Every edit is
             recorded as {from, to, reason}; non-target elements are byte-
             preserved, so reviewers can diff before/after.

Calling convention:
    make_schematic.py <spec.json> <output_dir>

spec.json (generate):
    {"mode":"generate", "case_id":"...", "width":760, "height":500,
     "palette":["#1f77b4"], "font_family":"Arial",
     "nodes":[{"id":"n1","label":"反应器","shape":"box","group":"装置"},
              {"id":"n2","label":"泵","shape":"cylinder","group":"装置"}],
     "edges":[{"from":"n1","to":"n2","type":"flow","label":"进料"}],
     "sources":{"n1":"正文 §3 第1段","e:n1:n2":"正文 §3 第2段"}}

spec.json (edit):
    {"mode":"edit", "case_id":"...", "input_svg":"/path/figure.svg",
     "edits":[
       {"op":"set_text","id":"n1","text":"催化反应器","reason":"按审稿意见更名"},
       {"op":"set_stroke","id":"n1","color":"#d62728","reason":"高亮目标装置"},
       {"op":"set_edge_type","from":"n1","to":"n2","type":"causal","reason":"关系由流程改为因果"},
       {"op":"remove","id":"n3","reason":"材料中无此部件"}
     ]}

Edit ops (target the generator's element ids):
    set_text       -> change the text inside element id
    set_stroke     -> change stroke color of the shape inside element id
    set_fill       -> change fill color of the shape inside element id
    set_edge_type  -> change marker/dash of edge "e:{from}:{to}"
    remove         -> remove element id (node group or edge group)
"""
import argparse
import json
import os
import re
import sys

from lxml import etree

SVG_NS = "http://www.w3.org/2000/svg"

EDGE_TYPES = {
    "flow":     {"desc": "流向", "marker": "arrow", "dash": None},
    "causal":   {"desc": "因果", "marker": "arrow", "dash": "4,3"},
    "contain":  {"desc": "包含", "marker": "diamond", "dash": None},
    "temporal": {"desc": "时序", "marker": "arrow", "dash": "6,4"},
    "parallel": {"desc": "并列", "marker": None, "dash": None},
}

SHAPES = ["box", "ellipse", "cylinder", "diamond", "hexagon"]


def _local(tag):
    return "{%s}%s" % (SVG_NS, tag)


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
           "#f6f6f6", "#e0e0e0", "#fdf0e6", "#eef5fb", "#dcebf7"}


def _layout(nodes, edges):
    rank = {n["id"]: 0 for n in nodes}
    for e in edges:
        if e["from"] in rank and e["to"] in rank:
            rank[e["to"]] = max(rank[e["to"]], rank[e["from"]] + 1)
    cols = {}
    for n in nodes:
        cols.setdefault(rank[n["id"]], []).append(n["id"])
    pos = {}
    for r, ids in cols.items():
        ids.sort()
        for k, i in enumerate(ids):
            pos[i] = (90 + r * 190, 90 + (k - (len(ids) - 1) / 2.0) * 110)
    return pos, rank


def _shape_svg(n, cx, cy, color):
    shape = n.get("shape", "box")
    if shape not in SHAPES:
        shape = "box"
    if shape == "ellipse":
        return '<ellipse cx="%.1f" cy="%.1f" rx="58" ry="26" fill="#eaf2fb" stroke="%s" stroke-width="1.6"/>' % (cx, cy, color)
    if shape == "cylinder":
        return ('<rect x="%.1f" y="%.1f" width="100" height="40" rx="4" fill="#eaf2fb" stroke="%s" stroke-width="1.6"/>'
                '<ellipse cx="%.1f" cy="%.1f" rx="50" ry="8" fill="#dcebf7" stroke="%s" stroke-width="1.2"/>'
                '<ellipse cx="%.1f" cy="%.1f" rx="50" ry="8" fill="none" stroke="%s" stroke-width="1.2"/>'
                % (cx - 50, cy - 20, color, cx, cy - 20, color, cx, cy + 20, color))
    if shape == "diamond":
        return ('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" '
                'fill="#fdf0e6" stroke="%s" stroke-width="1.6"/>'
                % (cx, cy - 26, cx + 58, cy, cx, cy + 26, cx - 58, cy, color))
    if shape == "hexagon":
        return ('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f" '
                'fill="#eef5fb" stroke="%s" stroke-width="1.6"/>'
                % (cx - 34, cy - 24, cx + 34, cy - 24, cx + 60, cy, cx + 34, cy + 24,
                   cx - 34, cy + 24, cx - 60, cy, color))
    return '<rect x="%.1f" y="%.1f" width="116" height="44" rx="8" fill="#eaf2fb" stroke="%s" stroke-width="1.6"/>' % (cx - 58, cy - 22, color)


def _generate(spec, outdir):
    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])
    sources = spec.get("sources", {})
    w = int(spec.get("width", 760))
    h = int(spec.get("height", 500))
    font = spec.get("font_family", "Arial")
    palette = spec.get("palette", ["#1f77b4"])
    color = palette[0] if palette else "#1f77b4"

    pos, rank = _layout(nodes, edges)
    # group containers
    groups = {}
    for n in nodes:
        g = n.get("group")
        if g:
            groups.setdefault(g, []).append(n["id"])
    used_types = set()
    used_shapes = set(n.get("shape", "box") for n in nodes)

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d" font-family="%s">' % (w, h, w, h, _esc(font))]
    svg.append('<defs>'
               '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#333333"/></marker>'
               '<marker id="diamond" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M5,0 L10,5 L5,10 L0,5 z" fill="#333333"/></marker>'
               '</defs>')
    svg.append('<rect width="100%" height="100%" fill="white"/>')
    # group containers
    for gi, (gname, ids) in enumerate(groups.items()):
        pts = [pos[i] for i in ids if i in pos]
        if not pts:
            continue
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        svg.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="10" fill="none" stroke="#cccccc" stroke-dasharray="4,4"/>'
                   % (min(xs) - 90, min(ys) - 80, max(xs) - min(xs) + 180, max(ys) - min(ys) + 160))
        svg.append('<text x="%.1f" y="%.1f" font-size="12" fill="#666666">%s</text>'
                   % (min(xs) - 80, min(ys) - 60, _esc(gname)))
    for e in edges:
        if e["from"] in pos and e["to"] in pos:
            etype = e.get("type", "flow")
            if etype not in EDGE_TYPES:
                etype = "flow"
            used_types.add(etype)
            cfg = EDGE_TYPES[etype]
            x1, y1 = pos[e["from"]]
            x2, y2 = pos[e["to"]]
            dx, dy = x2 - x1, y2 - y1
            dist = (dx * dx + dy * dy) ** 0.5 or 1
            ux, uy = dx / dist, dy / dist
            sx, sy = x1 + ux * 58, y1 + uy * 26
            tx, ty = x2 - ux * 58, y2 - uy * 26
            marker = (' marker-end="url(#%s)"' % cfg["marker"]) if cfg["marker"] else ""
            dash = (' stroke-dasharray="%s"' % cfg["dash"]) if cfg["dash"] else ""
            key = "e:%s:%s" % (e["from"], e["to"])
            svg.append('<g id="%s" data-source="%s">'
                       % (_esc(key), _esc(sources.get(key, ""))))
            svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#333333" stroke-width="1.8"%s%s/>'
                       % (sx, sy, tx, ty, marker, dash))
            if e.get("label"):
                svg.append('<text x="%.1f" y="%.1f" font-size="11" fill="#555555" text-anchor="middle">%s</text>'
                           % ((sx + tx) / 2, (sy + ty) / 2 - 6, _esc(str(e["label"]))))
            svg.append('</g>')
    for n in nodes:
        if n["id"] in pos:
            cx, cy = pos[n["id"]]
            svg.append('<g id="%s" data-source="%s">'
                       % (_esc(n["id"]), _esc(sources.get(n["id"], ""))))
            svg.append(_shape_svg(n, cx, cy, color))
            svg.append('<text x="%.1f" y="%.1f" font-size="13" text-anchor="middle" dominant-baseline="central">%s</text>'
                       % (cx, cy, _esc(n.get("label", n["id"]))))
            svg.append('</g>')
    # legend
    lx = 16
    svg.append('<g id="legend"><rect x="%d" y="12" width="240" height="%d" rx="6" fill="#ffffff" stroke="#cccccc"/>'
               % (lx, 16 + len(used_types) * 18))
    ly = 28
    svg.append('<text x="%d" y="%d" font-size="12" font-weight="bold">图例 Legend</text>' % (lx + 10, ly))
    ly += 18
    for t in sorted(used_types):
        cfg = EDGE_TYPES[t]
        marker = (' marker-end="url(#%s)"' % cfg["marker"]) if cfg["marker"] else ""
        dash = (' stroke-dasharray="%s"' % cfg["dash"]) if cfg["dash"] else ""
        svg.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#333333" stroke-width="1.8"%s%s/>'
                   % (lx + 10, ly, lx + 34, ly, marker, dash))
        svg.append('<text x="%d" y="%d" font-size="11">%s</text>' % (lx + 40, ly + 3, _esc(cfg["desc"])))
        ly += 18
    svg.append('</g>')
    svg.append("</svg>")
    svg_text = "\n".join(svg)

    sm = {"elements": {}, "missing": [], "version": spec.get("version", "v1")}
    for n in nodes:
        sm["elements"][n["id"]] = sources.get(n["id"], "")
        if not sources.get(n["id"]):
            sm["missing"].append(n["id"])
    for e in edges:
        key = "e:%s:%s" % (e["from"], e["to"])
        sm["elements"][key] = sources.get(key, "")
        if not sources.get(key):
            sm["missing"].append(key)

    used = sorted({_norm_hex(c) for c in re.findall(r'#[0-9a-fA-F]{3,6}', svg_text)})
    off = [c for c in used if c not in [_norm_hex(p) for p in palette] and c not in NEUTRAL]
    ec = {"width": w, "height": h, "font_family": font, "palette_used": used,
          "off_palette": off, "node_count": len(nodes), "edge_count": len(edges),
          "element_count": svg_text.count("<"), "has_editable_source": True,
          "text_is_editable": "<text" in svg_text, "pass": len(off) == 0}

    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "figure.svg"), "w", encoding="utf-8") as f:
        f.write(svg_text)
    with open(os.path.join(outdir, "source_mapping.json"), "w", encoding="utf-8") as f:
        json.dump(sm, f, ensure_ascii=False, indent=2)
    with open(os.path.join(outdir, "export_check.json"), "w", encoding="utf-8") as f:
        json.dump(ec, f, ensure_ascii=False, indent=2)

    case_id = spec.get("case_id") or spec.get("id") or "schematic"
    n_missing = len(sm["missing"])
    status = "success" if (n_missing == 0 and len(off) == 0) else "partial"
    uncertainty = []
    if n_missing:
        uncertainty.append("以下元素缺少来源（source_mapping.missing）：%s" % ", ".join(sm["missing"]))
    if off:
        uncertainty.append("以下颜色不在调色板内（export_check.off_palette）：%s" % ", ".join(off))
    result = {
        "case_id": str(case_id), "status": status,
        "main_result": {"figure": "figure.svg", "source_mapping": "source_mapping.json",
                        "export_check": "export_check.json", "kind": "schematic",
                        "node_count": len(nodes), "edge_count": len(edges),
                        "missing_sources": sm["missing"], "off_palette": off, "pass": ec["pass"]},
        "evidence": [{"claim": "元素 '%s' 来源 '%s'" % (eid, s or "(缺失)"),
                      "location": "figure.svg data-source / source_mapping.json",
                      "quote": str(s), "confidence": "high" if s else "low"}
                     for eid, s in sm["elements"].items()],
        "uncertainty": uncertainty, "changes": [],
        "limits": ("%d 个元素缺来源、%d 个颜色离板，详见 source_mapping.json / export_check.json"
                   % (n_missing, len(off))) if uncertainty else "",
    }
    with open(os.path.join(outdir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def _find_by_id(root, eid):
    for el in root.iter():
        if el.get("id") == eid:
            return el
    return None


def _first_desc(root_el, tag):
    for el in root_el.iter():
        if el.tag == tag:
            return el
    return None


def _text_of(el):
    return "".join(el.itertext())


def _apply_edit(root, edit, changes):
    op = edit.get("op")
    reason = edit.get("reason", "")
    if op == "remove":
        el = _find_by_id(root, edit.get("id"))
        if el is None:
            changes.append({"op": op, "id": edit.get("id"), "from": None, "to": None,
                            "reason": reason, "status": "not_found"})
            return
        parent = el.getparent()
        changes.append({"op": op, "id": edit.get("id"), "from": _text_of(el)[:80],
                        "to": None, "reason": reason, "status": "removed"})
        parent.remove(el)
        return
    if op == "set_text":
        el = _find_by_id(root, edit.get("id"))
        if el is None:
            changes.append({"op": op, "id": edit.get("id"), "from": None, "to": None,
                            "reason": reason, "status": "not_found"})
            return
        txt = _first_desc(el, _local("text")) if el.tag == _local("g") else None
        if txt is None and el.tag == _local("text"):
            txt = el
        if txt is None:
            changes.append({"op": op, "id": edit.get("id"), "from": None, "to": None,
                            "reason": reason, "status": "no_text_child"})
            return
        old = _text_of(txt)
        new = str(edit.get("text", ""))
        for child in list(txt):
            txt.remove(child)
        txt.text = new
        changes.append({"op": op, "id": edit.get("id"), "from": old, "to": new,
                        "reason": reason, "status": "ok"})
        return
    if op in ("set_stroke", "set_fill"):
        el = _find_by_id(root, edit.get("id"))
        if el is None:
            changes.append({"op": op, "id": edit.get("id"), "from": None, "to": None,
                            "reason": reason, "status": "not_found"})
            return
        attr = "stroke" if op == "set_stroke" else "fill"
        target = None
        for cand in el.iter():
            if cand.tag in (_local("rect"), _local("circle"), _local("ellipse"),
                            _local("polygon"), _local("line"), _local("path")):
                if attr in cand.attrib:
                    target = cand
                    break
        if target is None:
            changes.append({"op": op, "id": edit.get("id"), "from": None, "to": None,
                            "reason": reason, "status": "no_shape"})
            return
        old = target.get(attr)
        new = str(edit.get("color", ""))
        target.set(attr, new)
        changes.append({"op": op, "id": edit.get("id"), "from": old, "to": new,
                        "reason": reason, "status": "ok"})
        return
    if op == "set_edge_type":
        key = "e:%s:%s" % (edit.get("from"), edit.get("to"))
        el = _find_by_id(root, key)
        if el is None:
            changes.append({"op": op, "id": key, "from": None, "to": None,
                            "reason": reason, "status": "not_found"})
            return
        line = _first_desc(el, _local("line"))
        new_type = edit.get("type", "flow")
        cfg = EDGE_TYPES.get(new_type, EDGE_TYPES["flow"])
        old = line.get("marker-end") if line is not None else None
        if line is not None:
            if cfg["marker"]:
                line.set("marker-end", "url(#%s)" % cfg["marker"])
            else:
                line.attrib.pop("marker-end", None)
            if cfg["dash"]:
                line.set("stroke-dasharray", cfg["dash"])
            else:
                line.attrib.pop("stroke-dasharray", None)
        changes.append({"op": op, "id": key, "from": old, "to": new_type,
                        "reason": reason, "status": "ok"})
        return
    changes.append({"op": op, "id": edit.get("id"), "from": None, "to": None,
                    "reason": reason, "status": "unknown_op"})


def _edit(spec, outdir):
    input_svg = spec.get("input_svg")
    if not input_svg or not os.path.exists(input_svg):
        print("FATAL: input_svg not found: %s" % input_svg, file=sys.stderr)
        sys.exit(2)
    parser = etree.XMLParser(remove_blank_text=False, recover=False)
    tree = etree.parse(input_svg, parser)
    root = tree.getroot()
    changes = []
    for e in spec.get("edits", []):
        _apply_edit(root, e, changes)
    os.makedirs(outdir, exist_ok=True)
    out_path = os.path.join(outdir, "figure_edited.svg")
    tree.write(out_path, encoding="utf-8", xml_declaration=True)
    ok = sum(1 for c in changes if c["status"] == "ok" or c["status"] == "removed")
    bad = [c for c in changes if c["status"] not in ("ok", "removed")]
    report = {"changes": changes, "applied": ok, "failed": bad,
              "note": "非目标元素保持不变；每一处改动记录 from→to→reason"}
    with open(os.path.join(outdir, "changes.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    case_id = spec.get("case_id") or spec.get("id") or "schematic-edit"
    status = "success" if not bad else "partial"
    result = {
        "case_id": str(case_id), "status": status,
        "main_result": {"figure": "figure_edited.svg", "changes": "changes.json",
                        "applied": ok, "failed": len(bad)},
        "evidence": [{"claim": "元素 '%s' 由 '%s' 改为 '%s'（%s）" % (c["id"], c["from"], c["to"], c["reason"]),
                      "location": "figure_edited.svg / changes.json",
                      "quote": str(c["reason"]), "confidence": "high"}
                     for c in changes if c["status"] in ("ok", "removed")],
        "uncertainty": ["以下编辑未命中/失败：%s" % ", ".join(c["op"] + ":" + str(c["id"]) for c in bad)] if bad else [],
        "changes": [{"from": c["from"], "to": c["to"], "reason": c["reason"]}
                    for c in changes if c["status"] in ("ok", "removed")],
        "limits": ("%d 处编辑失败，详见 changes.json" % len(bad)) if bad else "",
    }
    with open(os.path.join(outdir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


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
    if spec.get("mode") == "edit":
        result = _edit(spec, args.outdir)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        result = _generate(spec, args.outdir)
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
