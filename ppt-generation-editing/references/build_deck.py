#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_deck.py — deterministic academic PPT generator + editor + validator.

Reference implementation for the `ppt-generation-editing` Skill. Builds an editable
.pptx from a deck spec (same core as the ppt-authoring family), and additionally
supports *localized edits* and *versioned iteration* so that "改一页" never silently
corrupts the master or the other slides:

  - `build`:    generate deck.pptx + validate + render manifest + result.json.
  - `edit`:     apply a JSON edit script (replace/append/remove bullet, change title
                or claim, swap figure, reorder slides) to produce a NEW deck version
                and a change log (from -> to -> reason). Never mutates the old deck.
  - `validate`: re-open and check, enforcing "one claim per content slide".
  - `render`:   soffice PDF if available, else explicit degraded fallback.
  - `result`:   assemble + re-check result.json (case_id/status/main_result/evidence/
                uncertainty/changes/limits).

Round-2 additions (shared with the ppt-authoring family):
  - page-level source_ref + source_quote + source_confidence are HARD-required on
    every content slide; missing → issue, never silently fabricated.
  - speaker_note may be a plain string OR a 4-element object
    {transition, emphasis, conditions, followup}, validated field-by-field.
  - build/result produce AND re-check result.json.
  - render degrades explicitly (no soffice → render_report status=degraded, exit 0).

Design invariants:
  1. One claim per slide (content slides must carry exactly one sentence claim).
  2. Edits are recorded as change entries (from/to/reason) for a verifiable diff.
  3. Versioning: each edit writes deck.vNNN.json; the previous version is kept.

Usage:
  python build_deck.py build    --deck deck.json --pptx out.pptx [--outdir dir]
  python build_deck.py edit     --deck deck.json --edit edits.json --out deck.v2.json [--outdir dir]
  python build_deck.py validate --deck deck.json --pptx out.pptx [--outdir dir]
  python build_deck.py render   --pptx out.pptx [--outdir dir]   # needs soffice
  python build_deck.py result   --deck deck.json --pptx out.pptx --result result.json \
                                 [--render render_report.json] [--meta meta.json] [--outdir dir]
"""
import argparse
import copy
import json
import os
import shutil
import subprocess
import sys

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR

SLIDE_W, SLIDE_H = 13.333, 7.5
TITLE_BOX = (0.5, 0.28, 12.333, 0.85)
CLAIM_BOX = (0.5, 1.18, 12.333, 0.62)
BODY_BOX = (0.5, 1.95, 12.333, 4.35)
FOOTER_BOX = (0.5, 7.02, 12.333, 0.40)
FIG_BOX = (0.5, 1.95, 6.1, 3.6)
FIG_CAPTION_BOX = (0.5, 5.65, 6.1, 0.9)
FIG2_BOX = (6.75, 1.95, 6.1, 3.6)
FIG2_CAPTION_BOX = (6.75, 5.65, 6.1, 0.9)

TITLE_FONT, CLAIM_FONT, BODY_FONT, CAPTION_FONT, FOOTER_FONT = 28, 20, 18, 12, 9
MAX_BULLETS = 6
MAX_TITLE_CHARS = 60
MAX_BULLET_CHARS = 96
CHARS_PER_LINE = 78

# content roles that MUST carry exactly one claim
CLAIM_ROLES = {"problem", "method", "result", "limitation", "conclusion", "claim"}
NO_CLAIM_ROLES = {"title", "section", "agenda", "backup", "thankyou"}

# roles that do not require a source backlink
NO_EVIDENCE_ROLES = NO_CLAIM_ROLES | {"hook"}

# mainline roles the deck should trace (warning-level)
MAINLINE_ROLES = ("problem", "method", "result", "limitation")
MAINLINE_ALT = {"limitation": ("conclusion", "limitation")}

# audience -> (max_bullets_per_slide, slides_per_10min)
AUDIENCE_PROFILE = {"expert": (6, 9), "general": (4, 6), "defense": (5, 7)}
DEFAULT_PROFILE = (6, 8)

ACCENT = RGBColor(0x1F, 0x4E, 0x79)
DARK = RGBColor(0x22, 0x22, 0x22)
GRAY = RGBColor(0x66, 0x66, 0x66)

# ---- result.json contract (round 2) -------------------------------------------
RESULT_KEYS = ("case_id", "status", "main_result", "evidence",
               "uncertainty", "changes", "limits")
STATUS_ENUM = {"success", "partial", "unable", "refused"}
CONFIDENCE_ENUM = {"high", "medium", "low"}


def _set_font(run, size, bold=False, italic=False, color=DARK):
    run.font.size = Pt(size); run.font.bold = bold; run.font.italic = italic
    run.font.color.rgb = color


def _add_textbox(slide, box):
    x, y, w, h = box
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    return tb, tf


def _estimate_text_height(text, chars_per_line, size_pt):
    if not text:
        return 0.0
    lines = sum(max(1, -(-len(p) // chars_per_line)) for p in text.split("\n"))
    return lines * (size_pt * 1.22) / 72.0


def _note_to_text(note):
    if isinstance(note, dict):
        return "\n".join(
            "%s: %s" % (label, (note.get(k) or "").strip())
            for label, k in (("过渡", "transition"), ("强调", "emphasis"),
                             ("条件", "conditions"), ("被问", "followup"))
        )
    return (note or "").strip()


def _check_speaker_note(note, bullets):
    problems = []
    if isinstance(note, dict):
        for key, label in (("transition", "过渡"), ("emphasis", "强调"),
                           ("conditions", "条件限制"), ("followup", "被问时")):
            if not (note.get(key) or "").strip():
                problems.append("speaker_note missing element '%s'" % label)
    elif isinstance(note, str):
        joined = "\n".join(str(b) for b in bullets).strip()
        if joined and note.strip() == joined:
            problems.append("speaker note duplicates bullets verbatim")
    return problems


def build(deck_path, pptx_path):
    with open(deck_path, "r", encoding="utf-8-sig") as f:
        deck = json.load(f)
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W); prs.slide_height = Inches(SLIDE_H)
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
        src_ref = (spec.get("source_ref") or "").strip()
        src_quote = (spec.get("source_quote") or "").strip()
        if src_ref:
            footer = "来源: %s" % src_ref
            if src_quote:
                footer += " | %s" % src_quote
        else:
            ev_lines = ["%s | %s" % (e.get("location", ""), (e.get("quote") or "").replace("\n", " "))
                        for e in spec.get("evidence", [])]
            footer = "证据: " + (" || ".join(ev_lines) if ev_lines else "[无来源]")
        tb, tf = _add_textbox(slide, FOOTER_BOX)
        r = tf.paragraphs[0].add_run(); r.text = footer
        _set_font(r, FOOTER_FONT, color=GRAY)
        note = _note_to_text(spec.get("speaker_note"))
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


def _get_slide(deck, idx):
    slides = deck.setdefault("slides", [])
    for s in slides:
        if s.get("index") == idx or s.get("_pos") == idx:
            return s
    if 0 < idx <= len(slides):
        return slides[idx - 1]
    raise KeyError("slide index %s not found" % idx)


def apply_edits(deck, edit_spec):
    """Apply an edit script, recording every change. Returns (new_deck, change_log)."""
    deck = copy.deepcopy(deck)
    log = []
    for op in edit_spec.get("ops", []):
        kind = op.get("op")
        idx = op.get("slide")
        slide = _get_slide(deck, idx) if idx is not None else None
        reason = op.get("reason", "(未说明)")
        if kind == "set":
            field = op.get("field")
            if slide is None or field not in ("title", "claim", "speaker_note"):
                log.append({"op": kind, "error": "bad field or missing slide", "detail": op})
                continue
            old = slide.get(field)
            slide[field] = op.get("value")
            log.append({"op": kind, "slide": idx, "field": field, "from": old, "to": op.get("value"), "reason": reason})
        elif kind == "replace_text":
            # replace substring inside every text field of the slide
            old, new = op.get("from", ""), op.get("to", "")
            hits = 0
            for field in ("title", "claim", "bullets", "speaker_note"):
                val = slide.get(field)
                if isinstance(val, str) and old in val:
                    slide[field] = val.replace(old, new); hits += 1
                elif isinstance(val, list):
                    slide[field] = [x.replace(old, new) if isinstance(x, str) else x for x in val]
            log.append({"op": kind, "slide": idx, "from": old, "to": new, "hits": hits, "reason": reason})
        elif kind == "append_bullet":
            slide.setdefault("bullets", []).append(op.get("value"))
            log.append({"op": kind, "slide": idx, "from": None, "to": op.get("value"), "reason": reason})
        elif kind == "remove_bullet":
            bullets = slide.setdefault("bullets", [])
            pos = op.get("index", len(bullets) - 1)
            if 0 <= pos < len(bullets):
                removed = bullets.pop(pos)
                log.append({"op": kind, "slide": idx, "from": removed, "to": None, "reason": reason})
            else:
                log.append({"op": kind, "error": "bullet index out of range", "detail": op})
        elif kind == "set_figure":
            figures = slide.setdefault("figures", [])
            if figures:
                old = figures[0].get("path")
                figures[0]["path"] = op.get("path")
                if op.get("caption"):
                    figures[0]["caption"] = op.get("caption")
                if op.get("source_ref"):
                    figures[0]["source_ref"] = op.get("source_ref")
                log.append({"op": kind, "slide": idx, "from": old, "to": op.get("path"), "reason": reason})
            else:
                log.append({"op": kind, "error": "no figure on slide", "detail": op})
        elif kind == "reorder":
            order = op.get("order")
            if order and set(order) == set(range(1, len(deck["slides"]) + 1)):
                old = [s.get("index", i + 1) for i, s in enumerate(deck["slides"])]
                deck["slides"] = [deck["slides"][p - 1] for p in order]
                log.append({"op": kind, "from": old, "to": order, "reason": reason})
            else:
                log.append({"op": kind, "error": "order must be a permutation of 1..N", "detail": op})
        else:
            log.append({"op": kind, "error": "unknown op", "detail": op})
    return deck, log


def _mainline_check(roles):
    warnings = []
    for r in MAINLINE_ROLES:
        alts = MAINLINE_ALT.get(r, (r,))
        if not (roles & set(alts)):
            warnings.append("mainline role missing: %s (need problem->method->result->limitation arc)" % r)
    return warnings


def _budget_check(deck, slides):
    meta = deck.get("meta") or {}
    audience = meta.get("audience", "expert")
    minutes = meta.get("time_minutes")
    page_count = meta.get("page_count")
    max_bullets, slides_per_10 = AUDIENCE_PROFILE.get(audience, DEFAULT_PROFILE)
    warnings = []
    over = [i + 1 for i, s in enumerate(slides) if len(s.get("bullets") or []) > max_bullets]
    if over:
        warnings.append("slides %s exceed %d-bullet budget for audience '%s'" % (over, max_bullets, audience))
    if page_count:
        if len(slides) != int(page_count):
            warnings.append("FIXED page count %d not met: deck has %d slides (must be exact; prefer partial over breaking mainline)" % (int(page_count), len(slides)))
    elif minutes:
        budget = max(1, round(slides_per_10 * minutes / 10.0))
        if len(slides) > budget:
            warnings.append("slide count %d exceeds %d-min budget ~%d for audience '%s'" % (len(slides), minutes, budget, audience))
    return warnings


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
        note = spec.get("speaker_note")
        ev = spec.get("evidence") or []
        figures = spec.get("figures") or []
        role = (spec.get("role") or "").strip()
        if role:
            roles.add(role)
        if not title:
            problems.append("missing title")
        elif len(title) > MAX_TITLE_CHARS:
            problems.append("title too long")
        # one-claim-per-page enforcement
        if role in CLAIM_ROLES and not claim:
            problems.append("content slide lacks a one-sentence claim")
        if role not in CLAIM_ROLES and role not in NO_CLAIM_ROLES and not claim:
            warnings.append("slide %d role '%s' has no claim (unclassified role)" % (i + 1, role))
        if len(bullets) > MAX_BULLETS:
            problems.append("too many bullets (%d > %d)" % (len(bullets), MAX_BULLETS))
        for b in bullets:
            if len(str(b)) > MAX_BULLET_CHARS:
                problems.append("bullet too long: %.40s..." % str(b))
        if not _note_to_text(note):
            problems.append("missing speaker note")
        else:
            problems.extend(_check_speaker_note(note, bullets))

        # page-level evidence mapping (round 2, HARD for content pages)
        src_ref = (spec.get("source_ref") or "").strip()
        src_quote = (spec.get("source_quote") or "").strip()
        src_conf = (spec.get("source_confidence") or "").strip()
        if role not in NO_EVIDENCE_ROLES:
            if not src_ref:
                problems.append("missing source_ref (page-level 页码/图表/章节)")
            if not src_quote:
                problems.append("missing source_quote (原文简短 quote)")
            if src_conf not in CONFIDENCE_ENUM:
                problems.append("invalid source_confidence '%s' (expect high|medium|low)" % src_conf)
        for e in ev:
            for k in ("claim", "location", "quote", "confidence"):
                if not e.get(k):
                    problems.append("evidence missing '%s'" % k)
            if e.get("confidence") not in CONFIDENCE_ENUM:
                problems.append("evidence confidence invalid: %r" % e.get("confidence"))
        for f in figures:
            p = f.get("path")
            if p and not os.path.exists(p):
                problems.append("figure path missing: %s" % p)
            if f.get("caption") and not f.get("source_ref"):
                problems.append("figure caption lacks source_ref")
        body_h_est = _estimate_text_height("\n".join(str(b) for b in bullets), CHARS_PER_LINE, BODY_FONT)
        body_h = 4.35 if figures else BODY_BOX[3]
        if body_h_est > body_h:
            problems.append("bullets may overflow (est %.2fin > %.2fin)" % (body_h_est, body_h))
        if problems:
            issues.append("slide %d (%s): %s" % (i + 1, title or "?", "; ".join(problems)))
        per_slide.append({"slide": i + 1, "title": title, "role": role, "ok": not problems, "problems": problems})

    warnings += _mainline_check(roles)
    warnings += _budget_check(deck, slides)

    return {
        "deck": os.path.basename(deck_path), "pptx": os.path.basename(pptx_path),
        "slide_count": len(slides), "issues": issues, "warnings": warnings,
        "mainline": {"roles_found": sorted(roles)},
        "passed": not issues, "per_slide": per_slide,
    }


def render_manifest(pptx_path, outdir):
    pages = len(Presentation(pptx_path).slides)
    return {
        "pptx": os.path.basename(pptx_path), "pages": pages,
        "required_previews": ["pdf"] + ["page_%02d.png" % (i + 1) for i in range(pages)],
        "suggested_tool": "Call office_render (PNG per slide) and office_convert format=pdf; or soffice --headless --convert-to pdf",
        "render_checklist": [
            "逐页：文字未溢出/被裁出占位符或文本框",
            "逐页：图表等比缩放未拉伸变形，坐标轴/图例可读",
            "逐页：项目符号/特殊字符未变成 tofu/方框",
            "逐页：字体与模板声明一致，无缺失回退替换",
            "逐页：页脚/页码/标题位置与留白整册一致",
            "导出页序 == pptx 页序（无跳页/重排）",
            "备注在 pptx 中保留（讲稿不随 PDF 导出，但源文件须可查）",
        ],
        "note": "Rendering is a runtime step; the pptx is the editable source of truth.",
    }


def try_render(pptx_path, outdir):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return {"pdf": None, "status": "degraded", "degraded": True,
                "reason": "soffice not found; use office_render (PNG per slide) + office_convert (PDF) at runtime"}
    os.makedirs(outdir, exist_ok=True)
    try:
        r = subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", outdir, pptx_path],
                           capture_output=True, text=True, timeout=180)
    except Exception as exc:
        return {"pdf": None, "status": "failed", "degraded": False,
                "reason": "soffice invocation failed: %s" % exc}
    if r.returncode != 0:
        return {"pdf": None, "status": "failed", "degraded": False,
                "reason": "soffice failed: %s" % (r.stderr or r.stdout or "unknown")}
    return {"pdf": os.path.join(outdir, os.path.splitext(os.path.basename(pptx_path))[0] + ".pdf"),
            "status": "success", "degraded": False, "reason": ""}


def _outline(slides):
    return [
        {
            "index": s.get("index", i + 1),
            "role": s.get("role"),
            "claim": s.get("claim"),
            "source_ref": s.get("source_ref"),
            "figures": [f.get("source_ref") for f in s.get("figures", []) if f.get("source_ref")],
        }
        for i, s in enumerate(slides)
    ]


def _collect_evidence(slides):
    evidence = []
    for s in slides:
        own = s.get("evidence") or []
        if own:
            for e in own:
                evidence.append(e)
        elif s.get("source_ref"):
            evidence.append({
                "claim": (s.get("claim") or s.get("title") or "").strip(),
                "location": s.get("source_ref", ""),
                "quote": s.get("source_quote", ""),
                "confidence": s.get("source_confidence", "medium"),
            })
    return evidence


def build_result(deck, pptx_path, validation, manifest, render_info):
    meta = deck.get("meta") or {}
    slides = deck.get("slides", [])
    case_id = deck.get("case_id") or meta.get("case_id") or "unknown"
    status = "success"
    if not slides:
        status = "unable"
    elif validation.get("issues"):
        status = "partial"
    elif render_info and render_info.get("status") == "degraded":
        status = "partial"
    main_result = {
        "deck_file": os.path.basename(pptx_path),
        "slide_count": len(slides),
        "render": {
            "pdf": (render_info or {}).get("pdf"),
            "png": manifest.get("required_previews", [])[1:],
            "status": (render_info or {}).get("status", "pending"),
        },
        "outline": _outline(slides),
        "render_check": {"passed": validation.get("passed"), "issues": validation.get("issues")},
    }
    result = {
        "case_id": case_id,
        "status": status,
        "main_result": main_result,
        "evidence": _collect_evidence(slides),
        "uncertainty": meta.get("uncertainty", []),
        "changes": meta.get("changes", []),
        "limits": (render_info or {}).get("reason", "") or meta.get("limits", ""),
    }
    oc = deck.get("output_contract") or meta.get("output_contract")
    if isinstance(oc, dict):
        for k in oc:
            result.setdefault(k, None)
    return result


def check_result(result):
    issues = []
    for k in RESULT_KEYS:
        if k not in result:
            issues.append("missing key '%s'" % k)
    if result.get("status") not in STATUS_ENUM:
        issues.append("bad status: %r" % result.get("status"))
    if not result.get("case_id"):
        issues.append("empty case_id")
    for i, e in enumerate(result.get("evidence") or []):
        for k in ("claim", "location", "quote", "confidence"):
            if not e.get(k):
                issues.append("evidence[%d] missing '%s'" % (i, k))
        if e.get("confidence") not in CONFIDENCE_ENUM:
            issues.append("evidence[%d] bad confidence %r" % (i, e.get("confidence")))
    for k in ("uncertainty", "changes"):
        if not isinstance(result.get(k), list):
            issues.append("'%s' must be a list" % k)
    if not isinstance(result.get("limits"), str):
        issues.append("'limits' must be a string")
    return issues


def _merge_meta(deck, extra):
    for k in ("uncertainty", "changes", "limits", "output_contract"):
        if k in extra:
            deck.setdefault("meta", {})[k] = extra[k]
    if extra.get("case_id"):
        deck["case_id"] = extra["case_id"]
    return deck


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--deck", required=True); b.add_argument("--pptx", required=True); b.add_argument("--outdir", default=None)
    e = sub.add_parser("edit"); e.add_argument("--deck", required=True); e.add_argument("--edit", required=True); e.add_argument("--out", required=True); e.add_argument("--outdir", default=None)
    v = sub.add_parser("validate"); v.add_argument("--deck", required=True); v.add_argument("--pptx", required=True); v.add_argument("--outdir", default=None)
    rd = sub.add_parser("render"); rd.add_argument("--pptx", required=True); rd.add_argument("--outdir", default=None)
    rs = sub.add_parser("result"); rs.add_argument("--deck", required=True); rs.add_argument("--pptx", required=True)
    rs.add_argument("--result", default=None); rs.add_argument("--render", default=None); rs.add_argument("--meta", default=None); rs.add_argument("--outdir", default=None)
    args = ap.parse_args()
    outdir = args.outdir or os.path.dirname(args.pptx) or "."

    if args.cmd == "build":
        os.makedirs(outdir, exist_ok=True)
        deck = build(args.deck, args.pptx)
        report = validate(args.deck, args.pptx)
        manifest = render_manifest(args.pptx, outdir)
        render_info = {"pdf": None, "status": "pending", "degraded": False,
                       "reason": "render pending; run `render` or office_render/office_convert"}
        result = build_result(deck, args.pptx, report, manifest, render_info)
        for name, obj in (("validate_report.json", report), ("render_manifest.json", manifest), ("result.json", result)):
            with open(os.path.join(outdir, name), "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=2)
        print(json.dumps({"built": args.pptx, "validation": report, "render_manifest": manifest,
                          "result": os.path.join(outdir, "result.json"),
                          "result_check": check_result(result)}, ensure_ascii=False, indent=2))
    elif args.cmd == "edit":
        with open(args.deck, "r", encoding="utf-8-sig") as f:
            deck = json.load(f)
        with open(args.edit, "r", encoding="utf-8-sig") as f:
            edit_spec = json.load(f)
        new_deck, log = apply_edits(deck, edit_spec)
        os.makedirs(outdir, exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(new_deck, f, ensure_ascii=False, indent=2)
        with open(os.path.join(outdir, "change_log.json"), "w", encoding="utf-8") as f:
            json.dump(log, f, ensure_ascii=False, indent=2)
        print(json.dumps({"out": args.out, "change_log": log,
                          "note": "run build/result on the new deck to regenerate pptx + result.json"},
                         ensure_ascii=False, indent=2))
    elif args.cmd == "validate":
        report = validate(args.deck, args.pptx)
        with open(os.path.join(outdir, "validate_report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif args.cmd == "render":
        os.makedirs(outdir, exist_ok=True)
        info = try_render(args.pptx, outdir)
        with open(os.path.join(outdir, "render_report.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
        print(json.dumps(info, ensure_ascii=False, indent=2))
        if info["status"] == "failed":
            sys.exit(1)
    elif args.cmd == "result":
        os.makedirs(outdir, exist_ok=True)
        with open(args.deck, "r", encoding="utf-8-sig") as f:
            deck = json.load(f)
        if args.meta and os.path.exists(args.meta):
            with open(args.meta, "r", encoding="utf-8-sig") as f:
                deck = _merge_meta(deck, json.load(f))
        report = validate(args.deck, args.pptx)
        manifest = render_manifest(args.pptx, outdir)
        render_info = {"pdf": None, "status": "pending", "degraded": False, "reason": ""}
        if args.render and os.path.exists(args.render):
            with open(args.render, "r", encoding="utf-8") as f:
                render_info = json.load(f)
        result = build_result(deck, args.pptx, report, manifest, render_info)
        result_path = args.result or os.path.join(outdir, "result.json")
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(json.dumps({"result": result_path, "result_check": check_result(result)},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
