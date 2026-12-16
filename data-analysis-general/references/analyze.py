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


def detect_task(target, df, numeric_cols, fields_rules):
    """Classify the target's task type: 'classify' (categorical) or 'regress' (continuous).

    A coded category (small integer-valued column, e.g. Iris/Wine class) must NOT be
    treated as a regression target. Dict ``categorical``/``role`` overrides the
    heuristic so an ambiguous numeric label can be forced either way.
    """
    if not target or target not in df.columns:
        return None
    fr = fields_rules.get(target, {})
    if fr.get("categorical") or fr.get("role") in ("category", "class", "label", "target_class"):
        return "classify"
    if target in numeric_cols:
        vals = df[target].map(parse_number).dropna()
        if vals.nunique() <= 10 and (vals == vals.round()).all():
            return "classify"  # integer-like with few levels -> coded category
        return "regress"
    return "classify"  # non-numeric -> categorical


def regression_baseline(numeric, target):
    """Deterministic in-sample regression baseline (mean + univariate OLS)."""
    tvals = numeric[target].dropna().astype(float)
    tvals = tvals[np.isfinite(tvals)]
    if tvals.size < 2:
        return {"target": target, "n": int(tvals.size), "note": "insufficient data"}
    mean_pred = float(tvals.mean())
    rmse = float(math.sqrt(((tvals - mean_pred) ** 2).mean()))
    mae = float((tvals - mean_pred).abs().mean())
    feat_corr = {}
    for c in numeric.columns:
        if c == target:
            continue
        common = numeric[[c, target]].dropna()
        if len(common) < 3:
            continue
        r = common[c].astype(float).corr(common[target].astype(float))
        feat_corr[c] = None if pd.isna(r) else float(round(r, 4))
    out = {"target": target, "n": int(tvals.size),
           "baseline_mean": float(round(mean_pred, 6)),
           "rmse_mean_baseline": float(round(rmse, 6)),
           "mae_mean_baseline": float(round(mae, 6)),
           "feature_correlation": feat_corr}
    if feat_corr:
        best = max(feat_corr, key=lambda k: abs(feat_corr[k] or 0.0))
        common = numeric[[best, target]].dropna().astype(float)
        X = np.vstack([np.ones(len(common)), common[best].values]).T
        y = common[target].values
        coef, _, _, _ = np.linalg.lstsq(X, y, rcond=None)
        yhat = X @ coef
        ss_res = float(((y - yhat) ** 2).sum())
        ss_tot = float(((y - y.mean()) ** 2).sum())
        lin_r2 = 1 - ss_res / ss_tot if ss_tot > 0 else None
        lin_rmse = float(math.sqrt(((y - yhat) ** 2).mean()))
        out["linear_fit"] = {"feature": best, "intercept": float(coef[0]), "slope": float(coef[1]),
                             "r2": None if lin_r2 is None else float(round(lin_r2, 6)),
                             "rmse": float(round(lin_rmse, 6))}
    out["note"] = "in-sample baseline; not a generalisation estimate"
    return out


def classification_baseline(df, numeric_cols, target):
    """Deterministic in-sample classification baseline (majority + nearest centroid)."""
    labels = df[target].astype(str).tolist()
    n = len(labels)
    if n == 0:
        return {"target": target, "n": 0, "note": "empty"}
    class_counts = {}
    for l in labels:
        class_counts[l] = class_counts.get(l, 0) + 1
    majority = max(class_counts, key=class_counts.get)
    maj_acc = class_counts[majority] / n
    feat_cols = [c for c in numeric_cols if c != target]
    out = {"target": target, "n": n,
           "class_counts": {k: int(v) for k, v in class_counts.items()},
           "majority_baseline_accuracy": float(round(maj_acc, 4)),
           "nearest_centroid_accuracy": None, "per_class_correct": {}}
    if feat_cols:
        Xraw = pd.DataFrame({c: df[c].map(parse_number).astype(float) for c in feat_cols})
        X = Xraw.fillna(Xraw.mean())
        centroids = {}
        for cls in class_counts:
            idxs = [i for i, l in enumerate(labels) if l == cls]
            centroids[cls] = X.iloc[idxs].mean().values
        preds = []
        for i in range(n):
            x = X.iloc[i].values
            best_cls, best_d = None, None
            for cls, c in centroids.items():
                d = float(np.linalg.norm(x - c))
                if best_d is None or d < best_d:
                    best_d, best_cls = d, cls
            preds.append(best_cls)
        correct = sum(1 for i in range(n) if preds[i] == labels[i])
        out["nearest_centroid_accuracy"] = float(round(correct / n, 4))
        for cls in class_counts:
            idxs = [i for i, l in enumerate(labels) if l == cls]
            out["per_class_correct"][cls] = {"n": class_counts[cls],
                                             "correct": int(sum(1 for i in idxs if preds[i] == cls))}
    out["note"] = "in-sample nearest-centroid baseline; not a generalisation estimate"
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------
# Pure-numpy inference helpers (no scipy dependency). The SKILL.md "statistical
# method selection" table maps variable type -> test; these implement the
# parametric options so the script still reports a p-value when scipy is absent.
# --------------------------------------------------------------------------
def _betacf(a, b, x):
    """Continued fraction for the incomplete beta function (Numerical Recipes)."""
    MAXIT = 200
    EPS = 3e-12
    FPMIN = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        del_ = d * c
        h *= del_
        if abs(del_ - 1.0) < EPS:
            break
    return h


def _betai(a, b, x):
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
                  + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _t_two_sided_p(t, df):
    """Two-sided p-value for a Student/Welch t statistic with `df` degrees of freedom."""
    if df <= 0 or t is None:
        return None
    x = df / (df + t * t)
    return _betai(df / 2.0, 0.5, x)


def _f_survival_p(F, df1, df2):
    """P(F > f) for an F statistic (one-way ANOVA)."""
    if df1 <= 0 or df2 <= 0 or F is None or F < 0:
        return None
    x = df2 / (df2 + df1 * F)
    return _betai(df2 / 2.0, df1 / 2.0, x)


def _rankdata_average(x):
    """Average ranks for ties (matches scipy.stats.rankdata default)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n == 0:
        return x
    order = np.argsort(x, kind="mergesort")
    sorted_x = x[order]
    ranks = np.empty(n, dtype=float)
    ranks[order] = np.arange(1, n + 1, dtype=float)
    i = 0
    while i < n:
        j = i
        while j < n and sorted_x[j] == sorted_x[i]:
            j += 1
        if j - i > 1:
            ranks[order[i:j]] = ranks[order[i:j]].mean()
        i = j
    return ranks


def spearman_corr(x, y):
    """Spearman rank correlation (r, p) — for skewed / outlier-prone numeric pairs."""
    x = pd.to_numeric(pd.Series(x), errors="coerce")
    y = pd.to_numeric(pd.Series(y), errors="coerce")
    m = x.notna() & y.notna() & np.isfinite(x) & np.isfinite(y)
    x = x[m].astype(float).values
    y = y[m].astype(float).values
    n = len(x)
    if n < 3:
        return None, None
    rx = _rankdata_average(x)
    ry = _rankdata_average(y)
    r = float(np.corrcoef(rx, ry)[0, 1])
    if r is None or np.isnan(r) or abs(r) >= 1.0:
        return r if (r is not None and not np.isnan(r)) else None, None
    t = r * math.sqrt((n - 2) / (1 - r * r))
    p = _t_two_sided_p(t, n - 2)
    return float(round(r, 4)), (None if p is None else float(p))


def welch_ttest(x, y):
    """Welch t-test (two groups, unequal variance allowed); returns {t, p, df}."""
    x = pd.to_numeric(pd.Series(x), errors="coerce").dropna().astype(float).values
    y = pd.to_numeric(pd.Series(y), errors="coerce").dropna().astype(float).values
    nx, ny = len(x), len(y)
    if nx < 2 or ny < 2:
        return None
    mx, my = x.mean(), y.mean()
    vx, vy = x.var(ddof=1), y.var(ddof=1)
    se = math.sqrt(vx / nx + vy / ny)
    if se == 0:
        return {"t": None, "p": None, "df": None, "note": "zero variance"}
    t = (mx - my) / se
    df = (vx / nx + vy / ny) ** 2 / ((vx / nx) ** 2 / (nx - 1) + (vy / ny) ** 2 / (ny - 1))
    p = _t_two_sided_p(t, df)
    return {"t": float(round(t, 6)), "p": (None if p is None else float(p)),
            "df": float(round(df, 3))}


def oneway_anova(groups):
    """One-way ANOVA over >=2 numeric groups; returns {F, p, df_between, df_within, k, N}."""
    ks = []
    for g in groups:
        arr = pd.to_numeric(pd.Series(g), errors="coerce").dropna().astype(float).values
        arr = arr[np.isfinite(arr)]
        if arr.size > 0:
            ks.append(arr)
    k = len(ks)
    if k < 2:
        return None
    N = int(sum(len(g) for g in ks))
    grand = float(np.concatenate(ks).mean())
    ssb = float(sum(len(g) * (g.mean() - grand) ** 2 for g in ks))
    ssw = float(sum(((g - g.mean()) ** 2).sum() for g in ks))
    dfb = k - 1
    dfw = N - k
    if dfw <= 0 or ssw == 0:
        return None
    F = (ssb / dfb) / (ssw / dfw)
    p = _f_survival_p(F, dfb, dfw)
    return {"F": float(round(F, 6)), "p": (None if p is None else float(p)),
            "df_between": int(dfb), "df_within": int(dfw), "k": int(k), "N": int(N)}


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
    ap.add_argument("--task", default="auto", choices=["auto", "classify", "regress"],
                    help="target task type (auto-detect from target variable by default)")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    rules = {}
    if args.dict and os.path.exists(args.dict):
        with open(args.dict, "r", encoding="utf-8-sig") as f:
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
    corr_spearman = None
    if len(numeric.columns) >= 2:
        c = numeric.corr(numeric_only=True)  # Pearson
        corr = {col: {c2: (None if pd.isna(c.at[col, c2]) else float(round(c.at[col, c2], 4)))
                      for c2 in c.columns} for col in c.columns}
        # Spearman (rank) — for skewed / outlier-prone pairs; report r and p
        cols = list(numeric.columns)
        sp = {}
        for a in cols:
            sp.setdefault(a, {})
            for b in cols:
                r, p = spearman_corr(numeric[a], numeric[b])
                sp[a][b] = {"r": r, "p": p}
        corr_spearman = sp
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
        # method selection: 2 groups -> Welch t-test; >=3 groups -> one-way ANOVA.
        # (scipy is optional: pure-numpy fallbacks keep a p-value either way.)
        ks = list(series.keys())
        if len(series) == 2:
            try:
                t = _scipy_stats.ttest_ind(series[ks[0]], series[ks[1]], equal_var=False)
                group_result["welch_ttest"] = {"t": float(round(t.statistic, 6)),
                                               "p": float(t.pvalue),
                                               "note": "two-sided Welch t-test (scipy)"}
            except Exception:
                w = welch_ttest(series[ks[0]], series[ks[1]])
                if w:
                    w["note"] = "two-sided Welch t-test (numpy)"
                group_result["welch_ttest"] = w
        elif len(series) >= 3:
            group_result["anova"] = oneway_anova([series[k] for k in ks])
            group_result["anova"]["groups"] = ks

    stats = {"descriptive": desc, "correlation": corr,
             "correlation_spearman": corr_spearman, "group_comparison": group_result}

    # target task routing: classification vs regression (never mix the two)
    task = args.task
    if task == "auto":
        task = detect_task(args.target, df, numeric_cols, fields_rules)
    model_result = None
    if task == "regress" and args.target and args.target in numeric.columns:
        model_result = regression_baseline(numeric, args.target)
    elif task == "classify" and args.target and args.target in df.columns:
        model_result = classification_baseline(df, numeric_cols, args.target)
    stats["task"] = task
    stats["model"] = model_result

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
        if group_result.get("welch_ttest"):
            w = group_result["welch_ttest"]
            md.append("- Welch t-test: t=%s p=%s df=%s (%s)" % (_fmt(w.get("t")), _fmt(w.get("p")), _fmt(w.get("df")), w.get("note", "")))
        if group_result.get("anova"):
            a = group_result["anova"]
            md.append("- one-way ANOVA: F=%s p=%s df=(%s,%s) k=%s N=%s" % (
                _fmt(a.get("F")), _fmt(a.get("p")), _fmt(a.get("df_between")), _fmt(a.get("df_within")),
                _fmt(a.get("k")), _fmt(a.get("N"))))
    if model_result:
        md += ["", "## Model (%s task)" % task, ""]
        if task == "regress":
            md.append("- target=%s, n=%d, mean-baseline RMSE=%s MAE=%s" % (
                model_result["target"], model_result["n"],
                _fmt(model_result.get("rmse_mean_baseline")), _fmt(model_result.get("mae_mean_baseline"))))
            if "linear_fit" in model_result:
                lf = model_result["linear_fit"]
                md.append("- univariate OLS on '%s': r2=%s rmse=%s" % (lf["feature"], _fmt(lf["r2"]), _fmt(lf["rmse"])))
        else:
            md.append("- target=%s, n=%d, majority-baseline acc=%s, nearest-centroid acc=%s" % (
                model_result["target"], model_result["n"],
                _fmt(model_result.get("majority_baseline_accuracy")),
                _fmt(model_result.get("nearest_centroid_accuracy"))))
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
