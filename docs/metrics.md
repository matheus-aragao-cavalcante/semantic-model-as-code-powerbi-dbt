# Metric definitions

All ratios are ratios of sums. Money is US dollars; the marts store cents upstream and convert once, in the marts.

| Measure (TMDL) | dbt metric | Definition |
| --- | --- | --- |
| Gross Sales | `gross_sales` | sum of quantity x unit price |
| Discounts | `discounts` | sum of rounded line discounts (basis points x gross, half-up) |
| Invoiced Sales | `invoiced_sales` | Gross Sales - Discounts |
| Returns | `returns` | credit for returned units, prorated from the invoiced value of the line |
| Net Sales | `net_sales` | Invoiced Sales - Returns |
| Cost of Goods | `cost_of_goods` | shipped standard cost + replacement shipments - restocked goods |
| Gross Margin | `gross_margin_amount` | Net Sales - Cost of Goods |
| Gross Margin % | `margin_pct` | Gross Margin / Net Sales |
| Return Rate | `return_rate` | Returns / Invoiced Sales |
| Discount Rate | `discount_rate` | Discounts / Gross Sales |
| Units Shipped | `units_shipped` | sum of invoiced quantity |
| Backlog Value | `backlog_value` | open quantity x order price for open order lines |
| Gross Margin % Last 3M / Prior 3M | - | Gross Margin % over the three months ending in the selected month, and the three before |
| Gross Margin Change vs Prior 3M (pp) | - | `Thornvale.PointChange(last, prior)` = (last - prior) x 100 |

Measures with no dbt twin (rolling windows, past-due backlog, customer flags, the calculation group) are reconciled by
`scripts/reconcile_measures.py` against SQL written directly on the marts.

## Conventions

- Returns are attributed to the invoice month of the originating line.
- Replacement shipments carry no revenue and are charged to cost at standard cost; goods returned to stock are credited back.
- "Last quarter" in the story means the last three loaded months (Sep-Nov 2026) against the three before (Jun-Aug 2026), not a calendar quarter.
- Past due means promised date earlier than the reporting end date (2026-11-30), with open quantity remaining.
