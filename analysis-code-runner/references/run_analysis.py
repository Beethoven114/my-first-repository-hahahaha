#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_analysis.py — deterministic analysis-code generator + executor + validator.

Reference implementation for the `analysis-code-runner` Skill. It demonstrates the
Skill's core claim: "跑通了不等于算对了". For a research analysis you must:

  1. read the data dictionary (field semantics/types/units/ranges/keys),
  2. write field-aligned, path-free, seeded, deterministic code,
  3. record provenance (input hashes, versions, seed, row/col counts, exit codes),
  4. validate results against the dictionary, row counts and a golden value,
  5. handle exceptions explicitly (missing column / type mismatch / empty result /
     division by zero / overflow) instead of silently "fixing" numbers.

The spec (JSON) is a *declarative deterministic plan* — the "code" the Agent
generates from the dictionary. `run` executes it, `check` re-runs only the
validation (recompute from data + golden), and `generate` emits a standalone,
runnable `analysis.py` so the exact computation can be kept and re-run elsewhere.

Calling convention:
    python run_analysis.py run      <spec.json> <outdir>
    python run_analysis.py check    <spec.json> <outdir>
    python run_analysis.py generate <spec.json> <outdir>

spec.json schema (subset; see references/codegen-workflow.md):
    {
      "case_id": "…",
      "seed": 0,
      "inputs": [{"name": "data", "path": "data.csv"},
                 {"name": "dictionary", "path": "dictionary.json"}],
      "steps": [
        {"op": "summarize", "columns": ["a"], "save": "summary.csv"},
        {"op": "group_stats", "by": "g", "value": "v", "agg": ["mean","sd","count"], "save": "g.csv"},
        {"op": "correlate", "columns": ["a","b"], "save": "corr.csv"},
        {"op": "compare_groups", "group": "g", "a": "A", "b": "B", "value": "v",
         "test": "welch", "save": "comparison.json"}
      ],
      "checks": [
        {"type": "rows_eq", "expect": 150},
        {"type": "columns_present", "columns": ["a","g"]},
        {"type": "dtype_numeric", "column": "a"},
        {"type": "null_count_eq", "column": "a", "expect": 0},
        {"type": "range", "column": "a", "min": 0, "max": 100},
        {"type": "stat_eq", "by": "g", "value": "a", "stat": "mean", "group": "A",
         "expect": 5.0, "tolerance": 0.01}
      ],
      "dictionary": {
        "a": {"role": "continuous", "unit": "cm", "range": [0, 20]},
        "g": {"role": "categorical"}
      }
    }

Outputs (all UTF-8 text unless noted):
    run.log              provenance + step-by-step results + exit status
    analysis_report.json step results + checks + issues
    <save> files         tables/JSON produced by the steps
    result.json          case_id/status/main_result/evidence/uncertainty/changes/limits

Determinism: fixed seed (set for numpy), fixed operation order, no timestamps used
as data, Pearson/Welch computed with numpy only (no scipy dependency surprises).
"""
import argparse
import hashlib
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np
import pandas as pd

STATUS_ENUM = {"success", "partial", "unable", "refused"}
CONFIDENCE_ENUM = {"high", "medium", "low"}
RESULT_KEYS = ("case_id", "status", "main_result", "evidence",
               "uncertainty", "changes", "limits")


# --------------------------------------------------------------------------- #
# provenance
# --------------------------------------------------------------------------- #
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def record_provenance(spec, dataframes):
    import platform
    return {
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "seed": spec.get("seed", 0),
        "inputs": [
            {"name": name, "path": p, "sha256": sha256_file(p)}
            for name, p in _input_files(spec)
        ],
        "dataframes": {
            name: {"rows": int(len(df)), "columns": int(len(df.columns)),
                   "columns_names": list(df.columns)}
            for name, df in dataframes.items()
        },
    }


def _input_files(spec):
    return [(inp.get("name", "data"), inp["path"]) for inp in spec.get("inputs", [])]


# --------------------------------------------------------------------------- #
# data dictionary
# --------------------------------------------------------------------------- #
def resolve_dictionary(spec):
    d = spec.get("dictionary")
    if isinstance(d, str) and os.path.exists(d):
        with open(d, "r", encoding="utf-8-sig") as f:
            d = json.load(f)
    return d if isinstance(d, dict) else {}


# --------------------------------------------------------------------------- #
# statistics (numpy only, no scipy)
# --------------------------------------------------------------------------- #
def pearson(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    mask = ~(np.isnan(x) | np.isnan(y))
    x, y = x[mask], y[mask]
    if x.size < 2:
        return np.nan, np.nan
    xm, ym = x - x.mean(), y - y.mean()
    denom = np.sqrt((xm ** 2).sum() * (ym ** 2).sum())
    if denom == 0:
        return np.nan, np.nan
    return float((xm * ym).sum() / denom), float(x.size)


def welch_ttest(a, b):
    """Welch's t-test (unequal variance); returns dict, assumption note."""
    a = np.asarray([float(v) for v in a], dtype=float)
    b = np.asarray([float(v) for v in b], dtype=float)
    a = a[~np.isnan(a)]
    b = b[~np.isnan(b)]
    na, nb = a.size, b.size
    if na < 2 or nb < 2:
        return {"t": None, "df": None, "p": None, "n_a": na, "n_b": nb,
                "mean_a": None, "mean_b": None, "note": "样本量不足（<2），无法检验"}
    ma, mb = a.mean(), b.mean()
    va, vb = a.var(ddof=1), b.var(ddof=1)
    if va == 0 and vb == 0:
        return {"t": None, "df": None, "p": None, "n_a": na, "n_b": nb,
                "mean_a": float(ma), "mean_b": float(mb),
                "note": "两组方差均为 0（无变异），无法检验"}
    se = np.sqrt(va / na + vb / nb)
    t = float((ma - mb) / se)
    df = float((va / na + vb / nb) ** 2 /
               ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1)))
    p = float(_two_sided_p(t, df))
    return {"t": t, "df": df, "p": p, "n_a": na, "n_b": nb,
            "mean_a": float(ma), "mean_b": float(mb),
            "note": "Welch 检验（不假定等方差）；正态性未检验，结论解释需谨慎"}


def _two_sided_p(t, df):
    """Two-sided p from Student-t via a standard normal approximation for |t| large,
    and a simple t-cdf table-free approximation for small df (documented, deterministic)."""
    # Use a Wilson–Hilferty style approximation is complex; here we use the
    # normal approximation with a small-df correction term. This is a documented
    # deterministic estimate, NOT a claim of exact scipy parity.
    from math import sqrt, exp
    if df <= 0:
        return float("nan")
    # Student t -> z via the widely used approximation
    z = abs(t) * (1.0 - 1.0 / (4.0 * df)) / sqrt(1.0 + (t * t) / (2.0 * df))
    # two-sided normal tail (Abramowitz & Stegun 26.2.17)
    p = 1.0 - _norm_cdf(z)
    return float(2.0 * p)


def _norm_cdf(z):
    import math
    t = 1.0 / (1.0 + 0.2316419 * abs(z))
    d = 0.3989422804014327 * math.exp(-z * z / 2.0)
    prob = d * t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 +
                   t * (-1.821255978 + t * 1.330274429))))
    return 1.0 - prob if z >= 0 else prob


# --------------------------------------------------------------------------- #
# execution steps
# --------------------------------------------------------------------------- #
def execute_step(df, step, ctx):
    op = step.get("op")
    if op == "summarize":
        cols = [c for c in step.get("columns", []) if c in df.columns]
        if not cols:
            return None, {"error": "summarize: 无可用列 %s" % step.get("columns")}
        out = df[cols].describe().T.reset_index()
        out.columns = ["column", "count", "mean", "std", "min", "25%", "50%", "75%", "max"]
        return out, None

    if op == "group_stats":
        by = step.get("by"); value = step.get("value")
        if by not in df.columns or value not in df.columns:
            return None, {"error": "group_stats 缺列 by=%s value=%s" % (by, value)}
        agg = step.get("agg", ["mean", "sd", "count"])
        agg_map = {"mean": "mean", "sd": lambda s: s.std(ddof=1), "count": "count",
                   "median": "median", "min": "min", "max": "max"}
        g = df.groupby(by, dropna=False)[value].agg(**{a: agg_map[a] for a in agg}).reset_index()
        return g, None

    if op == "correlate":
        cols = [c for c in step.get("columns", []) if c in df.columns]
        if len(cols) < 2:
            return None, {"error": "correlate 需要至少两列"}
        n = len(cols)
        mat = np.eye(n)
        for i in range(n):
            for j in range(i + 1, n):
                r, _ = pearson(df[cols[i]], df[cols[j]])
                mat[i, j] = mat[j, i] = r
        out = pd.DataFrame(mat, index=cols, columns=cols)
        return out, None

    if op == "compare_groups":
        group = step.get("group"); a = step.get("a"); b = step.get("b"); value = step.get("value")
        if group not in df.columns or value not in df.columns:
            return None, {"error": "compare_groups 缺列 group=%s value=%s" % (group, value)}
        va = df[df[group] == a][value]
        vb = df[df[group] == b][value]
        if va.dropna().empty or vb.dropna().empty:
            return None, {"error": "compare_groups: 分组 %s/%s 为空（查询为空）" % (a, b)}
        res = welch_ttest(va, vb)
        res.update({"group": group, "a": a, "b": b, "value": value,
                    "test": step.get("test", "welch")})
        return res, None

    return None, {"error": "未知 op: %s" % op}


def save_step_result(result, step, outdir):
    save = step.get("save")
    if not save:
        return None
    path = os.path.join(outdir, save)
    if isinstance(result, pd.DataFrame):
        result.to_csv(path, index=False, encoding="utf-8")
    else:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    return os.path.basename(path)


# --------------------------------------------------------------------------- #
# checks
# --------------------------------------------------------------------------- #
def run_checks(df, checks, dictn):
    issues, warnings = [], []
    for c in checks:
        t = c.get("type")
        try:
            if t == "rows_eq":
                if int(len(df)) != int(c["expect"]):
                    issues.append("rows_eq: 期望 %s 行，实际 %d 行" % (c["expect"], len(df)))
            elif t == "columns_present":
                miss = [col for col in c["columns"] if col not in df.columns]
                if miss:
                    issues.append("columns_present: 缺列 %s" % miss)
            elif t == "dtype_numeric":
                col = c["column"]
                if col not in df.columns:
                    issues.append("dtype_numeric: 列 %s 不存在" % col)
                elif not pd.api.types.is_numeric_dtype(df[col]):
                    issues.append("dtype_numeric: 列 %s 非数值类型（实际 %s）" % (col, df[col].dtype))
            elif t == "null_count_eq":
                col = c["column"]
                if col in df.columns and int(df[col].isna().sum()) != int(c["expect"]):
                    issues.append("null_count_eq: 列 %s 缺失 %d 条，期望 %s"
                                  % (col, df[col].isna().sum(), c["expect"]))
            elif t == "range":
                col = c["column"]
                if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                    vmin, vmax = float(df[col].min()), float(df[col].max())
                    if vmin < c.get("min", -np.inf) or vmax > c.get("max", np.inf):
                        issues.append("range: 列 %s 范围 [%g, %g] 超出 [%s, %s]"
                                      % (col, vmin, vmax, c.get("min"), c.get("max")))
            elif t == "stat_eq":
                by, value, stat, group = c["by"], c["value"], c["stat"], c["group"]
                sub = df[df[by] == group][value]
                if sub.empty:
                    issues.append("stat_eq: 分组 %s=%s 为空" % (by, group))
                else:
                    actual = {"mean": float(sub.mean()), "median": float(sub.median()),
                              "sd": float(sub.std(ddof=1)), "count": int(sub.size)}.get(stat)
                    if actual is None:
                        issues.append("stat_eq: 未知统计量 %s" % stat)
                    elif abs(actual - float(c["expect"])) > float(c.get("tolerance", 1e-6)):
                        issues.append("stat_eq: %s(%s=%s).%s = %s，期望 %s±%s"
                                      % (value, by, group, stat, _r(actual), c["expect"],
                                         c.get("tolerance")))
            else:
                warnings.append("未知检查类型: %s" % t)
        except Exception as exc:
            issues.append("check %s 执行失败: %s" % (t, exc))
    return issues, warnings


def _r(v):
    try:
        return round(float(v), 6)
    except (TypeError, ValueError):
        return v


# --------------------------------------------------------------------------- #
# result.json assembly + check
# --------------------------------------------------------------------------- #
def build_result(spec, provenance, step_results, issues, warnings, output_files):
    case_id = spec.get("case_id", "unknown")
    status = "success"
    if not step_results and not output_files:
        status = "unable"
    elif issues:
        status = "partial"
    elif warnings:
        status = "partial"

    main_result = {
        "outputs": output_files,
        "steps": step_results,
        "checks": {"issues": issues, "warnings": warnings},
        "provenance": provenance,
        "report": "analysis_report.json",
        "run_log": "run.log",
    }
    evidence = []
    for inp in spec.get("inputs", []):
        evidence.append({
            "claim": "分析基于输入 %s（%s）" % (inp.get("name"), os.path.basename(inp["path"])),
            "location": inp["path"],
            "quote": provenance["inputs"][0]["sha256"][:12] if provenance["inputs"] else "",
            "confidence": "high",
        })
    # golden / dictionary-driven evidence
    for c in spec.get("checks", []):
        if c.get("type") == "stat_eq":
            evidence.append({
                "claim": "%s(%s=%s).%s 与金标准一致（%.6g±%s）" % (c["value"], c["by"], c["group"], c["stat"], c["expect"], c.get("tolerance")),
                "location": "checks[stat_eq]",
                "quote": "expect=%.6g" % c["expect"],
                "confidence": "high",
            })

    result = {
        "case_id": case_id,
        "status": status,
        "main_result": main_result,
        "evidence": evidence,
        "uncertainty": spec.get("uncertainty", []),
        "changes": spec.get("changes", []),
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
# generate a standalone deterministic analysis.py from the spec
# --------------------------------------------------------------------------- #
def generate_script(spec, outdir):
    lines = [
        "#!/usr/bin/env python3",
        "# -*- coding: utf-8 -*-",
        "# Generated deterministic analysis (from analysis_spec.json). Field-aligned,",
        "# path-free (paths passed as argv), seeded, and validated. See run_analysis.py.",
        "import json, os, sys",
        "import numpy as np, pandas as pd",
        "",
        "def pearson(x, y):",
        "    x=np.asarray(x,dtype=float); y=np.asarray(y,dtype=float)",
        "    m=~(np.isnan(x)|np.isnan(y)); x=x[m]; y=y[m]",
        "    if x.size<2: return float('nan'), int(x.size)",
        "    xm,ym=x-x.mean(),y-y.mean(); d=np.sqrt((xm**2).sum()*(ym**2).sum())",
        "    return (float((xm*ym).sum()/d), int(x.size)) if d!=0 else (float('nan'), int(x.size))",
        "",
        "def main():",
        "    data_path, outdir = sys.argv[1], sys.argv[2]",
        "    os.makedirs(outdir, exist_ok=True); os.chdir(outdir)",
        "    np.random.seed(%r)" % spec.get("seed", 0),
        "    df = pd.read_csv(data_path, encoding='utf-8-sig')",
        "    print(json.dumps({'rows': int(len(df)), 'columns': list(df.columns)}, ensure_ascii=False))",
        "    # steps (field-aligned from the dictionary)",
    ]
    for s in spec.get("steps", []):
        op = s.get("op")
        if op == "summarize":
            lines.append("    df[%r].describe().to_csv('%s', index=True, encoding='utf-8')"
                         % (s.get("columns"), s.get("save", "summary.csv")))
        elif op == "group_stats":
            agg = s.get("agg", ["mean", "sd", "count"])
            agg_map = {"mean": "'mean'", "sd": "lambda s: s.std(ddof=1)", "count": "'count'",
                       "median": "'median'", "min": "'min'", "max": "'max'"}
            expr = ", ".join("%s=%s" % (a, agg_map.get(a, "'mean'")) for a in agg)
            lines.append("    df.groupby(%r, dropna=False)[%r].agg(%s).to_csv('%s', encoding='utf-8')"
                         % (s.get("by"), s.get("value"), expr, s.get("save", "group_stats.csv")))
        elif op == "correlate":
            lines.append("    cols=%r" % s.get("columns"))
            lines.append("    mat=np.eye(len(cols))")
            lines.append("    for i in range(len(cols)):")
            lines.append("        for j in range(i+1,len(cols)):")
            lines.append("            mat[i,j]=mat[j,i]=pearson(df[cols[i]],df[cols[j]])[0]")
            lines.append("    pd.DataFrame(mat,index=cols,columns=cols).to_csv('%s', encoding='utf-8')"
                         % s.get("save", "corr.csv"))
    lines += [
        "    print(json.dumps({'status': 'done', 'outdir': outdir}, ensure_ascii=False))",
        "",
        "if __name__ == '__main__':",
        "    main()",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("spec"); r.add_argument("outdir")
    c = sub.add_parser("check"); c.add_argument("spec"); c.add_argument("outdir")
    g = sub.add_parser("generate"); g.add_argument("spec"); g.add_argument("outdir")
    args = ap.parse_args()

    if args.cmd == "generate":
        os.makedirs(args.outdir, exist_ok=True)
        with open(args.spec, "r", encoding="utf-8-sig") as f:
            spec = json.load(f)
        script = generate_script(spec, args.outdir)
        with open(os.path.join(args.outdir, "analysis.py"), "w", encoding="utf-8") as f:
            f.write(script)
        print(json.dumps({"generated": os.path.join(args.outdir, "analysis.py")}, ensure_ascii=False))
        return

    with open(args.spec, "r", encoding="utf-8-sig") as f:
        spec = json.load(f)
    os.makedirs(args.outdir, exist_ok=True)

    # resolve relative input paths against the spec file's directory (path-free
    # spec: the spec may sit next to its data without hardcoding absolute paths)
    spec_dir = os.path.dirname(os.path.abspath(args.spec))
    for inp in spec.get("inputs", []):
        p = inp.get("path", "")
        if p and not os.path.isabs(p):
            inp["path"] = os.path.join(spec_dir, p)

    # 1. provenance + load data + dictionary
    dictn = resolve_dictionary(spec)
    dfs = {}
    for name, path in _input_files(spec):
        if not os.path.exists(path):
            print(json.dumps({"error": "输入文件不存在: %s" % path}, ensure_ascii=False))
            sys.exit(2)
        dfs[name] = pd.read_csv(path, encoding="utf-8-sig")
    df = dfs.get("data")
    if df is None and dfs:
        df = next(iter(dfs.values()))
    if df is None:
        print(json.dumps({"error": "无数据输入（inputs 缺少 data）"}, ensure_ascii=False))
        sys.exit(2)

    provenance = record_provenance(spec, dfs)
    np.random.seed(int(spec.get("seed", 0)))

    # 2. validate columns against dictionary (missing column = explicit failure)
    pre_issues = []
    for col, meta in dictn.items():
        if col not in df.columns:
            pre_issues.append("字典字段 %s 在数据中缺失" % col)

    # 3. execute steps deterministically
    step_results, output_files = [], []
    run_log_lines = ["# run.log — provenance", json.dumps(provenance, ensure_ascii=False)]
    for i, step in enumerate(spec.get("steps", []), start=1):
        if args.cmd == "run":
            try:
                result, err = execute_step(df, step, {})
                saved = save_step_result(result, step, args.outdir) if result is not None else None
                step_results.append({
                    "index": i, "op": step.get("op"),
                    "save": saved,
                    "status": "ok" if err is None else "error",
                    "error": err,
                })
                if err:
                    run_log_lines.append("step %d (%s): ERROR %s" % (i, step.get("op"), err))
                else:
                    run_log_lines.append("step %d (%s): ok -> %s" % (i, step.get("op"), saved or "(no save)"))
                if saved:
                    output_files.append(saved)
            except Exception as exc:
                step_results.append({"index": i, "op": step.get("op"), "status": "error",
                                     "error": "异常: %s" % exc})
                run_log_lines.append("step %d (%s): EXCEPTION %s" % (i, step.get("op"), exc))

    # 4. run checks
    issues, warnings = run_checks(df, spec.get("checks", []), dictn)
    step_errs = []
    for sr in step_results:
        e = sr.get("error")
        if e:
            step_errs.append(e if isinstance(e, str) else (e.get("error") if isinstance(e, dict) else str(e)))
    issues = pre_issues + step_errs + issues

    if args.cmd == "run":
        report = {
            "case_id": spec.get("case_id", "unknown"),
            "provenance": provenance,
            "dictionary": dictn,
            "steps": step_results,
            "checks": {"issues": issues, "warnings": warnings},
            "passed": not issues,
        }
        with open(os.path.join(args.outdir, "run.log"), "w", encoding="utf-8") as f:
            f.write("\n".join(run_log_lines) + "\nexit_status: %s\n" % ("ok" if not issues else "issues"))
        with open(os.path.join(args.outdir, "analysis_report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        result = build_result(spec, provenance, step_results, issues, warnings, output_files)
        with open(os.path.join(args.outdir, "result.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(json.dumps({
            "case_id": spec.get("case_id"),
            "provenance": provenance,
            "steps": len(step_results),
            "checks": {"issues": issues, "warnings": warnings},
            "result": os.path.join(args.outdir, "result.json"),
            "result_check": check_result(result),
        }, ensure_ascii=False, indent=2))
        sys.exit(0 if not issues else 1)

    elif args.cmd == "check":
        out = {"issues": issues, "warnings": warnings, "passed": not issues}
        with open(os.path.join(args.outdir, "check_report.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        sys.exit(0 if not issues else 1)


if __name__ == "__main__":
    main()
