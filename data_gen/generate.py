"""Deterministic synthetic data generator for Thornvale Supply (wholesale distribution).

Generates 24 months (2024-12-01 through 2026-11-30) of B2B invoicing, returns and open
orders into seeds/*.csv using random.Random(seed). Nothing here is real data.

Embedded story:
  On 2026-09-01 Thornvale changes the supplier of its Cold-Chain Packaging family
  (Northfrost Insulation Co. -> Glacierline Materials). From that date, Cold-Chain
  Packaging invoiced into the Southwest region comes back at a far higher rate
  (temperature excursions and quality defects). Returned goods are credited and,
  for most of them, a replacement is shipped at cost, so the gross margin of the
  whole company falls by roughly three points in the last quarter (Sep-Nov 2026)
  against the one before it (Jun-Aug 2026).
"""

from __future__ import annotations

import argparse
import csv
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

REPORTING_START = date(2024, 12, 1)
REPORTING_END = date(2026, 11, 30)
SUPPLIER_CHANGE = date(2026, 9, 1)
STORY_FAMILY = "Cold-Chain Packaging"
STORY_REGION = "SW"

# Story knobs (the generator is calibrated so the company margin drops ~3.1 pp).
SPIKE_RETURN_PROBABILITY = 0.485
SPIKE_REPLACEMENT_PROBABILITY = 0.84

REGIONS = (
    ("NE", "Northeast", 0.21),
    ("SE", "Southeast", 0.19),
    ("MW", "Midwest", 0.17),
    ("SW", "Southwest", 0.29),
    ("WE", "West", 0.14),
)


@dataclass(frozen=True)
class Family:
    name: str
    code: str
    skus: int
    price_lo: int  # cents
    price_hi: int
    cost_ratio: float
    qty_lo: int
    qty_hi: int
    base_return_p: float
    mix_weight: float
    summer_boost: float
    uom: str


FAMILIES = (
    Family("Cold-Chain Packaging", "CC", 18, 2400, 9800, 0.655, 6, 60, 0.020, 0.185, 0.22, "case"),
    Family("Corrugated Boxes", "CB", 22, 180, 1450, 0.715, 40, 600, 0.011, 0.240, 0.00, "bundle"),
    Family("Stretch & Shrink Film", "SF", 16, 1300, 6200, 0.700, 4, 48, 0.010, 0.170, 0.00, "roll"),
    Family("Janitorial Supplies", "JS", 24, 650, 4200, 0.640, 6, 80, 0.008, 0.150, 0.00, "case"),
    Family("Pallets & Crating", "PC", 14, 2200, 12400, 0.745, 5, 70, 0.021, 0.135, 0.00, "pallet"),
    Family("Labels & Tape", "LT", 20, 300, 2600, 0.620, 10, 240, 0.006, 0.120, 0.00, "carton"),
)

SUPPLIERS = {
    "CC": [("SUP-NORTHFROST", "Northfrost Insulation Co.", date(2023, 1, 1)),
           ("SUP-GLACIERLINE", "Glacierline Materials", SUPPLIER_CHANGE)],
    "CB": [("SUP-MILLBROOK", "Millbrook Paperboard", date(2023, 1, 1))],
    "SF": [("SUP-CLEARWRAP", "ClearWrap Polymers", date(2023, 1, 1))],
    "JS": [("SUP-BRIGHTHALL", "Brighthall Chemical", date(2023, 1, 1))],
    "PC": [("SUP-OAKRIDGE", "Oakridge Timber", date(2023, 1, 1))],
    "LT": [("SUP-STICKWELL", "Stickwell Adhesives", date(2023, 1, 1))],
}

SEGMENTS = (
    ("Distributor", 0.20, 0.080, 2.4),
    ("Food Service", 0.24, 0.040, 1.2),
    ("Healthcare", 0.12, 0.030, 1.0),
    ("Retail Chain", 0.18, 0.060, 1.9),
    ("Manufacturer", 0.16, 0.050, 1.5),
    ("Cold Storage", 0.10, 0.045, 1.4),
)

STATES = {
    "NE": ["NY", "MA", "PA", "NJ", "CT"],
    "SE": ["GA", "FL", "NC", "SC", "TN"],
    "MW": ["IL", "OH", "MI", "WI", "MN"],
    "SW": ["TX", "AZ", "OK", "NM", "LA"],
    "WE": ["CA", "WA", "OR", "NV", "UT"],
}

NAME_A = ["Alder", "Birchfield", "Cobalt", "Dunmore", "Elmstead", "Fairhaven", "Granite", "Harlow", "Ironbridge",
          "Juniper", "Kingsley", "Larkspur", "Meridian", "Northgate", "Oakmont", "Pinecrest", "Quarry", "Ridgeway",
          "Silverton", "Tidewater", "Upland", "Verity", "Westbrook", "Yarrow", "Zephyr", "Ashgrove", "Bramwell",
          "Cedarline", "Driftwood", "Evermoor"]
NAME_B = ["Foods", "Provisions", "Logistics", "Health Group", "Mercantile", "Industries", "Supply", "Wholesale",
          "Kitchens", "Cold Storage", "Distribution", "Pharmacy", "Markets", "Packaging", "Foodservice", "Trading"]

MANAGERS = (
    ("maya.okafor@thornvale.example", "NE"),
    ("daniel.reyes@thornvale.example", "SE"),
    ("priya.nair@thornvale.example", "MW"),
    ("tomas.lindqvist@thornvale.example", "SW"),
    ("grace.whitfield@thornvale.example", "WE"),
    ("owen.fairbanks@thornvale.example", "MW"),
    ("owen.fairbanks@thornvale.example", "SW"),
)


def month_iter(start: date, end: date):
    cur = date(start.year, start.month, 1)
    while cur <= end:
        yield cur
        cur = date(cur.year + (cur.month // 12), cur.month % 12 + 1, 1)


def month_end(d: date) -> date:
    nxt = date(d.year + (d.month // 12), d.month % 12 + 1, 1)
    return nxt - timedelta(days=1)


def weighted(rng: random.Random, items, weights):
    return rng.choices(items, weights=weights, k=1)[0]


def write_csv(path: Path, header: list[str], rows: list[list]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)
    return len(rows)


def build_products(rng: random.Random):
    products, assignments = [], []
    for fam in FAMILIES:
        for i in range(1, fam.skus + 1):
            sku_id = f"SKU-{fam.code}-{i:03d}"
            price = int(round(rng.uniform(fam.price_lo, fam.price_hi) / 5) * 5)
            cost = int(round(price * (fam.cost_ratio + rng.uniform(-0.03, 0.03))))
            pop = 1.0 / (1 + (i - 1) * 0.18)
            products.append({
                "sku_id": sku_id, "sku_name": f"{fam.name.split()[0]} {fam.uom.title()} {i:03d}",
                "family": fam, "price": price, "cost": cost, "pop": pop,
            })
            for sup_id, sup_name, valid_from in SUPPLIERS[fam.code]:
                assignments.append([sku_id, sup_id, sup_name, valid_from.isoformat()])
    return products, assignments


def build_customers(rng: random.Random, n: int = 300):
    customers, used = [], set()
    seg_names = [s[0] for s in SEGMENTS]
    seg_w = [s[1] for s in SEGMENTS]
    reg_ids = [r[0] for r in REGIONS]
    reg_w = [r[2] for r in REGIONS]
    for i in range(1, n + 1):
        while True:
            name = f"{rng.choice(NAME_A)} {rng.choice(NAME_B)}"
            if name not in used:
                used.add(name)
                break
        seg = weighted(rng, seg_names, seg_w)
        seg_row = next(s for s in SEGMENTS if s[0] == seg)
        region = weighted(rng, reg_ids, reg_w)
        onboard_month = rng.choice(list(month_iter(date(2023, 6, 1), date(2026, 6, 1))))
        if rng.random() < 0.55:
            onboard_month = date(2023, 6, 1)
        onboarded = onboard_month + timedelta(days=rng.randint(0, 20))
        size = max(0.4, rng.lognormvariate(0.0, 0.55)) * seg_row[3]
        dormant = None
        if rng.random() < 0.16:
            ds = rng.choice(list(month_iter(date(2025, 3, 1), date(2026, 3, 1))))
            dormant = (ds, rng.randint(4, 6))
        customers.append({
            "id": f"CUS-{i:04d}", "name": name, "segment": seg, "region": region,
            "state": rng.choice(STATES[region]), "terms": rng.choice(["Net 30", "Net 30", "Net 45", "Net 60"]),
            "onboarded": onboarded, "size": size, "base_bps": int(seg_row[2] * 10000) + rng.choice([0, 0, 100, 200]),
            "dormant": dormant, "credit_limit_cents": int(size * 4_000_000 // 100 * 100),
            "freq": rng.uniform(1.4, 3.6) * min(2.0, 0.6 + size / 2.0),
        })
    return customers


def seasonal(fam: Family, month: int) -> float:
    if fam.summer_boost and month in (5, 6, 7, 8, 9):
        return 1.0 + fam.summer_boost
    return 1.0


def generate(seed: int, out: Path) -> dict[str, int]:
    rng = random.Random(seed)
    products, assignments = build_products(rng)
    customers = build_customers(rng)
    fam_weights = [f.mix_weight for f in FAMILIES]
    by_family = {f.code: [p for p in products if p["family"].code == f.code] for f in FAMILIES}
    reg_ids = [r[0] for r in REGIONS]
    reg_w = [r[2] for r in REGIONS]

    invoices, lines, returns = [], [], []
    inv_n = line_n = ret_n = 0
    for month in month_iter(REPORTING_START, REPORTING_END):
        months_idx = (month.year - 2024) * 12 + month.month - 12
        growth = 1.0 + 0.006 * months_idx
        last_day = min(month_end(month), REPORTING_END)
        for c in customers:
            if c["onboarded"] > last_day:
                continue
            if c["dormant"]:
                ds, span = c["dormant"]
                de = date(ds.year + (ds.month - 1 + span) // 12, (ds.month - 1 + span) % 12 + 1, 1)
                if ds <= month < de:
                    continue
            lam = c["freq"] * growth
            n_inv = sum(1 for _ in range(8) if rng.random() < lam / 8)
            for _ in range(n_inv):
                day = month + timedelta(days=rng.randint(0, (last_day - month).days))
                if day < c["onboarded"]:
                    day = c["onboarded"]
                if day.weekday() == 6:
                    day -= timedelta(days=1)
                if day > REPORTING_END or day < REPORTING_START:
                    continue
                region = c["region"] if rng.random() < 0.86 else weighted(rng, reg_ids, reg_w)
                inv_n += 1
                inv_id = f"INV-{inv_n:07d}"
                invoices.append([inv_id, c["id"], region, day.isoformat(),
                                 rng.choice(["Net 30", "Net 45", "Net 60"]) if rng.random() < 0.1 else c["terms"]])
                for _ in range(weighted(rng, [1, 2, 3, 4, 5], [28, 30, 22, 13, 7])):
                    fam = weighted(rng, FAMILIES, [w * seasonal(f, day.month) for f, w in zip(FAMILIES, fam_weights)])
                    pool = by_family[fam.code]
                    prod = weighted(rng, pool, [p["pop"] for p in pool])
                    qty = max(1, int(round(rng.uniform(fam.qty_lo, fam.qty_hi) * min(1.8, 0.55 + c["size"] / 3.2))))
                    bps = min(2500, c["base_bps"] + rng.choice([0, 0, 0, 0, 200, 500]))
                    line_n += 1
                    line_id = f"LN-{line_n:08d}"
                    lines.append([line_id, inv_id, prod["sku_id"], qty, prod["price"], bps])

                    spike = fam.name == STORY_FAMILY and region == STORY_REGION and day >= SUPPLIER_CHANGE
                    p_ret = SPIKE_RETURN_PROBABILITY if spike else fam.base_return_p
                    if rng.random() < p_ret:
                        frac = rng.uniform(0.55, 1.0) if spike else rng.uniform(0.15, 1.0)
                        rq = max(1, min(qty, int(round(qty * frac))))
                        if spike:
                            reason = weighted(rng, ["temperature_excursion", "quality_defect", "damaged_in_transit"], [68, 24, 8])
                        elif fam.code == "CC":
                            reason = weighted(rng, ["temperature_excursion", "damaged_in_transit", "wrong_item", "quality_defect"], [30, 30, 25, 15])
                        else:
                            reason = weighted(rng, ["damaged_in_transit", "wrong_item", "customer_changed_order", "quality_defect"], [30, 28, 22, 20])
                        restock = "Y" if reason in ("wrong_item", "customer_changed_order") else "N"
                        repl_p = SPIKE_REPLACEMENT_PROBABILITY if spike else 0.60
                        repl = rq if (restock == "N" and rng.random() < repl_p) else 0
                        lag = rng.randint(2, 12)
                        rdate = min(day + timedelta(days=lag), REPORTING_END)
                        ret_n += 1
                        returns.append([f"RET-{ret_n:07d}", line_id, rdate.isoformat(), rq, repl, reason, restock])

    open_orders = build_open_orders(rng, customers, products)
    regions_rows = [[r[0], r[1]] for r in REGIONS]
    cust_rows = [[c["id"], c["name"], c["segment"], c["region"], c["state"], c["terms"], c["onboarded"].isoformat(),
                  c["credit_limit_cents"]] for c in customers]
    prod_rows = [[p["sku_id"], p["sku_name"], p["family"].name, p["family"].uom, p["price"], p["cost"]] for p in products]
    user_rows = [[email, reg] for email, reg in MANAGERS]

    counts = {
        "regions": write_csv(out / "regions.csv", ["region_id", "region_name"], regions_rows),
        "customers": write_csv(out / "customers.csv", ["customer_id", "customer_name", "segment", "home_region_id", "state",
                                                        "payment_terms", "onboarded_at", "credit_limit_cents"], cust_rows),
        "products": write_csv(out / "products.csv", ["sku_id", "sku_name", "product_family", "unit_of_measure",
                                                      "list_price_cents", "standard_cost_cents"], prod_rows),
        "supplier_assignments": write_csv(out / "supplier_assignments.csv", ["sku_id", "supplier_id", "supplier_name", "valid_from"], assignments),
        "invoices": write_csv(out / "invoices.csv", ["invoice_id", "customer_id", "region_id", "invoice_date", "payment_terms"], invoices),
        "invoice_lines": write_csv(out / "invoice_lines.csv", ["line_id", "invoice_id", "sku_id", "quantity", "unit_price_cents", "discount_bps"], lines),
        "returns": write_csv(out / "returns.csv", ["return_id", "line_id", "return_date", "returned_quantity", "replacement_quantity",
                                                    "reason_code", "restockable"], returns),
        "open_orders": write_csv(out / "open_orders.csv", ["order_line_id", "order_id", "customer_id", "region_id", "sku_id", "order_date",
                                                            "promised_date", "ordered_quantity", "shipped_quantity", "unit_price_cents",
                                                            "order_status"], open_orders),
        "user_region_map": write_csv(out / "user_region_map.csv", ["user_email", "region_id"], user_rows),
    }
    return counts


def build_open_orders(rng: random.Random, customers, products):
    rows, n = [], 0
    reg_ids = [r[0] for r in REGIONS]
    reg_w = [r[2] for r in REGIONS]
    for k in range(1, 361):
        c = rng.choice(customers)
        order_id = f"SO-{k:06d}"
        order_date = REPORTING_END - timedelta(days=rng.randint(0, 30))
        region = c["region"] if rng.random() < 0.85 else weighted(rng, reg_ids, reg_w)
        lead = rng.randint(9, 42)
        promised = order_date + timedelta(days=lead)
        for _ in range(weighted(rng, [1, 2, 3, 4], [35, 32, 22, 11])):
            prod = weighted(rng, products, [p["family"].mix_weight * p["pop"] for p in products])
            fam = prod["family"]
            qty = max(2, int(round(rng.uniform(fam.qty_lo, fam.qty_hi) * min(1.8, 0.55 + c["size"] / 3.2))))
            status = weighted(rng, ["open", "partial", "on_hold"], [66, 24, 10])
            shipped = int(qty * rng.uniform(0.2, 0.8)) if status == "partial" else 0
            n += 1
            rows.append([f"SOL-{n:07d}", order_id, c["id"], region, prod["sku_id"], order_date.isoformat(),
                         promised.isoformat(), qty, shipped, prod["price"], status])
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate deterministic Thornvale Supply seeds.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", default="seeds")
    args = parser.parse_args()
    counts = generate(args.seed, Path(args.output_dir))
    total = sum(counts.values())
    for name, n in counts.items():
        print(f"{name:<22}{n:>9,}")
    print(f"{'total':<22}{total:>9,}")


if __name__ == "__main__":
    main()
