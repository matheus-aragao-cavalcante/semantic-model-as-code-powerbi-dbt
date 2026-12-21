# Playbook: working on this semantic model with the Power BI Authoring MCP server

This playbook shows how an agent that speaks the Model Context Protocol can audit and change
`powerbi/Thornvale.SemanticModel` while every change still lands as a reviewable TMDL diff.
It only relies on behaviour that Microsoft documents on Learn
([Power BI Authoring MCP server](https://learn.microsoft.com/en-us/power-bi/developer/mcp/power-bi-authoring-mcp),
[Overview of the MCP servers](https://learn.microsoft.com/en-us/power-bi/developer/mcp/mcp-servers-overview))
and in the [`microsoft/powerbi-modeling-mcp`](https://github.com/microsoft/powerbi-modeling-mcp) repository.
Tool names and parameters can change between releases, so the prompts below describe intent and let the
agent discover the current tools at runtime.

## What the server is, and is not

| Topic | What is documented |
| --- | --- |
| Name | Power BI Authoring MCP server (previously published as the Power BI Modeling MCP server). |
| Local deployment | Generally available. Runs on your machine over `stdio`; works with Power BI Desktop, PBIP and TMDL files on disk, and supports transactions and traces. Not available on macOS. |
| Hosted deployment | Preview. Microsoft-hosted endpoint `https://api.fabric.microsoft.com/v1/mcp/powerbi/authoring`; semantic models in Fabric workspaces only; no transactions, no traces. |
| Scope | Modeling operations only. It cannot change report pages or diagram layouts. |
| DAX | It can run and validate DAX queries; DAX query execution tools have a hard limit of 100,000 rows. It is not meant to answer business questions for end users. |
| Permissions | Write permission is needed to change a model; with Build permission only, DAX queries run. Clients act with the signed-in user's permissions. |
| Data movement | Metadata and query results flow into the MCP client and may reach its LLM provider. Treat the model like any dataset you would paste into a chat. |

## 0. Before you start

1. Work on a branch: `git switch -c model/<change>`. The PBIP folder is plain text, so Git is the undo button.
2. Make sure the baseline is green: `make all` (generate, dbt build, export, lint, tests, reconcile, KPIs, assets).
3. Set the `ExportFolder` parameter (see the README) so the model can load the exported Parquet files.
4. Keep a copy of the folder outside the repository too. Microsoft advises backing up a model before an agent edits it.

## 1. Register the local server, read-only first

```json
{
  "mcpServers": {
    "powerbi-authoring-local": {
      "type": "stdio",
      "command": "npx",
      "args": ["-y", "@microsoft/powerbi-modeling-mcp@latest", "--start", "--readonly"],
      "tools": ["*"]
    }
  }
}
```

Equivalent one-liner for a quick test: `npx -y @microsoft/powerbi-modeling-mcp@latest --start --readonly`.
Needs Node.js 18 or later. The server asks you to accept its EULA on first use (`accept_eula`), or you can pass
`--accepteula` / set `PBI_MODELING_MCP_ACCEPT_EULA=true` for unattended runs.
`--readonly` is the documented safe mode: it prevents any write operation to the semantic model.

Register one deployment only. Learn warns that running the local and hosted servers together gives the agent two
overlapping tool sets and makes routing ambiguous.

## 2. Open the PBIP and audit (no writes)

Prompts, in order:

```text
Open semantic model from PBIP folder '<repo>/powerbi/Thornvale.SemanticModel/definition'
```
```text
List the tables, measures, relationships and roles in this model. Do not change anything.
```
```text
Evaluate this model against modeling best practices and list violations by rule name. Do not change anything.
```
```text
Which measures have no description or no format string, and which hidden columns are still used by a visible object?
```

What to compare against: `python scripts/tmdl_lint.py powerbi/Thornvale.SemanticModel/definition` reports the same
families of findings under the official Best Practice Analyzer rule names, so the agent's audit and the CI gate can be
read side by side. A clean audit here is the expected result; the baseline has zero lint violations.

## 3. Make a change inside a transaction (local only)

Remove `--readonly` only for the change itself. Per the repository README, read-write mode shows a confirmation prompt before each edit (once per database).
Use transactions for any bulk operation, because rolling back is cheap and committing is explicit:

```text
Start a transaction. Add a measure 'Net Sales Share of Cold-Chain' on the Sales table: Cold-Chain Packaging net sales
divided by total net sales for the same filters. Use DIVIDE, an unqualified measure reference for [Net Sales],
format '#,0.0%;-#,0.0%;#,0.0%', display folder 'Sales' and a plain-language description.
Show me the TMDL for the object before you commit.
```
```text
The expression is correct. Commit the transaction, then save the model to the PBIP folder as TMDL.
```

Good fits for an agent: bulk renames, adding descriptions to every visible object, refactoring near-duplicate measures
into a calculation group, adding display folders, translations. Poor fits: anything that is not a modeling operation
(report pages, visuals), and anything you cannot verify with a query or a diff.

## 4. Review the diff like any other code

```bash
git diff --stat -- powerbi/
python scripts/tmdl_lint.py powerbi/Thornvale.SemanticModel/definition   # exit code 1 on any violation
python -m pytest -q tests_py
```

Look for: unintended property changes (`lineageTag`, `summarizeBy`), measures that lost their `formatString`,
relationships added in the wrong direction, role filters that changed. CI repeats the lint and the tests on the pull
request, so a model change cannot merge without passing the same gates.

## 5. Reconcile measures against the warehouse

`python scripts/reconcile_measures.py` writes `docs/expected_measure_totals.json`: the expected value of every measure
for the latest month (and for the backlog snapshot), computed directly from the dbt marts in DuckDB, plus two ready
DAX queries under `dax_queries`.

```text
Run the DAX query stored under dax_queries.month in docs/expected_measure_totals.json against the model, then the one
under dax_queries.all. Return the result as a JSON object that maps each measure name to its value.
```

Save the answer as `actual.json` and compare:

```bash
python scripts/reconcile_measures.py --compare actual.json   # exit code 1 on any mismatch, with the measure names
```

Tolerances are 0.005 for money, exact for counts, 5e-7 for ratios. The story measure
`Gross Margin Change vs Prior 3M (pp)` must equal the value in `docs/kpis.json` (`story.margin_change_pp`).
A mismatch means the DAX and the SQL disagree about a definition, and that is exactly the bug this step exists to find.

## 6. Test row-level security as a user

The `Regional Manager` role filters `Region` through the hidden `User Region` mapping using `USERPRINCIPALNAME()`.
Learn lists "execute DAX queries as a specific security role or user" for both the local and the hosted server.

```text
Run the query under rls_dax_query in docs/expected_measure_totals.json three times: with no role, as role
'Regional Manager' impersonating tomas.lindqvist@thornvale.example, and as role 'Regional Manager' impersonating
owen.fairbanks@thornvale.example. Return the three Net Sales values.
```

Expected values are in `docs/expected_measure_totals.json` under `rls`: the Southwest manager sees only the Southwest,
`owen.fairbanks` sees Midwest plus Southwest, and the unfiltered total equals `executive_net_sales`. If a sign-in that
is not in `data/exports/dim_user_region.parquet` returns any rows, the role is wrong.

## 7. Hosted server variant (preview)

Use the hosted endpoint when the model lives in a Fabric workspace and nothing on disk needs to change. It supports the
same modeling and DAX operations and RLS impersonation, but not transactions or traces, and it cannot open PBIP folders.
It requires Microsoft Entra ID sign-in, Write permission, and the tenant setting *Users can use the Power BI Model
Context Protocol server endpoint*. Because it cannot touch the repository, treat its changes as hotfixes and export them
back to TMDL so Git stays the source of truth.

## Safety checklist

- [ ] Branch created, baseline green, copy of the model kept outside the repository.
- [ ] First session started with `--readonly`; audit findings read before any write.
- [ ] Edits made in a transaction and reviewed as TMDL before commit.
- [ ] `tmdl_lint.py` and `pytest` green; `reconcile_measures.py --compare` reconciled; RLS expectations checked.
- [ ] Least-privilege permissions for the signed-in identity; no secrets or real customer data in the model.
- [ ] Model metadata and query results are acceptable to send to your LLM provider (this repository is synthetic).
