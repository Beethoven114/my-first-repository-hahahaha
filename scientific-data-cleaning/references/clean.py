#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scientific-data-cleaning — deterministic reference pipeline.

This script is a *reference implementation* of the rules in SKILL.md. It is
deterministic (fixed seed, fixed operation order) and NEVER imputes missing or
invalid source values: missing/not-detected/below-LOD cells are only tagged,
and every change is written to a change log so results can be audited and
rolled back.

It also honours an explicit cleaning *workorder*: the cleaning steps are
dispatched in the exact order the workorder lists them (not a hard-coded order),
and each completed step is written to run.log. Per-metric unit/QC rules (target
unit + unit aliases + physical range + rounding) come from the --dict file, and
published-aggregate transcription cells (mean±SD / median[IQR] / n(%)) are
recognised and split into components so the downstream statistical-assumption
and chart-selection choices keep the correct form.

Usage:
  python clean.py --input table.csv [--dict rules.json] [--out out_dir]
  python clean.py --input table.csv --out out_dir --check   # verify report == table

Input:
  --input   path to a CSV/TSV (encoding auto-detected) of the dirty table
  --dict    optional JSON of field rules (primary keys, physical ranges, units,
            per-metric unit/QC, workorder, db_fields, variable_role)
  --out     output directory (default: ./cleaned_out)
  --check   recompute report counts from cleaned.csv (+change_log.csv) and
            verify consistency

Outputs (all UTF-8, all text):
  cleaned.csv                 cleaned table (original values preserved + tags)
  raw_snapshot.csv            byte-identical snapshot of the input rows
  rules.json                  the effective field-level rules used
  data_quality_report.json    field-level counts + actions
  data_quality_report.md      human-readable report (same numbers)
  change_log.csv              every changed/removed/flagged cell (from -> to -> reason)
  summary_components.csv      parsed mean±SD / median[IQR] / n(%) components
  run.log                     input hashes, dependency versions, order, counts
"""
import argparse
import csv
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------
# Mojibake map: UTF-8 bytes misread as Latin-1/Windows-1252 -> correct glyph.
# Longest patterns first so "Ã‚µ" is fixed before "Âµ".
# --------------------------------------------------------------------------
MOJIBAKE = [
    ("Ã‚µ", "µ"), ("â€“", "–"), ("â€”", "—"), ("â€™", "’"),
    ("â€œ", "“"), ("â€", "”"), ("â‰¤", "≤"), ("â‰¥", "≥"), ("â‰ˆ", "≈"),
    ("Â±", "±"), ("Â°", "°"), ("Âµ", "µ"), ("Ã—", "×"), ("Ã·", "÷"),
    ("Ã…", "Å"), ("Ã¤", "ä"), ("Ã¶", "ö"), ("Ã¼", "ü"), ("Ã©", "é"),
    ("Ã¨", "è"), ("Ãª", "ê"), ("Ã«", "ë"), ("Ã®", "î"), ("Ã¯", "ï"),
    ("Ã´", "ô"), ("Ã¶", "ö"), ("Ã»", "û"), ("Ã¼", "ü"), ("Ã¢", "â"),
    ("Ã§", "ç"), ("Ã±", "ñ"), ("Ã³", "ó"), ("Ãº", "ú"), ("Ã¡", "á"),
    ("Ã ", "à"), ("Ã‰", "É"), ("Ãˆ", "È"), ("Ã‡", "Ç"),
    ("Î¼", "μ"), ("Î±", "α"), ("Î²", "β"), ("Î³", "γ"),
    ("Î´", "δ"), ("Î»", "λ"), ("Â\xa0", " "),
]

# fullwidth -> halfwidth for ASCII semantics
FULLWIDTH = dict((ord(c), ord(c) - 0xFEE0) for c in "ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"
                 "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ"
                 "０１２３４５６７８９（）：，；．")
FULLWIDTH[ord("　")] = ord(" ")  # fullwidth space

MISSING_TOKENS = {"", "-999", "-9999", "-9999.0", "na", "n/a", "null", "none", ".", "·", "nan"}
NOT_DETECTED = {"nd", "n.d.", "n.d", "not detected", "not_detected", "未检出", "未检测"}

# summary_type -> (variable role, chart choice, downstream test). This keeps the
# "统计假设 / 图表选择" dependency records in step with the parsed aggregate form.
SUMMARY_ROLE = {
    "mean_sd":    {"variable_role": "continuous (approx symmetric)", "chart_type": "error_bar",
                   "downstream_test": "t-test / ANOVA (parametric)"},
    "median_iqr": {"variable_role": "continuous (skewed)", "chart_type": "boxplot",
                   "downstream_test": "Mann-Whitney U / Kruskal-Wallis (non-parametric)"},
    "n_pct":      {"variable_role": "count / proportion", "chart_type": "bar / composition",
                   "downstream_test": "chi-square / Fisher exact"},
}

# fields whose role marks them as free text / identifiers: never missing-classified
# or numeric-parsed, so a note "below lod" is not mistaken for a measurement.
FREE_TEXT_ROLES = {"text", "free_text", "note", "comment", "identifier", "id"}


def fix_encoding(value):
    """Return (fixed_text, changed_flag) for one string cell."""
    if not isinstance(value, str):
        return value, False
    changed = False
    s = value
    for bad, good in MOJIBAKE:
        if bad in s:
            s = s.replace(bad, good)
            changed = True
    # zero-width / non-breaking space -> normal space
    for z in ("\u200b", "\ufeff"):
        if z in s:
            s = s.replace(z, "")
            changed = True
    if "\u00a0" in s:
        s = s.replace("\u00a0", " ")
        changed = True
    # fullwidth -> halfwidth (ASCII semantics only)
    if any(ord(c) in FULLWIDTH for c in s):
        s = s.translate(FULLWIDTH)
        changed = True
    return s, changed


def classify_missing(value):
    """Return one of None | 'missing' | 'not_detected' | 'below_lod'."""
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
        if v == "0" or v == "0.0" or v == "0.00":
            return None  # true zero is NOT missing
    return None


def parse_number(value):
    """Best-effort numeric parse. Missing/not-detected/below-LOD are NOT numbers."""
    if value is None:
        return np.nan
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    low = s.lower()
    if low in MISSING_TOKENS or low in NOT_DETECTED or s == "":
        return np.nan
    # below-LOD keeps its threshold but is not a true numeric observation
    if s[:1] in ("<", "≤"):
        return np.nan
    s = s.replace(",", "")  # thousand separator (locale resolved by dict when ambiguous)
    try:
        return float(s)
    except ValueError:
        return np.nan


def _fnum(s):
    """Parse a numeric token that may use a comma as decimal separator."""
    return float(str(s).replace(",", "."))


def parse_summary_cell(value):
    """Detect a published-aggregate transcription cell and split its semantics.

    Returns ``(summary_type, components)`` or ``(None, None)``. The original
    string is always kept; this only *recognises* the summary statistic so that
    downstream statistical-assumption and chart-selection choices use the right
    form:
      * ``mean±SD``   -> symmetric / approx-normal (t-test / ANOVA; error-bar plot)
      * ``median[IQR]`` -> skewed / non-normal (non-parametric; box plot)
      * ``n(%)``      -> count / proportion (chi-square / Fisher; bar / composition)

    Never treats these as missing and never coerces them to a plain float.
    """
    if not isinstance(value, str):
        return None, None
    s = value.strip()
    if not s:
        return None, None
    # n(%) — "45 (12.5%)", "45/360 (12.5%)", "12.5% (45/360)"
    m = re.match(r"^(\d+)\s*/\s*(\d+)\s*\(\s*([\d.,]+)\s*%\s*\)$", s)
    if m:
        return "n_pct", {"n": int(m.group(1)), "N": int(m.group(2)), "pct": _fnum(m.group(3))}
    m = re.match(r"^(\d+)\s*\(\s*([\d.,]+)\s*%\s*\)$", s)
    if m:
        return "n_pct", {"n": int(m.group(1)), "pct": _fnum(m.group(2))}
    m = re.match(r"^([\d.,]+)\s*%\s*\(\s*(\d+)\s*/\s*(\d+)\s*\)$", s)
    if m:
        return "n_pct", {"pct": _fnum(m.group(1)), "n": int(m.group(2)), "N": int(m.group(3))}
    # mean ± SD — "12.3 ± 1.2", "12.3 ± 1.2 (SD)"
    m = re.match(r"^(-?[\d.,]+)\s*±\s*([\d.,]+)\s*(?:\(\s*SD\s*\))?$", s, re.IGNORECASE)
    if m:
        return "mean_sd", {"mean": _fnum(m.group(1)), "sd": _fnum(m.group(2))}
    # median [IQR] — "8 [6-10]", "8 [IQR 6-10]", "8 (6-10)", "8 (IQR 6-10)",
    # "median 3.2 [IQR 1.8-6.1]", "8 (6, 10)"
    m = re.match(r"^(?:median\s+)?(-?[\d.,]+)\s*\[\s*(?:IQR\s*)?([\d.,]+)\s*[–—−-]\s*([\d.,]+)\s*\]\s*$", s, re.IGNORECASE)
    if m:
        return "median_iqr", {"median": _fnum(m.group(1)), "q1": _fnum(m.group(2)), "q3": _fnum(m.group(3))}
    m = re.match(r"^(?:median\s+)?(-?[\d.,]+)\s*\(\s*(?:IQR\s*)?([\d.,]+)\s*[–—−-]\s*([\d.,]+)\s*\)\s*$", s, re.IGNORECASE)
    if m:
        return "median_iqr", {"median": _fnum(m.group(1)), "q1": _fnum(m.group(2)), "q3": _fnum(m.group(3))}
    m = re.match(r"^(?:median\s+)?(-?[\d.,]+)\s*\(\s*([\d.,]+)\s*,\s*([\d.,]+)\s*\)\s*$", s)
    if m:
        return "median_iqr", {"median": _fnum(m.group(1)), "q1": _fnum(m.group(2)), "q3": _fnum(m.group(3))}
    return None, None


def round_sig(x, sig):
    """Round to `sig` significant figures (avoids losing precision on ×0.001)."""
    import math
    if x is None or (isinstance(x, float) and (np.isnan(x) or x == 0)):
        return 0.0
    return round(x, sig - int(math.floor(math.log10(abs(x)))) - 1)


def normalize_key(value):
    """Normalize a primary-key value for duplicate comparison."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    s = str(value).strip().lower()
    s = " ".join(s.split())  # collapse whitespace
    # unit-writing aliases (same quantity)
    s = s.replace("mg·l⁻¹", "mg/l").replace("mgl-1", "mg/l").replace("mg l^-1", "mg/l")
    s = s.replace("μg/ml", "mg/l").replace("µg/ml", "mg/l")
    return s


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_table(path):
    """Read CSV/TSV with encoding detection; return (df, encoding)."""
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


def _report_columns(df):
    """Real data columns (excluding the __missing_type / __summary_type tag columns)."""
    return [c for c in df.columns if not c.startswith("__missing_type") and not c.startswith("__summary_type")]


def check_mode(out_dir):
    """Recompute report counts from cleaned.csv (+change_log.csv) and verify.

    Supports the "code execution / report == table" rule: every number in
    data_quality_report.json must be re-derivable from cleaned.csv (missing,
    not-detected, below-LOD, summary types) and change_log.csv (encoding fixes,
    outliers, unit conversions, duplicates removed). Prints a JSON verdict and
    returns 0 on pass, 1 on any mismatch.
    """
    cleaned_path = os.path.join(out_dir, "cleaned.csv")
    report_path = os.path.join(out_dir, "data_quality_report.json")
    change_path = os.path.join(out_dir, "change_log.csv")
    if not os.path.exists(cleaned_path) or not os.path.exists(report_path):
        print(json.dumps({"check": "fail",
                          "reason": "missing cleaned.csv or data_quality_report.json in %s" % out_dir},
                         ensure_ascii=False))
        return 1
    df = pd.read_csv(cleaned_path, dtype=str, keep_default_na=False)
    with open(report_path, "r", encoding="utf-8") as f:
        report = json.load(f)

    # free-text fields never carry missing/summary counts; recover that from rules.json
    free_text_cols = set()
    rules_path = os.path.join(out_dir, "rules.json")
    if os.path.exists(rules_path):
        with open(rules_path, "r", encoding="utf-8") as f:
            rr = json.load(f)
        for col, fr in (rr.get("field_roles") or {}).items():
            if fr.get("variable_role") == "free_text":
                free_text_cols.add(col)
        for col, fr in (rr.get("fields") or {}).items():
            if (fr or {}).get("role") in FREE_TEXT_ROLES:
                free_text_cols.add(col)

    # change_log-derived counts (per column + global totals)
    change_by_col = {}
    change_reasons = {}
    if os.path.exists(change_path):
        with open(change_path, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                col = r.get("col", "")
                reason = r.get("reason", "")
                change_by_col.setdefault(col, {})
                change_by_col[col][reason] = change_by_col[col].get(reason, 0) + 1
                change_reasons[reason] = change_reasons.get(reason, 0) + 1

    mismatches = []
    for fi in report.get("field_issues", []):
        col = fi["field"]
        if col not in df.columns:
            mismatches.append({"field": col, "reason": "column missing from cleaned.csv"})
            continue
        if col in free_text_cols:
            recomputed = {"missing": 0, "not_detected": 0, "below_lod": 0,
                          "summary_mean_sd": 0, "summary_median_iqr": 0, "summary_n_pct": 0}
        else:
            missing = df[col].map(classify_missing).fillna("")
            recomputed = {
                "missing": int((missing == "missing").sum()),
                "not_detected": int((missing == "not_detected").sum()),
                "below_lod": int((missing == "below_lod").sum()),
            }
            # summary types recomputed from cleaned.csv (original cells, not tag columns)
            sc = {"mean_sd": 0, "median_iqr": 0, "n_pct": 0}
            for v in df[col]:
                stype, _ = parse_summary_cell(v)
                if stype:
                    sc[stype] += 1
            recomputed["summary_mean_sd"] = sc["mean_sd"]
            recomputed["summary_median_iqr"] = sc["median_iqr"]
            recomputed["summary_n_pct"] = sc["n_pct"]
        # change_log-derived metrics
        cc = change_by_col.get(col, {})
        recomputed["outliers"] = sum(v for k, v in cc.items() if k.startswith("outlier"))
        recomputed["unit_converted"] = sum(v for k, v in cc.items() if k.startswith("unit_"))
        for k, v in recomputed.items():
            if fi.get(k) != v:
                mismatches.append({"field": col, "metric": k,
                                   "report": fi.get(k), "recomputed": v})

    # global totals
    recomputed_totals = {
        "encoding_fixes": sum(v for k, v in change_reasons.items() if k == "encoding_fix"),
        "unit_conversions": sum(v for k, v in change_reasons.items() if k.startswith("unit_")),
        "duplicate_rows_removed": sum(v for k, v in change_reasons.items() if k.startswith("duplicate_")),
    }
    for k, v in recomputed_totals.items():
        if report.get(k) != v:
            mismatches.append({"metric": k, "report": report.get(k), "recomputed": v})

    ok = not mismatches
    print(json.dumps({"check": "pass" if ok else "fail", "mismatches": mismatches},
                     ensure_ascii=False, indent=2))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--dict", default=None)
    ap.add_argument("--out", default="cleaned_out")
    ap.add_argument("--check", action="store_true",
                    help="recompute report counts from cleaned.csv and verify consistency")
    args = ap.parse_args()

    if args.check:
        sys.exit(check_mode(args.out))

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
    summary_components = []
    summary_counts = {}
    outlier_report = {}
    removed = []
    unit_total = 0
    unit_by_col = {}

    def is_free_text(col):
        role = fields_rules.get(col, {}).get("role", "")
        return role in FREE_TEXT_ROLES

    # ---- cleaning steps, dispatched in workorder order ---------------------
    def step_fix_encoding():
        for col in df.columns:
            for i, v in df[col].items():
                fixed, changed = fix_encoding(v)
                if changed:
                    change_log.append({"row": int(i), "col": col, "from": v, "to": fixed,
                                       "reason": "encoding_fix"})
                    df.at[i, col] = fixed
        emit("encoding fixes=%d" % sum(1 for c in change_log if c["reason"] == "encoding_fix"))

    def step_classify_missing():
        for col in df.columns:
            if is_free_text(col):
                continue
            tags = []
            for v in df[col]:
                tags.append(classify_missing(v) or "")
            if any(tags):
                df["__missing_type__" + col] = tags
        emit("missing classification done")

    def step_classify_summary():
        for col in df.columns:
            if col.startswith("__missing_type"):
                continue
            if is_free_text(col):
                continue
            tags = {}
            for i, v in df[col].items():
                stype, comp = parse_summary_cell(v)
                if stype:
                    tags[i] = stype
                    summary_counts.setdefault(col, {})
                    summary_counts[col][stype] = summary_counts[col].get(stype, 0) + 1
                    summary_components.append({"row": int(i), "col": col,
                                               "summary_type": stype, "components": comp, "raw": v})
            if tags:
                df["__summary_type__" + col] = pd.Series(tags).reindex(df.index).fillna("").astype(str)
        emit("summary cells classified=%d" % len(summary_components))

    def step_flag_outliers():
        for col in df.columns:
            if col.startswith("__missing_type") or col.startswith("__summary_type"):
                continue
            if is_free_text(col):
                continue
            frule = fields_rules.get(col, {})
            # per-metric QC: physical_range (dict) wins; else IQR as a hint only
            rng = frule.get("physical_range")
            nums = df[col].map(parse_number).astype(float)
            mask = pd.Series(False, index=df.index)
            if rng and len(rng) == 2:
                mask |= (nums < rng[0]) | (nums > rng[1])
            else:
                q1, q3 = nums.quantile(0.25), nums.quantile(0.75)
                iqr = q3 - q1
                if iqr > 0:
                    mask |= (nums < q1 - 1.5 * iqr) | (nums > q3 + 1.5 * iqr)
            mask &= nums.notna()
            if mask.any():
                outlier_report[col] = [int(i) for i in df.index[mask]]
                for i in df.index[mask]:
                    change_log.append({"row": int(i), "col": col, "from": df.at[i, col],
                                       "to": df.at[i, col], "reason": "outlier_flagged"})
        emit("outliers flagged=%d" % sum(len(v) for v in outlier_report.values()))

    def step_dedupe():
        if not primary_keys:
            emit("dedupe skipped: no primary_keys in dict")
            return
        norm = df[primary_keys].apply(lambda r: "|".join(normalize_key(x) for x in r), axis=1)
        dup_groups = norm[norm.duplicated(keep=False)]
        for key in dup_groups.unique():
            idx = norm[norm == key].index
            if len(idx) < 2:
                continue
            # keep the row with the fewest missing-classified cells (tie -> earliest)
            def missing_count(i):
                return sum(1 for c in df.columns
                           if not c.startswith("__") and classify_missing(df.at[i, c]) is not None)
            keep = min(idx, key=missing_count)
            for i in idx:
                if i != keep:
                    removed.append(int(i))
                    change_log.append({"row": int(i), "col": primary_keys[0],
                                       "from": df.at[i, primary_keys[0]], "to": "",
                                       "reason": "duplicate_removed keep_row=%d" % int(keep)})
        if removed:
            df.drop(index=removed, inplace=True)
            df.reset_index(drop=True, inplace=True)
        emit("duplicates removed=%d" % len(removed))

    def step_convert_units():
        nonlocal unit_total
        for col in df.columns:
            frule = fields_rules.get(col, {})
            aliases = frule.get("unit_aliases")
            target = frule.get("unit")
            if not aliases or not target:
                continue
            unit_by_col[col] = 0
            target_norm = str(target).strip().lower().replace("µ", "μ")
            for i, v in df[col].items():
                if not isinstance(v, str) or " " not in v:
                    continue
                try:
                    val_s, unit_s = v.split(" ", 1)
                    unit_s = unit_s.strip().lower().replace("µ", "μ")
                    factor = aliases.get(unit_s)
                    if factor is None:
                        continue
                    # already in target unit -> nothing to do
                    if factor == 1.0 and unit_s == target_norm:
                        continue
                    newval = float(val_s) * factor
                    sig = frule.get("rounding", 3)  # significant figures, not decimal places
                    newv = "%s %s" % (round_sig(newval, sig), target)
                    reason = "unit_normalized" if factor == 1.0 else ("unit_conversion x%s -> %s" % (factor, target))
                    change_log.append({"row": int(i), "col": col, "from": v, "to": newv,
                                       "reason": reason})
                    df.at[i, col] = newv
                    unit_total += 1
                    unit_by_col[col] += 1
                except (ValueError, IndexError):
                    continue
        emit("unit conversions=%d" % unit_total)

    STEPS = {
        "fix_encoding": step_fix_encoding,
        "classify_missing": step_classify_missing,
        "classify_summary": step_classify_summary,
        "flag_outliers": step_flag_outliers,
        "dedupe": step_dedupe,
        "convert_units": step_convert_units,
    }
    workorder = rules.get("workorder") or ["fix_encoding", "classify_missing",
                                           "classify_summary", "flag_outliers",
                                           "dedupe", "convert_units"]
    emit("workorder=%s" % ",".join(workorder))
    for step_name in workorder:
        fn = STEPS.get(step_name)
        if fn is None:
            emit("workorder step UNKNOWN: %s (skipped)" % step_name)
            continue
        fn()
        emit("workorder step %s done" % step_name)

    # ---- build report (always last) ---------------------------------------
    df.to_csv(os.path.join(args.out, "cleaned.csv"), index=False, encoding="utf-8-sig")
    with open(os.path.join(args.out, "change_log.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["row", "col", "from", "to", "reason"])
        w.writeheader()
        for r in change_log:
            w.writerow(r)
    with open(os.path.join(args.out, "summary_components.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["row", "col", "summary_type", "mean", "sd", "median", "q1", "q3", "n", "N", "pct"])
        for r in summary_components:
            c = r["components"]
            w.writerow([r["row"], r["col"], r["summary_type"],
                        c.get("mean", ""), c.get("sd", ""), c.get("median", ""),
                        c.get("q1", ""), c.get("q3", ""), c.get("n", ""),
                        c.get("N", ""), c.get("pct", "")])

    # field-level report
    field_issues = []
    for col in _report_columns(df):
        if is_free_text(col):
            missing = pd.Series("", index=df.index)
        else:
            missing = df[col].map(classify_missing).fillna("")
        sc = summary_counts.get(col, {})
        field_issues.append({
            "field": col,
            "missing": int((missing == "missing").sum()),
            "not_detected": int((missing == "not_detected").sum()),
            "below_lod": int((missing == "below_lod").sum()),
            "outliers": len(outlier_report.get(col, [])),
            "unit_converted": unit_by_col.get(col, 0),
            "summary_mean_sd": int(sc.get("mean_sd", 0)),
            "summary_median_iqr": int(sc.get("median_iqr", 0)),
            "summary_n_pct": int(sc.get("n_pct", 0)),
        })

    report = {
        "rows_before": int(len(raw)),
        "rows_after": int(len(df)),
        "columns": int(len(df.columns)),
        "duplicate_rows_removed": len(removed),
        "encoding_fixes": sum(1 for c in change_log if c["reason"] == "encoding_fix"),
        "unit_conversions": unit_total,
        "summary_cells_total": len(summary_components),
        "field_issues": field_issues,
    }
    with open(os.path.join(args.out, "data_quality_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    md_lines = ["# Data Quality Report", "",
                "- rows_before: %d" % report["rows_before"],
                "- rows_after: %d" % report["rows_after"],
                "- duplicate_rows_removed: %d" % report["duplicate_rows_removed"],
                "- encoding_fixes: %d" % report["encoding_fixes"],
                "- unit_conversions: %d" % report["unit_conversions"],
                "- summary_cells: %d" % report["summary_cells_total"], "",
                "| field | missing | not_detected | below_lod | outliers | unit_converted | mean_sd | median_iqr | n_pct |",
                "|---|---|---|---|---|---|---|---|---|"]
    for fi in field_issues:
        md_lines.append("| %s | %d | %d | %d | %d | %d | %d | %d | %d |" % (
            fi["field"], fi["missing"], fi["not_detected"], fi["below_lod"],
            fi["outliers"], fi["unit_converted"],
            fi["summary_mean_sd"], fi["summary_median_iqr"], fi["summary_n_pct"]))
    with open(os.path.join(args.out, "data_quality_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    db_fields = rules.get("db_fields", {})
    # field roles: per-field source name / db type / variable role / chart / downstream test.
    # This is the "数据库字段 / 统计假设 / 图表选择" dependency record kept for downstream.
    field_roles = {}
    for col in _report_columns(df):
        fr = fields_rules.get(col, {})
        role = fr.get("variable_role")
        chart = fr.get("chart_type")
        test = fr.get("downstream_test")
        # infer from summary type when present in this column
        col_types = [t for t, n in summary_counts.get(col, {}).items() if n > 0]
        if not role and len(col_types) == 1:
            role = SUMMARY_ROLE.get(col_types[0], {}).get("variable_role")
            chart = chart or SUMMARY_ROLE.get(col_types[0], {}).get("chart_type")
            test = test or SUMMARY_ROLE.get(col_types[0], {}).get("downstream_test")
        if not role:
            # coarse inference: numeric vs free text vs coded category vs categorical
            if is_free_text(col):
                role = "free_text"
            else:
                nums = df[col].map(parse_number).astype(float)
                numfrac = nums.notna().sum() / max(len(df), 1)
                if numfrac > 0.5:
                    vals = nums.dropna()
                    if vals.nunique() <= 10 and (vals == vals.round()).all():
                        role = "categorical (coded)"
                    else:
                        role = "continuous"
                else:
                    role = "categorical"
        db = db_fields.get(col, {})
        field_roles[col] = {
            "source_name": db.get("source", col),
            "db_type": db.get("type", ""),
            "variable_role": role,
            "chart_type": chart or "",
            "downstream_test": test or "",
        }
    emit("workorder=%s" % ",".join(workorder))
    rules_out = {"input_sha256": {os.path.basename(args.input): sha256(args.input)},
                 "seed": 0, "fields": fields_rules,
                 "workorder": workorder,
                 "db_fields": db_fields,
                 "field_roles": field_roles}
    with open(os.path.join(args.out, "rules.json"), "w", encoding="utf-8") as f:
        json.dump(rules_out, f, ensure_ascii=False, indent=2)

    with open(os.path.join(args.out, "run.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
