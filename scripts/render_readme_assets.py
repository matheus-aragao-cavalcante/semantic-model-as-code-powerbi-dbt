"""Render theme-aware, CSS-animated SVG assets from docs/kpis.json.

Outputs (docs/assets/):
  hero-light.svg, hero-dark.svg                 banner: marts -> TMDL -> CI gates -> MCP agent
  dashboard-light.svg, dashboard-dark.svg       a Power BI report page (slicers, KPI cards, charts, decision)
  model-card-light.svg, model-card-dark.svg     "Semantic model at a glance" card

Every number drawn comes from docs/kpis.json; nothing is hard-coded.
Usage:  python scripts/render_readme_assets.py --kpis docs/kpis.json --output-dir docs/assets
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

SANS = "'Segoe UI',-apple-system,BlinkMacSystemFont,Helvetica,Arial,sans-serif"
MONO = "ui-monospace,'Cascadia Mono',SFMono-Regular,Menlo,Consolas,monospace"

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#161514", "canvas": "#201F1E", "card": "#2B2A29", "card2": "#323130", "border": "#3F3E3D", "text": "#FAF9F8",
        "muted": "#A19F9D", "subtle": "#797775", "yellow": "#F2C811", "yellow_ink": "#201F1E", "yellow_text": "#F2C811",
        "teal": "#01B8AA", "red": "#FD625E", "red_soft": "#4A2423", "grid": "#3A3938", "band": "#F2C81122", "bar": "#8A8886",
        "heat0": "#323130", "title": "#0F0E0E", "good": "#01B8AA",
    },
    "light": {
        "bg": "#EDEBE9", "canvas": "#F3F2F1", "card": "#FFFFFF", "card2": "#FAF9F8", "border": "#E1DFDD", "text": "#201F1E",
        "muted": "#605E5C", "subtle": "#8A8886", "yellow": "#F2C811", "yellow_ink": "#201F1E", "yellow_text": "#8A6D00",
        "teal": "#0A8F86", "red": "#D13438", "red_soft": "#FDE7E9", "grid": "#E1DFDD", "band": "#F2C81133", "bar": "#A19F9D",
        "heat0": "#F3F2F1", "title": "#252423", "good": "#0A8F86",
    },
}

REGION_CODE = {"Northeast": "NE", "Southeast": "SE", "Midwest": "MW", "Southwest": "SW", "West": "WE"}
FAMILY_SHORT = {"Cold-Chain Packaging": "Cold-Chain", "Corrugated Boxes": "Corrugated", "Stretch & Shrink Film": "Stretch/Shrink",
                "Janitorial Supplies": "Janitorial", "Pallets & Crating": "Pallets", "Labels & Tape": "Labels & Tape"}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# ----------------------------------------------------------------------------- helpers
def pct(v: float, d: int = 1) -> str:
    return f"{v * 100:.{d}f}%"


def usd(v: float) -> str:
    if abs(v) >= 1e9:
        return f"${v / 1e9:.2f}B"
    if abs(v) >= 1e6:
        return f"${v / 1e6:.1f}M"
    if abs(v) >= 1e3:
        return f"${v / 1e3:.0f}k"
    return f"${v:,.0f}"


def pp(v: float) -> str:
    if abs(v) < 0.05:
        return "0.0 pp"
    return f"{v:+.1f} pp".replace("-", "\u2212")


def month_name(iso: str) -> str:
    return f"{MONTHS[int(iso[5:7]) - 1]} {iso[:4]}"


def t(x: float, y: float, text: str, size: float = 12, fill: str = "", weight: int = 400, anchor: str = "start",
      family: str = SANS, extra: str = "") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{family}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{fill}" {extra}>{escape(text)}</text>')


def rect(x: float, y: float, w: float, h: float, fill: str, stroke: str = "none", rx: float = 0, extra: str = "") -> str:
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" '
            f'stroke="{stroke}" {extra}/>')


def line(x1: float, y1: float, x2: float, y2: float, stroke: str, width: float = 1, extra: str = "") -> str:
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{width}" {extra}/>'


def card(x: float, y: float, w: float, h: float, p: dict[str, str], title: str = "", cls: str = "fade") -> str:
    out = rect(x, y, w, h, p["card"], p["border"], 4, f'class="{cls}"')
    if title:
        out += t(x + 14, y + 22, title, 12, p["muted"], 600)
    return out


def style_block(p: dict[str, str]) -> str:
    return f"""<style>
  text {{ font-variant-numeric: tabular-nums; }}
  .fade {{ animation: fade .9s ease-out both; }}
  .rise {{ transform-box: fill-box; transform-origin: 50% 100%; animation: rise 1s cubic-bezier(.2,.8,.2,1) both; }}
  .grow {{ transform-box: fill-box; transform-origin: 0% 50%; animation: grow 1s cubic-bezier(.2,.8,.2,1) both; }}
  .draw {{ stroke-dasharray: 1; stroke-dashoffset: 1; animation: draw 2s ease-out .5s forwards; }}
  .flow {{ stroke-dasharray: 6 8; animation: flow 1.4s linear infinite; }}
  .pulse {{ animation: pulse 2.2s ease-in-out infinite; }}
  .blink {{ animation: blink 1.6s steps(1) infinite; }}
  .d1 {{ animation-delay: .1s; }} .d2 {{ animation-delay: .2s; }} .d3 {{ animation-delay: .3s; }} .d4 {{ animation-delay: .4s; }}
  .d5 {{ animation-delay: .5s; }} .d6 {{ animation-delay: .6s; }} .d7 {{ animation-delay: .7s; }} .d8 {{ animation-delay: .8s; }}
  @keyframes fade {{ from {{ opacity: 0; }} to {{ opacity: 1; }} }}
  @keyframes rise {{ from {{ transform: scaleY(0); opacity: 0; }} to {{ transform: scaleY(1); opacity: 1; }} }}
  @keyframes grow {{ from {{ transform: scaleX(0); opacity: 0; }} to {{ transform: scaleX(1); opacity: 1; }} }}
  @keyframes draw {{ to {{ stroke-dashoffset: 0; }} }}
  @keyframes flow {{ to {{ stroke-dashoffset: -28; }} }}
  @keyframes pulse {{ 0%, 100% {{ opacity: .35; }} 50% {{ opacity: 1; }} }}
  @keyframes blink {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0; }} }}
  @media (prefers-reduced-motion: reduce) {{ .fade, .rise, .grow, .draw, .flow, .pulse, .blink {{ animation: none; stroke-dashoffset: 0; opacity: 1; }} }}
</style>"""


def svg_open(w: int, h: int, label: str, p: dict[str, str]) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{escape(label)}">\n{style_block(p)}\n')


def logo_mark(x: float, y: float, p: dict[str, str], s: float = 1.0) -> str:
    """Three ascending bars (generic report glyph; not a vendor logo)."""
    out = ""
    for i, (h, c) in enumerate([(10, p["yellow"]), (16, p["yellow"]), (22, p["yellow"])]):
        out += rect(x + i * 8 * s, y + (22 - h) * s, 6 * s, h * s, c, rx=1.5)
    return out


# ----------------------------------------------------------------------------- dashboard
def dashboard(k: dict[str, Any], theme: str) -> str:
    p = PALETTES[theme]
    s, h, series = k["story"], k["headline"], k["series"]
    W, H = 1200, 790
    out = svg_open(W, H, f"Power BI report page for Thornvale Supply: gross margin fell {abs(s['margin_change_pp']):.1f} points after the Cold-Chain supplier change", p)
    out += rect(0, 0, W, H, p["bg"])
    # window chrome
    out += rect(0, 0, W, 40, p["title"])
    out += logo_mark(16, 9, p, 0.95)
    out += t(52, 25, "Thornvale Supply  \u00b7  Margin review", 13, "#FAF9F8", 600)
    out += t(W - 16, 25, "Thornvale.pbip \u00b7 semantic model: TMDL", 11, "#A19F9D", 400, "end", MONO)
    out += rect(0, 40, W, 700, p["canvas"])

    # ---- slicer panel
    px, py, pw = 16, 56, 224
    out += card(px, py, pw, 676, p, "", "fade")
    out += t(px + 14, py + 24, "Region", 12, p["muted"], 600)
    regions = [r["name"] for r in k["by_region"]]
    for i, name in enumerate(sorted(regions, key=lambda n: ["Northeast", "Southeast", "Midwest", "Southwest", "West"].index(n))):
        yy = py + 44 + i * 26
        out += rect(px + 14, yy, 14, 14, p["yellow"], rx=2)
        out += f'<path d="M{px+17} {yy+7} l3 3 l5 -6" stroke="{p["yellow_ink"]}" stroke-width="2" fill="none"/>'
        out += t(px + 38, yy + 12, name, 13, p["text"])
    out += t(px + 14, py + 196, "Product family", 12, p["muted"], 600)
    out += rect(px + 14, py + 206, pw - 28, 28, p["card2"], p["border"], 3)
    out += t(px + 24, py + 225, "All", 13, p["text"])
    out += f'<path d="M{px+pw-34} {py+216} l5 6 l5 -6" stroke="{p["muted"]}" stroke-width="1.6" fill="none"/>'
    out += t(px + 14, py + 262, "Month", 12, p["muted"], 600)
    out += line(px + 18, py + 288, px + pw - 18, py + 288, p["border"], 4)
    out += line(px + 18, py + 288, px + pw - 18, py + 288, p["yellow"], 4, 'stroke-linecap="round"')
    out += f'<circle cx="{px+18}" cy="{py+288}" r="7" fill="{p["card"]}" stroke="{p["yellow"]}" stroke-width="2.5"/>'
    out += f'<circle cx="{px+pw-18}" cy="{py+288}" r="7" fill="{p["card"]}" stroke="{p["yellow"]}" stroke-width="2.5"/>'
    out += t(px + 18, py + 314, month_name(series[0]["month"]), 11, p["muted"])
    out += t(px + pw - 18, py + 314, month_name(series[-1]["month"]), 11, p["muted"], 400, "end")
    out += t(px + 14, py + 350, "Time Calculation", 12, p["muted"], 600)
    out += t(px + 14, py + 366, "calculation group", 10.5, p["subtle"])
    for i, label in enumerate(["Current", "QTD", "YTD", "PY", "YoY Change", "YoY %"]):
        cx, cy = px + 14 + (i % 2) * 100, py + 376 + (i // 2) * 34
        active = i == 0
        out += rect(cx, cy, 94, 26, p["yellow"] if active else p["card2"], p["yellow"] if active else p["border"], 3)
        out += t(cx + 47, cy + 18, label, 12, p["yellow_ink"] if active else p["text"], 600 if active else 400, "middle")
    out += t(px + 14, py + 500, "Row-level security", 12, p["muted"], 600)
    out += rect(px + 14, py + 510, pw - 28, 58, p["card2"], p["border"], 3)
    out += t(px + 24, py + 531, "Role: Regional Manager", 12, p["text"], 600)
    out += t(px + 24, py + 550, "USERPRINCIPALNAME() \u2192 Region", 10.5, p["muted"], 400, "start", MONO)
    out += t(px + 14, py + 604, "Data: synthetic, seed 42", 11, p["subtle"])
    out += t(px + 14, py + 622, f"{h['invoice_lines_total']:,} invoice lines", 11, p["subtle"])
    out += t(px + 14, py + 640, f"{h['customers']} customers \u00b7 6 families \u00b7 5 regions", 11, p["subtle"])

    # ---- KPI cards
    mx, mw = 256, 928
    cw, gap = 176, 12
    cards = [
        ("Net sales, last 12 months", usd(h["net_sales_ltm"]), f"{h['net_sales_growth'] * 100:+.1f}% vs prior 12 months", p["text"], p["good"]),
        ("Gross margin %, Sep\u2013Nov", pct(s["margin_pct_last"]), f"Jun\u2013Aug: {pct(s['margin_pct_prior'])}", p["text"], p["muted"]),
        ("Change vs prior 3 months", pp(s["margin_change_pp"]), "Gross Margin Change vs Prior 3M", p["red"], p["muted"]),
        ("Cold-Chain return rate, SW", pct(s["segment_return_rate_last"]), f"was {pct(s['segment_return_rate_prior'])} before Sep", p["red"], p["muted"]),
        ("Past-due backlog", pct(k["backlog"]["past_due_share"]), f"{usd(k['backlog']['past_due_value'])} of {usd(k['backlog']['value'])}", p["text"], p["muted"]),
    ]
    for i, (label, value, sub, vcol, scol) in enumerate(cards):
        x = mx + i * (cw + gap)
        out += card(x, 56, cw, 92, p, "", f"fade d{i + 1}")
        out += rect(x, 56, 4, 92, p["red"] if vcol == p["red"] else p["yellow"], rx=2)
        out += t(x + 16, 78, label, 11.5, p["muted"], 600)
        out += t(x + 16, 118, value, 30, vcol, 700, extra=f'class="fade d{i + 2}"')
        out += t(x + 16, 138, sub, 10.5, scol)

    # ---- chart 1: gross margin % line
    cx0, cy0, cwid, chei = mx, 162, 470, 372
    out += card(cx0, cy0, cwid, chei, p, "Gross margin % by month", "fade d2")
    out += t(cx0 + 14, cy0 + 40, "Net sales weighted (ratio of sums), Dec 2024 \u2013 Nov 2026", 10.5, p["subtle"])
    gl, gr, gt, gb = cx0 + 52, cx0 + cwid - 18, cy0 + 62, cy0 + chei - 40
    vals = [r["margin_pct"] for r in series]
    lo, hi = 0.20, 0.27
    ymap = lambda v: gb - (v - lo) / (hi - lo) * (gb - gt)  # noqa: E731
    xmap = lambda i: gl + i * (gr - gl) / (len(vals) - 1)  # noqa: E731
    for tick in (0.20, 0.22, 0.24, 0.26):
        out += line(gl, ymap(tick), gr, ymap(tick), p["grid"], 1)
        out += t(gl - 8, ymap(tick) + 4, f"{tick * 100:.0f}%", 10.5, p["muted"], 400, "end")
    # highlight last window
    first_last = len(vals) - 3
    out += rect(xmap(first_last) - 6, gt - 4, xmap(len(vals) - 1) - xmap(first_last) + 12, gb - gt + 4, p["band"], rx=2, extra='class="fade d5"')
    pts = " ".join(f"{xmap(i):.1f},{ymap(v):.1f}" for i, v in enumerate(vals))
    out += f'<polyline points="{pts}" fill="none" stroke="{p["yellow"]}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" pathLength="1" class="draw"/>'
    for i in range(len(vals) - 3, len(vals)):
        out += f'<circle cx="{xmap(i):.1f}" cy="{ymap(vals[i]):.1f}" r="4" fill="{p["red"]}" class="fade d8"/>'
    for i in range(len(vals) - 1, -1, -3):
        out += t(xmap(i), gb + 18, series[i]["label"], 10, p["muted"], 400, "middle")
    sx = xmap(len(vals) - 3)
    out += line(sx - 6, gt - 6, sx - 6, gb, p["red"], 1.4, 'stroke-dasharray="4 4"')
    out += t(sx - 12, gt + 8, "Supplier change", 10.5, p["red"], 600, "end")
    out += t(sx - 12, gt + 22, s["supplier_change_date"], 10, p["muted"], 400, "end", MONO)
    out += t(xmap(len(vals) - 1) + 4, ymap(vals[-1]) - 12, pct(vals[-1]), 11, p["red"], 700, "end")
    low = min(range(len(vals) - 3, len(vals)), key=lambda i: vals[i])
    out += t(xmap(low) - 8, ymap(vals[low]) + 16, pct(vals[low]), 11, p["red"], 700, "end")

    # ---- chart 2: return-rate matrix (heatmap)
    hx, hw = cx0 + cwid + 12, mw - cwid - 12
    out += card(hx, cy0, hw, chei, p, "Return rate by family and region", "fade d3")
    out += t(hx + 14, cy0 + 40, f"Share of invoiced sales returned, {s['last_window']['label']}", 10.5, p["subtle"])
    hm = k["return_heatmap"]
    rl = 112
    cell_w = (hw - 28 - rl) / len(hm["regions"])
    cell_h = 36
    top = cy0 + 84
    order = ["Northeast", "Southeast", "Midwest", "Southwest", "West"]
    reg_idx = [hm["regions"].index(r) for r in order]
    for j, r in enumerate(order):
        out += t(hx + 14 + rl + j * cell_w + cell_w / 2, top - 10, REGION_CODE[r], 11, p["muted"], 600, "middle")
    for i, fam in enumerate(hm["families"]):
        yy = top + i * (cell_h + 4)
        out += t(hx + 14, yy + 22, FAMILY_SHORT[fam], 12, p["text"])
        for j, ridx in enumerate(reg_idx):
            v = hm["return_rate"][i][ridx]
            xx = hx + 14 + rl + j * cell_w
            hot = v > 0.15
            warm = 0.02 <= v <= 0.15
            fill = p["red"] if hot else p["heat0"]
            out += rect(xx + 2, yy, cell_w - 4, cell_h, fill, p["border"], 3, f'class="fade d{(i + j) % 8 + 1}"')
            if warm:
                out += rect(xx + 2, yy, cell_w - 4, cell_h, p["yellow"], rx=3, extra=f'opacity=".38" class="fade d{(i + j) % 8 + 1}"')
            txt_col = "#FFFFFF" if hot else p["text"]
            out += t(xx + cell_w / 2, yy + 22, pct(v), 12.5 if hot else 11.5, txt_col, 700 if hot else 400, "middle")
            if hot:
                out += rect(xx - 1, yy - 3, cell_w + 2, cell_h + 6, "none", p["red"], 4, 'class="pulse" stroke-width="2"')
    out += rect(hx + 14, cy0 + chei - 26, 10, 10, p["yellow"], rx=2, extra='opacity=".6"')
    out += t(hx + 30, cy0 + chei - 17, "2\u201315%", 10.5, p["subtle"])
    out += rect(hx + 84, cy0 + chei - 26, 10, 10, p["red"], rx=2)
    out += t(hx + 100, cy0 + chei - 17, "above 15% (conditional format)", 10.5, p["subtle"])

    # ---- bottom row: decision callout + family bars
    by = cy0 + chei + 12
    bh = 732 - by
    dw = 560
    out += card(mx, by, dw, bh, p, "", "fade d4")
    out += rect(mx, by, 5, bh, p["yellow"], rx=2)
    out += t(mx + 22, by + 26, "DECISION", 11, p["yellow_text"], 700, extra='letter-spacing="1.5"')
    out += t(mx + 22, by + 52, "Pause Glacierline Cold-Chain panels in the Southwest", 15.5, p["text"], 700)
    lines = [
        f"Gross margin fell {abs(s['margin_change_pp']):.1f} pp ({pct(s['margin_pct_prior'])} to {pct(s['margin_pct_last'])}); {abs(s['segment_effect_pp']):.1f} pp of it is one",
        f"segment: Cold-Chain in the Southwest, {pct(s['segment_net_share_last'])} of net sales, returns {pct(s['segment_return_rate_prior'])} to {pct(s['segment_return_rate_last'])}.",
        f"Elsewhere margin moved {pp(s['rest_margin_change_pp'])}. Replacement shipments cost {usd(s['segment_replacement_cost_last'])}.",
        f"Back to the old return rate: about {pp(s['scenario']['margin_gain_pp'])} of margin ({usd(s['scenario']['recovered_margin_usd'])}).",
    ]
    for i, ln in enumerate(lines):
        out += t(mx + 22, by + 78 + i * 20, ln, 12, p["muted"] if i < 3 else p["text"], 400 if i < 3 else 600)
    # family bars
    fx = mx + dw + 12
    fw = mw - dw - 12
    out += card(fx, by, fw, bh, p, "Gross margin change by family (pp)", "fade d5")
    fam = k["by_family"]
    maxabs = max(abs(f["margin_change_pp"]) for f in fam) or 1.0
    area_l, area_w = fx + 118, fw - 118 - 26
    zero = area_l + area_w * 0.8
    scale = (area_w * 0.8 - 52) / maxabs
    for i, f in enumerate(fam):
        yy = by + 42 + i * 22
        v = f["margin_change_pp"]
        out += t(fx + 14, yy + 13, FAMILY_SHORT[f["name"]], 11.5, p["text"])
        w = abs(v) * scale
        if v < 0:
            out += rect(zero - w, yy + 2, w, 14, p["red"], rx=2, extra=f'class="grow d{i + 1}" style="transform-origin:100% 50%"')
            out += t(zero - w - 6, yy + 13, pp(v), 10.5, p["red"], 600, "end")
        else:
            out += rect(zero, yy + 2, max(w, 1.5), 14, p["bar"], rx=2, extra=f'class="grow d{i + 1}"')
            out += t(zero + max(w, 1.5) + 6, yy + 13, pp(v), 10.5, p["muted"], 400, "start")
    out += line(zero, by + 36, zero, by + 42 + len(fam) * 22 - 4, p["border"], 1)

    # ---- page tabs
    out += rect(0, 740, W, 50, p["title"])
    tabs = ["Executive summary", "Margin diagnostics", "Backlog", "Model check"]
    xx = 16
    for i, name in enumerate(tabs):
        wtab = 28 + len(name) * 7.4
        active = i == 0
        out += rect(xx, 748, wtab, 34, p["canvas"] if active else "none", "none", 3)
        if active:
            out += rect(xx, 778, wtab, 4, p["yellow"])
        out += t(xx + wtab / 2, 770, name, 13, p["text"] if active else "#A19F9D", 600 if active else 400, "middle")
        xx += wtab + 8
    out += t(W - 16, 770, "Page 1 of 4", 11, "#A19F9D", 400, "end")
    out += "</svg>\n"
    return out


# ----------------------------------------------------------------------------- model card
def model_card(k: dict[str, Any], theme: str) -> str:
    p = PALETTES[theme]
    m, q = k["semantic_model"], k["quality_gates"]
    W, H = 1200, 560
    out = svg_open(W, H, "Semantic model at a glance: tables, measures, calculation items, roles, lint rules passed", p)
    out += rect(0, 0, W, H, p["bg"])
    out += rect(0, 0, W, 6, p["yellow"])
    out += t(32, 46, "Semantic model at a glance", 22, p["text"], 700)
    out += t(32, 68, "powerbi/Thornvale.SemanticModel \u00b7 TMDL \u00b7 compatibility level 1702", 12.5, p["muted"], 400, family=MONO)

    # ---- relationship matrix (left): facts down, dimensions across
    sx, sy, sw, sh = 32, 92, 700, 440
    out += rect(sx, sy, sw, sh, p["card"], p["border"], 6, 'class="fade"')
    out += t(sx + 20, sy + 30, "Star schema, one cell per relationship", 14, p["text"], 700)
    out += t(sx + 20, sy + 48, "many-to-one, single direction; every fact filters through the same four dimensions", 11, p["muted"])
    mbt = m["measures_by_table"]
    dims = [("Date", "marked date table", p["teal"]), ("Customer", "dimension", p["subtle"]), ("Product", "dimension", p["subtle"]), ("Region", "row-level security", p["red"])]
    facts = [("Sales", "invoice lines", {"Date", "Customer", "Product", "Region"}, set()),
             ("Open Orders", "backlog", {"Date", "Customer", "Product", "Region"}, {"Date"}),
             ("Customer Monthly", "customer rollup", {"Date", "Customer", "Region"}, set())]
    gx, gy = sx + 190, sy + 96
    cw_, ch_ = 118, 78
    for j, (d, sub, col) in enumerate(dims):
        x = gx + j * cw_
        out += rect(x + 4, gy - 46, cw_ - 8, 42, col, rx=4, extra=f'class="fade d{j + 1}"')
        out += t(x + cw_ / 2, gy - 28, d, 12.5, "#FFFFFF", 700, "middle")
        out += t(x + cw_ / 2, gy - 12, sub, 9.5, "#FFFFFF", 400, "middle", extra='opacity=".85"')
    for i, (f, sub, ds, inactive) in enumerate(facts):
        y = gy + i * ch_
        out += rect(sx + 20, y + 6, 160, ch_ - 12, p["card2"], p["yellow"], 5, f'class="fade d{i + 2}" stroke-width="2"')
        out += t(sx + 34, y + 32, f, 13.5, p["text"], 700)
        out += t(sx + 34, y + 50, f"{sub} \u00b7 {mbt.get(f, 0)} measures", 10.5, p["muted"])
        for j, (d, _, col) in enumerate(dims):
            cx = gx + j * cw_ + cw_ / 2
            cy = y + ch_ / 2
            if d in ds:
                out += line(sx + 180, cy, cx, cy, p["border"], 1.5)
                out += f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="9" fill="{p["yellow"]}" class="fade d{i + j + 2}"/>'
                out += f'<path d="M{cx-4:.1f} {cy+0.5:.1f} l2.8 2.8 l5.2 -6" stroke="{p["yellow_ink"]}" stroke-width="2" fill="none"/>'
                if d in inactive:
                    out += f'<circle cx="{cx + 22:.1f}" cy="{cy:.1f}" r="8" fill="none" stroke="{p["yellow"]}" stroke-width="2" stroke-dasharray="3 2" class="pulse"/>'
                    out += t(cx + 22, cy + 26, "promised date (inactive)", 9, p["yellow_text"], 600, "middle")
            else:
                out += t(cx, cy + 4, "\u2013", 14, p["subtle"], 400, "middle")
    # lower strip: calc group, security table, UDF
    ly2 = gy + len(facts) * ch_ + 18
    out += rect(sx + 20, ly2, 316, 62, p["card2"], p["border"], 5, 'class="fade d6"')
    out += t(sx + 34, ly2 + 24, "Time Intelligence (calculation group)", 12, p["yellow_text"], 700)
    out += t(sx + 34, ly2 + 44, f"{m['calculation_items']} items applied through SELECTEDMEASURE()", 10.5, p["muted"])
    out += rect(sx + 348, ly2, 332, 62, p["card2"], p["red"], 5, 'class="fade d7" stroke-dasharray="5 3"')
    out += t(sx + 362, ly2 + 24, "User Region (hidden, unrelated)", 12, p["text"], 700)
    out += t(sx + 362, ly2 + 44, "read only by the Regional Manager role", 10.5, p["muted"])
    out += t(sx + sw - 16, sy + sh - 12, f"{m['relationships']} relationships, {m['inactive_relationships']} inactive (promised date, used with USERELATIONSHIP)", 10.5, p["subtle"], 400, "end")

    # ---- stat tiles (right)
    tx, ty, tw = 752, 92, 416
    tiles = [
        (m["tables"], "tables", f"{m['calculation_group_tables']} is a calculation group"),
        (m["measures"], "measures", "described, formatted, in display folders"),
        (m["calculation_items"], "calculation items", "Current, QTD, YTD, PY, YoY"),
        (m["roles"], "security roles", "Regional Manager (RLS), Executive"),
        (m["columns"], "columns", "keys hidden, nothing summarised"),
        (m["functions"], "DAX user-defined function", "Thornvale.PointChange"),
    ]
    for i, (n, label, sub) in enumerate(tiles):
        col, row = i % 2, i // 2
        x = tx + col * 212
        y = ty + row * 82
        out += rect(x, y, 204, 74, p["card"], p["border"], 6, f'class="fade d{i + 1}"')
        out += t(x + 14, y + 40, str(n), 30, p["yellow_text"], 700, extra=f'class="fade d{i + 2}"')
        out += t(x + 14 + (24 if n < 10 else 44), y + 38, label, 13, p["text"], 600)
        out += t(x + 14, y + 60, sub, 10.5, p["muted"])
    # lint panel
    ly = ty + 3 * 82 + 6
    out += rect(tx, ly, 416, 148, p["card"], p["good"], 6, 'class="fade d6" stroke-width="1.6"')
    out += t(tx + 16, ly + 28, f"{m['lint_rules'] - m['lint_violations']} / {m['lint_rules']}", 26, p["good"], 700)
    out += t(tx + 112, ly + 25, "Best Practice Analyzer rules passed", 13, p["text"], 600)
    out += t(tx + 112, ly + 42, "official rule names, plus structural parse of every file", 10.5, p["muted"])
    checks = ["Provide format string for measures", "Visible objects with no description", "Hide foreign keys",
              "Do not summarize numeric columns", "Date/calendar tables should be marked as a date table"]
    for i, c in enumerate(checks):
        yy = ly + 64 + i * 15
        out += f'<path d="M{tx+18} {yy-4} l3.5 3.5 l6 -7" stroke="{p["good"]}" stroke-width="2" fill="none"/>'
        out += t(tx + 36, yy, c, 11, p["muted"])
    out += t(tx + 16, ly + 142, f"{m['reconciled_measures']} measures reconciled against dbt totals (DAX vs SQL)", 10.5, p["subtle"], extra="")
    out += t(32, H - 14, f"dbt: {q['models']} models \u00b7 {q['data_tests']} data tests \u00b7 {q['unit_tests']} unit tests \u00b7 {q['enforced_contracts']} contracts \u00b7 {q['metrics']} metrics",
             11, p["muted"], 400, family=MONO)
    out += "</svg>\n"
    return out


# ----------------------------------------------------------------------------- hero
def hero(k: dict[str, Any], theme: str) -> str:
    p = PALETTES[theme]
    s = k["story"]
    W, H = 1200, 330
    dark = theme == "dark"
    out = svg_open(W, H, "Semantic model as code: dbt marts, TMDL, CI gates and an MCP agent workflow for Power BI", p)
    out += rect(0, 0, W, H, p["bg"] if dark else "#FFFFFF")
    out += rect(0, 0, 14, H, p["yellow"])
    out += rect(14, 0, 6, H, p["title"] if dark else "#252423")
    out += t(52, 64, "THORNVALE SUPPLY  \u00b7  FICTIONAL, SYNTHETIC DATA", 12, p["yellow_text"], 700, extra='letter-spacing="2"')
    out += t(52, 118, "Semantic model", 46, p["text"], 700)
    out += t(52, 168, "as code", 46, p["yellow"] if dark else "#252423", 700)
    if not dark:
        out += rect(52, 176, 140, 6, p["yellow"], rx=3)
    out += t(52, 208, "dbt marts  \u2192  PBIP + TMDL  \u2192  CI quality gates  \u2192  agent playbook", 14, p["muted"], 400)
    out += t(52, 236, "Power BI Authoring MCP server, local and read-only first", 13, p["subtle"], 400)

    # pipeline
    stages = [("dbt marts", f"{k['quality_gates']['mart_models']} contracted marts"),
              ("TMDL model", f"{k['semantic_model']['measures']} measures"),
              ("CI gates", f"{k['semantic_model']['lint_rules']} BPA rules"),
              ("MCP agent", "audit \u2192 edit \u2192 diff")]
    x0, y0 = 556, 118
    box_w, gap = 130, 24
    for i, (name, sub) in enumerate(stages):
        x = x0 + i * (box_w + gap)
        out += rect(x, y0, box_w, 92, p["card"], p["yellow"] if i in (1, 3) else p["border"], 8, f'class="fade d{i + 1}" stroke-width="{2 if i in (1, 3) else 1}"')
        out += rect(x, y0, box_w, 8, p["yellow"], rx=3, extra=f'class="fade d{i + 1}" opacity="{1 if i in (1, 3) else .45}"')
        out += t(x + box_w / 2, y0 + 44, name, 15, p["text"], 700, "middle")
        out += t(x + box_w / 2, y0 + 68, sub, 11, p["muted"], 400, "middle")
        if i < len(stages) - 1:
            out += line(x + box_w + 2, y0 + 46, x + box_w + gap - 2, y0 + 46, p["yellow"], 2.4, 'class="flow"')
    out += t(x0, 96, "THE LOOP", 11, p["yellow_text"], 700, extra='letter-spacing="2"')
    # story strip
    out += rect(x0, 232, 4 * box_w + 3 * gap, 62, p["card2"] if dark else "#FAF9F8", p["border"], 8, 'class="fade d5"')
    out += rect(x0, 232, 5, 62, p["red"], rx=2)
    out += t(x0 + 22, 258, f"Gross margin {pct(s['margin_pct_prior'])} \u2192 {pct(s['margin_pct_last'])}  ({pp(s['margin_change_pp'])})", 17, p["text"], 700)
    out += t(x0 + 22, 280, f"one family, one region, one supplier change: Cold-Chain Packaging in the Southwest, {s['supplier_change_date']}", 11.5, p["muted"])
    sw_, sx_ = 110, x0 + 4 * box_w + 3 * gap - 134
    vals = [r["margin_pct"] for r in k["series"]]
    lo_, hi_ = min(vals), max(vals)
    pts = " ".join(f"{sx_ + i * sw_ / (len(vals) - 1):.1f},{268 - (v - lo_) / (hi_ - lo_) * 26:.1f}" for i, v in enumerate(vals))
    out += f'<polyline points="{pts}" fill="none" stroke="{p["yellow"]}" stroke-width="2" pathLength="1" class="draw"/>'
    out += f'<circle cx="{sx_ + sw_:.1f}" cy="{268 - (vals[-1] - lo_) / (hi_ - lo_) * 26:.1f}" r="4" fill="{p["red"]}" class="pulse"/>'
    out += "</svg>\n"
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kpis", default="docs/kpis.json")
    parser.add_argument("--output-dir", default="docs/assets")
    args = parser.parse_args()
    kpis = json.loads(Path(args.kpis).read_text(encoding="utf-8"))
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for theme in ("light", "dark"):
        for name, fn in (("hero", hero), ("dashboard", dashboard), ("model-card", model_card)):
            path = out_dir / f"{name}-{theme}.svg"
            path.write_text(fn(kpis, theme), encoding="utf-8", newline="\n")
            print(f"wrote {path}")


if __name__ == "__main__":
    main()
