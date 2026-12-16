#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adapt_template.py — deterministic template/layout adaptation + validation.

Reference implementation for the `ppt-template-adaptation` Skill. It re-homes an
existing deck into a target template's master/layout system so that the theme
(fonts/colors/placeholders) is *actually inherited*, instead of just pasting text
onto a blank canvas. It then checks overflow, figure/scaling hints, and batch
consistency, and emits a render manifest.

What it does NOT do (mirror SKILL.md boundaries): it does not redesign scientific
figures, does not invent content, and does not edit the source deck in place — it
always writes a NEW adapted file.

Usage:
  python adapt_template.py adapt --template t.pptx --source s.pptx --out o.pptx \
        [--policy policy.json] [--outdir dir]
  python adapt_template.py validate --pptx o.pptx --template t.pptx [--outdir dir]
  python adapt_template.py render   --pptx o.pptx [--outdir dir]   # needs soffice

Policy JSON (optional; defaults below):
  { "title": {"font":"Microsoft YaHei","size":28,"color":"1F4E79"},
    "body":  {"font":"Microsoft YaHei","size":18,"color":"222222"},
    "footer":{"font":"Microsoft YaHei","size":9,"color":"666666"} }
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.enum.shapes import PP_PLACEHOLDER_TYPE as PHT

# placeholder types that can hold a title / body (python-pptx enum values)
TITLE_TYPES = {PHT.TITLE, PHT.CENTER_TITLE, PHT.SUBTITLE}
BODY_TYPES = {PHT.BODY, PHT.OBJECT}

DEFAULT_POLICY = {
    "title": {"font": "Microsoft YaHei", "size": 28, "color": "1F4E79"},
    "body": {"font": "Microsoft YaHei", "size": 18, "color": "222222"},
    "footer": {"font": "Microsoft YaHei", "size": 9, "color": "666666"},
}

# layout name substrings -> role
LAYOUT_HINTS = {
    "title": ("title slide", "title"),
    "section": ("section header", "section"),
    "content": ("title and content", "content", "title only", "two content"),
}

CHARS_PER_LINE = 78
MAX_TITLE_CHARS = 60

# ---- result.json contract (round 2) -------------------------------------------
RESULT_KEYS = ("case_id", "status", "main_result", "evidence",
               "uncertainty", "changes", "limits")
STATUS_ENUM = {"success", "partial", "unable", "refused"}
CONFIDENCE_ENUM = {"high", "medium", "low"}


def _hex_rgb(h):
    h = h.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _load_policy(path):
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    return dict(DEFAULT_POLICY)


def _find_layout(prs, role):
    hints = LAYOUT_HINTS.get(role, ())
    layouts = prs.slide_layouts
    for h in hints:
        for idx, lo in enumerate(layouts):
            if lo.name and h in lo.name.lower():
                return idx
    # fallback: first layout with a title placeholder, else blank (usually 6)
    for idx, lo in enumerate(layouts):
        if any(ph.placeholder_format.type in TITLE_TYPES for ph in lo.placeholders):
            return idx
    return 6


def _set_run(run, spec):
    run.font.name = spec.get("font", "Microsoft YaHei")
    run.font.size = Pt(int(spec.get("size", 18)))
    run.font.color.rgb = _hex_rgb(spec.get("color", "222222"))


def _style_placeholder(ph, spec):
    if not ph.has_text_frame:
        return
    for para in ph.text_frame.paragraphs:
        for run in para.runs:
            _set_run(run, spec)


def _fill_title(slide, text, title_policy):
    ph = None
    for s in slide.placeholders:
        if s.placeholder_format.type in TITLE_TYPES:
            ph = s
            break
    if ph is None and slide.placeholders:
        ph = slide.placeholders[0]
    if ph is None:
        return
    ph.text_frame.text = text
    _style_placeholder(ph, title_policy)


def _fill_body(slide, lines, body_policy):
    ph = None
    for s in slide.placeholders:
        if s.placeholder_format.type in BODY_TYPES:
            ph = s
            break
    if ph is None:
        # title slides: subtitle placeholder holds the author/affiliation line
        for s in slide.placeholders:
            if s.placeholder_format.type == PHT.SUBTITLE:
                ph = s
                break
    if ph is None:
        # find any non-title placeholder
        for s in slide.placeholders:
            if s.placeholder_format.type not in TITLE_TYPES:
                ph = s
                break
    if ph is None:
        # no body placeholder: add a textbox inside the slide
        tb = slide.shapes.add_textbox(Inches(0.5), Inches(1.5), Inches(12.3), Inches(5.0))
        ph = tb
    if not ph.has_text_frame:
        return
    tf = ph.text_frame
    tf.text = ""
    first = True
    for ln in lines:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        r = p.add_run(); r.text = ln
        _set_run(r, body_policy)


def _add_footer(slide, text, footer_policy, slide_w):
    if not text:
        return
    tb = slide.shapes.add_textbox(Inches(0.5), Inches(7.02), Inches(slide_w - 1.0), Inches(0.4))
    tf = tb.text_frame
    tf.word_wrap = True
    r = tf.paragraphs[0].add_run(); r.text = text
    _set_run(r, footer_policy)


def extract_source(pptx_path):
    """Deterministic, lossy text extraction: per slide -> (title, [body lines], note)."""
    prs = Presentation(pptx_path)
    slides = []
    for slide in prs.slides:
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                t = shape.text_frame.text.strip()
                if t:
                    texts.append(t)
        # heuristic: longest/most-heading-like text is the title, rest is body
        title = texts[0] if texts else ""
        body = texts[1:] if len(texts) > 1 else []
        note = ""
        if slide.has_notes_slide:
            note = (slide.notes_slide.notes_text_frame.text or "").strip()
        slides.append({"title": title, "body": body, "note": note})
    return slides


def adapt(template_path, source_path, out_path, policy):
    tpl = Presentation(template_path)
    source_slides = extract_source(source_path)
    slide_w_in = tpl.slide_width / 914400

    # drop all existing slides from the template; keep its masters/layouts
    while len(tpl.slides):
        rId = tpl.slides._sldIdLst[0].rId
        tpl.part.drop_rel(rId)
        tpl.slides._sldIdLst.remove(tpl.slides._sldIdLst[0])

    for i, src in enumerate(source_slides):
        role = "title" if i == 0 else "content"
        if src["title"] and not src["body"] and i > 0:
            role = "section"
        layout_idx = _find_layout(tpl, role)
        slide = tpl.slides.add_slide(tpl.slide_layouts[layout_idx])

        if src["title"]:
            _fill_title(slide, src["title"], policy["title"])
        if src["body"]:
            _fill_body(slide, src["body"], policy["body"])
        _add_footer(slide, "来源回链占位（运行时填证据）", policy["footer"], slide_w_in)
        if src["note"]:
            slide.notes_slide.notes_text_frame.text = src["note"]

    tpl.save(out_path)
    return len(source_slides)


def _est_height(text, chars_per_line, size_pt):
    if not text:
        return 0.0
    lines = sum(max(1, -(-len(p) // chars_per_line)) for p in text.split("\n"))
    return lines * (size_pt * 1.22) / 72.0


def validate(pptx_path, template_path):
    prs = Presentation(pptx_path)
    tpl = Presentation(template_path)
    issues, warnings = [], []
    masters = set()
    fonts = {"title": set(), "body": set()}
    overflow = []
    notes_count = 0
    for i, slide in enumerate(prs.slides, start=1):
        if slide.has_notes_slide and (slide.notes_slide.notes_text_frame.text or "").strip():
            notes_count += 1
        if slide.slide_layout and slide.slide_layout.slide_master:
            masters.add(slide.slide_layout.slide_master.part.partname)
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            txt = shape.text_frame.text
            if not txt:
                continue
            # classify title vs body by font size of first run
            size = 0
            for p in shape.text_frame.paragraphs:
                for r in p.runs:
                    size = r.font.size.pt if r.font.size else size
                    fonts["title" if (r.font.size and r.font.size.pt >= 24) else "body"].add(r.font.name)
                    break
                if size:
                    break
            # overflow estimate vs shape height
            h = shape.height / 914400 if shape.height else 5.0
            est = _est_height(txt, CHARS_PER_LINE, size or 18)
            if est > h * 1.05:
                overflow.append("slide %d: '%s' est %.2fin > box %.2fin" % (i, txt[:30], est, h))
    if len(masters) > 1:
        issues.append("slides inherit from %d different masters: %s" % (len(masters), sorted(masters)))
    else:
        warnings.append("all slides share one master (good)")
    for k, v in fonts.items():
        if len(v) > 1:
            warnings.append("inconsistent %s fonts: %s" % (k, sorted(v)))
    if overflow:
        issues.append("overflow detected: %d shape(s)" % len(overflow))
    if len(prs.slides) and notes_count == 0:
        warnings.append("no speaker notes found on any slide (notes may have been lost during adaptation)")
    return {
        "pptx": os.path.basename(pptx_path),
        "template": os.path.basename(template_path),
        "slide_count": len(prs.slides),
        "masters": sorted(masters),
        "fonts": {k: sorted(v) for k, v in fonts.items()},
        "overflow": overflow,
        "notes_preserved": notes_count,
        "issues": issues,
        "warnings": warnings,
        "passed": not issues,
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
    """Return render_report dict. Degradation (no soffice) is explicit, not a crash."""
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


def _merge_meta(meta, extra):
    for k in ("case_id", "uncertainty", "changes", "limits", "output_contract"):
        if k in extra:
            meta[k] = extra[k]
    return meta


def build_result(meta, adapted_path, template_path, validation, manifest, render_info):
    """Assemble result.json (case_id/status/main_result/evidence/uncertainty/changes/limits)."""
    meta = meta or {}
    case_id = meta.get("case_id") or "unknown"
    status = "success"
    if not validation.get("slide_count"):
        status = "unable"
    elif validation.get("issues"):
        status = "partial"
    elif render_info and render_info.get("status") == "degraded":
        status = "partial"
    main_result = {
        "adapted_file": os.path.basename(adapted_path),
        "slide_count": validation.get("slide_count"),
        "template": {"file": os.path.basename(template_path),
                     "masters": validation.get("masters", [])},
        "render": {
            "pdf": (render_info or {}).get("pdf"),
            "png": manifest.get("required_previews", [])[1:],
            "status": (render_info or {}).get("status", "pending"),
        },
        "batch_check": {
            "passed": validation.get("passed"),
            "overflow": validation.get("overflow", []),
            "fonts": validation.get("fonts", {}),
            "notes_preserved": validation.get("notes_preserved"),
        },
    }
    result = {
        "case_id": case_id,
        "status": status,
        "main_result": main_result,
        "evidence": meta.get("evidence", []),
        "uncertainty": meta.get("uncertainty", []),
        "changes": meta.get("changes", []),
        "limits": (render_info or {}).get("reason", "") or meta.get("limits", ""),
    }
    oc = meta.get("output_contract")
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


def _load_meta(path):
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    return {}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("adapt")
    a.add_argument("--template", required=True); a.add_argument("--source", required=True)
    a.add_argument("--out", required=True); a.add_argument("--policy", default=None)
    a.add_argument("--meta", default=None); a.add_argument("--outdir", default=None)
    v = sub.add_parser("validate"); v.add_argument("--pptx", required=True); v.add_argument("--template", required=True); v.add_argument("--outdir", default=None)
    rd = sub.add_parser("render"); rd.add_argument("--pptx", required=True); rd.add_argument("--outdir", default=None)
    rs = sub.add_parser("result"); rs.add_argument("--pptx", required=True); rs.add_argument("--template", required=True)
    rs.add_argument("--result", default=None); rs.add_argument("--render", default=None); rs.add_argument("--meta", default=None); rs.add_argument("--outdir", default=None)
    args = ap.parse_args()
    outdir = args.outdir or os.path.dirname(args.out) or "."

    if args.cmd == "adapt":
        os.makedirs(outdir, exist_ok=True)
        policy = _load_policy(args.policy)
        meta = _load_meta(args.meta)
        n = adapt(args.template, args.source, args.out, policy)
        report = validate(args.out, args.template)
        manifest = render_manifest(args.out, outdir)
        render_info = {"pdf": None, "status": "pending", "degraded": False,
                       "reason": "render pending; run `render` or office_render/office_convert"}
        result = build_result(meta, args.out, args.template, report, manifest, render_info)
        for name, obj in (("validate_report.json", report), ("render_manifest.json", manifest), ("result.json", result)):
            with open(os.path.join(outdir, name), "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, indent=2)
        print(json.dumps({"adapted": args.out, "slides": n, "validation": report,
                          "render_manifest": manifest,
                          "result": os.path.join(outdir, "result.json"),
                          "result_check": check_result(result)}, ensure_ascii=False, indent=2))
    elif args.cmd == "validate":
        report = validate(args.pptx, args.template)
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
        # "degraded" (no soffice) is an expected, handled fallback -> exit 0
    elif args.cmd == "result":
        os.makedirs(outdir, exist_ok=True)
        meta = _load_meta(args.meta)
        report = validate(args.pptx, args.template)
        manifest = render_manifest(args.pptx, outdir)
        render_info = {"pdf": None, "status": "pending", "degraded": False, "reason": ""}
        if args.render and os.path.exists(args.render):
            with open(args.render, "r", encoding="utf-8") as f:
                render_info = json.load(f)
        result = build_result(meta, args.pptx, args.template, report, manifest, render_info)
        result_path = args.result or os.path.join(outdir, "result.json")
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(json.dumps({"result": result_path, "result_check": check_result(result)},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
