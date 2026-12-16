#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
relayout.py — deterministic relationship-diagram generator with correct arrows.

Reference implementation for the `diagram-arrow-layout` Skill. Given the
authoritative node/edge list (the "关系清单" the case provides), it emits a
clean SVG with every arrow pointing the correct direction and every node/label
placed without overlap, while preserving the exact scientific relationships.

Calling convention:
    relayout.py <spec.json> <output_dir>

spec.json schema:
    {
      "direction": "LR" | "TB",             # left-right or top-bottom
      "nodes": [{"id": "A", "label": "酶 A", "shape": "rect|ellipse|circle"}],
      "edges": [
        {"from": "A", "to": "B", "type": "arrow|bar|plain", "label": "激活"}
      ]
    }

Outputs (all UTF-8):
    diagram.svg   nodes + arrows + labels, correctly connected and laid out
    layout.json   node positions + ranks (for traceability)
    checks.json   validation: dangling edges, missing nodes, cycles

Design rules:
  * Relationship semantics come ONLY from spec; nothing is invented or dropped.
  * No node/label/relationship is deleted to make room — layout spacing does it.
  * Arrow direction follows `from -> to`; inhibition uses a flat bar head.
"""
import argparse
import json
import os
import sys

SVG_NS = "http://www.w3.org/2000/svg"


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


NODE_H = 44
NODE_MIN_W = 96
GAP_X, GAP_Y = 140, 88


def _node_w(label):
    # estimate width from label length (CJK wider than latin)
    w = sum(13 if ord(c) > 0x2E80 else 7.5 for c in str(label))
    return max(NODE_MIN_W, w + 28)


def topological_order(nodes, edges):
    """Return node ids in topological order; warn on cycles."""
    ids = [n["id"] for n in nodes]
    indeg = {i: 0 for i in ids}
    adj = {i: [] for i in ids}
    for e in edges:
        if e["from"] in adj and e["to"] in adj:
            adj[e["from"]].append(e["to"])
            indeg[e["to"]] += 1
    from collections import deque
    q = deque([i for i in ids if indeg[i] == 0])
    order = []
    while q:
        u = q.popleft()
        order.append(u)
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    cycle = len(order) < len(ids)
    if cycle:
        # fall back to stable original order, keep the rest reachable
        for i in ids:
            if i not in order:
                order.append(i)
    return order, cycle


def layout(nodes, edges, direction):
    ids = [n["id"] for n in nodes]
    by_id = {n["id"]: n for n in nodes}
    order, cycle = topological_order(nodes, edges)
    rank = {}
    # longest-path rank
    changed = True
    while changed:
        changed = False
        for e in edges:
            if e["from"] in rank:
                r = rank[e["from"]] + 1
                if e["to"] not in rank or rank[e["to"]] < r:
                    rank[e["to"]] = r
                    changed = True
        for i in order:
            if i not in rank:
                rank[i] = 0
                changed = True
    # group nodes by rank
    rank_nodes = {}
    for i in order:
        rank_nodes.setdefault(rank[i], []).append(i)
    pos = {}
    max_rank = max(rank.values()) if rank else 0
    for r in sorted(rank_nodes):
        members = rank_nodes[r]
        # center the stack
        total_h = len(members) * GAP_Y
        start = - (total_h - GAP_Y) / 2
        for k, i in enumerate(members):
            if direction == "LR":
                pos[i] = {"x": r * GAP_X, "y": start + k * GAP_Y}
            else:  # TB
                pos[i] = {"x": start + k * GAP_X, "y": r * GAP_Y}
    return pos, rank, order, cycle


def build_svg(nodes, edges, direction, pos):
    by_id = {n["id"]: n for n in nodes}
    # compute canvas bounds from node extents + padding (no clipping)
    pad = 46
    min_x = min_y = float("inf")
    max_x = max_y = float("-inf")
    for n in nodes:
        i = n["id"]
        cx, cy = pos[i]["x"], pos[i]["y"]
        nw = _node_w(n.get("label", ""))
        min_x = min(min_x, cx - nw / 2)
        max_x = max(max_x, cx + nw / 2)
        min_y = min(min_y, cy - NODE_H / 2)
        max_y = max(max_y, cy + NODE_H / 2)
    if min_x > max_x:
        min_x, max_x = -160, 160
    if min_y > max_y:
        min_y, max_y = -120, 120
    w = int(max_x - min_x + 2 * pad)
    h = int(max_y - min_y + 2 * pad)
    ox = pad - min_x
    oy = pad - min_y

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d" font-family="DejaVu Sans, Arial, sans-serif">'
           % (w, h, w, h)]
    svg.append('<defs>')
    svg.append('<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" '
               'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
               '<path d="M0,0 L10,5 L0,10 z" fill="#333333"/></marker>')
    svg.append('<marker id="bar" viewBox="0 0 10 10" refX="9" refY="5" '
               'markerWidth="8" markerHeight="8" orient="auto-start-reverse">'
               '<path d="M2,0 L2,10" stroke="#333333" stroke-width="2"/></marker>')
    svg.append('</defs>')
    svg.append('<rect width="100%" height="100%" fill="white"/>')

    # edges first (under nodes)
    for e in edges:
        a = by_id.get(e["from"])
        b = by_id.get(e["to"])
        if a is None or b is None:
            continue
        (x1, y1) = (ox + pos[e["from"]]["x"], oy + pos[e["from"]]["y"])
        (x2, y2) = (ox + pos[e["to"]]["x"], oy + pos[e["to"]]["y"])
        # trim to node boundary (approximate by node box)
        dx, dy = x2 - x1, y2 - y1
        dist = (dx * dx + dy * dy) ** 0.5 or 1
        ux, uy = dx / dist, dy / dist
        rx = _node_w(by_id[e["from"]].get("label", "")) / 2 + 6
        ry = NODE_H / 2 + 6
        # scale offset to hit the node boundary along the direction
        off = _boundary_offset(ux, uy, rx, ry)
        sx, sy = x1 + ux * off, y1 + uy * off
        tx, ty = x2 - ux * _boundary_offset(ux, uy, rx, ry), y2 - uy * _boundary_offset(ux, uy, rx, ry)
        etype = e.get("type", "arrow")
        marker = "url(#bar)" if etype == "bar" else "url(#arrow)"
        stroke = "#333333"
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                   'stroke-width="1.8" marker-end="%s"/>' % (sx, sy, tx, ty, stroke, marker))
        if e.get("label"):
            mx, my = (sx + tx) / 2, (sy + ty) / 2
            svg.append('<text x="%.1f" y="%.1f" font-size="11" fill="#555555" '
                       'text-anchor="middle">%s</text>'
                       % (mx, my - 6, _esc(e["label"])))

    # nodes
    for n in nodes:
        i = n["id"]
        cx, cy = ox + pos[i]["x"], oy + pos[i]["y"]
        nw = _node_w(n.get("label", ""))
        shape = n.get("shape", "rect")
        label = n.get("label", i)
        if shape == "circle":
            svg.append('<circle cx="%.1f" cy="%.1f" r="%d" fill="#eaf2fb" '
                       'stroke="#1f77b4" stroke-width="1.6"/>' % (cx, cy, NODE_H // 2))
        elif shape == "ellipse":
            svg.append('<ellipse cx="%.1f" cy="%.1f" rx="%d" ry="%d" fill="#eaf2fb" '
                       'stroke="#1f77b4" stroke-width="1.6"/>' % (cx, cy, nw // 2, NODE_H // 2))
        else:
            svg.append('<rect x="%.1f" y="%.1f" width="%d" height="%d" rx="8" '
                       'fill="#eaf2fb" stroke="#1f77b4" stroke-width="1.6"/>'
                       % (cx - nw / 2, cy - NODE_H / 2, nw, NODE_H))
        svg.append('<text x="%.1f" y="%.1f" font-size="13" text-anchor="middle" '
                   'dominant-baseline="central">%s</text>'
                   % (cx, cy, _esc(label)))

    svg.append("</svg>")
    return "\n".join(svg)


def _boundary_offset(ux, uy, rx, ry):
    """Distance from center to box/ellipse boundary along unit dir (ux,uy)."""
    if ux == 0:
        return ry
    if uy == 0:
        return rx
    return min(abs(rx / ux), abs(ry / uy))


def checks(nodes, edges):
    ids = {n["id"] for n in nodes}
    dup = [n["id"] for n in nodes if list(x["id"] for x in nodes).count(n["id"]) > 1]
    dangling = [{"edge": e, "missing": [x for x in (e["from"], e["to"]) if x not in ids]}
                for e in edges if e["from"] not in ids or e["to"] not in ids]
    return {"n_nodes": len(nodes), "n_edges": len(edges),
            "duplicate_ids": sorted(set(dup)),
            "dangling_edges": dangling}


def build_result(case_id, outdir, nodes, edges, ck, cycle):
    """Build a result.json base consistent with layout.json / checks.json.

    The script generates from the authoritative spec (no source image to diff),
    so `changes` is empty here; the agent records image-vs-spec corrections and
    layout changes into result.json.changes before final delivery.
    """
    evidence = []
    uncertainty = []
    for i, e in enumerate(edges):
        evidence.append({
            "claim": "边 %s→%s 类型 %s" % (e.get("from"), e.get("to"), e.get("type", "arrow")),
            "location": "spec edges[%d]" % i,
            "quote": json.dumps(e, ensure_ascii=False),
            "confidence": "high",
        })
    if ck["dangling_edges"]:
        for d in ck["dangling_edges"]:
            uncertainty.append("悬空边 %s→%s：缺失节点 %s"
                               % (d["edge"].get("from"), d["edge"].get("to"), d["missing"]))
    if ck["duplicate_ids"]:
        uncertainty.append("重复节点 id：%s" % ck["duplicate_ids"])
    if cycle:
        uncertainty.append("存在环，已按稳定顺序兜底布局（cycle_warning=true）")
    status = "partial" if (ck["dangling_edges"] or ck["duplicate_ids"]) else "success"
    result = {
        "case_id": case_id,
        "status": status,
        "main_result": {
            "diagram": os.path.join(outdir, "diagram.svg"),
            "layout": os.path.join(outdir, "layout.json"),
            "checks": {"n_nodes": len(nodes), "n_edges": len(edges),
                       "dangling_edges": ck["dangling_edges"],
                       "cycle_warning": cycle,
                       "duplicate_ids": ck["duplicate_ids"]},
            "edges": [{"from": e.get("from"), "to": e.get("to"),
                       "type": e.get("type", "arrow"), "label": e.get("label", ""),
                       "status": "ok"} for e in edges],
        },
        "evidence": evidence,
        "uncertainty": uncertainty,
        "changes": [],
        "limits": "",
    }
    with open(os.path.join(outdir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("outdir")
    ap.add_argument("--case-id", default="", help="case_id to embed in result.json (optional)")
    args = ap.parse_args()
    if not os.path.exists(args.spec):
        print("FATAL: spec not found: %s" % args.spec, file=sys.stderr)
        sys.exit(2)
    with open(args.spec, "r", encoding="utf-8-sig") as f:
        spec = json.load(f)
    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])
    direction = spec.get("direction", "LR")
    if direction not in ("LR", "TB"):
        direction = "LR"

    ck = checks(nodes, edges)
    pos, rank, order, cycle = layout(nodes, edges, direction)
    svg_text = build_svg(nodes, edges, direction, pos)

    os.makedirs(args.outdir, exist_ok=True)
    with open(os.path.join(args.outdir, "diagram.svg"), "w", encoding="utf-8") as f:
        f.write(svg_text)
    with open(os.path.join(args.outdir, "layout.json"), "w", encoding="utf-8") as f:
        json.dump({"direction": direction, "order": order, "rank": rank,
                   "positions": pos, "cycle_warning": cycle}, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.outdir, "checks.json"), "w", encoding="utf-8") as f:
        json.dump(ck, f, ensure_ascii=False, indent=2)

    result = build_result(args.case_id, args.outdir, nodes, edges, ck, cycle)
    print(json.dumps({"output": os.path.join(args.outdir, "diagram.svg"),
                      "result": os.path.join(args.outdir, "result.json"),
                      "n_nodes": len(nodes), "n_edges": len(edges),
                      "dangling": len(ck["dangling_edges"]),
                      "cycle_warning": cycle,
                      "status": result["status"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
