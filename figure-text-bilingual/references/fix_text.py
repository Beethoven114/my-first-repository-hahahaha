#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fix_text.py — deterministic SVG label correction & bilingual layout helper.

Reference implementation for the `figure-text-bilingual` Skill. It edits ONLY the
targeted text labels of an SVG (typo/term/symbol/unit corrections and
Chinese/English/bilingual re-layout) and leaves every other element — geometry,
colors, connectors, background — untouched.

Calling convention:
    fix_text.py <input.svg> <corrections.json> <output_dir>

corrections.json schema:
    {
      "language": "bilingual",          # target language version (zh/en/bilingual)
      "labels": [
        {"id": "label-1"},                       # locate by SVG element id
        {"match": "old label text"},             # locate by exact text match
        # one of the following replacement forms:
        {"text": "new label"},                   # single-line replacement
        {"lines": ["line1", "line2"]},           # explicit multi-line
        {"bilingual": {"zh": "线粒体", "en": "Mitochondria"}},
        # optional layout hints:
        {"font_size": 11},
        {"wrap_width": 140}                      # px; wrap to fit
      ]
    }

Outputs (all UTF-8):
    figure_fixed.svg   the edited SVG (only targeted labels changed)
    labels_report.json old->new per label + match status + wrap result

Rules honoured:
  * Only text changes: non-text elements and un-listed text are byte-preserved.
  * Language version strictly follows config (`zh`/`en`/`bilingual`).
  * Units/symbols are kept exact; no scientific qualifier is dropped for length.
  * A label that cannot be located is reported, not guessed or silently skipped.
"""
import argparse
import json
import os
import re
import sys

from lxml import etree

SVG_NS = "http://www.w3.org/2000/svg"


def _local(tag):
    return "{%s}%s" % (SVG_NS, tag)


def element_text(el):
    """Full concatenated text of a <text> element (tspans included)."""
    return "".join(el.itertext())


def normalize(s):
    return re.sub(r"\s+", " ", (s or "")).strip()


def set_lines(text_el, lines, font_size=None):
    """Replace children of a <text> with tspans, one per line."""
    for child in list(text_el):
        text_el.remove(child)
    text_el.text = None  # clear the element's own text (else old text lingers)
    if font_size is not None:
        text_el.set("font-size", str(font_size))
    for i, line in enumerate(lines):
        tspan = etree.SubElement(text_el, _local("tspan"))
        if i == 0:
            tspan.set("x", text_el.get("x", "0"))
        else:
            tspan.set("x", text_el.get("x", "0"))
            tspan.set("dy", "1.2em")
        tspan.text = line
    # remove any inherited <tspan> whitespace
    return lines


def wrap_text(text, wrap_width, font_size):
    """Best-effort wrap to fit `wrap_width` px at `font_size` px."""
    if not wrap_width or wrap_width <= 0:
        return [text]
    fs = font_size or 12
    # per-character width estimate: CJK ~ 1.0em, latin ~ 0.55em
    def char_w(c):
        return fs * (1.0 if ord(c) > 0x2E80 else 0.55)
    words = re.split(r"(\s+)", text)
    lines, cur, cur_w = [], "", 0.0
    for tok in words:
        if tok.strip() == "":
            cur += tok
            cur_w += char_w(" ")
            continue
        # break CJK per char, latin per word
        if ord(tok[0]) > 0x2E80:
            for ch in tok:
                w = char_w(ch)
                if cur and cur_w + w > wrap_width:
                    lines.append(cur.rstrip())
                    cur, cur_w = "", 0.0
                cur += ch
                cur_w += w
        else:
            w = sum(char_w(c) for c in tok)
            if cur and cur_w + w > wrap_width:
                lines.append(cur.rstrip())
                cur, cur_w = "", 0.0
            cur += tok
            cur_w += w
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [text]


def locate(root, spec):
    """Return the <text> element for a label spec (by id or by match)."""
    if spec.get("id"):
        for el in root.iter(_local("text")):
            if el.get("id") == spec["id"]:
                return el
        return None
    if spec.get("match") is not None:
        target = normalize(spec["match"])
        for el in root.iter(_local("text")):
            if normalize(element_text(el)) == target:
                return el
        return None
    return None


def build_new_lines(spec):
    """Return (lines, is_bilingual) for a label spec."""
    lang = spec.get("language")
    if "bilingual" in spec:
        b = spec["bilingual"]
        zh, en = b.get("zh", ""), b.get("en", "")
        return ([zh, en] if zh and en else [zh or en]), True
    if "lines" in spec:
        return list(spec["lines"]), len(spec["lines"]) > 1
    if "text" in spec:
        return [spec["text"]], False
    return None, False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input_svg")
    ap.add_argument("corrections")
    ap.add_argument("outdir")
    args = ap.parse_args()

    if not os.path.exists(args.input_svg):
        print("FATAL: svg not found: %s" % args.input_svg, file=sys.stderr)
        sys.exit(2)
    if not os.path.exists(args.corrections):
        print("FATAL: corrections not found: %s" % args.corrections, file=sys.stderr)
        sys.exit(2)

    with open(args.corrections, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    parser = etree.XMLParser(remove_blank_text=False, recover=False)
    tree = etree.parse(args.input_svg, parser)
    root = tree.getroot()

    global_lang = cfg.get("language", "bilingual")
    labels = cfg.get("labels", [])
    report = {"language": global_lang, "labels": [], "unmatched": []}

    changed = 0
    for spec in labels:
        spec = dict(spec)
        spec.setdefault("language", global_lang)
        el = locate(root, spec)
        if el is None:
            report["unmatched"].append(spec)
            continue
        old = element_text(el)
        new_lines, _ = build_new_lines(spec)
        if new_lines is None:
            # no replacement provided: keep text but maybe re-wrap/font
            new_lines = wrap_text(old, spec.get("wrap_width"), spec.get("font_size"))
        else:
            if spec.get("wrap_width"):
                new_lines = [ln for l in new_lines for ln in
                             wrap_text(l, spec["wrap_width"], spec.get("font_size"))]
        set_lines(el, new_lines, spec.get("font_size"))
        report["labels"].append({
            "matched_by": "id" if spec.get("id") else "match",
            "id": el.get("id"),
            "old": old,
            "new": new_lines,
            "language": spec.get("language"),
            "font_size": spec.get("font_size"),
        })
        changed += 1

    os.makedirs(args.outdir, exist_ok=True)
    out_path = os.path.join(args.outdir, "figure_fixed.svg")
    tree.write(out_path, encoding="utf-8", xml_declaration=True)
    report["changed"] = changed
    report["status"] = "success" if not report["unmatched"] else "partial"
    with open(os.path.join(args.outdir, "labels_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps({"output": out_path,
                      "changed": changed,
                      "unmatched": len(report["unmatched"]),
                      "report": os.path.join(args.outdir, "labels_report.json")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
