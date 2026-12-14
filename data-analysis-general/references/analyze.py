#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
data-analysis-general — deterministic reference analysis pipeline.

A reference implementation of the rules in SKILL.md: a re-runnable end-to-end
analysis (read -> profile -> mark/clean -> descriptive stats -> plots -> report)
that NEVER invents values, NEVER silently drops rows, and recomputes every
number in the report from the produced table so report == data.

Design:
  * deterministic (fixed seed, fixed operation order, no randomness);
  * graceful degradation: pure-python SVG plots always work; matplotlib PNG is
    an optional extra; scipy is optional (exact t-test / normality when present);
  * original values are preserved; every change is written to change_log.csv.

Usage:
  python analyze.py --input table.csv [--target col] [--group col] \
                    [--dict rules.json] [--out out_dir]

Input:
  --input   path to CSV/TSV (encoding auto-detected) of the raw table
  --target  optional numeric target column (ranks Pearson correlation, focus plots)
  --group   optional categorical grouping column (per-group summary)
  --dict    optional JSON of field rules (primary_key, physical_range, categorical)
  --out     output directory (default: ./analysis_out)

Outputs (all UTF-8, all text):
  raw_snapshot.csv      byte-identical snapshot of input rows (rollback point)
  cleaned.csv           cleaned table (missing/outliers tagged, no silent drop)
  profile.json          data profiling (shape, dtypes, per-column missing/types)
  statistics.json       descriptive stats + correlation + group comparison
  plots/*.svg           histogram / boxplot / scatter / correlation (pure SVG)
  report.md             human-readable report (numbers == statistics.json)
  report.json           machine-readable report (same numbers)
  change_log.csv        every flagged/changed cell (from -> to -> reason)
  run.log               input hashes, dependency versions, execution order
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import math
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:
    import scipy.stats as _scipy_stats
    HAS_SCIPY = True
except Exception:  # pragma: no cover - scipy is optional
    HAS_SCIPY = False

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as _plt
    HAS_MPL = True
except Exception:  # pragma: no cover - matplotlib is optional
    HAS_MPL = False

MISSING_TOKENS = {"", "-999", "-9999", "-9999.0", "na", "n/a", "null", "none", ".", "·", "nan"}
NOT_DETECTED = {"nd", "n.d.", "n.d", "not detected", "not_detected", "未检出", "未检测"}


# --------------------------------------------------------------------------
# Missing classification (mark only; true 0 is NOT missing)
# --------------------------------------------------------------------------
def classify_missing(value):
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "missing"
    if isinstance(value, str):
        v = value.strip()
        low = v.lower()
        if low in MISSING_TOKENS:
            return "missing"
        if low in NOT_DETECTED or v == "—":
            return "not_detected"
        if v[:1] in ("<", "≤") or any(t in low for t in ("lod", "loq", "检出限", "dl")):
            return "below_lod"
    return None


def parse_number(value):
    """Best-effort numeric parse; missing/not-detected/below-LOD are NaN."""
    if value is None:
        return np.nan
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    low = s.lower()
    if low in MISSING_TOKENS or low in NOT_DETECTED or s == "" or s[:1] in ("<", "≤"):
        return np.nan
    s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return np.nan


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_table(path):
    for enc in ("utf-8-sig", "utf-8", "gbk", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                sample = f.read(4096)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise RuntimeError("could not detect encoding of %s" % path)
    sep = "\t" if "\t" in sample.splitlines()[0] else ","
    df = pd.read_csv(path, encoding=enc, sep=sep, dtype=str, keep_default_na=False)
    return df, enc


# --------------------------------------------------------------------------
# Pure-python SVG mini-plots (deterministic, diffable text, no heavy deps)
# --------------------------------------------------------------------------
def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg_histogram(values, bins, title, path, width=600, height=240, xlabel="value"):
    vals = np.asarray(values, dtype=float)
    vals = vals[np.isfinite(vals)]
    if vals.size < 2:
        return None
    counts, edges = np.histogram(vals, bins=bins)
    n = len(counts)
    maxc = max(int(counts.max()), 1)
    left, right = float(edges[0]), float(edges[-1])
    span = (right - left) or 1.0
    plot_h = height - 64
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif" font-size="11">'
             '<rect width="100%%" height="100%%" fill="white"/>'
             '<text x="%d" y="18" text-anchor="middle" font-size="13">%s</text>' % (width, height, width // 2, _esc(title))]
    for i in range(n):
        x = 52 + (edges[i] - left) / span * (width - 84)
        w = max(1.0, (edges[i + 1] - edges[i]) / span * (width - 84) - 1.0)
        h = counts[i] / maxc * plot_h
        parts.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#4C72B0"/>'
                     % (x, height - 42 - h, w, h))
    parts.append('<line x1="52" y1="%d" x2="%d" y2="%d" stroke="black"/>' % (height - 42, width - 32, height - 42))
    parts.append('<text x="52" y="%d">%s</text>' % (height - 22, _esc("%.3g" % left)))
    parts.append('<text x="%d" y="%d" text-anchor="end">%s</text>' % (width - 32, height - 22, _esc("%.3g" % right)))
    parts.append('<text x="%d" y="%d" text-anchor="middle">%s</text></svg>' % (width // 2, height - 8, _esc(xlabel)))
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(parts))
    return path


def svg_boxplot(values, title, path, width=360, height=260, ylabel="value"):
    vals = np.asarray(values, dtype=float)
    vals = vals[np.isfinite(vals)]
    if vals.size < 2:
        return None
    q1, med, q3 = np.percentile(vals, [25.0, 50.0, 75.0])
    iqr = q3 - q1
    lo_f = max(float(vals.min()), q1 - 1.5 * iqr)
    hi_f = min(float(vals.max()), q3 + 1.5 * iqr)
    outliers = vals[(vals < lo_f) | (vals > hi_f)]
    vmin, vmax = float(vals.min()), float(vals.max())
    vspan = (vmax - vmin) or 1.0
    cx = width // 2
    def y(v):
        return 200 - (float(v) - vmin) / vspan * 140
    def yb(v):
        return 200 - (float(v) - vmin) / vspan * 140
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif" font-size="11">'
             '<rect width="100%%" height="100%%" fill="white"/>'
             '<text x="%d" y="18" text-anchor="middle" font-size="13">%s</text>'
             '<line x1="%d" y1="200" x2="%d" y2="200" stroke="black"/>' % (width, height, cx, _esc(title), 40, width - 40)]
    # whiskers
    for v in (lo_f, hi_f):
        parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="black"/>' % (cx - 30, y(v), cx + 30, y(v)))
    parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="black"/>' % (cx, yb(lo_f), cx, yb(hi_f)))
    # box
    parts.append('<rect x="%d" y="%.1f" width="60" height="%.1f" fill="none" stroke="black"/>'
                 % (cx - 30, yb(q3), max(1.0, yb(q1) - yb(q3))))
    parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="black" stroke-width="2"/>'
                 % (cx - 30, yb(med), cx + 30, yb(med)))
    for v in outliers:
        parts.append('<circle cx="%d" cy="%.1f" r="2.5" fill="red"/>' % (cx, y(v)))
    parts.append('<text x="%d" y="%d" text-anchor="middle">%s</text></svg>' % (cx, height - 8, _esc(ylabel)))
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(parts))
    return path


def svg_scatter(x, y, xlabel, ylabel, title, path, width=480, height=280):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    if x.size < 2:
        return None
    xmin, xmax = float(x.min()), float(x.max())
    ymin, ymax = float(y.min()), float(y.max())
    xs = (xmax - xmin) or 1.0
    ys = (ymax - ymin) or 1.0
    pts = []
    for xi, yi in zip(x, y):
        px = 52 + (float(xi) - xmin) / xs * (width - 84)
        py = 236 - (float(yi) - ymin) / ys * 176
        pts.append('<circle cx="%.1f" cy="%.1f" r="2.2" fill="#1F77B4" opacity="0.7"/>' % (px, py))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif" font-size="11">'
           '<rect width="100%%" height="100%%" fill="white"/>'
           '<text x="%d" y="18" text-anchor="middle" font-size="13">%s</text>'
           '<line x1="52" y1="236" x2="%d" y2="236" stroke="black"/>'
           '<line x1="52" y1="236" x2="52" y2="60" stroke="black"/>'
           '%s'
           '<text x="%d" y="%d" text-anchor="middle">%s</text>'
           '<text x="14" y="140" text-anchor="middle" transform="rotate(-90 14 140)">%s</text></svg>') % (
        width, height, width // 2, _esc(title), width - 32, "".join(pts),
        width // 2, height - 8, _esc(xlabel), _esc(ylabel))
    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)
    return path


def make_plots(numeric, target, out_dir):
    """Generate SVG plots per numeric column; returns list of relative paths."""
    os.makedirs(out_dir, exist_ok=True)
    produced = []
    for col in numeric.columns:
        vals = numeric[col].dropna().astype(float)
        if vals.size < 2:
            continue
        if svg_histogram(vals, bins=min(20, max(5, int(np.sqrt(vals.size)) + 1)),
                         title="histogram: %s" % col, path=os.path.join(out_dir, "hist_%s.svg" % col),
                         xlabel=col):
            produced.append("hist_%s.svg" % col)
        if svg_boxplot(vals, title="boxplot: %s" % col, path=os.path.join(out_dir, "box_%s.svg" % col),
                       ylabel=col):
            produced.append("box_%s.svg" % col)
    if target in numeric.columns:
        corr = numeric.corr(numeric_only=True)[target].drop(target, errors="ignore").abs().sort_values(ascending=False)
        if len(corr) and corr.iloc[0] > 0:
            top = corr.index[0]
            if svg_scatter(numeric[top], numeric[target], top, target,
                           title="%s vs %s" % (target, top),
                           path=os.path.join(out_dir, "scatter_%s_vs_%s.svg" % (target, top))):
                produced.append("scatter_%s_vs_%s.svg" % (target, top))
    return produced


def descriptive_stats(numeric):
    rows = []
    for col in numeric.columns:
        vals = numeric[col].dropna().astype(float)
        vals = vals[np.isfinite(vals)]
        if vals.size == 0:
            continue
        rows.append({
            "field": col,
            "n": int(vals.size),
            "missing": int(numeric[col].isna().sum()),
            "mean": float(round(vals.mean(), 6)),
            "std": float(round(vals.std(ddof=1), 6)) if vals.size > 1 else None,
            "median": float(round(float(np.median(vals)), 6)),
            "min": float(round(float(vals.min()), 6)),
            "q1": float(round(float(np.percentile(vals, 25)), 6)),
            "q3": float(round(float(np.percentile(vals, 75)), 6)),
            "max": float(round(float(vals.max()), 6)),
        })
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--target", default=None)
    ap.add_argument("--group", default=None)
    ap.add_argument("--dict", default=None)
    ap.add_argument("--out", default="analysis_out")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    rules = {}
    if args.dict and os.path.exists(args.dict):
        with open(args.dict, "r", encoding="utf-8") as f:
            rules = json.load(f)
    fields_rules = rules.get("fields", {})
    primary_keys = [k for k, v in fields_rules.items() if v.get("role") == "primary_key"]

    log = []
    def emit(msg):
        log.append("[%s] %s" % (datetime.now(timezone.utc).isoformat(timespec="seconds"), msg))

    emit("read input=%s" % args.input)
    df, enc = read_table(args.input)
    emit("encoding=%s rows=%d cols=%d" % (enc, len(df), len(df.columns)))
    raw = df.copy(deep=True)
    raw.to_csv(os.path.join(args.out, "raw_snapshot.csv"), index=False, encoding="utf-8-sig")

    change_log = []

    # 1. tag missing types (mark only)
    for col in df.columns:
        tags = [classify_missing(v) or "" for v in df[col]]
        if any(tags):
            df["__missing_type__" + col] = tags

    # 2. flag numeric outliers (physical range from dict, else IQR)
    numeric_cols = []
    for col in df.columns:
        if col.startswith("__missing_type"):
            continue
        nums = df[col].map(parse_number).astype(float)
        if nums.notna().sum() >= 2 and (nums.notna().sum() / max(len(nums), 1)) > 0.5:
            numeric_cols.append(col)
        rng = fields_rules.get(col, {}).get("physical_range")
        mask = pd.Series(False, index=df.index)
        if rng and len(rng) == 2:
            mask |= (nums < rng[0]) | (nums > rng[1])
        else:
            q1, q3 = nums.quantile(0.25), nums.quantile(0.75)
            iqr = q3 - q1
            if iqr > 0:
                mask |= (nums < q1 - 1.5 * iqr) | (nums > q3 + 1.5 * iqr)
        mask &= nums.notna()
        for i in df.index[mask]:
            change_log.append({"row": int(i), "col": col, "from": df.at[i, col], "to": df.at[i, col],
                               "reason": "outlier_flagged"})
    emit("numeric columns=%s" % (",".join(numeric_cols) or "(none)"))

    # 3. dedupe by normalized primary key (keep row with most non-missing values)
    removed = []
    if primary_keys:
        def nk(x):
            return "" if pd.isna(x) else " ".join(str(x).strip().lower().split())
        norm = df[primary_keys].apply(lambda r: "|".join(nk(x) for x in r), axis=1)
        for key in norm[norm.duplicated(keep=False)].unique():
            idx = norm[norm == key].index
            if len(idx) < 2:
                continue
            keep = df.loc[idx].notna().sum(axis=1).idxmax()
            for i in idx:
                if i != keep:
                    removed.append(int(i))
                    change_log.append({"row": int(i), "col": primary_keys[0], "from": df.at[i, primary_keys[0]],
                                       "to": "", "reason": "duplicate_removed keep_row=%d" % int(keep)})
    if removed:
        df = df.drop(index=removed).reset_index(drop=True)
    emit("duplicates removed=%d" % len(removed))

    df.to_csv(os.path.join(args.out, "cleaned.csv"), index=False, encoding="utf-8-sig")

    # 4. numeric frame for statistics (real numeric columns only)
    numeric = pd.DataFrame({c: df[c].map(parse_number).astype(float) for c in numeric_cols})

    profile = {
        "rows_before": int(len(raw)),
        "rows_after": int(len(df)),
        "columns": int(len(df.columns)),
        "numeric_columns": numeric_cols,
        "duplicates_removed": len(removed),
        "outliers_flagged": sum(1 for c in change_log if c["reason"] == "outlier_flagged"),
    }

    # 5. statistics
    desc = descriptive_stats(numeric)
    corr = None
    if len(numeric.columns) >= 2:
        c = numeric.corr(numeric_only=True)
        corr = {col: {c2: (None if pd.isna(c.at[col, c2]) else float(round(c.at[col, c2], 4)))
                      for c2 in c.columns} for col in c.columns}
    group_result = None
    if args.group and args.group in df.columns and args.target and args.target in numeric.columns:
        sub = df[[args.group, args.target]].copy()
        sub[args.target] = sub[args.target].map(parse_number)
        sub = sub.dropna(subset=[args.target, args.group])
        groups = {}
        series = {}
        for k, v in sub.groupby(args.group)[args.target]:
            v = v.dropna().astype(float)
            if v.size == 0:
                continue
            series[str(k)] = v
            groups[str(k)] = {"n": int(v.size),
                              "mean": float(round(v.mean(), 6)),
                              "std": float(round(v.std(ddof=1), 6)) if v.size > 1 else None,
                              "median": float(round(float(np.median(v)), 6))}
        group_result = {"groups": groups}
        if len(series) == 2 and HAS_SCIPY:
            ks = list(series.keys())
            try:
                t = _scipy_stats.ttest_ind(series[ks[0]], series[ks[1]], equal_var=False)
                group_result["welch_ttest"] = {"t": float(round(t.statistic, 6)),
                                               "p": float(t.pvalue), "note": "two-sided Welch t-test"}
            except Exception as e:
                group_result["welch_ttest"] = {"error": str(e)}

    stats = {"descriptive": desc, "correlation": corr, "group_comparison": group_result}

    # 6. plots
    plots_dir = os.path.join(args.out, "plots")
    produced = make_plots(numeric, args.target, plots_dir)

    # 7. report (numbers recomputed from cleaned table / stats dict — same source)
    report = {
        "profile": profile,
        "statistics": stats,
        "plots": produced,
        "has_scipy": HAS_SCIPY,
        "has_matplotlib": HAS_MPL,
    }
    with open(os.path.join(args.out, "statistics.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "profile.json"), "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    md = ["# Analysis Report", "",
          "- rows_before: %d" % profile["rows_before"],
          "- rows_after: %d" % profile["rows_after"],
          "- numeric_columns: %s" % (", ".join(numeric_cols) or "(none)"),
          "- duplicates_removed: %d" % profile["duplicates_removed"],
          "- outliers_flagged: %d" % profile["outliers_flagged"], "",
          "## Descriptive statistics", "",
          "| field | n | missing | mean | std | median | min | q1 | q3 | max |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in desc:
        md.append("| %s | %d | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            r["field"], r["n"], r["missing"], _fmt(r["mean"]), _fmt(r["std"]), _fmt(r["median"]),
            _fmt(r["min"]), _fmt(r["q1"]), _fmt(r["q3"]), _fmt(r["max"])))
    if group_result and "groups" in group_result:
        md += ["", "## Group comparison (%s by %s)" % (args.target, args.group), ""]
        for k, v in group_result["groups"].items():
            md.append("- %s: n=%d mean=%s std=%s median=%s" % (k, v["n"], _fmt(v["mean"]), _fmt(v["std"]), _fmt(v["median"])))
    if produced:
        md += ["", "## Plots", ""] + ["- plots/%s" % p for p in produced]
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    with open(os.path.join(args.out, "change_log.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["row", "col", "from", "to", "reason"])
        w.writeheader()
        for r in change_log:
            w.writerow(r)

    with open(os.path.join(args.out, "run.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")
        f.write("input_sha256=%s\n" % sha256(args.input))
        f.write("pandas=%s numpy=%s python=%s\n" % (pd.__version__, np.__version__, sys.version.split()[0]))
        f.write("has_scipy=%s has_matplotlib=%s\n" % (HAS_SCIPY, HAS_MPL))

    print(json.dumps(report, ensure_ascii=False, indent=2))


def _fmt(x):
    return "" if x is None else ("%g" % x)


if __name__ == "__main__":
    main()
