#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_outline.py — deterministic academic-presentation outline builder + validator.

Reference implementation for the `presentation-outline` Skill. It turns a *content
outline* (JSON) into an editable .pptx, then validates the intellectual structure
that matters for an academic talk:

  1. Mainline: the deck must trace question -> method -> result -> limitation
     (NOT just copy the paper's section order).
  2. Page-level claims: one claim per content slide; bullets only support it.
  3. Narrative order: problem before method before result; results ordered by
     "main conclusion first, supporting detail later".
  4. Evidence backlink: every content slide carries source_ref + source_quote +
     source_confidence; numbers/units/labels are copied verbatim from source.
  5. Speaker notes: four elements (transition / emphasis / conditions / followup),
     and they explain rather than repeat the page bullets.
  6. Q&A prep: anticipated questions, each bound to a source location + a backup
     slide + a consistent answer point (机制/数据/对照/局限 coverage).
  7. Audience / time / fixed page-count budget.

Calling convention:
    python build_outline.py build    --outline outline.json --pptx out.pptx [--outdir dir]
    python build_outline.py validate --outline outline.json --pptx out.pptx [--outdir dir]
    python build_outline.py render   --pptx out.pptx [--outdir dir]      # needs soffice
    python build_outline.py result   --outline outline.json --pptx out.pptx \
                                     --result result.json [--render render_report.json] \
                                     [--meta meta.json] [--outdir dir]

outline.json schema (subset; see references/content-workflow.md):
    {
      "case_id": "…", "deck_title": "…",
      "meta": {"audience": "defense|expert|general", "time_minutes": 10, "page_count": 8},
      "mainline": {"question": "…", "method": ["…"], "results": [{"fig": "Fig 3", "finding": "…", "source_ref": "…"}], "limitations": ["…"]},
      "slides": [
        {"index": 1, "role": "title|hook|problem|method|result|limitation|conclusion|backup",
         "title": "…", "claim": "…", "bullets": ["…"],
         "figures": [{"path": "figs/f3.png", "caption": "…", "source_ref": "…"}],
         "speaker_note": "…或 {transition,emphasis,conditions,followup}",
         "source_ref": "论文第X页·图Y", "source_quote": "…", "source_confidence": "high",
         "evidence": [{"claim":"…","location":"…","quote":"…","confidence":"high"}]}
      ],
      "qa": [{"question": "…", "answer": "…", "source_ref": "…", "backup_slide": 12, "confidence": "high"}]
    }

Outputs (UTF-8 text unless noted):
    <deck>.pptx           editable presentation (binary, runtime artifact)
    validate_report.json  validation incl. mainline + Q&A coverage
    render_manifest.json  pages needing real PDF/PNG preview + checklist
    render_report.json    `render` result: success|degraded|failed
    result.json           assembled result, re-checked
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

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

TITLE_FONT, CLAIM_FONT, BODY_FONT, CAPTION_FONT, FOOTER_FONT = 28, 20, 18, 12, 9
MAX_BULLETS, MAX_TITLE_CHARS, MAX_BULLET_CHARS = 6, 60, 96
CHARS_PER_LINE, CHARS_PER_LINE_FOOTER = 78, 150

MAINLINE_ROLES = ("problem", "method", "result", "limitation")
MAINLINE_ALT = {"limitation": ("conclusion", "limitation")}
NARRATIVE_ORDER = {"problem": 0, "method": 1, "result": 2, "limitation": 3, "conclusion": 4}
NO_EVIDENCE_ROLES = {"title", "hook", "backup", "section", "agenda", "thankyou"}
QA_TOPICS = ("mechanism", "data", "control", "limitation")  # 机制/数据/对照/局限

AUDIENCE_PROFILE = {"expert": (6, 9), "general": (4, 6), "defense": (5, 7)}
DEFAULT_PROFILE = (6, 8)

ACCENT = RGBColor(0x1F, 0x4E, 0x79)
DARK = RGBColor(0x22, 0x22, 0x22)
GRAY = RGBColor(0x66, 0x66, 0x66)

STATUS_ENUM = {"success", "partial", "unable", "refused"}
CONFIDENCE_ENUM = {"high", "medium", "low"}
RESULT_KEYS = ("case_id", "status", "main_result", "evidence",
               "uncertainty", "changes", "limits")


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


def _note_to_text(note):
    if isinstance(note, dict):
        return "\n".join("%s: %s" % (label, (note.get(k) or "").strip())
                         for label, k in (("过渡", "transition"), ("强调", "emphasis"),
                                          ("条件", "conditions"), ("被问", "followup")))
    return (note or "").strip()


def build(outline_path, pptx_path):
    with open(outline_path, "r", encoding="utf-8-sig") as f:
        outline = json.load(f)
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    blank = prs.slide_layouts[6]

    for i, spec in enumerate(outline.get("slides", []), start=1):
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
    return outline


def _place_figure(slide, fig, box, caption_box):
    x, y, w, h = box
    path = fig.get("path")
    if path and os.path.exists(path):
        try:
            pic = slide.shapes.add_picture(path, Inches(x), Inches(y), Inches(w), Inches(h))
            ratio = min(w / (pic.width / 914400), h / (pic.height / 914400))
            pic.width, pic.height = int(pic.width * ratio), int(pic.height * ratio)
            pic.left = int(Inches(x) + (Inches(w) - pic.width) // 2)
            pic.top = int(Inches(y) + (Inches(h) - pic.height) // 2)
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


def validate(outline_path, pptx_path):
    with open(outline_path, "r", encoding="utf-8-sig") as f:
        outline = json.load(f)
    issues, warnings = [], []
    slides = outline.get("slides", [])
    if os.path.exists(pptx_path):
        if len(Presentation(pptx_path).slides) != len(slides):
            issues.append("slide count mismatch: pptx=%d spec=%d"
                          % (len(Presentation(pptx_path).slides), len(slides)))

    # ---- mainline four elements ----
    mainline = outline.get("mainline") or {}
    for k in ("question", "method", "results", "limitations"):
        if not mainline.get(k):
            issues.append("mainline missing element '%s'" % k)
    if not isinstance(mainline.get("results"), list) or not mainline["results"]:
        issues.append("mainline.results 空或非列表（结果必须挂图/表/数字）")
    for res in mainline.get("results", []):
        if not res.get("finding"):
            issues.append("mainline.result 缺 finding")
        if not res.get("source_ref") and not res.get("fig"):
            issues.append("mainline.result 缺图/表或来源定位")

    # ---- per-slide checks ----
    roles, seen_order = set(), []
    per_slide = []
    for i, spec in enumerate(slides):
        problems = []
        title = (spec.get("title") or "").strip()
        claim = (spec.get("claim") or "").strip()
        bullets = spec.get("bullets") or []
        note = spec.get("speaker_note")
        role = (spec.get("role") or "").strip()
        if role:
            roles.add(role)
            if role in NARRATIVE_ORDER:
                seen_order.append(NARRATIVE_ORDER[role])

        if not title:
            problems.append("missing title")
        elif len(title) > MAX_TITLE_CHARS:
            problems.append("title too long (%d > %d)" % (len(title), MAX_TITLE_CHARS))
        if len(bullets) > MAX_BULLETS:
            problems.append("too many bullets (%d > %d)" % (len(bullets), MAX_BULLETS))
        for b in bullets:
            if len(str(b)) > MAX_BULLET_CHARS:
                problems.append("bullet too long: %.40s..." % str(b))
        if not _note_to_text(note):
            problems.append("missing speaker note")
        else:
            problems.extend(_check_speaker_note(note, bullets))

        src_ref = (spec.get("source_ref") or "").strip()
        src_quote = (spec.get("source_quote") or "").strip()
        src_conf = (spec.get("source_confidence") or "").strip()
        if role not in NO_EVIDENCE_ROLES:
            if not src_ref:
                problems.append("missing source_ref (页码/图表/章节)")
            if not src_quote:
                problems.append("missing source_quote (原文简短 quote)")
            if src_conf not in CONFIDENCE_ENUM:
                problems.append("invalid source_confidence '%s'" % src_conf)
        for e in spec.get("evidence") or []:
            for k in ("claim", "location", "quote", "confidence"):
                if not e.get(k):
                    problems.append("evidence missing field '%s'" % k)
            if e.get("confidence") not in CONFIDENCE_ENUM:
                problems.append("evidence confidence invalid: %r" % e.get("confidence"))
        for f in spec.get("figures") or []:
            p = f.get("path")
            if p and not os.path.exists(p):
                problems.append("figure path missing: %s" % p)
            if f.get("caption") and not f.get("source_ref"):
                problems.append("figure caption lacks source_ref")
        if problems:
            issues.append("slide %d (%s): %s" % (i + 1, title or "?", "; ".join(problems)))
        per_slide.append({"slide": i + 1, "title": title, "role": role,
                          "ok": not problems, "problems": problems})

    # ---- mainline role coverage + narrative order ----
    missing = []
    for r in MAINLINE_ROLES:
        alts = MAINLINE_ALT.get(r, (r,))
        if not (roles & set(alts)):
            missing.append(r)
    if missing:
        warnings.append("mainline roles missing: %s" % ", ".join(missing))
    if seen_order != sorted(seen_order):
        warnings.append("narrative order not in problem->method->result arc (chapter-copy suspected)")

    # ---- Q&A prep ----
    qa = outline.get("qa") or []
    for q in qa:
        if not q.get("question") or not q.get("answer"):
            issues.append("qa entry missing question/answer")
        if not q.get("source_ref"):
            issues.append("qa entry missing source_ref: %s" % q.get("question", "?")[:40])
        if not q.get("backup_slide"):
            warnings.append("qa entry missing backup_slide: %s" % q.get("question", "?")[:40])
    topics = {q.get("topic") for q in qa if q.get("topic")}
    for t in QA_TOPICS:
        if t not in topics:
            warnings.append("Q&A 未覆盖追问类型 '%s'（机制/数据/对照/局限）" % t)

    warnings += _budget_check(outline, slides)

    return {
        "outline": os.path.basename(outline_path),
        "pptx": os.path.basename(pptx_path),
        "slide_count": len(slides),
        "issues": issues,
        "warnings": warnings,
        "mainline": {"roles_found": sorted(roles), "missing": missing},
        "qa_topics": sorted(topics),
        "passed": not issues,
        "per_slide": per_slide,
    }


def _budget_check(outline, slides):
    meta = outline.get("meta") or {}
    audience = meta.get("audience", "expert")
    minutes = meta.get("time_minutes")
    page_count = meta.get("page_count")
    max_bullets, slides_per_10 = AUDIENCE_PROFILE.get(audience, DEFAULT_PROFILE)
    warnings = []
    over = [i + 1 for i, s in enumerate(slides) if len(s.get("bullets") or []) > max_bullets]
    if over:
        warnings.append("slides %s exceed %d-bullet budget for audience '%s'"
                        % (over, max_bullets, audience))
    if page_count:
        if len(slides) != int(page_count):
            warnings.append("FIXED page count %d not met: deck has %d slides"
                            % (int(page_count), len(slides)))
    elif minutes:
        budget = max(1, round(slides_per_10 * minutes / 10.0))
        if len(slides) > budget:
            warnings.append("slide count %d exceeds %d-min budget ~%d for audience '%s'"
                            % (len(slides), minutes, budget, audience))
    return warnings


def render_manifest(pptx_path, outdir):
    pages = len(Presentation(pptx_path).slides)
    return {
        "pptx": os.path.basename(pptx_path),
        "pages": pages,
        "required_previews": ["pdf"] + ["page_%02d.png" % (i + 1) for i in range(pages)],
        "suggested_tool": "office_render (PNG) + office_convert (PDF) 或 soffice --headless --convert-to pdf",
        "render_checklist": [
            "逐页：文字未溢出/被裁；图表等比缩放未变形",
            "逐页：项目符号/特殊字符未变成 tofu；字体与模板一致",
            "逐页：页脚/页码/标题位置整册一致；导出页序 == pptx 页序",
            "备注在 pptx 中保留（讲稿不随 PDF 导出，源文件须可查）",
        ],
        "note": "渲染是运行时步骤；pptx 是可编辑的『事实源』。",
    }


def try_render(pptx_path, outdir):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return {"pdf": None, "status": "degraded", "degraded": True,
                "reason": "soffice not found; use office_render (PNG) + office_convert (PDF)"}
    os.makedirs(outdir, exist_ok=True)
    try:
        r = subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", outdir, pptx_path],
                           capture_output=True, text=True, timeout=180)
    except Exception as exc:
        return {"pdf": None, "status": "failed", "degraded": False, "reason": "soffice failed: %s" % exc}
    if r.returncode != 0:
        return {"pdf": None, "status": "failed", "degraded": False,
                "reason": "soffice failed: %s" % (r.stderr or r.stdout or "unknown")}
    return {"pdf": os.path.join(outdir, os.path.splitext(os.path.basename(pptx_path))[0] + ".pdf"),
            "status": "success", "degraded": False, "reason": ""}


def _outline_view(slides):
    return [{"index": s.get("index", i + 1), "role": s.get("role"), "claim": s.get("claim"),
             "source_ref": s.get("source_ref")} for i, s in enumerate(slides)]


def _collect_evidence(slides):
    evidence = []
    for s in slides:
        own = s.get("evidence") or []
        if own:
            evidence.extend(own)
        elif s.get("source_ref"):
            evidence.append({"claim": (s.get("claim") or s.get("title") or "").strip(),
                             "location": s.get("source_ref", ""),
                             "quote": s.get("source_quote", ""),
                             "confidence": s.get("source_confidence", "medium")})
    return evidence


def build_result(outline, pptx_path, validation, manifest, render_info):
    meta = outline.get("meta") or {}
    slides = outline.get("slides", [])
    case_id = outline.get("case_id") or meta.get("case_id") or "unknown"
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
        "render": {"pdf": (render_info or {}).get("pdf"),
                   "png": manifest.get("required_previews", [])[1:],
                   "status": (render_info or {}).get("status", "pending")},
        "mainline": outline.get("mainline"),
        "outline": _outline_view(slides),
        "qa": outline.get("qa", []),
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
    oc = outline.get("output_contract") or meta.get("output_contract")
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


def _merge_meta(outline, extra):
    for k in ("uncertainty", "changes", "limits", "output_contract"):
        if k in extra:
            outline.setdefault("meta", {})[k] = extra[k]
    if extra.get("case_id"):
        outline["case_id"] = extra["case_id"]
    return outline


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--outline", required=True); b.add_argument("--pptx", required=True); b.add_argument("--outdir", default=None)
    v = sub.add_parser("validate"); v.add_argument("--outline", required=True); v.add_argument("--pptx", required=True); v.add_argument("--outdir", default=None)
    rd = sub.add_parser("render"); rd.add_argument("--pptx", required=True); rd.add_argument("--outdir", default=None)
    rs = sub.add_parser("result"); rs.add_argument("--outline", required=True); rs.add_argument("--pptx", required=True)
    rs.add_argument("--result", default=None); rs.add_argument("--render", default=None); rs.add_argument("--meta", default=None); rs.add_argument("--outdir", default=None)
    args = ap.parse_args()
    outdir = args.outdir or os.path.dirname(args.pptx) or "."

    if args.cmd == "build":
        os.makedirs(outdir, exist_ok=True)
        outline = build(args.outline, args.pptx)
        report = validate(args.outline, args.pptx)
        manifest = render_manifest(args.pptx, outdir)
        render_info = {"pdf": None, "status": "pending", "degraded": False,
                       "reason": "render pending; run `render` or office_render/office_convert"}
        result = build_result(outline, args.pptx, report, manifest, render_info)
        for name, obj in (("validate_report.json", report), ("render_manifest.json", manifest),
                          ("result.json", result)):
            with open(os.path.join(outdir, name), "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=2)
        print(json.dumps({"built": args.pptx, "validation": report,
                          "result": os.path.join(outdir, "result.json"),
                          "result_check": check_result(result)}, ensure_ascii=False, indent=2))
    elif args.cmd == "validate":
        os.makedirs(outdir, exist_ok=True)
        report = validate(args.outline, args.pptx)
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
        with open(args.outline, "r", encoding="utf-8-sig") as f:
            outline = json.load(f)
        if args.meta and os.path.exists(args.meta):
            with open(args.meta, "r", encoding="utf-8-sig") as f:
                outline = _merge_meta(outline, json.load(f))
        report = validate(args.outline, args.pptx)
        manifest = render_manifest(args.pptx, outdir)
        render_info = {"pdf": None, "status": "pending", "degraded": False, "reason": ""}
        if args.render and os.path.exists(args.render):
            with open(args.render, "r", encoding="utf-8") as f:
                render_info = json.load(f)
        result = build_result(outline, args.pptx, report, manifest, render_info)
        result_path = args.result or os.path.join(outdir, "result.json")
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(json.dumps({"result": result_path, "result_check": check_result(result)},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
