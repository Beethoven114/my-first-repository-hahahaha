#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
style_check.py — deterministic series-style consistency checker.

Reference implementation for the `series-style-unify` Skill. Given a reusable
style config and a set of figure SVGs, it reports which figures violate the
declared palette, fonts, font sizes, line widths and asset mapping — so the
agent can prove (not just claim) that a figure series is visually unified.

Calling convention:
    style_check.py <manifest.json> <output_dir>

manifest.json schema:
    {
      "style": {
        "palette": ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd"],
        "font": {"family": "Arial", "sizes": [11, 12, 14]},
        "line": {"widths": [1.6, 2.0]},
        "assets": {"cell": "assets/cell.svg", "enzyme": "assets/enzyme.svg"}
      },
      "figures": ["fig1.svg", "fig2.svg"]
    }

Outputs (all UTF-8):
    style_report.json   per-figure violations + overall pass/fail

Design rules:
  * Only checks, never edits: figures are not modified.
  * Every figure's actual colors/fonts/widths/assets are extracted and compared
    against the declared style; deviations are reported with element ids.
  * Neutral colors (none/white/black/transparent) are always allowed.
"""
import argparse
import json
import os
import re
import sys

from lxml import etree

SVG_NS = "http://www.w3.org/2000/svg"
XH_NS = "http://www.w3.org/1999/xlink"

NEUTRAL = {"none", "transparent", "white", "black", "#ffffff", "#000000",
           "#fff", "#000", "currentcolor"}


def _norm_color(c):
    if c is None:
        return None
    return c.strip().lower()


def _local(tag):
    return "{%s}%s" % (SVG_NS, tag)


def collect_figure(path):
    """Extract colors, font family/size, stroke widths and asset hrefs."""
    if not os.path.exists(path):
        return {"path": path, "error": "missing"}
    tree = etree.parse(path)
    root = tree.getroot()
    colors = set()
    fonts = set()
    sizes = set()
    widths = set()
    assets = set()
    for el in root.iter():
        for attr in ("fill", "stroke"):
            v = el.get(attr)
            if v:
                colors.add(_norm_color(v))
        style = el.get("style") or ""
        for m in re.finditer(r"(?:fill|stroke)\s*:\s*([^;]+)", style):
            colors.add(_norm_color(m.group(1).strip()))
        fam = el.get("font-family")
        if fam:
            fonts.add(fam.split(",")[0].strip().lower())
        fs = el.get("font-size")
        if fs:
            sizes.add(fs.strip())
        sw = el.get("stroke-width")
        if sw:
            widths.add(sw.strip())
        href = el.get("{%s}href" % XH_NS) or el.get("href")
        if href and href.endswith(".svg"):
            assets.add(href)
    return {"path": path, "colors": sorted(colors), "fonts": sorted(fonts),
            "sizes": sorted(sizes), "widths": sorted(widths), "assets": sorted(assets)}


def check_figure(fig, style):
    violations = []
    palette = {_norm_color(c) for c in style.get("palette", [])} | NEUTRAL
    off = [c for c in fig.get("colors", []) if c and c not in palette]
    if off:
        violations.append({"type": "off_palette", "values": off})
    family = (style.get("font", {}).get("family") or "").lower()
    if family:
        bad = [f for f in fig.get("fonts", []) if family not in f]
        if bad:
            violations.append({"type": "font_family", "values": bad, "expected": family})
    allowed_sizes = {str(s) for s in style.get("font", {}).get("sizes", [])}
    if allowed_sizes:
        bad = [s for s in fig.get("sizes", []) if s not in allowed_sizes]
        if bad:
            violations.append({"type": "font_size", "values": bad, "expected": sorted(allowed_sizes)})
    allowed_widths = [str(w) for w in style.get("line", {}).get("widths", [])]
    if allowed_widths:
        bad = [w for w in fig.get("widths", []) if w not in allowed_widths]
        if bad:
            violations.append({"type": "stroke_width", "values": bad, "expected": allowed_widths})
    allowed_assets = set(style.get("assets", {}).values())
    if allowed_assets:
        bad = [a for a in fig.get("assets", []) if a not in allowed_assets]
        if bad:
            violations.append({"type": "asset", "values": bad, "expected": sorted(allowed_assets)})
    return violations


def build_result(case_id, outdir, report):
    """Build a result.json base consistent with style_report.json.

    The script only checks (never edits), so `changes` is empty. The agent
    completes `case_id` + `output_contract` fields and the style.json /
    asset_map.json paths before final delivery to /app/output/result.json.
    """
    evidence = []
    uncertainty = []
    n_violating = 0
    for f in report["figures"]:
        if f.get("error"):
            uncertainty.append("图稿 %s 缺失，无法校验" % f["path"])
            n_violating += 1
            continue
        if f.get("violations"):
            n_violating += 1
        for v in f.get("violations", []):
            vals = ", ".join(str(x) for x in v.get("values", []))
            evidence.append({
                "claim": "%s 违反样式规则 %s" % (f["path"], v["type"]),
                "location": "%s" % f["path"],
                "quote": vals,
                "confidence": "high",
            })
    status = "success" if report["pass"] else "partial"
    result = {
        "case_id": case_id,
        "status": status,
        "main_result": {
            "style_report": os.path.join(outdir, "style_report.json"),
            "figures": [f["path"] for f in report["figures"]],
            "consistency_pass": report["pass"],
            "n_violating": n_violating,
        },
        "evidence": evidence,
        "uncertainty": uncertainty,
        "changes": [],
        "limits": "" if report["pass"] else "存在越界样式项，需回到统一步骤修正后重跑 style_check",
    }
    with open(os.path.join(outdir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest")
    ap.add_argument("outdir")
    ap.add_argument("--case-id", default="", help="case_id to embed in result.json (optional)")
    args = ap.parse_args()
    if not os.path.exists(args.manifest):
        print("FATAL: manifest not found: %s" % args.manifest, file=sys.stderr)
        sys.exit(2)
    with open(args.manifest, "r", encoding="utf-8-sig") as f:
        mf = json.load(f)
    style = mf.get("style", {})
    figures = mf.get("figures", [])
    base_dir = os.path.dirname(os.path.abspath(args.manifest))

    report = {"style": style, "figures": [], "pass": True}
    for path in figures:
        resolved = path if os.path.isabs(path) else os.path.join(base_dir, path)
        fig = collect_figure(resolved)
        if "error" in fig:
            report["figures"].append({"path": path, "error": "missing", "violations": []})
            report["pass"] = False
            continue
        violations = check_figure(fig, style)
        if violations:
            report["pass"] = False
        report["figures"].append({"path": path, "violations": violations,
                                  "colors": fig["colors"], "fonts": fig["fonts"],
                                  "sizes": fig["sizes"], "widths": fig["widths"],
                                  "assets": fig["assets"]})

    os.makedirs(args.outdir, exist_ok=True)
    out = os.path.join(args.outdir, "style_report.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    n_bad = sum(1 for f in report["figures"] if f.get("violations") or f.get("error"))
    result = build_result(args.case_id, args.outdir, report)
    print(json.dumps({"report": out, "result": os.path.join(args.outdir, "result.json"),
                      "n_figures": len(figures),
                      "n_violating": n_bad, "pass": report["pass"],
                      "status": result["status"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
