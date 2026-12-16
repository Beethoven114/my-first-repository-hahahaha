#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
plot_cycles.py — deterministic battery charge/discharge & cycling-performance plotter.

Reference implementation for the `battery-cycle-plot` Skill. It reads a battery
tester CSV plus a JSON plotting config and emits a self-contained editable SVG
figure plus a metrics JSON whose numbers must match the figure annotations.

Calling convention (fixed by the challenge):
    plot_cycles.py <data.csv> <config.json> <output_dir>

No third-party plotting library is required: the SVG is built from raw paths so
the output is deterministic, re-runnable, and byte-comparable across runs for
the same inputs (no matplotlib, no random state).

Outputs (all UTF-8, all text):
    figure.svg      charge/discharge curves + cycle-performance panels
    metrics.json    per-cycle table + summary (the numbers the figure shows)

Design rules honoured:
  * Only change what must change: raw data rows are never edited or invented.
  * Missing/NaN measurements are skipped, never interpolated or filled.
  * Charge vs discharge steps are identified from step type (keywords) first,
    then from current sign; both are documented in metrics.json.
  * Specific capacity, retention base and coulombic-efficiency definition are
    taken ONLY from config; nothing is silently re-interpreted.
"""
import argparse
import json
import math
import os
import re
import sys

_CJK = "\u4e00-\u9fff"


def norm_header(h):
    """Normalize a CSV header cell into a comparable token."""
    if h is None:
        return ""
    s = str(h).strip().lower()
    s = re.sub(r"\(.*?\)", "", s)
    s = re.sub(r"\[.*?\]", "", s)
    s = re.sub(r"/.*$", "", s)
    s = re.sub(r"[^a-z0-9_%s]+" % _CJK, "_", s)
    return s.strip("_")


SYNONYMS = {
    "cycle": ["cycle", "cycle_index", "cycleindex", "cyclenumber", "cycle_number",
              "cyc", "cyc_index", "cycindex", "循环", "循环序号", "循环号"],
    "step": ["step", "step_index", "stepindex", "stepnumber", "step_number",
             "steptype", "step_type", "stepname", "step_name", "工步", "工步序号", "工步类型"],
    "voltage": ["voltage", "voltage_v", "volt", "vol", "电压", "电位", "端电压"],
    "current": ["current", "current_a", "curr", "amp", "电流"],
    "capacity": ["capacity", "capacity_mah", "capacity_ah", "cap", "cap_mah",
                 "cap_ah", "chargecapacity", "dischargecapacity", "容量", "充电容量", "放电容量"],
    "time": ["time", "test_time", "testtime", "timestamp", "time_s", "时间", "测试时间"],
}


def detect_columns(headers):
    norm = [norm_header(h) for h in headers]
    mapping = {}
    used = set()
    for role, syns in SYNONYMS.items():
        for i, n in enumerate(norm):
            if i in used or not n:
                continue
            if n in syns:
                mapping[role] = headers[i]
                used.add(i)
                break
    for role, syns in SYNONYMS.items():
        if role in mapping:
            continue
        for i, n in enumerate(norm):
            if i in used or not n:
                continue
            for syn in syns:
                if len(syn) >= 3 and syn in n:
                    mapping[role] = headers[i]
                    used.add(i)
                    break
            if role in mapping:
                break
    return mapping, norm


def to_float(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return None if math.isnan(f) else f
    s = str(v).strip()
    if s == "" or s.lower() in ("nan", "na", "n/a", "null", "none", "-"):
        return None
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


# charge/discharge identification: discharge keywords MUST be tested before
# charge keywords because the literal "charge" is a substring of "discharge".
DISCHARGE_KW = ["discharge", "dchg", "discharging", "dis", "dch",
                "恒流放电", "放电"]
CHARGE_KW = ["charge", "chg", "cc_chg", "ccchg", "cc_cv", "cccv",
             "charging", "恒流充电", "恒压充电", "充电"]


def step_to_phase(step_val, config):
    explicit = config.get("step_type_map") or {}
    if step_val is not None:
        s = str(step_val).strip()
        low = s.lower()
        if s in explicit or low in explicit:
            return _norm_phase(explicit.get(s, explicit.get(low)))
        for kw in DISCHARGE_KW:
            if kw in low:
                return "discharge"
        for kw in CHARGE_KW:
            if kw in low:
                return "charge"
    return None


def _norm_phase(p):
    if p is None:
        return None
    p = str(p).strip().lower()
    if p in ("charge", "chg", "c", "1"):
        return "charge"
    if p in ("discharge", "dchg", "d", "dis", "2"):
        return "discharge"
    return None


def phase_from_current(cur, config):
    if cur is None:
        return None
    sign = config.get("current_sign", "pos_charge")
    if sign == "pos_charge":
        if cur > 0:
            return "charge"
        if cur < 0:
            return "discharge"
    elif sign == "neg_charge":
        if cur < 0:
            return "charge"
        if cur > 0:
            return "discharge"
    return None


def to_mah_per_g(capacity_mah, config):
    mass = config.get("active_mass")
    if not mass:
        return None
    value = float(mass.get("value", 0))
    unit = str(mass.get("unit", "g")).strip().lower()
    if unit in ("mg", "毫克"):
        mass_g = value / 1000.0
    elif unit in ("g", "克"):
        mass_g = value
    elif unit in ("kg", "千克"):
        mass_g = value * 1000.0
    else:
        raise ValueError("unsupported active_mass unit: %r" % unit)
    if mass_g <= 0:
        return None
    return capacity_mah / mass_g


def capacity_col_to_mah(raw_cap, config):
    if raw_cap is None:
        return None
    unit = str(config.get("capacity_unit", "mAh")).strip().lower()
    if unit in ("mah", "ma·h"):
        return raw_cap
    if unit in ("ah", "a·h"):
        return raw_cap * 1000.0
    raise ValueError("unsupported capacity_unit: %r" % unit)


def specific_capacity(cap_mah, config):
    """Convert an already-in-mAh capacity to specific capacity mAh/g."""
    if cap_mah is None:
        return None
    return to_mah_per_g(cap_mah, config)


# --------------------------------------------------------------------------
# SVG helpers (pure-python chart). All mapping uses (value - vmin) * scale so
# raw data values are correctly placed on the axes.
# --------------------------------------------------------------------------

def _svg_escape(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _nice(x, places=3):
    if x is None:
        return "—"
    if abs(x) >= 10000 or (0 < abs(x) < 1e-3):
        return "%.3g" % x
    return ("%." + str(places) + "f") % x


def _ticks(lo, hi, n=5):
    if lo == hi:
        hi = lo + 1.0
    span = hi - lo
    step = span / float(n)
    mag = 10 ** math.floor(math.log10(step))
    step = round(step / mag) * mag
    if step <= 0:
        step = mag
    out = []
    v = math.floor(lo / step) * step
    while v <= hi + step * 1e-9:
        if lo - step * 1e-9 <= v <= hi + step * 1e-9:
            out.append(v)
        v += step
    return out


def _segments(xs, ys):
    """Split a (x,y) series into contiguous segments on None gaps."""
    segs = []
    cur = []
    for x, y in zip(xs, ys):
        if x is None or y is None:
            if cur:
                segs.append(cur)
                cur = []
            continue
        cur.append((x, y))
    if cur:
        segs.append(cur)
    return segs


def _path(pts, x0, y0, xscale, yscale, xmin, ymin, color, width, dash):
    d = "M"
    first = True
    for (x, y) in pts:
        px = x0 + (x - xmin) * xscale
        py = y0 - (y - ymin) * yscale
        d += (" " if first else " L") + "%.3f,%.3f" % (px, py)
        first = False
    dashattr = (' stroke-dasharray="%s"' % dash) if dash else ""
    return ('<path d="%s" fill="none" stroke="%s" stroke-width="%s"%s/>'
            % (d, color, width, dashattr))


def _axis(svg, x0, y0, x1, y1, lo, hi, orient, color="#222222"):
    svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1"/>'
               % (x0, y0, x1, y1, color))
    ticks = _ticks(lo, hi)
    for t in ticks:
        if orient == "x":
            px = x0 + (t - lo) * (x1 - x0) / (hi - lo)
            svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s"/>'
                       % (px, y1, px, y1 + 5, color))
            svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="middle">%s</text>'
                       % (px, y1 + 17, _svg_escape(_nice(t))))
        else:
            py = y1 - (t - lo) * (y1 - y0) / (hi - lo)
            svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s"/>'
                       % (x0, py, x0 - 5, py, color))
            svg.append('<text x="%.1f" y="%.1f" font-size="11" text-anchor="end">%s</text>'
                       % (x0 - 8, py + 4, _svg_escape(_nice(t))))


def _panel(svg, x, y, w, h, title, xlabel, ylabel, series, xlim=None, ylim=None):
    svg.append('<text x="%.1f" y="%.1f" font-size="14" font-weight="bold">%s</text>'
               % (x, y - 12, _svg_escape(title)))
    pad_l, pad_r, pad_t, pad_b = 60, 24, 16, 40
    ax = x + pad_l
    ay = y + pad_t
    aw = w - pad_l - pad_r
    ah = h - pad_t - pad_b
    allx = [v for s in series for v in s["xs"] if v is not None]
    ally = [v for s in series for v in s["ys"] if v is not None]
    if xlim is None:
        xlim = (min(allx) if allx else 0.0, max(allx) if allx else 1.0)
    if ylim is None:
        ylim = (min(ally) if ally else 0.0, max(ally) if ally else 1.0)
    if xlim[0] == xlim[1]:
        xlim = (xlim[0] - 1.0, xlim[0] + 1.0)
    if ylim[0] == ylim[1]:
        ylim = (ylim[0] - 1.0, ylim[0] + 1.0)
    xscale = aw / (xlim[1] - xlim[0])
    yscale = ah / (ylim[1] - ylim[0])
    for t in _ticks(xlim[0], xlim[1]):
        px = ax + (t - xlim[0]) * xscale
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#e5e5e5"/>'
                   % (px, ay, px, ay + ah))
    for t in _ticks(ylim[0], ylim[1]):
        py = ay + ah - (t - ylim[0]) * yscale
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#e5e5e5"/>'
                   % (ax, py, ax + aw, py))
    for s in series:
        for seg in _segments(s["xs"], s["ys"]):
            svg.append(_path(seg, ax, ay + ah, xscale, yscale,
                             xlim[0], ylim[0], s["color"], s.get("width", 1.6),
                             s.get("dash")))
    _axis(svg, ax, ay + ah, ax + aw, ay + ah, xlim[0], xlim[1], "x")
    _axis(svg, ax, ay, ax, ay + ah, ylim[0], ylim[1], "y")
    svg.append('<text x="%.1f" y="%.1f" font-size="12" text-anchor="middle">%s</text>'
               % (ax + aw / 2, ay + ah + 34, _svg_escape(xlabel)))
    svg.append('<text x="%.1f" y="%.1f" font-size="12" text-anchor="middle" '
               'transform="rotate(-90 %.1f %.1f)">%s</text>'
               % (ax - 44, ay + ah / 2, ax - 44, ay + ah / 2, _svg_escape(ylabel)))
    return (ax, ay, aw, ah, xlim, ylim)


def _legend(svg, x, y, items):
    lx = x
    for color, label, dash in items:
        if dash:
            svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                       'stroke-width="2" stroke-dasharray="%s"/>'
                       % (lx, y, lx + 22, y, color, dash))
        else:
            svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" '
                       'stroke-width="2"/>' % (lx, y, lx + 22, y, color))
        svg.append('<text x="%.1f" y="%.1f" font-size="11">%s</text>'
                   % (lx + 26, y + 4, _svg_escape(label)))
        lx += 26 + len(str(label)) * 6.4 + 16
    return lx


# --------------------------------------------------------------------------
# Pipeline
# --------------------------------------------------------------------------

def read_csv(path):
    import csv as _csv
    header = None
    rows = None
    for enc in ("utf-8-sig", "utf-8", "gbk", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=enc, newline="") as f:
                reader = _csv.reader(f)
                header = next(reader)
                rows = list(reader)
            break
        except (UnicodeDecodeError, StopIteration):
            continue
    if header is None:
        raise RuntimeError("cannot read CSV: %s" % path)
    return header, rows


def build_cycle_rows(header, rows, config):
    mapping, norm = detect_columns(header)
    required = ["cycle", "voltage", "capacity"]
    missing = [r for r in required if r not in mapping]
    if missing:
        raise RuntimeError("missing required columns: %s (found: %s)"
                           % (", ".join(missing), ", ".join(header)))
    records = []
    for row in rows:
        def get(role):
            if role not in mapping:
                return None
            ci = header.index(mapping[role])
            return row[ci] if ci < len(row) else None
        cyc = to_float(get("cycle"))
        records.append({
            "row": len(records) + 2,
            "cycle": int(cyc) if cyc is not None else None,
            "phase": step_to_phase(get("step"), config)
                     or phase_from_current(to_float(get("current")), config),
            "voltage": to_float(get("voltage")),
            "capacity_mah": capacity_col_to_mah(to_float(get("capacity")), config),
            "current": to_float(get("current")),
        })
    return records, mapping, norm


def aggregate(records, config):
    mode = config.get("capacity_accumulation", "auto")
    curves = {}
    for rec in records:
        if rec["cycle"] is None or rec["phase"] is None:
            continue
        if rec["capacity_mah"] is None or rec["voltage"] is None:
            continue
        curves.setdefault((rec["cycle"], rec["phase"]), []).append(
            (rec["capacity_mah"], rec["voltage"]))

    per_cycle = {}
    for (cyc, phase), pts in curves.items():
        pts_sorted = sorted(pts, key=lambda p: p[0])
        caps = [p[0] for p in pts_sorted]
        lo, hi = min(caps), max(caps)
        if mode == "reset":
            cap_end = hi
        elif mode == "cumulative":
            cap_end = hi - lo
        else:  # auto: reset if series starts near zero, else cumulative
            if lo >= 0 and lo < 0.5 * (hi - lo + 1e-12):
                cap_end = hi
            else:
                cap_end = hi - lo
        cap_end = max(cap_end, 0.0)
        per_cycle.setdefault(cyc, {})[phase] = {
            "capacity_mah": cap_end,
            "points": pts_sorted,
        }
    return per_cycle


def compute_metrics(per_cycle, config):
    cyc_ids = sorted(per_cycle.keys())
    cap_type = config.get("capacity_type", "specific_discharge")
    ret_base = config.get("retention_base", "first")
    ce_def = config.get("coulombic_efficiency", "discharge_over_charge")

    base_cap = None
    first_cycle = None
    if ret_base == "first":
        for c in cyc_ids:
            cap = _series_capacity(per_cycle[c], cap_type, config)
            if cap is not None:
                first_cycle, base_cap = c, cap
                break
    elif ret_base == "max":
        vals = [(_series_capacity(per_cycle[c], cap_type, config) or 0) for c in cyc_ids]
        if vals:
            base_cap = max(vals)
    elif isinstance(ret_base, int) or (isinstance(ret_base, str) and ret_base.isdigit()):
        target = int(ret_base)
        base_cap = _series_capacity(per_cycle.get(target, {}), cap_type, config)
        first_cycle = target

    cycles = []
    for c in cyc_ids:
        entry = per_cycle[c]
        q_chg = entry.get("charge", {}).get("capacity_mah")
        q_dch = entry.get("discharge", {}).get("capacity_mah")
        sp_chg = specific_capacity(q_chg, config) if q_chg is not None else None
        sp_dch = specific_capacity(q_dch, config) if q_dch is not None else None
        cap = _series_capacity(entry, cap_type, config)
        retention = (cap / base_cap * 100.0) if (cap is not None and base_cap) else None
        if ce_def == "discharge_over_charge":
            ce = (q_dch / q_chg * 100.0) if (q_dch is not None and q_chg not in (None, 0)) else None
        elif ce_def == "charge_over_discharge":
            ce = (q_chg / q_dch * 100.0) if (q_chg is not None and q_dch not in (None, 0)) else None
        else:
            ce = None
        cycles.append({
            "cycle": c,
            "charge_capacity_mAh": _round3(q_chg),
            "discharge_capacity_mAh": _round3(q_dch),
            "specific_charge_mAh_g": _round3(sp_chg),
            "specific_discharge_mAh_g": _round3(sp_dch),
            "capacity_used_mAh_g": _round3(cap),
            "capacity_retention_pct": _round3(retention),
            "coulombic_efficiency_pct": _round3(ce),
        })

    missing_cycles = [c for c in cyc_ids
                      if "charge" not in per_cycle[c] and "discharge" not in per_cycle[c]]
    return {
        "active_mass": config.get("active_mass"),
        "capacity_type": cap_type,
        "retention_base": ret_base,
        "coulombic_efficiency_definition": ce_def,
        "capacity_unit": config.get("capacity_unit", "mAh"),
        "base_cycle": first_cycle,
        "cycles": cycles,
        "missing_cycles": missing_cycles,
    }


def _series_capacity(entry, cap_type, config):
    if cap_type == "specific_discharge":
        return specific_capacity(entry.get("discharge", {}).get("capacity_mah"), config)
    if cap_type == "specific_charge":
        return specific_capacity(entry.get("charge", {}).get("capacity_mah"), config)
    if cap_type == "discharge":
        return entry.get("discharge", {}).get("capacity_mah")
    if cap_type == "charge":
        return entry.get("charge", {}).get("capacity_mah")
    return None


def _round3(x):
    return None if x is None else round(float(x), 3)


def _as_specific(points, config):
    out = []
    for cap, vol in points:
        sp = specific_capacity(cap, config)
        if sp is not None and vol is not None:
            out.append((sp, vol))
    return out


CHG_COLOR, DCH_COLOR = "#d62728", "#1f77b4"
RET_COLOR, CE_COLOR = "#2ca02c", "#ff7f0e"


def build_svg(metrics, per_cycle, config):
    W, H = 980, 780
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
           'viewBox="0 0 %d %d" font-family="DejaVu Sans, Arial, sans-serif">'
           % (W, H, W, H)]
    svg.append('<rect width="100%" height="100%" fill="white"/>')

    cycles = metrics["cycles"]
    cyc_ids = [c["cycle"] for c in cycles]
    target = config.get("target_cycles") or cyc_ids
    if isinstance(target, str) and target == "all":
        target = cyc_ids
    else:
        target = [int(t) for t in target if int(t) in cyc_ids]

    # ---- panel 1: voltage vs specific capacity ----
    series1 = []
    for c in target:
        entry = per_cycle.get(c, {})
        for phase, col in (("charge", CHG_COLOR), ("discharge", DCH_COLOR)):
            if phase in entry:
                pts = _as_specific(entry[phase]["points"], config)
                if not pts:
                    continue
                series1.append({"xs": [p[0] for p in pts], "ys": [p[1] for p in pts],
                                "color": col, "width": 1.6,
                                "dash": "4,3" if phase == "charge" else None})
    _panel(svg, 40, 40, W - 80, 300, "(a) Charge / discharge curves",
           "Specific capacity (mAh g\u207b\u00b9)", "Voltage (V)", series1)
    _legend(svg, 150, 60, [(CHG_COLOR, "charge", "4,3"), (DCH_COLOR, "discharge", None)])

    # ---- panel 2: cycling performance ----
    cap_chg = [c["specific_charge_mAh_g"] for c in cycles]
    cap_dch = [c["specific_discharge_mAh_g"] for c in cycles]
    series2 = []
    if any(v is not None for v in cap_chg):
        series2.append({"xs": cyc_ids, "ys": cap_chg, "color": CHG_COLOR, "width": 1.6, "dash": "4,3"})
    if any(v is not None for v in cap_dch):
        series2.append({"xs": cyc_ids, "ys": cap_dch, "color": DCH_COLOR, "width": 1.6})
    ret = [c["capacity_retention_pct"] for c in cycles]
    ce = [c["coulombic_efficiency_pct"] for c in cycles]
    cap_vals = [v for v in cap_chg + cap_dch if v is not None]
    ylim2 = (0.0, max(cap_vals) * 1.05 if cap_vals else 1.0)
    (ax, ay, aw, ah, xlim2, ylim2) = _panel(
        svg, 40, 410, W - 80, 300, "(b) Cycling performance",
        "Cycle number", "Specific capacity (mAh g\u207b\u00b9)",
        series2, xlim=(cyc_ids[0] if cyc_ids else 0, cyc_ids[-1] if cyc_ids else 1),
        ylim=ylim2)

    # retention & CE on right axes
    xscale = aw / (xlim2[1] - xlim2[0])
    r_lo, r_hi = 0.0, 110.0
    for s in [{"xs": cyc_ids, "ys": ret, "color": RET_COLOR, "width": 1.6, "dash": None}]:
        for seg in _segments(s["xs"], s["ys"]):
            svg.append(_path(seg, ax, ay + ah, xscale, ah / (r_hi - r_lo),
                             xlim2[0], r_lo, s["color"], s["width"], s["dash"]))
    for s in [{"xs": cyc_ids, "ys": ce, "color": CE_COLOR, "width": 1.6, "dash": "2,2"}]:
        for seg in _segments(s["xs"], s["ys"]):
            svg.append(_path(seg, ax, ay + ah, xscale, ah / (r_hi - r_lo),
                             xlim2[0], r_lo, s["color"], s["width"], s["dash"]))
    _axis_right(svg, ax + aw, ay, ay + ah, r_lo, r_hi, ah, "Retention (%)", RET_COLOR)
    _axis_right(svg, ax + aw + 34, ay, ay + ah, r_lo, r_hi, ah, "CE (%)", CE_COLOR)
    legend2 = []
    if any(v is not None for v in cap_chg):
        legend2.append((CHG_COLOR, "charge cap.", "4,3"))
    if any(v is not None for v in cap_dch):
        legend2.append((DCH_COLOR, "discharge cap.", None))
    legend2.append((RET_COLOR, "retention", None))
    legend2.append((CE_COLOR, "CE", "2,2"))
    _legend(svg, 150, 430, legend2)

    svg.append("</svg>")
    return "\n".join(svg)


def _axis_right(svg, x, ytop, ybot, lo, hi, ah, label, color):
    for t in _ticks(lo, hi):
        py = ybot - (t - lo) * ah / (hi - lo)
        svg.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s"/>'
                   % (x, py, x + 4, py, color))
        svg.append('<text x="%.1f" y="%.1f" font-size="9" fill="%s">%s</text>'
                   % (x + 6, py + 3, color, _nice(t, 1)))
    svg.append('<text x="%.1f" y="%.1f" font-size="11" fill="%s" text-anchor="middle" '
               'transform="rotate(-90 %.1f %.1f)">%s</text>'
               % (x + 14, (ytop + ybot) / 2, color, x + 14, (ytop + ybot) / 2, label))


def _phase_counts(records):
    c = {"charge": 0, "discharge": 0, "unknown": 0}
    for r in records:
        c[r["phase"] or "unknown"] += 1
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("config")
    ap.add_argument("outdir")
    args = ap.parse_args()

    if not os.path.exists(args.data):
        print("FATAL: data file not found: %s" % args.data, file=sys.stderr)
        sys.exit(2)
    if not os.path.exists(args.config):
        print("FATAL: config file not found: %s" % args.config, file=sys.stderr)
        sys.exit(2)
    with open(args.config, "r", encoding="utf-8") as f:
        config = json.load(f)
    os.makedirs(args.outdir, exist_ok=True)

    header, rows = read_csv(args.data)
    records, mapping, norm = build_cycle_rows(header, rows, config)
    per_cycle = aggregate(records, config)
    metrics = compute_metrics(per_cycle, config)
    metrics["column_map"] = dict(mapping)
    metrics["phase_counts"] = _phase_counts(records)

    svg_text = build_svg(metrics, per_cycle, config)
    with open(os.path.join(args.outdir, "figure.svg"), "w", encoding="utf-8") as f:
        f.write(svg_text)
    with open(os.path.join(args.outdir, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)

    # ---- result.json (platform-unified contract) ----
    case_id = config.get("case_id") or config.get("id") \
        or os.path.splitext(os.path.basename(args.data))[0]
    cyc = metrics["cycles"]
    evidence = []
    if cyc:
        first = cyc[0]
        last = cyc[-1]
        evidence.append({"claim": "首循环放电比容量 %.3f mAh/g" % first["specific_discharge_mAh_g"]
                         if first.get("specific_discharge_mAh_g") is not None else
                         "首循环比容量已计算",
                         "location": "metrics.json cycles[0]", "quote": str(first),
                         "confidence": "high"})
        if last is not first:
            evidence.append({"claim": "末循环放电比容量 %.3f mAh/g" % last["specific_discharge_mAh_g"]
                             if last.get("specific_discharge_mAh_g") is not None else
                             "末循环比容量已计算",
                             "location": "metrics.json cycles[%d]" % (len(cyc) - 1),
                             "quote": str(last), "confidence": "high"})
        if last.get("capacity_retention_pct") is not None:
            evidence.append({"claim": "末循环容量保持率 %.2f%%" % last["capacity_retention_pct"],
                             "location": "metrics.json cycles[%d]" % (len(cyc) - 1),
                             "quote": "%.3f" % last["capacity_retention_pct"], "confidence": "high"})
    uncertainty = []
    if metrics.get("missing_cycles"):
        uncertainty.append("缺失循环（无充放电数据）: %s" % metrics["missing_cycles"])
    if not cyc:
        uncertainty.append("未解析到任何有效循环数据")
    result = {
        "case_id": case_id,
        "status": "success" if cyc else "partial",
        "main_result": {
            "figure": "figure.svg",
            "metrics": "metrics.json",
            "n_cycles": len(cyc),
            "capacity_type": metrics["capacity_type"],
            "retention_base": metrics["retention_base"],
            "coulombic_efficiency_definition": metrics["coulombic_efficiency_definition"],
            "missing_cycles": metrics["missing_cycles"],
            "phase_counts": metrics.get("phase_counts"),
        },
        "evidence": evidence,
        "uncertainty": uncertainty,
        "changes": [],
        "limits": "" if cyc else "无有效循环数据，需人工核对 CSV 列名与配置口径。",
    }
    with open(os.path.join(args.outdir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(json.dumps({
        "figure": os.path.join(args.outdir, "figure.svg"),
        "metrics": os.path.join(args.outdir, "metrics.json"),
        "result": os.path.join(args.outdir, "result.json"),
        "n_cycles": len(metrics["cycles"]),
        "missing_cycles": metrics["missing_cycles"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
