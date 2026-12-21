"""Export the dbt marts to Parquet so the Power BI partitions can read them.

The TMDL partitions read `<ExportFolder>/<mart>.parquet` through the `ExportFolder` parameter
(see powerbi/Thornvale.SemanticModel/definition/expressions.tmdl).

Usage:  python scripts/export_marts.py --warehouse thornvale.duckdb --output-dir data/exports
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

MARTS = (
    "dim_region",
    "dim_customer",
    "dim_product",
    "dim_date",
    "dim_user_region",
    "fct_sales",
    "fct_orders_open",
    "mart_customer_monthly",
)


def export(warehouse: Path, output_dir: Path) -> dict[str, int]:
    output_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    con = duckdb.connect(str(warehouse), read_only=True)
    try:
        for mart in MARTS:
            target = (output_dir / f"{mart}.parquet").resolve().as_posix()
            con.execute(f"copy (select * from main.{mart} order by 1) to '{target}' (format parquet, compression zstd)")
            counts[mart] = con.execute(f"select count(*) from main.{mart}").fetchone()[0]
    finally:
        con.close()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warehouse", default="thornvale.duckdb")
    parser.add_argument("--output-dir", default="data/exports")
    args = parser.parse_args()
    counts = export(Path(args.warehouse), Path(args.output_dir))
    for mart, n in counts.items():
        print(f"{mart:<24}{n:>9,} rows -> {Path(args.output_dir) / (mart + '.parquet')}")


if __name__ == "__main__":
    main()
