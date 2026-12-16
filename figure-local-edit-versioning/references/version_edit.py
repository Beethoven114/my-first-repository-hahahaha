#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
version_edit.py — deterministic local SVG edit with continuous version protection.

Reference implementation for the `figure-local-edit-versioning` Skill. Each call
edits ONLY one targeted element (color / stroke / shape attribute / asset swap),
verifies that every protected element is byte-identical after the edit, records
a version, and emits a before/after diff for audit and rollback.

Calling convention:
    version_edit.py <base.svg> <edit.json> <versions_dir> [--base N]

    <base.svg>       initial figure (used for v0; later versions chain forward)
    <edit.json>      single-round edit spec (see below)
    <versions_dir>   directory holding versions/vN/figure.svg + versions.json
    --base N         base the edit on version N instead of the latest (rollback)

edit.json schema:
    {
      "edit": {
        "target": "node2",                  # SVG element id to change
        "changes": {"fill": "#ff0000", "stroke": "#990000", "stroke-width": "2"},
        "asset": "assets/rough_tex.svg"     # optional: replace <image>/<use> href
      },
      "protected": ["node1", "edge1"],      # must remain byte-identical
      "note": "change node2 colour to red"
    }

Outputs (all UTF-8):
    versions/vN/figure.svg   the edited SVG (version N)
    versions.json            chain of versions + notes + protection checks
    versions/vN/diff.json    from -> to for the edited element

Design rules:
  * One edit per round; only the target element changes.
  * Protected elements are byte-compared before/after; a violation aborts.
  * Each version chains from an explicit base (default: latest), so earlier
    confirmed edits are always preserved and any version is a rollback point.
"""
import argparse
import copy
import json
import os
import sys

from lxml import etree

SVG_NS = "http://www.w3.org/2000/svg"
XH_NS = "http://www.w3.org/1999/xlink"


def _local(tag):
    return "{%s}%s" % (SVG_NS, tag)


def _serialize(el):
    return etree.tostring(el, encoding="utf-8", method="xml")


def find_by_id(root, el_id):
    for el in root.iter():
        if el.get("id") == el_id:
            return el
    return None


def load_versions(versions_dir):
    path = os.path.join(versions_dir, "versions.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    return {"versions": []}


def save_versions(versions_dir, data):
    os.makedirs(versions_dir, exist_ok=True)
    with open(os.path.join(versions_dir, "versions.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def build_result(case_id, versions_dir, new_n, base_n, target_id, diff, protected, note):
    """Build a result.json base consistent with versions.json / diff.json.

    The agent completes `case_id` + `output_contract` fields before final
    delivery to /app/output/result.json. `changes` records from->to->reason.
    """
    evidence = []
    changes = []
    for attr, after_val in diff["after"].items():
        before_val = diff["before"].get(attr)
        evidence.append({
            "claim": "元素 %s 的 %s 由 %s 改为 %s" % (target_id, attr, before_val, after_val),
            "location": "figure.svg id=%s · %s" % (target_id, attr),
            "quote": str(after_val),
            "confidence": "high",
        })
        changes.append({"from": before_val, "to": after_val, "reason": note})
    if diff.get("asset"):
        a = diff["asset"]
        evidence.append({
            "claim": "元素 %s 的素材由 %s 替换为 %s" % (target_id, a.get("before"), a.get("after")),
            "location": "figure.svg id=%s · href" % target_id,
            "quote": a.get("after"),
            "confidence": "high",
        })
        changes.append({"from": a.get("before"), "to": a.get("after"), "reason": note})
    result = {
        "case_id": case_id,
        "status": "success",
        "main_result": {
            "version": new_n,
            "base_version": base_n,
            "figure": "v%d/figure.svg" % new_n,
            "diff": diff,
            "protected": protected,
            "protected_verified": True,
        },
        "evidence": evidence,
        "uncertainty": [],
        "changes": changes,
        "limits": "",
    }
    with open(os.path.join(versions_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base_svg")
    ap.add_argument("edit_json")
    ap.add_argument("versions_dir")
    ap.add_argument("--base", type=int, default=None)
    ap.add_argument("--case-id", default="", help="case_id to embed in result.json (optional)")
    args = ap.parse_args()

    if not os.path.exists(args.base_svg):
        print("FATAL: base svg not found: %s" % args.base_svg, file=sys.stderr)
        sys.exit(2)
    if not os.path.exists(args.edit_json):
        print("FATAL: edit json not found: %s" % args.edit_json, file=sys.stderr)
        sys.exit(2)
    with open(args.edit_json, "r", encoding="utf-8-sig") as f:
        spec = json.load(f)

    vs = load_versions(args.versions_dir)
    # initialize v0 from base if nothing recorded
    if not vs["versions"]:
        os.makedirs(os.path.join(args.versions_dir, "v0"), exist_ok=True)
        with open(args.base_svg, "rb") as f:
            data = f.read()
        with open(os.path.join(args.versions_dir, "v0", "figure.svg"), "wb") as f:
            f.write(data)
        vs["versions"].append({"version": 0, "base": None, "note": "initial",
                               "file": "v0/figure.svg", "changes": []})

    base_n = args.base if args.base is not None else vs["versions"][-1]["version"]
    base_entry = next((v for v in vs["versions"] if v["version"] == base_n), None)
    if base_entry is None:
        print("FATAL: base version %d not found" % base_n, file=sys.stderr)
        sys.exit(2)
    base_file = os.path.join(args.versions_dir, base_entry["file"])
    if not os.path.exists(base_file):
        print("FATAL: base file missing: %s" % base_file, file=sys.stderr)
        sys.exit(2)

    parser = etree.XMLParser(remove_blank_text=False, recover=False)
    tree = etree.parse(base_file, parser)
    root = tree.getroot()

    edit = spec.get("edit", {})
    target_id = edit.get("target")
    protected = spec.get("protected", [])
    target = find_by_id(root, target_id)
    if target is None:
        print("FATAL: target id %r not found in base" % target_id, file=sys.stderr)
        sys.exit(2)

    # snapshot protected subtrees
    prot_snaps = {}
    for pid in protected:
        el = find_by_id(root, pid)
        if el is None:
            print("FATAL: protected id %r not found" % pid, file=sys.stderr)
            sys.exit(2)
        prot_snaps[pid] = _serialize(el)

    diff = {"target": target_id, "before": {}, "after": {}, "asset": None}
    changes = edit.get("changes") or {}
    for attr, val in changes.items():
        diff["before"][attr] = target.get(attr)
        target.set(attr, str(val))
        diff["after"][attr] = str(val)

    asset = edit.get("asset")
    if asset:
        ref = target
        href = ref.get("{%s}href" % XH_NS) or ref.get("href")
        diff["asset"] = {"before": href, "after": asset}
        if "{%s}href" % XH_NS in ref.attrib:
            ref.set("{%s}href" % XH_NS, asset)
        else:
            ref.set("href", asset)

    # verify protected elements unchanged
    violations = []
    for pid, snap in prot_snaps.items():
        el = find_by_id(root, pid)
        if el is None or _serialize(el) != snap:
            violations.append(pid)
    if violations:
        print("FATAL: protected elements changed: %s" % ", ".join(violations), file=sys.stderr)
        sys.exit(3)

    new_n = vs["versions"][-1]["version"] + 1
    out_dir = os.path.join(args.versions_dir, "v%d" % new_n)
    os.makedirs(out_dir, exist_ok=True)
    out_file = os.path.join(out_dir, "figure.svg")
    tree.write(out_file, encoding="utf-8", xml_declaration=True)
    with open(os.path.join(out_dir, "diff.json"), "w", encoding="utf-8") as f:
        json.dump({"base_version": base_n, "version": new_n, "diff": diff,
                   "protected": protected, "protected_verified": True,
                   "note": spec.get("note", "")}, f, ensure_ascii=False, indent=2)

    vs["versions"].append({"version": new_n, "base": base_n, "note": spec.get("note", ""),
                           "file": "v%d/figure.svg" % new_n,
                           "changes": diff})
    save_versions(args.versions_dir, vs)

    result = build_result(args.case_id, args.versions_dir, new_n, base_n,
                          target_id, diff, protected, spec.get("note", ""))
    print(json.dumps({"version": new_n, "base": base_n, "target": target_id,
                      "protected_verified": True,
                      "file": out_file,
                      "result": os.path.join(args.versions_dir, "result.json"),
                      "status": result["status"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
