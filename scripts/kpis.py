"""Extract business KPIs, quality-gate counts and semantic-model stats into docs/kpis.json.

Every number in the README, the SVG dashboards and the post comes from this file.
Run after `dbt build`, `export_marts.py`, `tmdl_lint.py` and `reconcile_measures.py`:

    python scripts/kpis.py --warehouse thornvale.duckdb --manifest target/manifest.json --output docs/kpis.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tmdl_lint  # noqa: E402

PACKAGE = "thornvale_supply"
STORY_FAMILY = "Cold-Chain Packaging"
STORY_REGION = "Southwest"
SUPPLIER_FROM, SUPPLIER_TO, SUPPLIER_DATE = "Northfrost Insulation Co.", "Glacierline Materials", "2026-09-01"
FAMILIES = ["Cold-Chain Packaging", "Corrugated Boxes", "Stretch & Shrink Film", "Janitorial Supplies", "Pallets & Crating", "Labels & Tape"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def num(v: Any) -> float:
    if v is None:
        return 0.0
    return float(v) if isinstance(v, Decimal) else float(v)


def rows(con: duckdb.DuckDBPyConnection, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    cur = con.execute(sql, params or [])
    cols = [c[0] for c in cur.description]
    return [{k: (num(v) if isinstance(v, Decimal) else v) for k, v in zip(cols, r)} for r in cur.fetchall()]


def one(con: duckdb.DuckDBPyConnection, sql: str, params: list[Any] | None = None) -> dict[str, Any]:
    return rows(con, sql, params)[0]


def pct(n: float, d: float) -> float:
    return n / d if d else 0.0


def quality_gates(manifest_path: Path) -> dict[str, int]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    nodes = manifest.get("nodes", {})

    def own(items: Any) -> list[dict[str, Any]]:
        return [n for n in items if n.get("package_name") == PACKAGE]

    models = own(n for n in nodes.values() if n.get("resource_type") == "model")
    tests = own(n for n in nodes.values() if n.get("resource_type") == "test")
    layer = lambda name: sum(1 for m in models if len(m.get("fqn", [])) > 1 and m["fqn"][1] == name)  # noqa: E731
    return {
        "models": len(models),
        "staging_models": layer("staging"),
        "intermediate_models": layer("intermediate"),
        "mart_models": layer("marts"),
        "semantic_spine_models": layer("semantic"),
        "seeds": len(own(n for n in nodes.values() if n.get("resource_type") == "seed")),
        "snapshots": len(own(n for n in nodes.values() if n.get("resource_type") == "snapshot")),
        "data_tests": len(tests),
        "singular_tests": sum(1 for t in tests if not t.get("test_metadata")),
        "unit_tests": len(own(manifest.get("unit_tests", {}).values())),
        "enforced_contracts": sum(1 for m in models if m.get("config", {}).get("contract", {}).get("enforced") is True),
        "semantic_models": len(own(manifest.get("semantic_models", {}).values())),
        "metrics": len(own(manifest.get("metrics", {}).values())),
    }


def month_label(iso: str) -> str:
    return f"{MONTHS[int(iso[5:7]) - 1]} {iso[2:4]}"


def build(con: duckdb.DuckDBPyConnection, manifest_path: Path, tmdl_dir: Path, reconcile_path: Path) -> dict[str, Any]:
    latest = one(con, "select min(date_day) as month_start, max(month_index) as idx, max(date_day) filter (where is_latest_month) as month_end "
                      "from main.dim_date where is_latest_month")
    idx = int(latest["idx"])
    last_lo, last_hi, prior_lo, prior_hi = idx - 2, idx, idx - 5, idx - 3

    base = """
        from main.fct_sales f
        join main.dim_date d on f.invoice_date_key = d.date_key
        join main.dim_product p on f.product_key = p.product_key
        join main.dim_region r on f.region_key = r.region_key
        join main.dim_customer c on f.customer_key = c.customer_key
    """
    agg = """
        sum(f.net_amount) as net, sum(f.gross_margin_amount) as margin, sum(f.return_amount) as returns,
        sum(f.invoiced_amount) as invoiced, sum(f.replacement_cost_amount) as replacement_cost,
        sum(f.cost_amount) as cost, sum(f.discount_amount) as discounts, sum(f.gross_amount) as gross,
        count(distinct f.invoice_id) as invoices, count(distinct f.customer_key) as customers,
        sum(f.quantity) as units, count(*) as lines
    """

    def window(lo: int, hi: int, where: str = "true") -> dict[str, Any]:
        r = one(con, f"select {agg} {base} where d.month_index between ? and ? and {where}", [lo, hi])
        r["margin_pct"] = pct(r["margin"], r["net"])
        r["return_rate"] = pct(r["returns"], r["invoiced"])
        return r

    seg = f"p.product_family = '{STORY_FAMILY}' and r.region_name = '{STORY_REGION}'"
    not_seg = f"not ({seg})"
    last, prior = window(last_lo, last_hi), window(prior_lo, prior_hi)
    seg_last, seg_prior = window(last_lo, last_hi, seg), window(prior_lo, prior_hi, seg)
    rest_last, rest_prior = window(last_lo, last_hi, not_seg), window(prior_lo, prior_hi, not_seg)
    cc_other_last = window(last_lo, last_hi, f"p.product_family = '{STORY_FAMILY}' and r.region_name <> '{STORY_REGION}'")
    cc_other_prior = window(prior_lo, prior_hi, f"p.product_family = '{STORY_FAMILY}' and r.region_name <> '{STORY_REGION}'")

    delta_pp = (last["margin_pct"] - prior["margin_pct"]) * 100
    rest_delta_pp = (rest_last["margin_pct"] - rest_prior["margin_pct"]) * 100

    # linear what-if: segment returns back at the prior-window rate
    excess_return = max(seg_last["returns"] - seg_prior["return_rate"] * seg_last["invoiced"], 0.0)
    repl_per_return = pct(seg_last["replacement_cost"], seg_last["returns"])
    recovered_margin = excess_return * (1 + repl_per_return)
    scenario_margin_pct = pct(last["margin"] + recovered_margin, last["net"] + excess_return)

    # monthly series
    monthly = rows(con, f"""
        select d.year_month as ym, sum(f.net_amount) as net, sum(f.gross_margin_amount) as margin,
               sum(f.return_amount) as returns, sum(f.invoiced_amount) as invoiced,
               sum(f.net_amount) filter (where {seg}) as seg_net,
               sum(f.return_amount) filter (where {seg}) as seg_returns,
               sum(f.invoiced_amount) filter (where {seg}) as seg_invoiced
        {base} group by 1 order by 1""")
    series = [{
        "month": m["ym"], "label": month_label(m["ym"]), "net_sales": m["net"],
        "margin_pct": pct(m["margin"], m["net"]), "return_rate": pct(m["returns"], m["invoiced"]),
        "segment_return_rate": pct(m["seg_returns"] or 0.0, m["seg_invoiced"] or 0.0),
    } for m in monthly]

    def cut(col: str, order: list[str] | None = None) -> list[dict[str, Any]]:
        out = []
        cur = rows(con, f"select {col} as k, {agg} {base} where d.month_index between ? and ? group by 1", [last_lo, last_hi])
        pri = {r["k"]: r for r in rows(con, f"select {col} as k, {agg} {base} where d.month_index between ? and ? group by 1", [prior_lo, prior_hi])}
        for r in sorted(cur, key=lambda x: (order.index(x["k"]) if order else -x["net"])):
            p = pri.get(r["k"], {"margin": 0.0, "net": 0.0, "returns": 0.0, "invoiced": 0.0})
            out.append({
                "name": r["k"], "net_sales": r["net"], "margin_pct": pct(r["margin"], r["net"]),
                "prior_margin_pct": pct(p["margin"], p["net"]), "margin_change_pp": (pct(r["margin"], r["net"]) - pct(p["margin"], p["net"])) * 100,
                "return_rate": pct(r["returns"], r["invoiced"]), "prior_return_rate": pct(p["returns"], p["invoiced"]),
                "net_share": pct(r["net"], last["net"]),
            })
        return out

    by_family = cut("p.product_family", FAMILIES)
    by_region = cut("r.region_name")
    heat = rows(con, f"""
        select p.product_family as family, r.region_name as region, sum(f.return_amount) as returns, sum(f.invoiced_amount) as invoiced
        {base} where d.month_index between ? and ? group by 1, 2""", [last_lo, last_hi])
    regions = [r["name"] for r in by_region]
    heatmap = {"families": FAMILIES, "regions": regions,
               "return_rate": [[pct(next((h["returns"] for h in heat if h["family"] == fam and h["region"] == reg), 0.0),
                                    next((h["invoiced"] for h in heat if h["family"] == fam and h["region"] == reg), 0.0))
                                for reg in regions] for fam in FAMILIES]}

    reasons = rows(con, f"""
        select rt.reason_code as reason, sum(rt.returned_quantity) as units
        from main_staging.stg_thornvale__returns rt
        join main.fct_sales f on f.line_id = rt.line_id
        join main.dim_date d on f.invoice_date_key = d.date_key
        join main.dim_product p on f.product_key = p.product_key
        join main.dim_region r on f.region_key = r.region_key
        where d.month_index between ? and ? and {seg} group by 1 order by 2 desc""", [last_lo, last_hi])

    # headline: last twelve months and totals
    ltm = window(idx - 11, idx)
    total = window(1, idx)
    ltm_prev = window(idx - 23, idx - 12)
    backlog = one(con, """
        select sum(backlog_amount) as value, sum(open_quantity) as units, count(*) as lines,
               coalesce(sum(backlog_amount) filter (where is_past_due), 0) as past_due_value,
               count(*) filter (where is_past_due) as past_due_lines, max(days_open) as oldest_days,
               max(days_past_due) as max_days_past_due from main.fct_orders_open""")
    backlog_status = rows(con, "select order_status as status, sum(backlog_amount) as value, count(*) as lines from main.fct_orders_open group by 1 order by 2 desc")
    cust = one(con, """
        select count(distinct customer_key) filter (where is_first_purchase_month and month_index_ok) as new_customers_ltm,
               count(distinct customer_key) filter (where is_reactivation and month_index_ok) as reactivated_ltm
        from (select c.*, d.month_index >= (select max(month_index) - 11 from main.dim_date where is_latest_month) as month_index_ok
              from main.mart_customer_monthly c join main.dim_date d on c.month_start_key = d.date_key)""")
    seed_rows = sum(one(con, f"select count(*) as n from main_raw.{t}")["n"] for t in
                    ["regions", "customers", "products", "supplier_assignments", "invoices", "invoice_lines", "returns", "open_orders", "user_region_map"])
    totals = one(con, "select count(*) as lines, count(distinct invoice_id) as invoices from main.fct_sales")

    lint = tmdl_lint.lint(tmdl_dir)
    recon = json.loads(reconcile_path.read_text(encoding="utf-8")) if reconcile_path.exists() else {"measures": {}}

    story_cut = {
        "supplier_from": SUPPLIER_FROM, "supplier_to": SUPPLIER_TO, "supplier_change_date": SUPPLIER_DATE,
        "family": STORY_FAMILY, "region": STORY_REGION,
        "last_window": {"label": "Sep-Nov 2026", "months": [series[-3]["month"], series[-1]["month"]]},
        "prior_window": {"label": "Jun-Aug 2026", "months": [series[-6]["month"], series[-4]["month"]]},
        "margin_pct_last": last["margin_pct"], "margin_pct_prior": prior["margin_pct"], "margin_change_pp": delta_pp,
        "net_sales_last": last["net"], "net_sales_prior": prior["net"],
        "margin_amount_last": last["margin"], "margin_amount_prior": prior["margin"],
        "segment_return_rate_last": seg_last["return_rate"], "segment_return_rate_prior": seg_prior["return_rate"],
        "segment_returns_last": seg_last["returns"], "segment_replacement_cost_last": seg_last["replacement_cost"],
        "segment_net_share_last": pct(seg_last["net"], last["net"]),
        "segment_margin_pct_last": seg_last["margin_pct"], "segment_margin_pct_prior": seg_prior["margin_pct"],
        "rest_margin_pct_last": rest_last["margin_pct"], "rest_margin_pct_prior": rest_prior["margin_pct"], "rest_margin_change_pp": rest_delta_pp,
        "segment_effect_pp": delta_pp - rest_delta_pp,
        "cold_chain_other_regions_return_rate_last": cc_other_last["return_rate"],
        "cold_chain_other_regions_return_rate_prior": cc_other_prior["return_rate"],
        "return_rate_last": last["return_rate"], "return_rate_prior": prior["return_rate"],
        "return_reasons": reasons,
        "scenario": {"recovered_margin_usd": recovered_margin, "margin_pct": scenario_margin_pct,
                     "margin_gain_pp": (scenario_margin_pct - last["margin_pct"]) * 100,
                     "assumption": "segment returns fall back to the prior-window rate; replacement cost follows proportionally"},
    }

    return {
        "meta": {"company": "Thornvale Supply", "seed": 42, "period": ["2024-12-01", latest["month_end"].isoformat()],
                 "latest_month": series[-1]["month"], "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
        "headline": {
            "net_sales_total": total["net"], "net_sales_ltm": ltm["net"], "net_sales_ltm_prior": ltm_prev["net"],
            "net_sales_growth": pct(ltm["net"], ltm_prev["net"]) - 1 if ltm_prev["net"] else 0.0,
            "margin_pct_ltm": ltm["margin_pct"], "margin_pct_total": total["margin_pct"], "return_rate_ltm": ltm["return_rate"],
            "invoices_total": totals["invoices"], "invoice_lines_total": totals["lines"], "customers": total["customers"],
            "units_ltm": ltm["units"], "latest_month_net_sales": series[-1]["net_sales"], "latest_month_margin_pct": series[-1]["margin_pct"],
            "new_customers_ltm": cust["new_customers_ltm"], "reactivated_customers_ltm": cust["reactivated_ltm"],
            "seed_rows": seed_rows,
        },
        "story": story_cut,
        "series": series, "by_family": by_family, "by_region": by_region, "return_heatmap": heatmap,
        "backlog": {**backlog, "by_status": backlog_status, "past_due_share": pct(backlog["past_due_value"], backlog["value"])},
        "quality_gates": quality_gates(manifest_path),
        "semantic_model": {
            **lint.stats, "lint_rules": lint.rules_checked, "lint_violations": len(lint.violations),
            "reconciled_measures": len(recon["measures"]),
            "pbip_files": ["Thornvale.pbip", "definition.pbism", "definition.pbir"],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--warehouse", default="thornvale.duckdb")
    parser.add_argument("--manifest", default="target/manifest.json")
    parser.add_argument("--tmdl", default="powerbi/Thornvale.SemanticModel/definition")
    parser.add_argument("--reconcile", default="docs/expected_measure_totals.json")
    parser.add_argument("--output", default="docs/kpis.json")
    args = parser.parse_args()
    con = duckdb.connect(args.warehouse, read_only=True)
    try:
        data = build(con, Path(args.manifest), Path(args.tmdl), Path(args.reconcile))
    finally:
        con.close()
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2, default=str) + "\n", encoding="utf-8")
    s = data["story"]
    print(f"wrote {out}: gross margin {s['margin_pct_prior']*100:.1f}% -> {s['margin_pct_last']*100:.1f}% ({s['margin_change_pp']:+.1f} pp)")


if __name__ == "__main__":
    main()
