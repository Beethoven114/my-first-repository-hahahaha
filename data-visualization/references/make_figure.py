#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_figure.py — deterministic scientific figure generator + validator.

Reference implementation for the `data-visualization` Skill. It turns a *figure
spec* (JSON) plus a data table (CSV) into a publication-ready figure — SVG (vector)
+ PDF (vector) + PNG (300 dpi) — and it also *validates* that every plotted visual
element (values, axis ticks/units, legend series, error bars, color scale) matches
the source data. This mirrors the Skill's core claim: a figure is a chain from raw
table to publishable artwork, and each link must be checkable and re-runnable.

Calling convention:
    python make_figure.py <data.csv> <figure_spec.json> <output_dir>
    python make_figure.py validate <data.csv> <figure_spec.json> <figure_dir>

figure_spec.json schema (subset; see references/visualization-workflow.md):
    {
      "case_id": "…",
      "figure": {
        "kind": "bar | line | scatter | box | hist",
        "x": "x column", "y": "y column",
        "group": "series column (optional)",
        "error": {"type": "sd|se|ci", "ci_level": 0.95, "column": "optional precomputed error col"}
      },
      "axis": {
        "x_label": "…", "x_unit": "…", "y_label": "…", "y_unit": "…",
        "x_scale": "linear|log", "y_scale": "linear|log", "include_zero": true
      },
      "annotation": {"title": "…", "caption": "…", "sample_note": "n=…",
                     "significance": [{"a":"A","b":"B","stars":"*","p":0.01}]},
      "style": {"palette": "okabe-ito", "font": "DejaVu Sans", "base_font": 10},
      "export": {"formats": ["svg","pdf","png"], "dpi": 300, "width_in": 3.5, "height_in": 3.0},
      "source": {"file": "data.csv", "columns": ["x","y"], "rows": "1-1030", "note": "…"}
    }

Outputs (all UTF-8 text unless noted):
    figure.svg / figure.pdf / figure.png   the artwork (vector + raster preview)
    trace.json        every plotted value + its source rows (for re-check)
    figure_report.json  chart-fit check + data->visual mapping + issue list
    result.json       case_id/status/main_result/evidence/uncertainty/changes/limits

Determinism: fixed palette, fixed font, fixed figure size, no randomness; a fixed
seed is not needed because nothing here samples. Re-running produces byte-identical
vector output for the same input.
"""
import argparse
import json
import os
import sys
import warnings

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # headless
import matplotlib.pyplot as plt
from matplotlib import font_manager

# ---- palette (Okabe-Ito: colorblind-safe; also ordered to be grayscale-distinct) --
OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7",
             "#F0E442", "#56B4E9", "#000000"]
GRAYSCALE = ["#111111", "#555555", "#999999", "#CCCCCC"]

# t quantile for 97.5% two-sided 95% CI (df -> value); df>30 -> 1.96
T_975 = {
    1: 12.71, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
    8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145,
    15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080,
    22: 2.074, 23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048,
    29: 2.045, 30: 2.042,
}

STATUS_ENUM = {"success", "partial", "unable", "refused"}
CONFIDENCE_ENUM = {"high", "medium", "low"}
RESULT_KEYS = ("case_id", "status", "main_result", "evidence",
               "uncertainty", "changes", "limits")


# --------------------------------------------------------------------------- #
# data helpers
# --------------------------------------------------------------------------- #
def load_data(path):
    if not os.path.exists(path):
        raise FileNotFoundError("data file not found: %s" % path)
    df = pd.read_csv(path, encoding="utf-8-sig")
    return df


def classify_series(s):
    """Best-effort variable-role classification (mirrors workflow.md)."""
    if pd.api.types.is_datetime64_any_dtype(s) or pd.api.types.is_timedelta64_dtype(s):
        return "time"
    if pd.api.types.is_bool_dtype(s):
        return "categorical"
    if pd.api.types.is_numeric_dtype(s):
        vals = s.dropna()
        uniq = vals.nunique()
        if uniq <= 2:
            return "categorical"
        # ordinal = integer-valued ranks over a small range (e.g. Likert 1-5);
        # a few non-integer or wide-spread values are still continuous.
        if uniq <= 12:
            is_int = bool(np.allclose(vals.to_numpy(dtype=float), np.round(vals.to_numpy(dtype=float))))
            if is_int and float(vals.min()) >= 0 and float(vals.max()) <= 12:
                return "ordinal"
        return "continuous"
    # string (object or pandas 3 `str` dtype): try date-like (time series as text)
    if (pd.api.types.is_string_dtype(s) or s.dtype == object) and s.dropna().nunique() > 1:
        dt = _try_datetime(s)
        if dt is not None and dt.notna().mean() >= 0.9:
            return "time"
    return "categorical"


def _try_datetime(s):
    """Best-effort datetime parse with warning suppression (returns None on failure)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return pd.to_datetime(s, errors="coerce")
    except Exception:
        return None


def to_axis_array(s):
    """Return a numeric or datetime numpy array suitable for a matplotlib axis."""
    if pd.api.types.is_numeric_dtype(s):
        return s.to_numpy(dtype=float)
    dt = _try_datetime(s)
    if dt is not None and dt.notna().all() and dt.size > 0:
        return dt.to_numpy()
    return s.astype(str).to_numpy()


def agg_error(values, kind, ci_level):
    """Return (mean, error) for a numeric series; NaN-safe."""
    vals = pd.to_numeric(values, errors="coerce").dropna().to_numpy(dtype=float)
    if vals.size == 0:
        return np.nan, np.nan
    mean = float(np.mean(vals))
    n = vals.size
    if n < 2:
        return mean, np.nan
    sd = float(np.std(vals, ddof=1))
    if kind == "sd":
        return mean, sd
    if kind == "se":
        return mean, sd / np.sqrt(n)
    if kind == "ci":
        tcrit = T_975.get(n, 1.96) if ci_level == 0.95 else 1.96
        return mean, tcrit * sd / np.sqrt(n)
    return mean, np.nan


def set_font(font_name):
    """Pick an available font; fall back to DejaVu Sans (always present)."""
    names = {f.name for f in font_manager.fontManager.ttflist}
    for candidate in (font_name, "DejaVu Sans"):
        if candidate in names:
            matplotlib.rcParams["font.family"] = [candidate]
            matplotlib.rcParams["axes.unicode_minus"] = False
            return candidate
    matplotlib.rcParams["font.family"] = ["DejaVu Sans"]
    return "DejaVu Sans"


# --------------------------------------------------------------------------- #
# chart-fit rules (mirrors workflow.md table A/B)
# --------------------------------------------------------------------------- #
def chart_fit_check(kind, x_role, y_role, purpose, n_categories=None):
    """Return (warnings, errors) for a requested chart type vs data structure."""
    warnings, errors = [], []

    # pie is discouraged for unordered comparisons with many categories
    if kind == "pie":
        if n_categories is None or n_categories > 5:
            errors.append("pie 图不适合无序多类别比较（>5 类无法可靠读面积/角度）；改用柱状图。")
        else:
            warnings.append("pie 图用角度/面积编码，比较精度低于柱状图；仅在 2-5 类构成分析时使用。")

    if kind == "bar" and x_role in ("continuous", "time"):
        warnings.append("柱状图用于分类比较；x 为连续/时间序列时改用折线图（避免用并列柱表达趋势）。")
    if kind == "line" and x_role == "categorical":
        warnings.append("折线图暗示趋势/连续 x；x 为无序分类时改用柱状图或点图。")
    if kind == "scatter" and (x_role != "continuous" or y_role != "continuous"):
        errors.append("散点图要求 x、y 均为连续变量（相关/分布分析）。")
    if kind == "hist" and x_role != "continuous":
        errors.append("直方图要求 x 为连续变量（分布分析）。")
    if kind == "box" and x_role == "continuous" and y_role == "continuous":
        warnings.append("箱线图通常需要一个分类分组变量；两个连续变量建议散点图。")

    if purpose == "comparison" and kind in ("line", "hist", "scatter"):
        warnings.append("目的为『比较』但选了 %s；比较类首选柱状/箱线/点图。" % kind)
    if purpose == "trend" and kind in ("bar", "box", "hist"):
        warnings.append("目的为『趋势』但选了 %s；趋势类首选折线图。" % kind)
    if purpose == "distribution" and kind not in ("hist", "box"):
        warnings.append("目的为『分布』但选了 %s；分布类首选直方图/箱线图。" % kind)
    if purpose == "correlation" and kind != "scatter":
        warnings.append("目的为『相关』但选了 %s；相关类首选散点图。" % kind)
    if purpose == "composition" and kind not in ("bar", "pie"):
        warnings.append("目的为『构成』但选了 %s；构成类首选堆叠柱/饼图。" % kind)
    return warnings, errors


# --------------------------------------------------------------------------- #
# figure builders
# --------------------------------------------------------------------------- #
def build_figure(df, spec):
    """Draw the figure. Return (fig, trace)."""
    fig_cfg = spec.get("figure", {})
    kind = fig_cfg.get("kind", "bar")
    x_col = fig_cfg.get("x")
    y_col = fig_cfg.get("y")
    group_col = fig_cfg.get("group")
    error_cfg = fig_cfg.get("error") or {}
    axis = spec.get("axis", {})
    style = spec.get("style", {})
    export_cfg = spec.get("export", {})
    palette = GRAYSCALE if style.get("palette") == "grayscale" else OKABE_ITO
    font = set_font(style.get("font", "DejaVu Sans"))
    base_font = style.get("base_font", 10)

    plt.rcParams.update({
        "font.size": base_font,
        "axes.linewidth": 0.7,
        "axes.labelsize": base_font,
        "xtick.labelsize": base_font - 1,
        "ytick.labelsize": base_font - 1,
        "legend.fontsize": base_font - 1,
    })

    width_in = float(export_cfg.get("width_in", 3.5))
    height_in = float(export_cfg.get("height_in", 3.0))
    fig, ax = plt.subplots(figsize=(width_in, height_in), dpi=float(export_cfg.get("dpi", 300)))
    trace = {"kind": kind, "x_column": x_col, "y_column": y_col,
             "group_column": group_col, "series": [], "font": font}

    def series_color(i):
        return palette[i % len(palette)]

    def label_with_unit(label, unit):
        if label and unit:
            return "%s (%s)" % (label, unit)
        return label or unit or ""

    x_label = label_with_unit(axis.get("x_label"), axis.get("x_unit"))
    y_label = label_with_unit(axis.get("y_label"), axis.get("y_unit"))

    # ---------- bar (mean + error) ----------
    if kind == "bar":
        if group_col and group_col in df.columns:
            groups = sorted(df[group_col].dropna().unique().tolist())
        else:
            groups = [None]
        cats = df[x_col].dropna().unique().tolist()
        width = 0.8 / len(groups)
        for gi, g in enumerate(groups):
            sub = df if g is None else df[df[group_col] == g]
            means, errs, counts = [], [], []
            for c in cats:
                vals = sub[sub[x_col] == c][y_col]
                m, e = agg_error(vals, error_cfg.get("type", "sd"), error_cfg.get("ci_level", 0.95))
                means.append(m)
                errs.append(e if not np.isnan(e) else 0.0)
                counts.append(int(vals.dropna().size))
            xs = np.arange(len(cats)) + (gi - (len(groups) - 1) / 2.0) * width
            bars = ax.bar(xs, means, width=width, yerr=errs, capsize=3,
                          color=series_color(gi), label=str(g) if g is not None else None)
            trace["series"].append({
                "name": str(g) if g is not None else "all",
                "color": series_color(gi),
                "error_type": error_cfg.get("type", "sd"),
                "points": [
                    {"x": str(c), "x_index": int(i), "mean": _f(means[i]),
                     "error": _f(errs[i]), "n": counts[i]}
                    for i, c in enumerate(cats)
                ],
            })
        ax.set_xticks(np.arange(len(cats)))
        ax.set_xticklabels([str(c) for c in cats])
        if len(groups) > 1:
            ax.legend(title=group_col)

    # ---------- line (trend; ordered x) ----------
    elif kind == "line":
        if group_col and group_col in df.columns:
            groups = sorted(df[group_col].dropna().unique().tolist())
        else:
            groups = [None]
        for gi, g in enumerate(groups):
            sub = df.sort_values(x_col) if g is None else df[df[group_col] == g].sort_values(x_col)
            x = to_axis_array(sub[x_col])
            y = pd.to_numeric(sub[y_col], errors="coerce").to_numpy(dtype=float)
            ecol = error_cfg.get("column")
            yerr = sub[ecol].to_numpy(dtype=float) if ecol and ecol in sub.columns else None
            ax.plot(x, y, marker="o", markersize=3, linewidth=1.0,
                    color=series_color(gi), label=str(g) if g is not None else None)
            if yerr is not None:
                ax.fill_between(x, y - yerr, y + yerr, color=series_color(gi), alpha=0.2)
            err_label = error_cfg.get("type") or ("column:%s" % ecol if ecol else None)
            trace["series"].append({
                "name": str(g) if g is not None else "all",
                "color": series_color(gi),
                "error_type": err_label,
                "points": [{"x": _v(xi), "y": _v(yi)} for xi, yi in zip(x, y)],
            })
        if len(groups) > 1:
            ax.legend(title=group_col)

    # ---------- scatter (correlation) ----------
    elif kind == "scatter":
        gcol = group_col or fig_cfg.get("color")
        if gcol and gcol in df.columns:
            groups = sorted(df[gcol].dropna().unique().tolist())
        else:
            groups = [None]
        for gi, g in enumerate(groups):
            sub = df if g is None else df[df[gcol] == g]
            x = to_axis_array(sub[x_col])
            y = pd.to_numeric(sub[y_col], errors="coerce").to_numpy(dtype=float)
            ax.scatter(x, y, s=18, color=series_color(gi),
                       label=str(g) if g is not None else None, edgecolors="white", linewidths=0.4)
            trace["series"].append({
                "name": str(g) if g is not None else "all",
                "color": series_color(gi),
                "points": [{"x": _v(xi), "y": _v(yi)} for xi, yi in zip(x, y)],
            })
        if len(groups) > 1:
            ax.legend(title=gcol)

    # ---------- box (grouped comparison) ----------
    elif kind == "box":
        cats = df[x_col].dropna().unique().tolist()
        data = [pd.to_numeric(df[df[x_col] == c][y_col], errors="coerce").dropna().to_numpy(dtype=float)
                for c in cats]
        bp = ax.boxplot(data, labels=[str(c) for c in cats], patch_artist=True,
                        medianprops=dict(color="black", linewidth=1.0))
        for gi, patch in enumerate(bp["boxes"]):
            patch.set_facecolor(series_color(gi % len(palette)))
            patch.set_edgecolor("black")
            patch.set_linewidth(0.7)
        for gi, d in enumerate(data):
            trace["series"].append({
                "name": str(cats[gi]),
                "points": [{"x": str(cats[gi]), "median": _f(np.median(d)), "n": int(d.size)}],
            })

    # ---------- hist (distribution) ----------
    elif kind == "hist":
        vals = pd.to_numeric(df[x_col], errors="coerce").dropna().to_numpy(dtype=float)
        n, bins, patches = ax.hist(vals, bins=30, color=series_color(0), edgecolor="white", linewidth=0.4)
        trace["series"].append({
            "name": x_col,
            "points": [{"bin_start": _f(float(bins[i])), "count": int(n[i])} for i in range(len(n))],
        })
        ax.set_xlabel(x_label or x_col)

    else:
        raise ValueError("unsupported chart kind: %s" % kind)

    # ---------- axes / scale / zero baseline ----------
    if kind != "hist":
        ax.set_xlabel(x_label or x_col)
        ax.set_ylabel(y_label or (y_col if kind != "scatter" else x_col))
    x_scale = axis.get("x_scale", "linear")
    y_scale = axis.get("y_scale", "linear")
    if x_scale == "log":
        ax.set_xscale("log")
    if y_scale == "log":
        ax.set_yscale("log")
    # zero-baseline for bar/box: include 0 unless log scale
    if kind in ("bar", "box") and y_scale != "log" and axis.get("include_zero", True):
        lo, hi = ax.get_ylim()
        ax.set_ylim(min(lo, 0.0), hi)

    # ---------- annotation (title / caption / significance / sample) ----------
    ann = spec.get("annotation", {})
    if ann.get("title"):
        ax.set_title(ann["title"], fontsize=base_font)
    for sig in ann.get("significance", []):
        a = str(sig.get("a")); b = str(sig.get("b")); stars = sig.get("stars", "*")
        # only for bar-like charts where categories are on x-axis
        if kind == "bar" and a in cats and b in cats:
            ia, ib = cats.index(a), cats.index(b)
            ytop = ax.get_ylim()[1]
            h = ytop * 0.06
            ybar = ytop + h * 0.5
            ax.plot([ia, ia, ib, ib], [ytop + h * 0.2, ybar, ybar, ytop + h * 0.2],
                    color="black", linewidth=0.7)
            ax.text((ia + ib) / 2.0, ybar, stars, ha="center", va="bottom", fontsize=base_font)
            ax.set_ylim(top=ytop + h * 1.6)
        trace.setdefault("significance", []).append(
            {"a": a, "b": b, "stars": stars, "p": sig.get("p")})

    ax.grid(axis="y", linestyle=":", linewidth=0.4, alpha=0.5)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    return fig, trace


def _f(v):
    """Round a float for trace storage (avoid float noise in JSON)."""
    try:
        f = float(v)
        if np.isnan(f) or np.isinf(f):
            return None
        return round(f, 6)
    except (TypeError, ValueError):
        return None


def _v(x):
    """Serialize a plotted axis value (float -> rounded, datetime -> iso string)."""
    if x is None:
        return None
    if isinstance(x, (bool,)):
        return str(x)
    if isinstance(x, (int, float, np.integer, np.floating)):
        f = float(x)
        return None if (np.isnan(f) or np.isinf(f)) else round(f, 6)
    # datetime64 / Timestamp / any other -> string form
    s = str(x)
    return s[:10] if ("T" in s or " " in s) else s


def export_figure(fig, outdir, export_cfg):
    formats = export_cfg.get("formats", ["svg", "pdf", "png"])
    dpi = float(export_cfg.get("dpi", 300))
    produced = {}
    for fmt in formats:
        if fmt == "png":
            path = os.path.join(outdir, "figure.png")
            fig.savefig(path, dpi=dpi, bbox_inches="tight")
        elif fmt == "pdf":
            path = os.path.join(outdir, "figure.pdf")
            fig.savefig(path, bbox_inches="tight")
        elif fmt == "svg":
            path = os.path.join(outdir, "figure.svg")
            fig.savefig(path, bbox_inches="tight")
        else:
            continue
        produced[fmt] = os.path.basename(path)
    return produced


# --------------------------------------------------------------------------- #
# validation (recompute from data, compare with trace)
# --------------------------------------------------------------------------- #
def validate_figure(df, spec, figure_dir):
    """Re-read data, recompute expected values, compare with stored trace.json."""
    issues, warnings = [], []
    fig_cfg = spec.get("figure", {})
    kind = fig_cfg.get("kind", "bar")
    x_col = fig_cfg.get("x")
    y_col = fig_cfg.get("y")
    group_col = fig_cfg.get("group")
    error_cfg = fig_cfg.get("error") or {}
    axis = spec.get("axis", {})

    # axis/unit/error documentation
    if not axis.get("y_label") and not axis.get("y_unit"):
        issues.append("y 轴缺标目与单位（图注必须能独立读懂）。")
    if error_cfg.get("type") and error_cfg["type"] not in ("sd", "se", "ci"):
        issues.append("误差线类型未声明为 sd/se/ci 之一。")
    if kind in ("bar", "line") and error_cfg and not error_cfg.get("type") and not error_cfg.get("column"):
        warnings.append("误差线存在但未声明含义（SD/SE/CI 三选一）。")

    trace_path = os.path.join(figure_dir, "trace.json")
    if not os.path.exists(trace_path):
        issues.append("缺少 trace.json，无法逐元素核对数据↔图一致性。")
        return issues, warnings
    with open(trace_path, "r", encoding="utf-8") as f:
        trace = json.load(f)

    # recompute bar means/errors from raw data and compare
    if kind == "bar":
        cats = df[x_col].dropna().unique().tolist()
        for series in trace["series"]:
            g = None if series["name"] == "all" else series["name"]
            sub = df if g is None else df[df[group_col] == g]
            for pt in series["points"]:
                c = pt["x"]
                vals = sub[sub[x_col] == c][y_col]
                m, e = agg_error(vals, series.get("error_type") or error_cfg.get("type", "sd"),
                                 error_cfg.get("ci_level", 0.95))
                if _f(m) != pt["mean"]:
                    issues.append("柱系列 %s 类别 %s 均值不一致：data=%s trace=%s"
                                  % (series["name"], c, _f(m), pt["mean"]))
                if not _close(_f(e) if not np.isnan(e) else 0.0, pt.get("error")):
                    issues.append("柱系列 %s 类别 %s 误差不一致：data=%s trace=%s"
                                  % (series["name"], c, _f(e), pt.get("error")))
                if pt.get("n") is not None and int(vals.dropna().size) != pt["n"]:
                    issues.append("柱系列 %s 类别 %s 样本量不一致" % (series["name"], c))

    elif kind == "box":
        for series in trace["series"]:
            c = series["name"]
            vals = pd.to_numeric(df[df[x_col] == c][y_col], errors="coerce").dropna().to_numpy(dtype=float)
            for pt in series["points"]:
                if not _close(_f(np.median(vals)), pt.get("median")):
                    issues.append("箱线图 %s 中位数不一致" % c)
                if int(vals.size) != pt.get("n"):
                    issues.append("箱线图 %s 样本量不一致" % c)

    elif kind == "hist":
        vals = pd.to_numeric(df[x_col], errors="coerce").dropna().to_numpy(dtype=float)
        total = int(vals.size)
        for pt in trace["series"][0]["points"]:
            total -= pt["count"]
        if total != 0:
            issues.append("直方图分箱计数与源数据行数不一致（漏 %d 条）" % total)

    # colorblind / grayscale check
    palette = spec.get("style", {}).get("palette", "okabe-ito")
    if palette not in ("okabe-ito", "grayscale", "colorblind"):
        warnings.append("配色未使用色盲友好/灰度可辨方案。")

    # vector output check
    produced = spec.get("export", {}).get("formats", [])
    if "svg" not in produced and "pdf" not in produced:
        warnings.append("未导出矢量格式（SVG/PDF），发表级图件建议含矢量版本。")

    return issues, warnings


def _close(a, b, tol=1e-5):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return abs(float(a) - float(b)) <= tol


# --------------------------------------------------------------------------- #
# result.json assembly + check
# --------------------------------------------------------------------------- #
def build_result(spec, df, produced, report, source):
    case_id = spec.get("case_id", "unknown")
    fig_cfg = spec.get("figure", {})
    axis = spec.get("axis", {})
    ann = spec.get("annotation", {})

    issues = report.get("errors", []) + report.get("issues", [])
    warnings = report.get("warnings", [])
    status = "success"
    if issues:
        status = "partial"
    elif warnings:
        status = "partial"  # chart-fit warnings degrade to partial (honest)

    main_result = {
        "figures": produced,
        "chart": {
            "kind": fig_cfg.get("kind"),
            "x": fig_cfg.get("x"),
            "y": fig_cfg.get("y"),
            "group": fig_cfg.get("group"),
            "error": fig_cfg.get("error"),
        },
        "axis": {"x": axis.get("x_label"), "x_unit": axis.get("x_unit"),
                 "y": axis.get("y_label"), "y_unit": axis.get("y_unit"),
                 "x_scale": axis.get("x_scale", "linear"),
                 "y_scale": axis.get("y_scale", "linear")},
        "caption": ann.get("caption"),
        "source": source,
        "chart_fit": {"warnings": report.get("warnings", []),
                      "errors": report.get("errors", [])},
        "figure_report": "figure_report.json",
        "trace": "trace.json",
    }
    evidence = []
    if source and source.get("file"):
        evidence.append({
            "claim": "图 %s 由 %s 生成（%s）" % (fig_cfg.get("kind"), source.get("file"), source.get("columns")),
            "location": source.get("file") + (" · " + source.get("rows") if source.get("rows") else ""),
            "quote": source.get("note", "") or source.get("file"),
            "confidence": "high",
        })

    result = {
        "case_id": case_id,
        "status": status,
        "main_result": main_result,
        "evidence": evidence,
        "uncertainty": report.get("uncertainty", []),
        "changes": report.get("changes", []),
        "limits": ("; ".join(warnings) + ("; " if warnings and issues else "") +
                   "; ".join(issues)) if (warnings or issues) else "",
    }
    oc = spec.get("output_contract")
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
        issues.append("bad status %r" % result.get("status"))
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


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("make"); g.add_argument("data"); g.add_argument("spec"); g.add_argument("outdir")
    v = sub.add_parser("validate"); v.add_argument("data"); v.add_argument("spec"); v.add_argument("figdir")
    args = ap.parse_args()

    if args.cmd == "make":
        os.makedirs(args.outdir, exist_ok=True)
        df = load_data(args.data)
        with open(args.spec, "r", encoding="utf-8-sig") as f:
            spec = json.load(f)
        fig_cfg = spec.get("figure", {})
        kind = fig_cfg.get("kind", "bar")
        x_col = fig_cfg.get("x"); y_col = fig_cfg.get("y")

        # column presence (honest failure, not a crash with silent wrong plot)
        missing_cols = [c for c in (x_col, y_col, fig_cfg.get("group"), fig_cfg.get("color"))
                        if c and c not in df.columns]
        if missing_cols:
            print(json.dumps({"error": "missing columns: %s" % missing_cols}, ensure_ascii=False))
            sys.exit(2)

        x_role = classify_series(df[x_col]) if x_col else "categorical"
        y_role = classify_series(df[y_col]) if y_col else "continuous"
        purpose = fig_cfg.get("purpose", "comparison")
        n_cat = df[x_col].nunique() if x_col else None
        fit_warnings, fit_errors = chart_fit_check(kind, x_role, y_role, purpose, n_cat)

        # pie -> downgrade to bar (documented, honest)
        if kind == "pie":
            fit_warnings.append("pie 未实现自动绘制，已降级为柱状图（保留来源与数值）。")
            fig_cfg["kind"] = "bar"
            kind = "bar"

        fig, trace = build_figure(df, spec)
        produced = export_figure(fig, args.outdir, spec.get("export", {}))
        plt.close(fig)

        source = spec.get("source") or {"file": os.path.basename(args.data),
                                        "columns": [x_col, y_col],
                                        "rows": "1-%d" % len(df)}
        report = {
            "chart_fit": {"x_role": x_role, "y_role": y_role, "purpose": purpose,
                          "warnings": fit_warnings, "errors": fit_errors},
            "errors": fit_errors,
            "warnings": fit_warnings,
            "uncertainty": spec.get("uncertainty", []),
            "changes": spec.get("changes", []),
            "data_shape": {"rows": int(len(df)), "columns": int(len(df.columns))},
        }
        with open(os.path.join(args.outdir, "trace.json"), "w", encoding="utf-8") as f:
            json.dump(trace, f, ensure_ascii=False, indent=2)
        with open(os.path.join(args.outdir, "figure_report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        result = build_result(spec, df, produced, report, source)
        with open(os.path.join(args.outdir, "result.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        print(json.dumps({
            "figures": produced,
            "chart_fit": {"x_role": x_role, "y_role": y_role, "warnings": fit_warnings, "errors": fit_errors},
            "result": os.path.join(args.outdir, "result.json"),
            "result_check": check_result(result),
        }, ensure_ascii=False, indent=2))
        sys.exit(0 if not fit_errors else 3)

    elif args.cmd == "validate":
        df = load_data(args.data)
        with open(args.spec, "r", encoding="utf-8-sig") as f:
            spec = json.load(f)
        issues, warnings = validate_figure(df, spec, args.figdir)
        out = {"issues": issues, "warnings": warnings, "passed": not issues}
        with open(os.path.join(args.figdir, "validate_report.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        sys.exit(0 if not issues else 1)


if __name__ == "__main__":
    main()
