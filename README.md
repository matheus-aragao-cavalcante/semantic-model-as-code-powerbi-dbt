<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-light.svg">
    <img alt="Thornvale Supply: semantic model as code with dbt, PBIP and TMDL" src="docs/assets/hero-dark.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/matheus-aragao-cavalcante/semantic-model-as-code-powerbi-dbt/actions/workflows/ci.yml"><img src="https://github.com/matheus-aragao-cavalcante/semantic-model-as-code-powerbi-dbt/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-F2C811.svg?labelColor=252423" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/Python-3.12-F2C811?logo=python&logoColor=white&labelColor=252423" alt="Python 3.12">
  <img src="https://img.shields.io/badge/dbt%20Core-1.12-F2C811?logo=dbt&logoColor=white&labelColor=252423" alt="dbt Core 1.12">
  <img src="https://img.shields.io/badge/Power%20BI-PBIP%20%C2%B7%20TMDL-F2C811?labelColor=252423" alt="Power BI PBIP and TMDL">
  <img src="https://img.shields.io/badge/MCP-Authoring%20server%20playbook-F2C811?labelColor=252423" alt="Power BI Authoring MCP playbook">
  <img src="https://img.shields.io/badge/DuckDB-local%20%26%20CI-F2C811?logo=duckdb&logoColor=white&labelColor=252423" alt="DuckDB">
</p>

<p align="center">
  <img src="media/post.gif" alt="Animated walkthrough of the gross margin drop and the semantic model workflow" width="720">
</p>
<p align="center">
  <sub><a href="media/post.mp4">Watch the full MP4</a> &middot; Fictional company (<b>Thornvale Supply</b>) and 100% deterministic synthetic data (<code>--seed 42</code>).</sub>
</p>

---

**Thornvale Supply** is a fictional B2B wholesale distributor: 5 regions, 6 product families, 300 customers and 24 months of invoices ending `2026-11-30`. This repository treats the Power BI **semantic model as code**. dbt Core 1.12 builds contracted marts on DuckDB, a Power BI Project (**PBIP**) holds the semantic model as **TMDL** text, a Python linter and a reconciliation script act as quality gates in CI, and a playbook shows how to drive the **Power BI Authoring MCP server** against the same files without losing code review. Every number on this page is read from `docs/kpis.json`.

<table align="center">
  <tr>
    <td align="center"><b>21</b><br><sub>dbt models</sub></td>
    <td align="center"><b>257</b><br><sub>data tests</sub></td>
    <td align="center"><b>5</b><br><sub>unit tests</sub></td>
    <td align="center"><b>30</b><br><sub>DAX measures</sub></td>
    <td align="center"><b>27/27</b><br><sub>BPA rules passed</sub></td>
    <td align="center"><b>30</b><br><sub>measures reconciled</sub></td>
  </tr>
</table>

## The loop

| Stage | What happens | Command | Gate |
| --- | --- | --- | --- |
| 1. Marts | Synthetic seeds become 9 staging, 3 intermediate and 8 mart models with enforced contracts. | `make generate build` | `dbt build`: 257 data tests, 5 unit tests, 8 contracts, deprecations as errors |
| 2. Model | Marts are exported to Parquet; the TMDL tables read them through one `ExportFolder` parameter. | `make export` | partitions resolve to exported marts (`pytest`) |
| 3. Lint | Every `.tmdl` file is parsed, every reference resolved, 27 Best Practice Analyzer rules checked. | `make lint test` | exit code 1 on any violation |
| 4. Reconcile | Expected value of each of the 30 measures is computed from the marts; DAX results must match. | `make reconcile` | `--compare actual.json` |
| 5. Agent | An MCP agent audits read-only, edits in a transaction, and the change is reviewed as a TMDL diff. | [`docs/mcp-playbook.md`](docs/mcp-playbook.md) | pull request + the gates above |

## The report page

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/dashboard-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/dashboard-light.svg">
    <img alt="Power BI report page: gross margin by month, return-rate matrix, KPI cards and the decision" src="docs/assets/dashboard-dark.svg" width="100%">
  </picture>
</p>

<p align="center"><sub>Drawn from <code>docs/kpis.json</code> by <code>scripts/render_readme_assets.py</code>, styled as the page a Power BI report would show on top of this model. <code>make all</code> reproduces every number and both themes.</sub></p>

### The story in four lines

1. Gross margin was **25.3%** for June to August and **22.2%** for September to November: **−3.1 pp** on $17.6M of net sales.
2. **3.0 pp** of that comes from one segment: Cold-Chain Packaging shipped to the Southwest (4.7% of net sales). Its return rate went from **1.0%** to **32.7%**; the rest of the business moved **−0.1 pp**.
3. The trigger is visible in the data: the family's supplier changed from Northfrost Insulation Co. to Glacierline Materials on `2026-09-01`. 71% of the units returned from the segment are temperature excursions. Cold-Chain in the other four regions returns 1.4% (it was 1.1%).
4. Returns cost twice: the credit ($406k in the quarter) and the free replacement shipments ($240k at cost). The segment's own margin went from 29.3% to −32.0%.

**Decision:** pause Glacierline Cold-Chain panels for Southwest orders until the temperature-excursion claims are root-caused. Scenario estimate: returns back at the old rate would restore about **+3.0 pp** of gross margin ($627k over the three months).

### Where the margin moved

| Product family | Net sales (Sep-Nov) | Gross margin % | Change vs Jun-Aug | Return rate |
| --- | ---: | ---: | ---: | ---: |
| Cold-Chain Packaging | $3.5M | 14.7% | −14.6 pp | 11.1% |
| Corrugated Boxes | $6.0M | 22.7% | +0.3 pp | 0.3% |
| Stretch & Shrink Film | $1.5M | 23.9% | −0.4 pp | 0.5% |
| Janitorial Supplies | $1.4M | 30.4% | −0.2 pp | 0.5% |
| Pallets & Crating | $3.2M | 19.0% | +0.1 pp | 1.5% |
| Labels & Tape | $1.9M | 32.3% | 0.0 pp | 0.3% |

| Region | Net sales (Sep-Nov) | Gross margin % | Change vs Jun-Aug | Return rate |
| --- | ---: | ---: | ---: | ---: |
| Southwest | $4.9M | 14.6% | −11.0 pp | 8.0% |
| Southeast | $3.7M | 24.0% | −0.5 pp | 1.4% |
| Northeast | $3.5M | 25.5% | −0.2 pp | 0.6% |
| West | $2.8M | 25.2% | −0.3 pp | 0.8% |
| Midwest | $2.8M | 26.0% | +0.8 pp | 0.4% |

## Semantic model at a glance

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/model-card-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/model-card-light.svg">
    <img alt="Semantic model at a glance: 9 tables, 30 measures, 6 calculation items, 2 roles, 27 lint rules passed" src="docs/assets/model-card-dark.svg" width="100%">
  </picture>
</p>

What is inside `powerbi/` (all text, all diffable):

| Path | Contents |
| --- | --- |
| `Thornvale.pbip` | Project entry point; points at the report folder. |
| `Thornvale.SemanticModel/definition.pbism` | Semantic model item properties (version 4.0, which allows TMDL). |
| `.../definition/database.tmdl`, `model.tmdl` | Compatibility level 1702, `discourageImplicitMeasures`, auto date/time off, table and role ordering. |
| `.../definition/tables/*.tmdl` | 9 tables, 85 columns, 30 measures with `///` descriptions, format strings and display folders; one hierarchy; partitions that read `<ExportFolder>\<mart>.parquet`. |
| `.../definition/relationships.tmdl` | 12 many-to-one relationships, single direction; 1 inactive (promised date), used by `USERELATIONSHIP`. |
| `.../definition/roles/*.tmdl` | `Regional Manager` (row filter through the hidden `User Region` mapping and `USERPRINCIPALNAME()`) and `Executive` (all regions). |
| `.../definition/functions.tmdl` | One DAX user-defined function, `Thornvale.PointChange`, used by the story measure. |
| `.../definition/expressions.tmdl` | The `ExportFolder` parameter. |
| `Thornvale.Report/` | A one-page PBIR shell bound to the model by relative path, so the project opens as a whole. Build real pages on top of the model. |

Time Intelligence is a **calculation group** (6 items: Current, QTD, YTD, PY, YoY Change, YoY %) rather than a measure per period. Security is a **role over a mapping table**, so adding a manager is a data change, not a model change.

## Questions this answers

| Question | Mart | Measure | Answer from the synthetic build (`docs/kpis.json`) |
| --- | --- | --- | --- |
| How big is the business, and is it growing? | `fct_sales` | `Net Sales` | $65.6M net sales in the last 12 months, +21.4% on the 12 months before (`headline`). |
| Why did gross margin fall? | `fct_sales` | `Gross Margin Change vs Prior 3M (pp)` | −3.1 pp: 25.3% to 22.2% (`story`). |
| Is it the whole business or a pocket? | `fct_sales`, `dim_product`, `dim_region` | `Gross Margin %` by family and region | One pocket: Cold-Chain x Southwest explains 3.0 pp; the rest moved −0.1 pp (`story`). |
| Which return rate jumped? | `fct_sales` | `Return Rate`, `Return Rate Cold-Chain` | 1.0% to 32.7% in the segment; the next-highest cell of the matrix is 3.6% (`return_heatmap`). |
| What did the supplier change do to cost? | `fct_sales` | `Replacement Cost`, `Cost of Goods` | $240k of free replacement shipments in the quarter in that segment (`story`). |
| How much margin is recoverable? | `fct_sales` | `Gross Margin` | About +3.0 pp ($627k) if returns returned to their old rate (`story.scenario`, a linear estimate). |
| How much is waiting to ship? | `fct_orders_open` | `Backlog Value`, `Past Due Share` | $1.4M across 756 open lines; 22.9% ($323k) is past its promised date (`backlog`). |
| Are we winning and winning back customers? | `mart_customer_monthly` | `New Customers`, `Reactivated Customers` | 25 new and 33 reactivated customers in the last 12 months (`headline`). |
| Does each manager see only their region? | `dim_user_region` | `Net Sales` as role | `tomas.lindqvist@thornvale.example` sees $1.6M of the $5.8M in the latest month (`docs/expected_measure_totals.json`). |

## Lineage

```mermaid
flowchart LR
    GEN["data_gen/generate.py<br/>seed 42, 83,937 rows"] --> SEEDS["9 raw seeds"]
    SEEDS --> STG["9 staging views"]
    STG --> SNAP["snap_customers<br/>YAML snapshot"]
    STG --> I1["int_invoice_lines_priced<br/>cents, supplier as of invoice date"]
    STG --> I3["int_open_order_backlog"]
    I1 --> I2["int_returns_by_line<br/>credit, replacement, restock"]
    I1 --> F1["fct_sales<br/>contract, invoice-line grain"]
    I2 --> F1
    I3 --> F2["fct_orders_open"]
    STG --> D["dim_customer, dim_product,<br/>dim_region, dim_date, dim_user_region"]
    F1 --> CM["mart_customer_monthly"]
    D --> F1
    F1 --> MF["MetricFlow<br/>2 semantic models, 13 metrics"]
    F1 --> PQ["scripts/export_marts.py<br/>Parquet"]
    F2 --> PQ
    CM --> PQ
    D --> PQ
    PQ --> TMDL["Thornvale.SemanticModel<br/>TMDL, 9 tables"]
    TMDL --> LINT["tmdl_lint.py<br/>27 BPA rules + structure"]
    TMDL --> MCP["Power BI Authoring MCP server<br/>playbook"]
    F1 --> REC["reconcile_measures.py<br/>30 expected totals"]
    REC --> MCP
    F1 --> K["scripts/kpis.py<br/>docs/kpis.json"]
    K --> DASH["SVG report page<br/>this README"]
```

## Run it in 2 minutes

```bash
git clone https://github.com/matheus-aragao-cavalcante/semantic-model-as-code-powerbi-dbt.git
cd semantic-model-as-code-powerbi-dbt
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

make all        # generate, dbt build, export Parquet, TMDL lint, pytest, reconcile, KPIs, SVG assets
```

or step by step:

```bash
python data_gen/generate.py --seed 42 --output-dir seeds      # 9 CSV seeds, 83,937 rows
dbt build --profiles-dir . --target duckdb                    # seeds, snapshot, models, tests, unit tests
python scripts/export_marts.py                                # data/exports/*.parquet
python scripts/tmdl_lint.py powerbi/Thornvale.SemanticModel/definition
python scripts/reconcile_measures.py                          # docs/expected_measure_totals.json
python scripts/kpis.py && python scripts/render_readme_assets.py
```

The build takes seconds on a laptop. The linter exits with code 1 on any violation, so it works as a pre-commit hook or a CI step.

## Open it in Power BI Desktop

1. Run `make export` so `data/exports/*.parquet` exists.
2. Open `powerbi/Thornvale.pbip` in a recent Power BI Desktop (the user-defined function needs compatibility level 1702, generally available since the June 2026 release).
3. In **Transform data > Manage parameters** set `ExportFolder` to the absolute path of `data/exports`, then refresh.
4. Add visuals on top of the model, or switch to **DAX query view** and run the queries stored in `docs/expected_measure_totals.json`.

Edit TMDL in VS Code with the TMDL extension while the project is open; Desktop offers to apply external changes when you save.

## Quality gates

Counts come from the real build (`docs/kpis.json`, `quality_gates` and `semantic_model`).

| Gate | Count |
| --- | ---: |
| dbt models (9 staging, 3 intermediate, 8 marts, 1 time spine) | 21 |
| Seeds / snapshots | 9 / 1 |
| Data tests (generic and singular) | 257 |
| Singular business-invariant tests | 8 |
| Unit tests | 5 |
| Enforced mart contracts | 8 |
| MetricFlow semantic models / metrics | 2 / 13 |
| TMDL files / tables / measures / calculation items / roles | 16 / 9 / 30 / 6 / 2 |
| Best Practice Analyzer rules checked / violations | 27 / 0 |
| Measures with an expected total for DAX reconciliation | 30 |

`dbt parse` runs with deprecations as errors. The unit tests cover price rounding and the supplier as of the invoice date, return credit proration, margin with replacement shipments and restocking, new and reactivated customer flags, and the past-due boundary. The singular tests prove that net equals invoiced minus returns, that the fact reconciles to staging, that returns never exceed shipments, that the customer mart ties to the fact, that the date table has no gaps, that every region has a manager in the security map, and that the supplier switch is applied as of the invoice date.

### Lint rules (official Best Practice Analyzer names)

- [Formatting] Provide format string for measures
- [Maintenance] Visible objects with no description
- [Formatting] Hide foreign keys
- [Formatting] Do not summarize numeric columns
- [Performance] Avoid excessive bi-directional or many-to-many relationships
- [Performance] Date/calendar tables should be marked as a date table
- [Performance] Do not use floating point data types
- [Error Prevention] Data columns must have a source column
- [Error Prevention] Relationship columns should be of the same data type
- [Formatting] Relationship columns should be of integer data type
- [Naming Conventions] Partition name should match table name for single partition tables
- [Maintenance] Calculation groups with no calculation items
- [Formatting] Provide format string for "Date" columns
- [Formatting] Mark primary keys
- [Formatting] Month (as a string) must be sorted
- [Formatting] Percentages should be formatted with thousands separators and 1 decimal
- [Formatting] Whole numbers should be formatted with thousands separators and no decimals
- [DAX Expressions] Use the DIVIDE function for division
- [DAX Expressions] Column references should be fully qualified
- [DAX Expressions] Measure references should be unqualified
- [Performance] Remove auto-date table
- [Formatting] Hide fact table columns
- [DAX Expressions] No two measures should have the same definition
- [DAX Expressions] Avoid using the IFERROR function
- [Formatting] First letter of objects must be capitalized
- [Error Prevention] Expression-reliant objects must have an expression
- [Naming Conventions] Trim object names

Rule names are the ones published in [microsoft/Analysis-Services](https://github.com/microsoft/Analysis-Services/tree/master/BestPracticeRules). Each rule has a mutation test: `tests_py/test_tmdl_lint.py` breaks the real model on purpose and asserts that the rule fires. On top of the rules the linter fails on any TMDL syntax problem (spaces instead of tabs, unknown properties, bad enum values), unresolved `ref`, relationship, `sortByColumn`, hierarchy or DAX references (table, column, measure or function), missing partitions, and a broken `.pbip` / `.pbism` / `.pbir` trio.

## Design decisions

- **The marts are the contract; the model mirrors them.** One TMDL table per mart, business names through `sourceColumn`, surrogate integer keys hidden and never summarized. A dbt contract change shows up as a TMDL diff.
- **Explicit measures only.** `discourageImplicitMeasures` is on (calculation groups require it) and every numeric fact column is hidden behind a measure.
- **Ratios are ratios of sums.** Margin %, return rate and discount rate are computed from summed numerators and denominators, in SQL and in DAX; the reconciliation script catches any drift between the two.
- **Integer keys everywhere, including dates.** Relationships join on integer keys, and the date table is marked on its date column, so time intelligence works without a date-typed relationship.
- **One inactive relationship, on purpose.** Open orders relate to the calendar by order date; promised date is inactive and used through `USERELATIONSHIP`.
- **Row-level security through a mapping table.** `Regional Manager` filters `Region` by `USERPRINCIPALNAME()`; the mapping table is hidden, unrelated and guarded by its own filter. Adding a manager is a data change.
- **Replacement shipments are cost.** Cold-chain returns are credited and usually replaced free of charge; the replacement is charged to cost at standard cost, which is why one segment moves company margin by three points.
- **The agent never bypasses review.** The playbook starts read-only, edits inside a local transaction and ends in a Git diff plus the same lint, test and reconciliation gates.

## Limitations

- Data is synthetic; absolute values illustrate the method, not a real distributor.
- The TMDL is checked by a strict structural parser and the Learn-documented schemas (the PBIP, PBISM and PBIR JSON files were validated against Microsoft's published JSON schemas while authoring), but CI does not open Power BI Desktop. Open the project once locally to confirm it loads on your Desktop version.
- Partitions read exported Parquet files through a folder parameter so that the repository runs anywhere. A production model would read the warehouse directly (for example Snowflake, Databricks or PostgreSQL connectors) with the same table and column names.
- Returns are attributed to the originating invoice line, so margin for an invoice month can still change as late returns arrive. The window comparison is stable here because returns book within two weeks.
- `Thornvale.Report` is a one-page shell, not a finished report; reports are not covered by the MCP server, which performs modeling operations only.
- The DAX user-defined function needs compatibility level 1702; Desktop and service versions older than the June 2026 release will not load the model.
- The scenario estimate (about +3.0 pp) is linear, assuming replacement cost scales with returns; it is not a forecast.

<details>
<summary><b>Measure catalogue (30 measures)</b></summary>

| Measure | Table / folder | Description |
| --- | --- | --- |
| `New Customers` | Customer Monthly / Customers | Customers buying for the first time in the period. |
| `Reactivated Customers` | Customer Monthly / Customers | Customers buying again after a gap of at least four months. |
| `Backlog Value` | Open Orders / Backlog | Value of open order quantity at order price. |
| `Backlog Units` | Open Orders / Backlog | Units ordered and not yet shipped. |
| `Open Order Lines` | Open Orders / Backlog | Open sales-order lines. |
| `Past Due Backlog Value` | Open Orders / Backlog | Backlog whose promised date has already passed. |
| `Past Due Share` | Open Orders / Backlog | Share of backlog value that is past due. |
| `Backlog Due by Promised Date` | Open Orders / Backlog | Backlog value placed on the Date table by promised ship date (activates the inactive relationship). |
| `Oldest Open Order Age` | Open Orders / Backlog | Age in days of the oldest open order in the current filter context. |
| `Gross Sales` | Sales / Sales | Quantity times list price before discounts and returns. |
| `Discounts` | Sales / Sales | Discounts granted on invoice lines. |
| `Invoiced Sales` | Sales / Sales | Gross sales minus discounts, before returns. |
| `Returns` | Sales / Sales | Credit issued for returned goods, attributed to the originating invoice date. |
| `Net Sales` | Sales / Sales | Invoiced sales minus returns. The headline revenue measure. |
| `Units Shipped` | Sales / Sales | Units invoiced. |
| `Invoices` | Sales / Sales | Distinct invoices in the current filter context. |
| `Active Customers` | Sales / Sales | Customers with at least one invoice line in the current filter context. |
| `Average Invoice Value` | Sales / Sales | Net sales per invoice. |
| `Net Sales Share` | Sales / Sales | Share of net sales across all regions, products and customers for the same period. |
| `Cost of Goods` | Sales / Margin | Shipped cost plus replacement shipments minus goods returned to stock. |
| `Replacement Cost` | Sales / Margin | Cost of free replacement shipments after returns. Already included in Cost of Goods. |
| `Gross Margin` | Sales / Margin | Net sales minus cost of goods. |
| `Gross Margin %` | Sales / Margin | Gross margin divided by net sales (ratio of sums, never an average of ratios). |
| `Gross Margin % Last 3M` | Sales / Margin | Gross margin % over the three months ending in the selected month. |
| `Gross Margin % Prior 3M` | Sales / Margin | Gross margin % over the three months before the last three. |
| `Gross Margin Change vs Prior 3M (pp)` | Sales / Margin | Percentage-point change of gross margin % between the last 3 months and the 3 before them. Selected on November 2026 it is the story number. |
| `Return Rate` | Sales / Returns | Returns divided by invoiced sales (ratio of sums). |
| `Return Rate Cold-Chain` | Sales / Returns | Return rate restricted to the Cold-Chain Packaging family, whatever else is selected. |
| `Units Returned` | Sales / Returns | Units returned against invoice lines. |
| `Lines With Returns` | Sales / Returns | Invoice lines with at least one return. |

</details>

<details>
<summary><b>Data model (ERD)</b></summary>

```mermaid
erDiagram
    DATE ||--o{ SALES : "invoice date key"
    CUSTOMER ||--o{ SALES : customer
    PRODUCT ||--o{ SALES : product
    REGION ||--o{ SALES : "ship-to region"
    DATE ||--o{ OPEN_ORDERS : "order date key"
    DATE ||..o{ OPEN_ORDERS : "promised date key (inactive)"
    CUSTOMER ||--o{ OPEN_ORDERS : customer
    PRODUCT ||--o{ OPEN_ORDERS : product
    REGION ||--o{ OPEN_ORDERS : region
    DATE ||--o{ CUSTOMER_MONTHLY : "month start key"
    CUSTOMER ||--o{ CUSTOMER_MONTHLY : customer
    REGION ||--o{ CUSTOMER_MONTHLY : region
    USER_REGION }o..o| REGION : "role filter (no relationship)"
```

</details>

<details>
<summary><b>Repository layout</b></summary>

```text
data_gen/generate.py                 deterministic synthetic generator (--seed 42)
models/staging|intermediate|marts    dbt models with contracts, tests and unit tests
models/semantic/                     time spine, MetricFlow ratio metrics
snapshots/                           YAML snapshot of customer terms
tests/                               singular business-invariant tests and generic tests
powerbi/Thornvale.pbip               Power BI Project entry point
powerbi/Thornvale.SemanticModel/     TMDL semantic model (definition/)
powerbi/Thornvale.Report/            PBIR report shell
scripts/export_marts.py              marts to Parquet for the partitions
scripts/tmdl_lint.py                 structural parser and Best Practice Analyzer rules
scripts/reconcile_measures.py        expected measure totals and RLS expectations
scripts/kpis.py                      docs/kpis.json
scripts/render_readme_assets.py      theme-aware animated SVGs
tests_py/                            pytest: linter, generator, exports, reconciliation, story
docs/                                architecture, metrics, MCP playbook, generated KPIs and assets
```

</details>
