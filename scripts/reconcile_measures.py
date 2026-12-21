"""Expected measure totals, computed straight from the dbt marts (DuckDB), for DAX reconciliation.

Writes docs/expected_measure_totals.json. Each entry holds the expected value of one TMDL measure
for the latest loaded month (or for the whole backlog), plus a ready-to-run DAX query per scope.
Run those queries through any DAX client (Power BI Desktop DAX query view, or the dax query
operations of the Power BI Authoring MCP server) and compare:

    python scripts/reconcile_measures.py --compare actual.json

where actual.json maps measure name to the value the model returned.

Usage:  python scripts/reconcile_measures.py --warehouse thornvale.duckdb --output docs/expected_measure_totals.json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path(__file__).resolve().parents[1]
TOLERANCE = {"money": 0.005, "count": 0.0, "ratio": 5e-7, "points": 5e-5}

# name -> (kind, scope). Scope "month" = Date[Is Latest Month] = TRUE(); "all" = no date filter.
MEASURES: dict[str, tuple[str, str]] = {
    "Gross Sales": ("money", "month"), "Discounts": ("money", "month"), "Invoiced Sales": ("money", "month"),
    "Returns": ("money", "month"), "Net Sales": ("money", "month"), "Units Shipped": ("count", "month"),
    "Invoices": ("count", "month"), "Active Customers": ("count", "month"), "Average Invoice Value": ("money", "month"),
    "Net Sales Share": ("ratio", "month"), "Cost of Goods": ("money", "month"), "Replacement Cost": ("money", "month"),
    "Gross Margin": ("money", "month"), "Gross Margin %": ("ratio", "month"), "Gross Margin % Last 3M": ("ratio", "month"),
    "Gross Margin % Prior 3M": ("ratio", "month"), "Gross Margin Change vs Prior 3M (pp)": ("points", "month"),
    "Return Rate": ("ratio", "month"), "Return Rate Cold-Chain": ("ratio", "month"), "Units Returned": ("count", "month"),
    "Lines With Returns": ("count", "month"), "New Customers": ("count", "month"), "Reactivated Customers": ("count", "month"),
    "Backlog Value": ("money", "all"), "Backlog Units": ("count", "all"), "Open Order Lines": ("count", "all"),
    "Past Due Backlog Value": ("money", "all"), "Past Due Share": ("ratio", "all"), "Oldest Open Order Age": ("count", "all"),
    "Backlog Due by Promised Date": ("money", "month"),
}


def num(value: Any) -> float:
    if value is None:
        return 0.0
    return float(value) if isinstance(value, Decimal) else float(value)


def ratio(n: float, d: float) -> float:
    return n / d if d else 0.0


def compute(con: duckdb.DuckDBPyConnection) -> tuple[dict[str, float], date]:
    latest = con.execute("select min(date_day), max(month_index) from main.dim_date where is_latest_month").fetchone()
    month_start, month_index = latest
    sales_sql = """
        select
            sum(f.gross_amount), sum(f.discount_amount), sum(f.invoiced_amount), sum(f.return_amount), sum(f.net_amount),
            sum(f.quantity), count(distinct f.invoice_id), count(distinct f.customer_key), sum(f.cost_amount),
            sum(f.replacement_cost_amount), sum(f.gross_margin_amount), sum(f.returned_quantity),
            count(*) filter (where f.has_return)
        from main.fct_sales f join main.dim_date d on f.invoice_date_key = d.date_key
        {where}
    """
    s = [num(v) for v in con.execute(sales_sql.format(where="where d.is_latest_month")).fetchone()]
    (gross, disc, invoiced, returns, net, units, invoices, customers, cogs, repl, margin, units_ret, lines_ret) = s

    def window(lo: int, hi: int) -> tuple[float, float]:
        row = con.execute(
            "select sum(f.gross_margin_amount), sum(f.net_amount) from main.fct_sales f "
            "join main.dim_date d on f.invoice_date_key = d.date_key where d.month_index between ? and ?", [lo, hi]).fetchone()
        return num(row[0]), num(row[1])

    last_m, last_n = window(month_index - 2, month_index)
    prior_m, prior_n = window(month_index - 5, month_index - 3)
    last_pct, prior_pct = ratio(last_m, last_n), ratio(prior_m, prior_n)

    cold = con.execute(
        "select sum(f.return_amount), sum(f.invoiced_amount) from main.fct_sales f "
        "join main.dim_date d on f.invoice_date_key = d.date_key "
        "join main.dim_product p on f.product_key = p.product_key "
        "where d.is_latest_month and p.product_family = 'Cold-Chain Packaging'").fetchone()

    b = [num(v) for v in con.execute(
        "select sum(backlog_amount), sum(open_quantity), count(*), "
        "sum(backlog_amount) filter (where is_past_due), max(days_open) from main.fct_orders_open").fetchone()]
    due = num(con.execute(
        "select sum(o.backlog_amount) from main.fct_orders_open o "
        "join main.dim_date d on o.promised_date_key = d.date_key where d.is_latest_month").fetchone()[0])
    cm = [num(v) for v in con.execute(
        "select count(distinct c.customer_key) filter (where c.is_first_purchase_month), "
        "count(distinct c.customer_key) filter (where c.is_reactivation) "
        "from main.mart_customer_monthly c join main.dim_date d on c.month_start_key = d.date_key "
        "where d.is_latest_month").fetchone()]

    values = {
        "Gross Sales": gross, "Discounts": disc, "Invoiced Sales": invoiced, "Returns": returns, "Net Sales": net,
        "Units Shipped": units, "Invoices": invoices, "Active Customers": customers,
        "Average Invoice Value": ratio(net, invoices), "Net Sales Share": 1.0 if net else 0.0,
        "Cost of Goods": cogs, "Replacement Cost": repl, "Gross Margin": margin, "Gross Margin %": ratio(margin, net),
        "Gross Margin % Last 3M": last_pct, "Gross Margin % Prior 3M": prior_pct,
        "Gross Margin Change vs Prior 3M (pp)": (last_pct - prior_pct) * 100,
        "Return Rate": ratio(returns, invoiced), "Return Rate Cold-Chain": ratio(num(cold[0]), num(cold[1])),
        "Units Returned": units_ret, "Lines With Returns": lines_ret,
        "New Customers": cm[0], "Reactivated Customers": cm[1],
        "Backlog Value": b[0], "Backlog Units": b[1], "Open Order Lines": b[2], "Past Due Backlog Value": b[3],
        "Past Due Share": ratio(b[3], b[0]), "Oldest Open Order Age": b[4], "Backlog Due by Promised Date": due,
    }
    return values, month_start


def rls_expectations(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Net sales of the latest month each Regional Manager sign-in should see (and the total for Executive)."""
    base = ("from main.fct_sales f join main.dim_date d on f.invoice_date_key = d.date_key "
            "join main.dim_region r on f.region_key = r.region_key where d.is_latest_month")
    total = num(con.execute(f"select sum(f.net_amount) {base}").fetchone()[0])
    users: dict[str, Any] = {}
    for email, regions in con.execute(
            "select u.user_email, list(r.region_id order by r.region_id) from main.dim_user_region u "
            "join main.dim_region r on u.region_key = r.region_key group by 1 order by 1").fetchall():
        net = num(con.execute(
            f"select sum(f.net_amount) {base} and r.region_key in "
            "(select region_key from main.dim_user_region where user_email = ?)", [email]).fetchone()[0])
        users[email] = {"regions": regions, "net_sales": round(net, 2)}
    return {"executive_net_sales": round(total, 2), "regional_manager": users}


def dax_query(names: list[str], scope: str) -> str:
    row = ",\n".join(f'    "{n}", [{n}]' for n in names)
    if scope == "month":
        return f"EVALUATE\nCALCULATETABLE(\n  ROW(\n{row}\n  ),\n  'Date'[Is Latest Month] = TRUE()\n)"
    return f"EVALUATE\nROW(\n{row}\n)"


def build_report(values: dict[str, float], month_start: date, rls: dict[str, Any] | None = None) -> dict[str, Any]:
    queries = {}
    for scope in ("month", "all"):
        names = [n for n, (_, sc) in MEASURES.items() if sc == scope]
        queries[scope] = dax_query(names, scope)
    return {
        "as_of_month": month_start.isoformat()[:7],
        "scopes": {
            "month": "Date[Is Latest Month] = TRUE() (November 2026 in the synthetic build)",
            "all": "No date filter: the backlog is a snapshot at the end of the reporting period",
        },
        "tolerance": TOLERANCE,
        "measures": {
            name: {"value": round(values[name], 6), "kind": kind, "scope": scope}
            for name, (kind, scope) in MEASURES.items()
        },
        "dax_queries": queries,
        "rls": rls or {},
        "rls_dax_query": "EVALUATE\nCALCULATETABLE(\n  ROW(\"Net Sales\", [Net Sales]),\n  'Date'[Is Latest Month] = TRUE()\n)",
    }


def compare(report: dict[str, Any], actual: dict[str, float]) -> list[str]:
    problems = []
    for name, spec in report["measures"].items():
        if name not in actual:
            problems.append(f"{name}: missing from the actual results")
            continue
        tol = TOLERANCE[spec["kind"]]
        if abs(float(actual[name]) - spec["value"]) > tol:
            problems.append(f"{name}: expected {spec['value']}, model returned {actual[name]} (tolerance {tol})")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--warehouse", default="thornvale.duckdb")
    parser.add_argument("--output", default="docs/expected_measure_totals.json")
    parser.add_argument("--compare", help="JSON file {measure name: value} returned by the semantic model")
    args = parser.parse_args()

    con = duckdb.connect(args.warehouse, read_only=True)
    try:
        values, month_start = compute(con)
        rls = rls_expectations(con)
    finally:
        con.close()
    report = build_report(values, month_start, rls)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(report['measures'])} measures, month {report['as_of_month']})")
    if args.compare:
        problems = compare(report, json.loads(Path(args.compare).read_text(encoding="utf-8")))
        for p in problems:
            print("MISMATCH", p)
        print("reconciled" if not problems else f"{len(problems)} mismatch(es)")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
