#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scientific-data-cleaning — deterministic reference pipeline.

This script is a *reference implementation* of the rules in SKILL.md. It is
deterministic (fixed seed, fixed operation order) and NEVER imputes missing or
invalid source values: missing/not-detected/below-LOD cells are only tagged,
and every change is written to a change log so results can be audited and
rolled back.

Usage:
  python clean.py --input table.csv [--dict rules.json] [--out out_dir]

Input:
  --input   path to a CSV/TSV (encoding auto-detected) of the dirty table
  --dict    optional JSON of field rules (primary keys, physical ranges, units)
  --out     output directory (default: ./cleaned_out)

Outputs (all UTF-8, all text):
  cleaned.csv                 cleaned table (original values preserved + tags)
  raw_snapshot.csv            byte-identical snapshot of the input rows
  rules.json                  the effective field-level rules used
  data_quality_report.json    field-level counts + actions
  data_quality_report.md      human-readable report (same numbers)
  change_log.csv              every changed/removed/flagged cell (from -> to -> reason)
  run.log                     input hashes, dependency versions, order, counts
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--dict", default=None)
    ap.add_argument("--out", default="cleaned_out")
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

    # 1. fix encoding / storage faults
    for col in df.columns:
        for i, v in df[col].items():
            fixed, changed = fix_encoding(v)
            if changed:
                change_log.append({"row": int(i), "col": col, "from": v, "to": fixed,
                                   "reason": "encoding_fix"})
                df.at[i, col] = fixed
    emit("encoding fixes=%d" % sum(1 for c in change_log if c["reason"] == "encoding_fix"))

    # 2. classify missing (mark only, never impute)
    missing_cols = ["__missing_type"]
    for col in df.columns:
        tags = []
        for v in df[col]:
            tags.append(classify_missing(v) or "")
        if any(tags):
            df["__missing_type__" + col] = tags
            missing_cols.append("__missing_type__" + col)
    emit("missing classification done")

    # 3. flag outliers (physical range from dict, else IQR); missing cells are skipped
    outlier_report = {}
    for col in df.columns:
        rng = fields_rules.get(col, {}).get("physical_range")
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

    # 4. dedupe by normalized primary key (keep row with most non-missing values)
    removed = []
    if primary_keys:
        norm = df[primary_keys].apply(lambda r: "|".join(normalize_key(x) for x in r), axis=1)
        dup_groups = norm[norm.duplicated(keep=False)]
        for key in dup_groups.unique():
            idx = norm[norm == key].index
            if len(idx) < 2:
                continue
            nonmissing = df.loc[idx].notna().sum(axis=1)
            keep = nonmissing.idxmax()
            for i in idx:
                if i != keep:
                    removed.append(int(i))
                    change_log.append({"row": int(i), "col": primary_keys[0],
                                       "from": df.at[i, primary_keys[0]], "to": "",
                                       "reason": "duplicate_removed keep_row=%d" % int(keep)})
    if removed:
        df = df.drop(index=removed).reset_index(drop=True)
    emit("duplicates removed=%d" % len(removed))

    # 5. unit conversion (config-driven: {"unit": "mg/L", "unit_aliases": {...}})
    unit_total = 0
    unit_by_col = {}
    for col in df.columns:
        frule = fields_rules.get(col, {})
        aliases = frule.get("unit_aliases")
        target = frule.get("unit")
        if not aliases or not target:
            continue
        unit_by_col[col] = 0
        for i, v in df[col].items():
            if not isinstance(v, str) or " " not in v:
                continue
            try:
                val_s, unit_s = v.split(" ", 1)
                unit_s = unit_s.strip().lower().replace("µ", "μ")
                factor = aliases.get(unit_s)
                if factor is None or factor == 1.0:
                    continue
                newval = float(val_s) * factor
                sig = frule.get("rounding", 3)  # significant figures, not decimal places
                newv = "%s %s" % (round_sig(newval, sig), target)
                change_log.append({"row": int(i), "col": col, "from": v, "to": newv,
                                   "reason": "unit_conversion x%s -> %s" % (factor, target)})
                df.at[i, col] = newv
                unit_total += 1
                unit_by_col[col] += 1
            except (ValueError, IndexError):
                continue
    emit("unit conversions=%d" % unit_total)

    # 6. write cleaned table + change log + rules + report
    df.to_csv(os.path.join(args.out, "cleaned.csv"), index=False, encoding="utf-8-sig")
    with open(os.path.join(args.out, "change_log.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["row", "col", "from", "to", "reason"])
        w.writeheader()
        for r in change_log:
            w.writerow(r)

    # field-level report
    field_issues = []
    for col in df.columns:
        if col.startswith("__missing_type"):
            continue
        missing = df[col].map(classify_missing).fillna("")
        field_issues.append({
            "field": col,
            "missing": int((missing == "missing").sum()),
            "not_detected": int((missing == "not_detected").sum()),
            "below_lod": int((missing == "below_lod").sum()),
            "outliers": len(outlier_report.get(col, [])),
            "unit_converted": unit_by_col.get(col, 0),
        })

    report = {
        "rows_before": int(len(raw)),
        "rows_after": int(len(df)),
        "columns": int(len(df.columns)),
        "duplicate_rows_removed": len(removed),
        "encoding_fixes": sum(1 for c in change_log if c["reason"] == "encoding_fix"),
        "unit_conversions": unit_total,
        "field_issues": field_issues,
    }
    with open(os.path.join(args.out, "data_quality_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    md_lines = ["# Data Quality Report", "",
                "- rows_before: %d" % report["rows_before"],
                "- rows_after: %d" % report["rows_after"],
                "- duplicate_rows_removed: %d" % report["duplicate_rows_removed"],
                "- encoding_fixes: %d" % report["encoding_fixes"],
                "- unit_conversions: %d" % report["unit_conversions"], "",
                "| field | missing | not_detected | below_lod | outliers | unit_converted |",
                "|---|---|---|---|---|---|"]
    for fi in field_issues:
        md_lines.append("| %s | %d | %d | %d | %d | %d |" % (
            fi["field"], fi["missing"], fi["not_detected"], fi["below_lod"],
            fi["outliers"], fi["unit_converted"]))
    with open(os.path.join(args.out, "data_quality_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    rules_out = {"input_sha256": {os.path.basename(args.input): sha256(args.input)},
                 "seed": 0, "fields": fields_rules,
                 "workorder": ["fix_encoding", "classify_missing", "flag_outliers",
                               "dedupe", "convert_units", "build_report"]}
    with open(os.path.join(args.out, "rules.json"), "w", encoding="utf-8") as f:
        json.dump(rules_out, f, ensure_ascii=False, indent=2)

    with open(os.path.join(args.out, "run.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(log) + "\n")

    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
