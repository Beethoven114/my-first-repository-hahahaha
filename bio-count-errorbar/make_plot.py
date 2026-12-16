#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_plot.py — 生物实验样本计数与误差线（技术重复聚合 + 样本统计 + 配对处理 + 英文图注）

用法:
    python make_plot.py <raw.csv> <design.json> <输出目录>

输入:
    raw.csv         原始实验数据表（长表：组别、独立个体、技术重复、测量值等列）。
    design.json     实验设计说明：列名映射、实验组别、配对关系、误差线类型、线性/对数口径、
                    中心值规则（均值/中位数）。
    输出目录         产物落盘目录（不存在自动创建）。

输出:
    figure.svg      矢量统计图（文字可编辑）。
    figure.png      600 dpi 位图统计图。
    caption.txt     英文图注（描述样本数、中心值、误差线、口径、配对关系）。
    result.json     平台统一约定结果。

统计规则（以 design.json 为准）:
    1. 技术重复先聚合：同一 (组别, 个体) 的技术重复在工作尺度上取均值，得到一个个体层级值。
    2. 工作尺度：linear 直接用原始值；log 先取 log10，在该尺度上完成聚合与统计。
    3. 配对设计：缺少任一条件（组别）数据的个体整体剔除（剔除到所有组）。
    4. 中心值：mean=算术均值（linear）/几何均值（log）；median=中位数。
    5. 误差线：SD=样本标准差(ddof=1)；SEM=SD/sqrt(n)。
    6. 换回原单位：log 口径下中心与误差界取 10**(工作尺度值)。
"""
import argparse
import csv
import json
import math
import os
import re
import sys

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
plt.rcParams["svg.fonttype"] = "none"  # SVG 文字保留为可编辑 <text>

_CJK = "\u4e00-\u9fff"


# --------------------------------------------------------------------------
# 通用工具
# --------------------------------------------------------------------------
def _pick(d, keys, default=None):
    if isinstance(d, dict):
        for k in keys:
            if k in d and d[k] not in (None, ""):
                return d[k]
    return default


def norm_header(h):
    if h is None:
        return ""
    s = str(h).strip().lower()
    s = re.sub(r"\(.*?\)", "", s)
    s = re.sub(r"\[.*?\]", "", s)
    s = re.sub(r"/.*$", "", s)
    s = re.sub(r"[^a-z0-9_%s]+" % _CJK, "_", s)
    return s.strip("_")


def read_csv(path):
    header = None
    rows = None
    for enc in ("utf-8-sig", "utf-8", "gbk", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                reader = csv.reader(f)
                header = next(reader)
                rows = [r for r in reader if any((c or "").strip() for c in r)]
            break
        except (UnicodeDecodeError, StopIteration):
            continue
    if header is None:
        raise RuntimeError("无法读取 CSV：%s" % path)
    header = [h.strip() for h in header]
    return header, rows


def to_float(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return None if (math.isnan(f) or math.isinf(f)) else f
    s = str(v).strip()
    if s == "" or s.lower() in ("nan", "na", "n/a", "null", "none", "-"):
        return None
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


# --------------------------------------------------------------------------
# 列名检测（宽松键名）
# --------------------------------------------------------------------------
COLUMN_SYNONYMS = {
    "group": ["group", "treatment", "condition", "arm", "cohort", "组别", "实验组", "处理", "分组"],
    "subject": ["subject", "individual", "sample", "sample_id", "sampleid", "id", "animal",
                "mouse", "patient", "donor", "specimen", "个体", "样本", "编号", "动物", "患者"],
    "replicate": ["replicate", "rep", "technical_replicate", "tech_rep", "techrep", "重复", "技术重复"],
    "value": ["value", "measurement", "measure", "count", "result", "signal", "y", "readout",
              "值", "数值", "计数", "测量值", "结果"],
    "pair": ["pair", "pairing", "pair_id", "match", "block", "配对", "对号"],
}


def detect_columns(header):
    norm = [norm_header(h) for h in header]
    mapping = {}
    used = set()
    for role, syns in COLUMN_SYNONYMS.items():
        for i, n in enumerate(norm):
            if i in used or not n:
                continue
            if n in syns:
                mapping[role] = i
                used.add(i)
                break
    for role, syns in COLUMN_SYNONYMS.items():
        if role in mapping:
            continue
        for i, n in enumerate(norm):
            if i in used or not n:
                continue
            for syn in syns:
                if len(syn) >= 3 and syn in n:
                    mapping[role] = i
                    used.add(i)
                    break
            if role in mapping:
                break
    return mapping


def resolve_column(mapping, header, role, explicit):
    if explicit:
        for i, h in enumerate(header):
            if norm_header(h) == norm_header(explicit) or h == explicit:
                return i
        raise RuntimeError("design.json 指定的 %s 列 '%s' 在 CSV 表头中不存在" % (role, explicit))
    if role in mapping:
        return mapping[role]
    raise RuntimeError("无法识别 %s 列；请在 design.json 的 columns 中显式指定" % role)


# --------------------------------------------------------------------------
# design.json 解析
# --------------------------------------------------------------------------
def load_design(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        d = json.load(f)
    if not isinstance(d, dict):
        raise ValueError("design.json 顶层必须是对象")
    cols = d.get("columns") or d.get("column_map") or {}
    err = str(_pick(d, ("errorbar", "error_bar", "error", "errorbar_type"), "SD")).strip().upper()
    errorbar = "SEM" if err in ("SEM", "SE", "STANDARD_ERROR") else "SD"
    scale = str(_pick(d, ("scale", "axis_scale", "log_scale", "口径"), "linear")).strip().lower()
    scale = "log" if scale in ("log", "log10", "logarithmic") else "linear"
    center = str(_pick(d, ("center", "central", "center_type", "中心值"), "mean")).strip().lower()
    center = "median" if center in ("median", "med") else "mean"
    paired = bool(_pick(d, ("paired", "is_paired"), False))
    return {
        "case_id": _pick(d, ("case_id", "id")),
        "group_col": cols.get("group") or _pick(d, ("group_column", "group", "treatment_col")),
        "subject_col": cols.get("subject") or _pick(d, ("subject_column", "subject", "id_col", "sample_col")),
        "replicate_col": cols.get("replicate") or _pick(d, ("replicate_column", "replicate", "rep_col")),
        "value_col": cols.get("value") or _pick(d, ("value_column", "value", "measurement_col")),
        "pair_col": cols.get("pair") or _pick(d, ("pair_column", "pair", "pairing_col")),
        "groups": _pick(d, ("groups", "group_order", "treatments"), None),
        "paired": paired,
        "errorbar": errorbar,
        "scale": scale,
        "center": center,
    }


# --------------------------------------------------------------------------
# 聚合与统计
# --------------------------------------------------------------------------
def _work(v, scale):
    return math.log10(v) if scale == "log" else v


def aggregate(header, rows, gcol, scol, pcol, vcol, scale):
    """技术重复聚合：返回 {(group, pair_key): working_mean}，pair_key=subject 或 pair 列。"""
    subject_level = {}
    dropped = []
    for ridx, row in enumerate(rows):
        def cell(i):
            return row[i] if i is not None and i < len(row) else None
        g = cell(gcol)
        s = cell(scol)
        v = to_float(cell(vcol))
        if g is None or s is None:
            dropped.append({"row": ridx + 2, "reason": "missing group/subject"})
            continue
        g = str(g).strip()
        s = str(s).strip()
        if v is None:
            dropped.append({"row": ridx + 2, "reason": "missing value"})
            continue
        if v <= 0 and scale == "log":
            dropped.append({"row": ridx + 2, "reason": "log scale but value <= 0"})
            continue
        # 配对键：有 pair 列用 pair 列，否则用 subject
        key = str(cell(pcol)).strip() if pcol is not None else s
        subject_level.setdefault((g, key), []).append(_work(v, scale))
    agg = {}
    for k, vals in subject_level.items():
        agg[k] = float(np.mean(vals))
    return agg, dropped


def compute_groups(agg, scale, groups_order, paired):
    """按组别汇总并做配对剔除。返回 (stats, order, excluded_pairs)。"""
    by_group = {}
    for (g, key), wv in agg.items():
        by_group.setdefault(g, {})[key] = wv

    order = [str(x) for x in groups_order] if groups_order else sorted(by_group.keys())
    for g in list(by_group.keys()):
        if g not in order:
            order.append(g)

    # 配对：只保留出现在所有组中的配对键
    excluded = []
    if paired and len(order) >= 2:
        common = None
        for g in order:
            keys = set(by_group.get(g, {}).keys())
            common = keys if common is None else (common & keys)
        common = common or set()
        for g in order:
            for k in list(by_group.get(g, {}).keys()):
                if k not in common:
                    del by_group[g][k]
                    if k not in excluded:
                        excluded.append(k)

    stats = {}
    for g in order:
        stats[g] = {"subject_values": dict(by_group.get(g, {})), "n": 0,
                    "center_work": None, "error_work": None}
    return stats, order, excluded


def recompute_centers(stats, center, errorbar):
    for g, s in stats.items():
        vals = list(s["subject_values"].values())
        n = len(vals)
        s["n"] = n
        if n == 0:
            s["center_work"] = None
            s["error_work"] = None
            continue
        s["center_work"] = float(np.mean(vals)) if center == "mean" else float(np.median(vals))
        sd = float(np.std(vals, ddof=1)) if n >= 2 else 0.0
        s["error_work"] = sd / math.sqrt(n) if errorbar == "SEM" else sd


def to_display(w, scale):
    if w is None:
        return None
    return 10.0 ** w if scale == "log" else w


# --------------------------------------------------------------------------
# 绘图
# --------------------------------------------------------------------------
def draw_figure(stats, order, scale, paired, out_dir):
    fig, ax = plt.subplots(figsize=(max(4.2, 1.5 * len(order) + 1.6), 4.4), dpi=100)
    xpos = list(range(len(order)))

    # 配对连线（按配对键顺序连接跨组）
    if paired and len(order) >= 2:
        pair_lines = {}
        for gi, g in enumerate(order):
            for k, w in stats[g]["subject_values"].items():
                pair_lines.setdefault(k, {})[gi] = to_display(w, scale)
        for k, gmap in pair_lines.items():
            gidxs = sorted(gmap.keys())
            for a, b in zip(gidxs, gidxs[1:]):
                ax.plot([a, b], [gmap[a], gmap[b]], color="#bbbbbb", lw=0.8, zorder=1)

    # 个体数据点（确定性水平散开）
    for gi, g in enumerate(order):
        s = stats[g]
        vals = [to_display(w, scale) for w in s["subject_values"].values()]
        n = len(vals)
        if n > 1:
            spread = [(i - (n - 1) / 2.0) * (0.6 / max(n - 1, 1)) for i in range(n)]
        else:
            spread = [0.0]
        ax.scatter([gi + sp for sp in spread], vals, s=30, color="#333333", zorder=3, alpha=0.9)

    # 中心值 + 误差线
    for gi, g in enumerate(order):
        s = stats[g]
        if s["center_work"] is None:
            continue
        c = to_display(s["center_work"], scale)
        if s["error_work"] is not None and s["error_work"] > 0:
            lo = to_display(s["center_work"] - s["error_work"], scale)
            hi = to_display(s["center_work"] + s["error_work"], scale)
            ax.plot([gi, gi], [lo, hi], color="#1f77b4", lw=1.7, zorder=4)
            ax.plot([gi - 0.08, gi + 0.08], [lo, lo], color="#1f77b4", lw=1.4, zorder=4)
            ax.plot([gi - 0.08, gi + 0.08], [hi, hi], color="#1f77b4", lw=1.4, zorder=4)
        ax.scatter([gi], [c], marker="_", s=360, color="#d62728", zorder=5, linewidths=2.4)

    ax.set_xticks(xpos)
    ax.set_xticklabels(order)
    ax.set_xlim(-0.5, len(order) - 0.5)
    if scale == "log":
        ax.set_yscale("log")
        ax.set_ylabel("Measurement (log scale)")
    else:
        ax.set_ylabel("Measurement")
    ax.grid(axis="y", linestyle=":", alpha=0.4)

    # n 标注
    for gi, g in enumerate(order):
        s = stats[g]
        vals = [to_display(w, scale) for w in s["subject_values"].values()]
        if vals:
            ymax = max(vals)
            ylab = ymax * (1.12 if scale == "log" else 1.0) + (0 if scale == "log" else ymax * 0.03)
            ax.text(gi, ylab, "n=%d" % s["n"], ha="center", va="bottom", fontsize=10, color="#555555")

    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, "figure.svg"), format="svg")
    fig.savefig(os.path.join(out_dir, "figure.png"), format="png", dpi=600)
    plt.close(fig)


def _round(v):
    if v is None:
        return None
    return round(float(v), 6)


def build_caption(stats, order, center, errorbar, scale, paired, excluded):
    n_desc = ", ".join("n=%d" % stats[g]["n"] for g in order)
    if scale == "log":
        ctype = "geometric mean" if center == "mean" else "median (on log10 scale)"
    else:
        ctype = "arithmetic mean" if center == "mean" else "median"
    err_label = "standard deviation (SD)" if errorbar == "SD" else "standard error of the mean (SEM)"
    lines = [
        "Figure: individual sample values (points), central tendency (red dash) and %s error bars (blue)." % err_label,
        "Central value: %s." % ctype,
        "Sample sizes: %s." % n_desc,
        "Technical replicates were averaged per sample before sample-level statistics.",
        "Scale: %s." % ("log10 (back-transformed for display)" if scale == "log" else "linear"),
    ]
    if paired:
        lines.append("Paired design: samples missing any condition were excluded entirely (%d key(s) excluded)." % len(excluded))
    else:
        lines.append("Unpaired design: groups are independent.")
    return "\n".join(lines) + "\n"


def _write_unable(out_dir, case_id, reason):
    result = {"case_id": str(case_id), "status": "unable",
              "main_result": {"figure_svg": None, "figure_png": None, "caption": None, "groups": []},
              "evidence": [], "uncertainty": [reason], "changes": [], "limits": reason}
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


def main():
    ap = argparse.ArgumentParser(description="生物实验样本计数与误差线")
    ap.add_argument("csv_path")
    ap.add_argument("design_path")
    ap.add_argument("out_dir")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    design = load_design(args.design_path)
    case_id = design["case_id"] or os.path.splitext(os.path.basename(args.design_path))[0]

    try:
        header, rows = read_csv(args.csv_path)
        mapping = detect_columns(header)
        gcol = resolve_column(mapping, header, "group", design["group_col"])
        scol = resolve_column(mapping, header, "subject", design["subject_col"])
        vcol = resolve_column(mapping, header, "value", design["value_col"])
        # replicate 列可选（缺失时每个 (group,subject) 仅一行，同样适用）
        try:
            rcol = resolve_column(mapping, header, "replicate", design["replicate_col"])
        except RuntimeError:
            rcol = None
        pcol = None
        if design["paired"] and design["pair_col"]:
            pcol = resolve_column(mapping, header, "pair", design["pair_col"])
    except Exception as e:
        _write_unable(args.out_dir, case_id, str(e))
        print("unable: %s" % e)
        return 2

    agg, dropped = aggregate(header, rows, gcol, scol, pcol, vcol, design["scale"])
    if not agg:
        _write_unable(args.out_dir, case_id, "未解析到任何有效 (组别, 个体) 数据行")
        print("unable: no data")
        return 2

    stats, order, excluded = compute_groups(agg, design["scale"], design["groups"], design["paired"])
    recompute_centers(stats, design["center"], design["errorbar"])

    draw_figure(stats, order, design["scale"], design["paired"], args.out_dir)

    caption = build_caption(stats, order, design["center"], design["errorbar"],
                            design["scale"], design["paired"], excluded)
    with open(os.path.join(args.out_dir, "caption.txt"), "w", encoding="utf-8") as f:
        f.write(caption)

    groups_out = []
    for g in order:
        s = stats[g]
        groups_out.append({
            "group": g,
            "n": s["n"],
            "center": _round(to_display(s["center_work"], design["scale"])),
            "center_type": design["center"],
            "errorbar_type": design["errorbar"],
            "error_low": _round(to_display(s["center_work"] - s["error_work"], design["scale"])) if s["error_work"] is not None else None,
            "error_high": _round(to_display(s["center_work"] + s["error_work"], design["scale"])) if s["error_work"] is not None else None,
            "scale": design["scale"],
        })

    status = "partial" if excluded else "success"
    uncertainty = []
    if dropped:
        uncertainty.append("%d 行因缺失/非法值被跳过（不补造）" % len(dropped))
    if excluded:
        uncertainty.append("配对设计中缺失任一条件而整体剔除的个体/配对键：%s" % ", ".join(str(x) for x in excluded))
    if design["scale"] == "log":
        uncertainty.append("对数口径：先对原始值取 log10 完成技术重复聚合与统计，再换回原单位显示（中心为几何均值，误差界为 10^(log 均值 ± log %s)）" % design["errorbar"])
    if any(stats[g]["n"] < 2 for g in order):
        uncertainty.append("存在 n<2 的组，SD 记为 0（无法估计离散度）")

    result = {
        "case_id": str(case_id),
        "status": status,
        "main_result": {
            "figure_svg": "figure.svg",
            "figure_png": "figure.png",
            "caption": "caption.txt",
            "scale": design["scale"],
            "center_type": design["center"],
            "errorbar_type": design["errorbar"],
            "paired": design["paired"],
            "groups": groups_out,
        },
        "evidence": [
            {"claim": "组 '%s'：n=%d，%s=%s（%s），%s 误差线 [%s, %s]" % (
                g["group"], g["n"], g["center_type"], g["center"], g["scale"],
                g["errorbar_type"], g["error_low"], g["error_high"]),
             "location": "caption.txt + figure", "quote": str(g), "confidence": "high"}
            for g in groups_out
        ],
        "uncertainty": uncertainty,
        "changes": [],
        "limits": "" if not excluded else "配对设计有整体剔除的个体，详见 uncertainty",
    }
    with open(os.path.join(args.out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(json.dumps({"case_id": str(case_id), "status": status, "groups": len(groups_out),
                      "scale": design["scale"], "errorbar": design["errorbar"],
                      "excluded_pairs": len(excluded)}, ensure_ascii=False))
    return 0 if status == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
