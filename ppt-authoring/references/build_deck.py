#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_deck.py — deterministic academic-deck builder + validator (ppt-authoring).

Reference implementation for the `ppt-authoring` Skill. It turns a *deck spec*
(JSON) into an editable .pptx with python-pptx. Every slide carries: a title, an
optional one-line claim, supporting bullets, optional figure(s) with caption +
source_ref, a speaker note, and an "evidence footer" that links the page back to
the source material. It then re-opens the file, validates it, checks that the
deck covers the research mainline (problem / method / result / limitation), and
writes a render manifest listing the pages that still need a real PDF/PNG preview.

Design invariants (mirror SKILL.md):
  1. One claim per slide (a single sentence; bullets only support it).
  2. Every slide has a speaker note; notes explain, never repeat bullets verbatim.
  3. Every slide has >=1 evidence entry (claim -> location -> quote -> confidence).
  4. Numbers/units/labels are copied verbatim from the source; the builder never
     invents them (it only formats what the deck spec already contains).
  5. Deterministic: same deck.json -> same layout (fixed positions/sizes/fonts).
  6. Mainline coverage: the deck must trace question -> method -> result -> limit.

Usage:
  python build_deck.py build   --deck deck.json --pptx out.pptx [--outdir dir]
  python build_deck.py validate --deck deck.json --pptx out.pptx [--outdir dir]
  python build_deck.py render   --pptx out.pptx [--outdir dir]   # needs soffice

Outputs (all UTF-8 text unless noted):
  <deck>.pptx           editable presentation (binary, runtime artifact)
  validate_report.json  machine-readable validation result (incl. mainline check)
  render_manifest.json  pages needing PDF/PNG preview + suggested tool
  <deck>.pdf            only produced by `render` when soffice is available
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

# ---- layout constants (inches) -------------------------------------------------
SLIDE_W, SLIDE_H = 13.333, 7.5
TITLE_BOX = (0.5, 0.28, 12.333, 0.85)
CLAIM_BOX = (0.5, 1.18, 12.333, 0.62)
BODY_BOX = (0.5, 1.95, 12.333, 4.35)
FOOTER_BOX = (0.5, 7.02, 12.333, 0.40)
FIG_BOX = (0.5, 1.95, 6.1, 3.6)
FIG_CAPTION_BOX = (0.5, 5.65, 6.1, 0.9)
FIG2_BOX = (6.75, 1.95, 6.1, 3.6)
FIG2_CAPTION_BOX = (6.75, 5.65, 6.1, 0.9)

TITLE_FONT = 28
CLAIM_FONT = 20
BODY_FONT = 18
CAPTION_FONT = 12
FOOTER_FONT = 9

MAX_BULLETS = 6
MAX_TITLE_CHARS = 60
MAX_BULLET_CHARS = 96
CHARS_PER_LINE = 78
CHARS_PER_LINE_FOOTER = 150

# mainline roles the deck must trace (limitation may be merged into conclusion)
MAINLINE_ROLES = ("problem", "method", "result", "limitation")
MAINLINE_ALT = {"limitation": ("conclusion", "limitation")}

# audience -> (max_bullets_per_slide, slides_per_10min)
AUDIENCE_PROFILE = {
    "expert": (6, 9),
    "general": (4, 6),
    "defense": (5, 7),
}
DEFAULT_PROFILE = (6, 8)

# roles that do not require a source backlink (title/hook/backup are structural)
NO_EVIDENCE_ROLES = {"title", "hook", "backup", "section", "agenda", "thankyou"}

ACCENT = RGBColor(0x1F, 0x4E, 0x79)
DARK = RGBColor(0x22, 0x22, 0x22)
GRAY = RGBColor(0x66, 0x66, 0x66)


def _set_font(run, size, bold=False, italic=False, color=DARK):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color


def _add_textbox(slide, box, anchor=MSO_ANCHOR.TOP):
    x, y, w, h = box
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    return tb, tf


def _estimate_text_height(text, chars_per_line, size_pt):
    if not text:
        return 0.0
    lines = 0
    for para in text.split("\n"):
        lines += max(1, -(-len(para) // chars_per_line))
    return lines * (size_pt * 1.22) / 72.0


def _budget_check(deck, slides):
    """Audience/time/fixed-page-count budget (mirrors workflow.md section I)."""
    meta = deck.get("meta") or {}
    audience = meta.get("audience", "expert")
    minutes = meta.get("time_minutes")
    page_count = meta.get("page_count")  # exact page count (hard), if given
    max_bullets, slides_per_10 = AUDIENCE_PROFILE.get(audience, DEFAULT_PROFILE)
    warnings = []
    # per-slide bullet budget by audience
    over = [i + 1 for i, s in enumerate(slides) if len(s.get("bullets") or []) > max_bullets]
    if over:
        warnings.append("slides %s exceed %d-bullet budget for audience '%s'" % (over, max_bullets, audience))
    # fixed (exact) page count is a HARD constraint
    if page_count:
        if len(slides) != int(page_count):
            warnings.append("FIXED page count %d not met: deck has %d slides (must be exact; do not split/merge to break mainline — prefer partial)" % (int(page_count), len(slides)))
    elif minutes:
        budget = max(1, round(slides_per_10 * minutes / 10.0))
        if len(slides) > budget:
            warnings.append("slide count %d exceeds %d-min budget ~%d for audience '%s'" % (len(slides), minutes, budget, audience))
    return warnings


def build(deck_path, pptx_path):
    with open(deck_path, "r", encoding="utf-8-sig") as f:
        deck = json.load(f)
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    blank = prs.slide_layouts[6]

    for i, spec in enumerate(deck.get("slides", []), start=1):
        slide = prs.slides.add_slide(blank)
        title = (spec.get("title") or "").strip() or ("Untitled %d" % i)
        tb, tf = _add_textbox(slide, TITLE_BOX)
        r = tf.paragraphs[0].add_run(); r.text = title
        _set_font(r, TITLE_FONT, bold=True, color=ACCENT)

        claim = (spec.get("claim") or "").strip()
        if claim:
            tb, tf = _add_textbox(slide, CLAIM_BOX)
            r = tf.paragraphs[0].add_run(); r.text = claim
            _set_font(r, CLAIM_FONT, bold=True, italic=True, color=DARK)

        figures = spec.get("figures") or []
        bullets = spec.get("bullets") or []
        if figures:
            _place_figure(slide, figures[0], FIG_BOX, FIG_CAPTION_BOX)
            if len(figures) > 1:
                _place_figure(slide, figures[1], FIG2_BOX, FIG2_CAPTION_BOX)
            body_x = 0.5 if len(figures) > 1 else 6.9
            body_w = 12.333 if len(figures) > 1 else 5.95
            body_y, body_h = 1.95, 4.35
        else:
            body_x, body_y, body_w, body_h = BODY_BOX

        if bullets:
            tb, tf = _add_textbox(slide, (body_x, body_y, body_w, body_h))
            first = True
            for b in bullets:
                p = tf.paragraphs[0] if first else tf.add_paragraph()
                first = False
                r = p.add_run(); r.text = "\u2022  " + str(b)
                _set_font(r, BODY_FONT, color=DARK)

        ev_lines = ["%s | %s" % (e.get("location", ""), (e.get("quote") or "").replace("\n", " "))
                    for e in spec.get("evidence", [])]
        footer = "证据: " + (" || ".join(ev_lines) if ev_lines else "(缺失)")
        tb, tf = _add_textbox(slide, FOOTER_BOX)
        r = tf.paragraphs[0].add_run(); r.text = footer
        _set_font(r, FOOTER_FONT, color=GRAY)

        note = (spec.get("speaker_note") or "").strip()
        if note:
            slide.notes_slide.notes_text_frame.text = note

    prs.save(pptx_path)
    return deck


def _place_figure(slide, fig, box, caption_box):
    x, y, w, h = box
    path = fig.get("path")
    if path and os.path.exists(path):
        try:
            pic = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
            ratio = min(w / (pic.width / 914400), h / (pic.height / 914400))
            nw, nh = int(pic.width * ratio), int(pic.height * ratio)
            pic.width, pic.height = nw, nh
            pic.left = int(Inches(x) + (Inches(w) - nw) // 2)
            pic.top = int(Inches(y) + (Inches(h) - nh) // 2)
        except Exception as exc:
            _add_fallback(slide, box, "[图片无法嵌入: %s] %s" % (path, exc))
    else:
        _add_fallback(slide, box, "[缺失图片: %s]" % (path or "(未给路径)"))

    cap = fig.get("caption") or ""
    src = fig.get("source_ref") or ""
    cap_text = ("%s\n来源: %s" % (cap, src)) if src else cap
    tb, tf = _add_textbox(slide, caption_box)
    r = tf.paragraphs[0].add_run(); r.text = cap_text
    _set_font(r, CAPTION_FONT, italic=True, color=GRAY)


def _add_fallback(slide, box, text):
    tb, tf = _add_textbox(slide, box)
    r = tf.paragraphs[0].add_run(); r.text = text
    _set_font(r, CAPTION_FONT, italic=True, color=RGBColor(0xB0, 0x00, 0x00))


def validate(deck_path, pptx_path):
    with open(deck_path, "r", encoding="utf-8-sig") as f:
        deck = json.load(f)
    issues, warnings = [], []
    prs = Presentation(pptx_path)
    slides = deck.get("slides", [])
    if len(prs.slides) != len(slides):
        issues.append("slide count mismatch: pptx=%d spec=%d" % (len(prs.slides), len(slides)))

    roles = set()
    per_slide = []
    for i, spec in enumerate(slides):
        problems = []
        title = (spec.get("title") or "").strip()
        claim = (spec.get("claim") or "").strip()
        bullets = spec.get("bullets") or []
        note = (spec.get("speaker_note") or "").strip()
        ev = spec.get("evidence") or []
        figures = spec.get("figures") or []
        role = (spec.get("role") or "").strip()
        if role:
            roles.add(role)

        if not title:
            problems.append("missing title")
        elif len(title) > MAX_TITLE_CHARS:
            problems.append("title too long (%d > %d)" % (len(title), MAX_TITLE_CHARS))
        if len(bullets) > MAX_BULLETS:
            problems.append("too many bullets (%d > %d)" % (len(bullets), MAX_BULLETS))
        for b in bullets:
            if len(str(b)) > MAX_BULLET_CHARS:
                problems.append("bullet too long: %.40s..." % str(b))
        if not note:
            problems.append("missing speaker note")
        if not ev and role not in NO_EVIDENCE_ROLES:
            problems.append("missing evidence")
        for e in ev:
            for k in ("claim", "location", "quote", "confidence"):
                if not e.get(k):
                    problems.append("evidence missing field '%s'" % k)
        for f in figures:
            p = f.get("path")
            if p and not os.path.exists(p):
                problems.append("figure path missing: %s" % p)
            if f.get("caption") and not f.get("source_ref"):
                problems.append("figure caption lacks source_ref: %s" % f.get("caption"))
        if claim and _estimate_text_height(claim, int(CHARS_PER_LINE * 18.0 / CLAIM_FONT), CLAIM_FONT) > CLAIM_BOX[3]:
            problems.append("claim may overflow box")
        body_h_est = _estimate_text_height("\n".join(str(b) for b in bullets), CHARS_PER_LINE, BODY_FONT)
        body_h = 4.35 if figures else BODY_BOX[3]
        if body_h_est > body_h:
            problems.append("bullets may overflow body box (est %.2fin > %.2fin)" % (body_h_est, body_h))

        if problems:
            issues.append("slide %d (%s): %s" % (i + 1, title or "?", "; ".join(problems)))
        per_slide.append({"slide": i + 1, "title": title, "role": role, "ok": not problems, "problems": problems})

    # mainline coverage check (warning-level: does not fail the file build)
    missing = []
    for r in MAINLINE_ROLES:
        alts = MAINLINE_ALT.get(r, (r,))
        if not (roles & set(alts)):
            missing.append(r)
    if missing:
        warnings.append("mainline roles missing: %s (need question->method->result->limitation arc)" % ", ".join(missing))

    warnings += _budget_check(deck, slides)

    return {
        "deck": os.path.basename(deck_path),
        "pptx": os.path.basename(pptx_path),
        "slide_count": len(slides),
        "issues": issues,
        "warnings": warnings,
        "mainline": {"roles_found": sorted(roles), "missing": missing},
        "passed": not issues,
        "per_slide": per_slide,
    }


def render_manifest(pptx_path, outdir):
    pages = len(Presentation(pptx_path).slides)
    return {
        "pptx": os.path.basename(pptx_path),
        "pages": pages,
        "required_previews": ["pdf"] + ["page_%02d.png" % (i + 1) for i in range(pages)],
        "suggested_tool": (
            "Call office_render on each slide (PNG) and office_convert format=pdf (PDF); "
            "or run: soffice --headless --convert-to pdf --outdir <outdir> <pptx>"
        ),
        "note": "Rendering is a runtime step; the pptx is the editable source of truth.",
    }


def try_render(pptx_path, outdir):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return None, "soffice not found; use office_render/office_convert at runtime"
    os.makedirs(outdir, exist_ok=True)
    r = subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", outdir, pptx_path],
                       capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        return None, "soffice failed: %s" % (r.stderr or r.stdout or "unknown error")
    return os.path.join(outdir, os.path.splitext(os.path.basename(pptx_path))[0] + ".pdf"), "ok"


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--deck", required=True); b.add_argument("--pptx", required=True); b.add_argument("--outdir", default=None)
    v = sub.add_parser("validate"); v.add_argument("--deck", required=True); v.add_argument("--pptx", required=True); v.add_argument("--outdir", default=None)
    rd = sub.add_parser("render"); rd.add_argument("--pptx", required=True); rd.add_argument("--outdir", default=None)
    args = ap.parse_args()
    outdir = args.outdir or os.path.dirname(args.pptx) or "."

    if args.cmd == "build":
        os.makedirs(outdir, exist_ok=True)
        build(args.deck, args.pptx)
        report = validate(args.deck, args.pptx)
        manifest = render_manifest(args.pptx, outdir)
        with open(os.path.join(outdir, "validate_report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        with open(os.path.join(outdir, "render_manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
        print(json.dumps({"built": args.pptx, "validation": report, "render_manifest": manifest}, ensure_ascii=False, indent=2))
    elif args.cmd == "validate":
        report = validate(args.deck, args.pptx)
        with open(os.path.join(outdir, "validate_report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif args.cmd == "render":
        pdf, msg = try_render(args.pptx, outdir)
        print(json.dumps({"pdf": pdf, "message": msg}, ensure_ascii=False, indent=2))
        if pdf is None:
            sys.exit(1)


if __name__ == "__main__":
    main()
