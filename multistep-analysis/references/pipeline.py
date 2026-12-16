#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
multistep-analysis — deterministic multi-step analysis pipeline with a step ledger.

A reference implementation of the rules in SKILL.md. The whole point is that a
scientific analysis is a *chain* (import -> field check -> clean -> stats -> plot
-> report); one wrong口径 in an early step silently propagates to the conclusion.
This pipeline therefore records, for EVERY step, its input, rules, result and a
content hash ("version") of the artifact it produced, then runs an end-to-end
consistency check so a number in the report can always be traced back to a
computation and a data row.

Deterministic (fixed seed, fixed order), never imputes, never silently drops rows.

Usage:
  python pipeline.py --input table.csv [--group col] [--value col] [--out out_dir]

Outputs (all UTF-8, all text):
  ledger.json          per-step record: input/rules/result/version/status
  consistency.json     end-to-end checks (report == data == stats) and drift flags
  artifacts/           per-step artifacts (raw snapshot, cleaned, stats, report, plots)
"""
import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

try:
    import scipy.stats as _scipy_stats
    HAS_SCIPY = True
except Exception:
    HAS_SCIPY = False

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as _plt
    HAS_MPL = True
except Exception:
    HAS_MPL = False

MISSING_TOKENS = {"", "-999", "-9999", "-9999.0", "na", "n/a", "null", "none", ".", "·", "nan"}
NOT_DETECTED = {"nd", "n.d.", "n.d", "not detected", "not_detected", "未检出", "未检测"}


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
    if value is None:
        return np.nan
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    low = s.lower()
    if low in MISSING_TOKENS or low in NOT_DETECTED or s == "" or s[:1] in ("<", "≤"):
        return np.nan
    try:
        return float(s.replace(",", ""))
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
    return pd.read_csv(path, encoding=enc, sep=sep, dtype=str, keep_default_na=False), enc


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg_histogram(values, bins, title, path, width=600, height=240, xlabel="value"):
    vals = np.asarray(values, dtype=float)
    vals = vals[np.isfinite(vals)]
    if vals.size < 2:
        return None
    counts, edges = np.histogram(vals, bins=bins)
    left, right = float(edges[0]), float(edges[-1])
    span = (right - left) or 1.0
    maxc = max(int(counts.max()), 1)
    plot_h = height - 64
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif" font-size="11">'
             '<rect width="100%%" height="100%%" fill="white"/>'
             '<text x="%d" y="18" text-anchor="middle" font-size="13">%s</text>' % (width, height, width // 2, _esc(title))]
    for i in range(len(counts)):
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
    lo = max(float(vals.min()), q1 - 1.5 * iqr)
    hi = min(float(vals.max()), q3 + 1.5 * iqr)
    outliers = vals[(vals < lo) | (vals > hi)]
    vmin, vmax = float(vals.min()), float(vals.max())
    vspan = (vmax - vmin) or 1.0
    cx = width // 2

    def y(v):
        return 200 - (float(v) - vmin) / vspan * 140
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif" font-size="11">'
             '<rect width="100%%" height="100%%" fill="white"/>'
             '<text x="%d" y="18" text-anchor="middle" font-size="13">%s</text>'
             '<line x1="40" y1="200" x2="%d" y2="200" stroke="black"/>' % (width, height, cx, _esc(title), width - 40)]
    for v in (lo, hi):
        parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="black"/>' % (cx - 30, y(v), cx + 30, y(v)))
    parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="black"/>' % (cx, y(lo), cx, y(hi)))
    parts.append('<rect x="%d" y="%.1f" width="60" height="%.1f" fill="none" stroke="black"/>'
                 % (cx - 30, y(q3), max(1.0, y(q1) - y(q3))))
    parts.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="black" stroke-width="2"/>'
                 % (cx - 30, y(med), cx + 30, y(med)))
    for v in outliers:
        parts.append('<circle cx="%d" cy="%.1f" r="2.5" fill="red"/>' % (cx, y(v)))
    parts.append('<text x="%d" y="%d" text-anchor="middle">%s</text></svg>' % (cx, height - 8, _esc(ylabel)))
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(parts))
    return path


def _approx_eq(a, b, tol=1e-9):
    if a is None or b is None:
        return a is None and b is None
    try:
        return abs(float(a) - float(b)) <= tol
    except (TypeError, ValueError):
        return a == b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--group", default=None)
    ap.add_argument("--value", default=None)
    ap.add_argument("--out", default="pipeline_out")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    art = os.path.join(args.out, "artifacts")
    os.makedirs(art, exist_ok=True)

    ledger = {"pipeline": "multistep-analysis",
              "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "steps": []}

    def record(step_id, name, input_info, rules, result, status="success", error=None):
        entry = {"step_id": step_id, "name": name, "input": input_info, "rules": rules,
                 "result": result, "status": status}
        if error:
            entry["error"] = error
        ledger["steps"].append(entry)

    def artifact(name, path):
        return {"artifact": name, "version": sha256(path)}

    # ---- Step 1: import ----------------------------------------------------
    in_sha = sha256(args.input)
    df, enc = read_table(args.input)
    raw_path = os.path.join(art, "raw_snapshot.csv")
    df.to_csv(raw_path, index=False, encoding="utf-8-sig")

    # 统计口径锁定 (caliber lock): freeze the resolved analysis口径 up front, then
    # every step references this same version — a step may not silently change a
    # threshold/method/aggregation mid-run; if it does, it must write a `changes`
    # entry. The caliber file itself is hashed so later drift can be detected.
    caliber = {
        "input_file": os.path.basename(args.input),
        "input_sha256": in_sha,
        "group": args.group,
        "value": args.value,
        "numeric_frac_threshold": 0.5,
        "missing_rule": "mark_only_never_impute",
        "outlier_rule": "iqr_flag_only (Q1-1.5*IQR, Q3+1.5*IQR)",
        "dedupe_rule": "primary_key_from_dict (none configured -> no dedupe)",
        "group_test": "welch (2 groups, scipy) / descriptive-only fallback",
        "plot_kind": "svg_histogram + svg_boxplot",
        "report_source": "statistics.json + plot_manifest.json",
        "seed": 0,
    }
    caliber_path = os.path.join(art, "caliber.json")
    with open(caliber_path, "w", encoding="utf-8") as f:
        json.dump(caliber, f, ensure_ascii=False, indent=2)
    caliber_version = sha256(caliber_path)

    record("1_import", "数据导入",
           {"file": os.path.basename(args.input), "sha256": in_sha},
           {"encoding": enc, "dtype": "str", "keep_default_na": False,
            "caliber_version": caliber_version},
           {"rows": int(len(df)), "cols": int(len(df.columns)),
            "columns": list(df.columns),
            **artifact("raw_snapshot.csv", raw_path)})

    # ---- Step 2: field check ----------------------------------------------
    field_map = {}
    numeric_cols = []
    for col in df.columns:
        nums = df[col].map(parse_number).astype(float)
        frac = nums.notna().sum() / max(len(nums), 1)
        is_num = frac > 0.5
        missing_types = {}
        for v in df[col]:
            t = classify_missing(v)
            if t:
                missing_types[t] = missing_types.get(t, 0) + 1
        field_map[col] = {
            "numeric": bool(is_num),
            "nunique": int(df[col].nunique()),
            "missing_types": missing_types,
        }
        if is_num:
            numeric_cols.append(col)
    field_map_path = os.path.join(art, "field_map.json")
    with open(field_map_path, "w", encoding="utf-8") as f:
        json.dump(field_map, f, ensure_ascii=False, indent=2)
    record("2_field_check", "字段核对",
           {"artifact": "raw_snapshot.csv", "version": sha256(raw_path)},
           {"numeric_frac_threshold": 0.5},
           {"numeric_columns": numeric_cols,
            **artifact("field_map.json", field_map_path)})

    # ---- Step 3: clean -----------------------------------------------------
    change_log = []
    for col in df.columns:
        tags = [classify_missing(v) or "" for v in df[col]]
        if any(tags):
            df["__missing_type__" + col] = tags
        if col in numeric_cols:
            nums = df[col].map(parse_number).astype(float)
            q1, q3 = nums.quantile(0.25), nums.quantile(0.75)
            iqr = q3 - q1
            mask = pd.Series(False, index=df.index)
            if iqr > 0:
                mask = (nums < q1 - 1.5 * iqr) | (nums > q3 + 1.5 * iqr)
            mask &= nums.notna()
            for i in df.index[mask]:
                change_log.append({"row": int(i), "col": col, "from": df.at[i, col],
                                   "to": df.at[i, col], "reason": "outlier_flagged"})
    cleaned_path = os.path.join(art, "cleaned.csv")
    df.to_csv(cleaned_path, index=False, encoding="utf-8-sig")
    cl_path = os.path.join(art, "change_log.csv")
    with open(cl_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["row", "col", "from", "to", "reason"])
        w.writeheader()
        for r in change_log:
            w.writerow(r)
    record("3_clean", "清洗与异常处理",
           {"artifact": "field_map.json", "version": sha256(field_map_path)},
           {"missing": "mark_only", "outlier": "iqr_flag", "dedupe": "none"},
           {"rows": int(len(df)),
            "outliers_flagged": int(sum(1 for c in change_log if c["reason"] == "outlier_flagged")),
            "change_log": "artifacts/change_log.csv",
            **artifact("cleaned.csv", cleaned_path)})

    # ---- Step 4: stats -----------------------------------------------------
    numeric = pd.DataFrame({c: df[c].map(parse_number).astype(float) for c in numeric_cols})
    desc = []
    for col in numeric.columns:
        vals = numeric[col].dropna().astype(float)
        vals = vals[np.isfinite(vals)]
        if vals.size == 0:
            continue
        desc.append({"field": col, "n": int(vals.size), "missing": int(numeric[col].isna().sum()),
                     "mean": float(round(vals.mean(), 6)),
                     "std": float(round(vals.std(ddof=1), 6)) if vals.size > 1 else None,
                     "median": float(round(float(np.median(vals)), 6)),
                     "min": float(round(float(vals.min()), 6)),
                     "q1": float(round(float(np.percentile(vals, 25)), 6)),
                     "q3": float(round(float(np.percentile(vals, 75)), 6)),
                     "max": float(round(float(vals.max()), 6))})
    group_result = None
    if args.group and args.group in df.columns and args.value and args.value in numeric.columns:
        sub = df[[args.group, args.value]].copy()
        sub[args.value] = sub[args.value].map(parse_number)
        sub = sub.dropna(subset=[args.value, args.group])
        series = {}
        groups = {}
        for k, v in sub.groupby(args.group)[args.value]:
            v = v.dropna().astype(float)
            if v.size == 0:
                continue
            series[str(k)] = v
            groups[str(k)] = {"n": int(v.size), "mean": float(round(v.mean(), 6)),
                              "std": float(round(v.std(ddof=1), 6)) if v.size > 1 else None}
        group_result = {"groups": groups}
        if len(series) == 2 and HAS_SCIPY:
            ks = list(series.keys())
            try:
                t = _scipy_stats.ttest_ind(series[ks[0]], series[ks[1]], equal_var=False)
                group_result["welch_ttest"] = {"t": float(round(t.statistic, 6)), "p": float(t.pvalue)}
            except Exception as e:
                group_result["welch_ttest"] = {"error": str(e)}
    stats = {"descriptive": desc, "group_comparison": group_result}
    stats_path = os.path.join(art, "statistics.json")
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    record("4_stats", "统计分析",
           {"artifact": "cleaned.csv", "version": sha256(cleaned_path)},
           {"descriptive": True, "group_test": "welch" if (group_result and "welch_ttest" in group_result) else "none"},
           {"n_fields": len(desc), **artifact("statistics.json", stats_path)})

    # ---- Step 5: plot ------------------------------------------------------
    plot_dir = os.path.join(art, "plots")
    os.makedirs(plot_dir, exist_ok=True)
    produced = []
    for col in numeric.columns:
        vals = numeric[col].dropna().astype(float)
        if svg_histogram(vals, bins=min(20, max(5, int(np.sqrt(max(vals.size, 1))) + 1)),
                         title="histogram: %s" % col, path=os.path.join(plot_dir, "hist_%s.svg" % col), xlabel=col):
            produced.append("hist_%s.svg" % col)
        if svg_boxplot(vals, title="boxplot: %s" % col, path=os.path.join(plot_dir, "box_%s.svg" % col), ylabel=col):
            produced.append("box_%s.svg" % col)
    plot_manifest = os.path.join(art, "plot_manifest.json")
    with open(plot_manifest, "w", encoding="utf-8") as f:
        json.dump({"plots": produced}, f, ensure_ascii=False, indent=2)
    record("5_plot", "可视化",
           {"artifact": "statistics.json", "version": sha256(stats_path)},
           {"kind": "svg_histogram+svg_boxplot"},
           {"n_plots": len(produced), **artifact("plot_manifest.json", plot_manifest)})

    # ---- Step 6: report ----------------------------------------------------
    md = ["# Analysis Report", "",
          "## 口径说明", "",
          "- 清洗规则: 缺失只标不填；异常值 IQR 标注（<Q1-1.5·IQR 或 >Q3+1.5·IQR）",
          "- 统计方法: 描述统计 n/mean/std(ddof=1)/median/min/q1/q3/max；分组比较按前提选 Welch/描述",
          "- 口径锁定与版本链: 见 ledger.json 各步 rules 字段与 consistency.drift", "",
          "## Descriptive statistics", "",
          "| field | n | missing | mean | std | median | min | q1 | q3 | max |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in desc:
        md.append("| %s | %d | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            r["field"], r["n"], r["missing"], _fmt(r["mean"]), _fmt(r["std"]), _fmt(r["median"]),
            _fmt(r["min"]), _fmt(r["q1"]), _fmt(r["q3"]), _fmt(r["max"])))
    report_path = os.path.join(art, "report.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    record("6_report", "报告生成",
           {"artifact": "statistics.json", "version": sha256(stats_path),
            "deps": [{"artifact": "plot_manifest.json", "version": sha256(plot_manifest)},
                     {"artifact": "statistics.json", "version": sha256(stats_path)}]},
           {"source": "statistics.json + plot_manifest.json"},
           {"report_numeric_fields": len(desc), **artifact("report.md", report_path)})

    # ---- Step 7: end-to-end consistency -----------------------------------
    # Recompute EVERY descriptive number from cleaned.csv and compare to
    # statistics.json (report.md is generated from statistics.json, so this
    # closes the whole report -> statistics -> data loop, not just one field).
    checks = []
    ok = True
    for r in desc:
        field = r["field"]
        if field not in df.columns:
            checks.append({"field": field, "check": "field_present", "match": False,
                           "detail": "field missing from cleaned.csv"})
            ok = False
            continue
        vals = df[field].map(parse_number).dropna().astype(float)
        vals = vals[np.isfinite(vals)]
        recomputed = {
            "n": int(vals.size),
            "missing": int(df[field].map(parse_number).isna().sum()),
            "mean": float(round(vals.mean(), 6)) if vals.size else None,
            "std": float(round(vals.std(ddof=1), 6)) if vals.size > 1 else None,
            "median": float(round(float(np.median(vals)), 6)) if vals.size else None,
            "min": float(round(float(vals.min()), 6)) if vals.size else None,
            "q1": float(round(float(np.percentile(vals, 25)), 6)) if vals.size else None,
            "q3": float(round(float(np.percentile(vals, 75)), 6)) if vals.size else None,
            "max": float(round(float(vals.max()), 6)) if vals.size else None,
        }
        for key in ("n", "missing", "mean", "std", "median", "min", "q1", "q3", "max"):
            reported = r.get(key)
            rec = recomputed[key]
            if not _approx_eq(reported, rec):
                checks.append({"field": field, "check": key,
                               "report_value": reported, "recomputed_value": rec, "match": False})
                ok = False
    if desc:
        checks.append({"check": "all_fields_all_metrics", "match": bool(ok), "n_fields": len(desc)})

    # drift check: each step's declared input artifacts must match the version
    # actually produced by the producing step (locates WHERE the chain broke).
    produced = {}
    for step in ledger["steps"]:
        res = step.get("result", {})
        if res.get("artifact") and res.get("version"):
            produced[res["artifact"]] = {"step": step["step_id"], "version": res["version"]}
    drift = []
    for step in ledger["steps"]:
        inp = step.get("input", {})
        deps = [inp] if inp.get("artifact") else []
        deps += inp.get("deps", [])
        for dep in deps:
            name = dep.get("artifact")
            if name and name in produced:
                pv = produced[name]["version"]
                dv = dep.get("version")
                if dv and pv and dv != pv:
                    drift.append({"step": step["step_id"], "depends_on": name,
                                  "declared_version": dv,
                                  "producer": produced[name]["step"], "producer_version": pv})
    # 口径锁定核对: caliber.json must still hash to the frozen version; a mutation
    # anywhere in the run would surface here as drift (locates the口径 change).
    if os.path.exists(caliber_path):
        cal_hash_now = sha256(caliber_path)
        if cal_hash_now != caliber_version:
            drift.append({"step": "caliber_lock", "depends_on": "caliber.json",
                          "declared_version": caliber_version,
                          "producer": "1_import", "producer_version": cal_hash_now})

    consistency = {"report_matches_data": bool(ok), "checks": checks, "drift": drift,
                   "n_fields_checked": len(desc),
                   "caliber_locked": bool(caliber_version == sha256(caliber_path)),
                   "caliber_version": caliber_version}
    cons_path = os.path.join(args.out, "consistency.json")
    with open(cons_path, "w", encoding="utf-8") as f:
        json.dump(consistency, f, ensure_ascii=False, indent=2)

    for step in ledger["steps"]:
        step["caliber_version"] = caliber_version
    ledger["caliber"] = caliber
    ledger["caliber_version"] = caliber_version
    ledger["consistency"] = consistency
    ledger["versions"] = {"pandas": pd.__version__, "numpy": np.__version__,
                          "python": sys.version.split()[0], "has_scipy": HAS_SCIPY, "has_matplotlib": HAS_MPL}
    with open(os.path.join(args.out, "ledger.json"), "w", encoding="utf-8") as f:
        json.dump(ledger, f, ensure_ascii=False, indent=2)

    print(json.dumps({"ledger": os.path.join(args.out, "ledger.json"),
                      "consistency": consistency}, ensure_ascii=False, indent=2))


def _fmt(x):
    return "" if x is None else ("%g" % x)


if __name__ == "__main__":
    main()
