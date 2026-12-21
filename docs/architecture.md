# Architecture

```mermaid
flowchart LR
    GEN["data_gen/generate.py<br/>seed 42"] --> RAW["9 raw seeds"]
    RAW --> STG["9 staging views"]
    STG --> INT["3 intermediate views<br/>priced lines, return credits, backlog"]
    INT --> MARTS["8 contracted marts<br/>5 dimensions, 2 facts, 1 customer rollup"]
    STG --> MARTS
    MARTS --> MF["MetricFlow<br/>2 semantic models, 13 metrics"]
    MARTS --> EXP["scripts/export_marts.py<br/>data/exports/*.parquet"]
    EXP --> PBIP["powerbi/Thornvale.pbip<br/>TMDL semantic model + report shell"]
    PBIP --> LINT["scripts/tmdl_lint.py<br/>structure + 27 BPA rules"]
    MARTS --> REC["scripts/reconcile_measures.py<br/>expected totals"]
    PBIP --> AGENT["Power BI Authoring MCP server<br/>docs/mcp-playbook.md"]
    REC --> AGENT
    LINT --> CI["GitHub Actions"]
    MARTS --> KPI["scripts/kpis.py<br/>docs/kpis.json"]
    KPI --> SVG["SVG README assets"]
```

## Layers

| Layer | Materialization | Purpose |
| --- | --- | --- |
| Seeds | tables in `raw` | Synthetic source extracts: customers, products, supplier assignments, invoices, lines, returns, open orders, security map. |
| Staging | views | One model per seed: trimmed, typed, snake_case. Money stays in integer cents; dates become `date`. |
| Intermediate | views | `int_invoice_lines_priced` (gross, discount, invoiced, shipped cost, supplier as of invoice date), `int_returns_by_line` (credit prorated from the invoiced value, replacement and restocked cost), `int_open_order_backlog`. |
| Marts | tables with enforced contracts | The star schema the Power BI model mirrors one-to-one: `dim_region`, `dim_customer`, `dim_product`, `dim_date`, `dim_user_region`, `fct_sales`, `fct_orders_open`, `mart_customer_monthly`. |
| Semantic | table | `time_spine_daily` for MetricFlow; `dim_date` reuses it. |

## From marts to the semantic model

Each mart becomes one TMDL table (`powerbi/Thornvale.SemanticModel/definition/tables/*.tmdl`). Column names move from
`snake_case` to business names through `sourceColumn`; partitions read `<ExportFolder>\<mart>.parquet` through the
`ExportFolder` parameter in `expressions.tmdl`. Surrogate keys are integers, hidden, and never summarized; every
relationship is many-to-one and single direction. The calculation group, the role definitions and the user-defined
function live in the model only; they have no counterpart in dbt.

## Grain decisions

- `fct_sales`: one row per invoice line. Returns are attributed to the originating line, so margin by invoice month is
  not restated when a return arrives later (a deliberate trade-off, listed under limitations in the README).
- `fct_orders_open`: one row per open order line at the as-of date; fully shipped lines are excluded.
- `mart_customer_monthly`: customer x ship-to region x month, so the same table can be filtered by the Region security role.

## Where each quality gate runs

| Gate | Where | Fails when |
| --- | --- | --- |
| dbt data tests, unit tests, contracts | `dbt build` | a column, key, invariant or mart type drifts |
| Deprecations as errors | `dbt parse` | any dbt deprecation appears |
| TMDL structure and BPA rules | `scripts/tmdl_lint.py` | a file does not parse, a reference does not resolve, or a rule is violated |
| Linter unit tests | `pytest tests_py` | a rule stops firing on its target mutation |
| Measure reconciliation | `scripts/reconcile_measures.py --compare` | DAX results differ from the marts (run with an MCP or Desktop DAX client) |
