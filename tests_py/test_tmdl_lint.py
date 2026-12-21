"""Tests for scripts/tmdl_lint.py: the real model is clean and every rule fires on a targeted mutation."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import tmdl_lint
from tmdl_lint import lint, parse_tmdl, split_name, split_qualified, dax_refs

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "powerbi"


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    """A throwaway copy of the PBIP project; tests mutate TMDL text in place."""
    dest = tmp_path / "powerbi"
    shutil.copytree(PROJECT, dest)
    return dest


def definition(project: Path) -> Path:
    return project / "Thornvale.SemanticModel" / "definition"


def mutate(project: Path, relative: str, old: str, new: str) -> None:
    path = definition(project) / relative
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not found in {relative}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def rules(project: Path) -> set[str]:
    return {v.rule for v in lint(definition(project)).violations}


def test_real_model_has_zero_violations():
    result = lint(definition(PROJECT))
    assert result.violations == [], "\n".join(v.format() for v in result.violations)
    assert result.stats["tables"] == 9
    assert result.stats["calculation_items"] == 6
    assert result.stats["roles"] == 2


def test_cli_exit_codes(project: Path, capsys):
    assert tmdl_lint.main([str(definition(project))]) == 0
    mutate(project, "tables/Sales.tmdl", "\t\tformatString: $#,0;-$#,0;$#,0\n\t\tdisplayFolder: Sales\n", "\t\tdisplayFolder: Sales\n")
    assert tmdl_lint.main([str(definition(project))]) == 1
    assert "Provide format string for measures" in capsys.readouterr().out


# ---------------------------------------------------------------- parser
def test_names_quotes_and_escapes():
    assert split_name("'Gross Sales' = SUM(x)") == ("Gross Sales", " = SUM(x)")
    assert split_name("'It''s fine'")[0] == "It's fine"
    assert split_qualified("'Open Orders'.'Customer Key'") == ("Open Orders", "Customer Key")
    assert split_qualified("Sales.Quantity") == ("Sales", "Quantity")


def test_multiline_expression_and_properties_are_separated():
    text = (
        "table T\n\tmeasure M =\n\t\t\tVAR x = 1\n\t\t\tRETURN x\n\t\tformatString: 0\n"
        "\n\tmeasure N = 2\n\t\tformatString: 0\n"
    )
    nodes, problems = parse_tmdl(text, "t.tmdl")
    assert problems == []
    m, n = nodes[0].kids("measure")
    assert m.expression == "VAR x = 1\nRETURN x"
    assert m.props["formatString"] == "0"
    assert n.expression == "2"


def test_backtick_block_is_read_verbatim():
    text = "table T\n\tmeasure M = ```\n\t\t\t\tline one\n\t\t\t\t\tline two\n\t\t\t```\n\t\tformatString: 0\n"
    nodes, problems = parse_tmdl(text, "t.tmdl")
    assert problems == []
    assert "line two" in nodes[0].kids("measure")[0].expression


@pytest.mark.parametrize(
    "text, fragment",
    [
        ("table T\n    column C\n", "tabs"),
        ("table T\n\tcolumn C\n\t\tdataTyp: string\n", "unknown property"),
        ("table T\n\tcolumn C\n\t\tdataType: text\n", "invalid value"),
        ("table T\n\tcolumn C\n\t\tlineageTag: nope\n", "GUID"),
        ("table T\n\twidget X\n", "cannot parse"),
        ("\t\tcolumn C\n", "unexpected indentation"),
        ("/// orphan description\n", "dangling"),
    ],
)
def test_syntax_errors_are_reported(text: str, fragment: str):
    _, problems = parse_tmdl(text, "t.tmdl")
    assert any(fragment in p.message for p in problems), [p.message for p in problems]


def test_dax_reference_extraction_ignores_strings_and_comments():
    refs = dax_refs("""CALCULATE([Net Sales], 'Open Orders'[Is Past Due] = TRUE(), Product[Family] = "[Not A Ref]") // [nope]""")
    assert refs.unqualified == ["Net Sales"]
    assert ("Open Orders", "Is Past Due") in refs.qualified
    assert ("Product", "Family") in refs.qualified


# ---------------------------------------------------------------- structure
@pytest.mark.parametrize(
    "relative, old, new, rule",
    [
        ("relationships.tmdl", "toColumn: Customer.'Customer Key'", "toColumn: Customer.'Customer Ky'", "Unresolved reference"),
        ("tables/Sales.tmdl", "SUM(Sales[Gross Amount])", "SUM(Sales[Gross Amt])", "Unresolved reference"),
        ("tables/Sales.tmdl", "DIVIDE([Net Sales], [Invoices])", "DIVIDE([Net Sales], [Invoice Count])", "Unresolved reference"),
        ("tables/Sales.tmdl", "Thornvale.PointChange(", "Thornvale.Missing(", "Unresolved reference"),
        ("tables/Date.tmdl", "sortByColumn: 'Month Number'", "sortByColumn: 'Month Nr'", "Unresolved reference"),
        ("roles/Regional Manager.tmdl", "tablePermission Region =", "tablePermission Regions =", "Unresolved reference"),
        ("model.tmdl", "ref table Region\n", "ref table Region\nref table Ghost\n", "Unresolved reference"),
        ("tables/Sales.tmdl", "\t\tmode: import\n", "", "Partition"),
        ("tables/Customer Monthly.tmdl", "measure 'New Customers'", "measure 'Net Sales'", "Duplicate object"),
        ("database.tmdl", "\tcompatibilityLevel: 1702\n", "", "Structure"),
    ],
)
def test_structural_checks_fire(project: Path, relative: str, old: str, new: str, rule: str):
    mutate(project, relative, old, new)
    assert rule in rules(project)


def test_missing_pbism_is_reported(project: Path):
    (project / "Thornvale.SemanticModel" / "definition.pbism").unlink()
    assert "PBIP" in rules(project)


def test_pbism_version_below_tmdl_support_is_reported(project: Path):
    path = project / "Thornvale.SemanticModel" / "definition.pbism"
    path.write_text(path.read_text(encoding="utf-8").replace('"4.0"', '"1.0"'), encoding="utf-8")
    assert "PBIP" in rules(project)


# ---------------------------------------------------------------- official BPA rules
@pytest.mark.parametrize(
    "relative, old, new, rule",
    [
        ("tables/Sales.tmdl", "\t\tformatString: $#,0;-$#,0;$#,0\n\t\tdisplayFolder: Sales\n\t\tlineageTag: 7e5c3c4b", "\t\tdisplayFolder: Sales\n\t\tlineageTag: 7e5c3c4b", "[Formatting] Provide format string for measures"),
        ("tables/Sales.tmdl", "\t/// Discounts granted on invoice lines.\n", "", "[Maintenance] Visible objects with no description"),
        ("tables/Sales.tmdl", "\t\tisHidden\n\t\tformatString: 0\n\t\tlineageTag: " , "\t\tformatString: 0\n\t\tlineageTag: ", "[Formatting] Hide foreign keys"),
        ("tables/Customer.tmdl", "\t\tsummarizeBy: none\n\t\tsourceColumn: credit_limit_usd", "\t\tsummarizeBy: sum\n\t\tsourceColumn: credit_limit_usd", "[Formatting] Do not summarize numeric columns"),
        ("relationships.tmdl", "fromColumn: Sales.'Customer Key'", "crossFilteringBehavior: bothDirections\n\tfromColumn: Sales.'Customer Key'", "[Performance] Avoid excessive bi-directional or many-to-many relationships"),
        ("tables/Date.tmdl", "\tdataCategory: Time\n", "", "[Performance] Date/calendar tables should be marked as a date table"),
        ("tables/Customer.tmdl", "dataType: decimal", "dataType: double", "[Performance] Do not use floating point data types"),
        ("tables/Customer.tmdl", "\t\tsourceColumn: customer_id\n", "", "[Error Prevention] Data columns must have a source column"),
        ("tables/Sales.tmdl", "column 'Customer Key'\n\t\tdataType: int64", "column 'Customer Key'\n\t\tdataType: string", "[Error Prevention] Relationship columns should be of the same data type"),
        ("tables/Sales.tmdl", "partition Sales = m", "partition SalesFacts = m", "[Naming Conventions] Partition name should match table name for single partition tables"),
        ("tables/Customer.tmdl", "\t\tformatString: yyyy-mm-dd\n", "", '[Formatting] Provide format string for "Date" columns'),
        ("tables/Customer.tmdl", "\t\tisKey\n", "", "[Formatting] Mark primary keys"),
        ("tables/Date.tmdl", "\t\tsortByColumn: 'Month Number'\n", "", "[Formatting] Month (as a string) must be sorted"),
        ("tables/Sales.tmdl", "formatString: #,0.0%;-#,0.0%;#,0.0%\n\t\tdisplayFolder: Margin\n\t\tlineageTag: " + "", "formatString: 0%\n\t\tdisplayFolder: Margin\n\t\tlineageTag: ", "[Formatting] Percentages should be formatted with thousands separators and 1 decimal"),
        ("tables/Sales.tmdl", "measure 'Units Shipped' = SUM(Sales[Quantity])\n\t\tformatString: #,0", "measure 'Units Shipped' = SUM(Sales[Quantity])\n\t\tformatString: 0", "[Formatting] Whole numbers should be formatted with thousands separators and no decimals"),
        ("tables/Sales.tmdl", "DIVIDE([Net Sales], [Invoices])", "[Net Sales] / [Invoices]", "[DAX Expressions] Use the DIVIDE function for division"),
        ("tables/Sales.tmdl", "SUM(Sales[Gross Amount])", "SUM([Gross Amount])", "[DAX Expressions] Column references should be fully qualified"),
        ("tables/Sales.tmdl", "DIVIDE([Gross Margin], [Net Sales])", "DIVIDE(Sales[Gross Margin], [Net Sales])", "[DAX Expressions] Measure references should be unqualified"),
        ("model.tmdl", "__PBI_TimeIntelligenceEnabled = 0", "__PBI_TimeIntelligenceEnabled = 1", "[Performance] Remove auto-date table"),
        ("tables/Sales.tmdl", "column 'Gross Amount'\n\t\tdataType: decimal\n\t\tisHidden\n", "column 'Gross Amount'\n\t\tdataType: decimal\n", "[Formatting] Hide fact table columns"),
        ("tables/Sales.tmdl", "measure Discounts = SUM(Sales[Discount Amount])", "measure Discounts = SUM(Sales[Gross Amount])", "[DAX Expressions] No two measures should have the same definition"),
        ("tables/Sales.tmdl", "DIVIDE([Net Sales], [Invoices])", "IFERROR([Net Sales] , 0)", "[DAX Expressions] Avoid using the IFERROR function"),
        ("tables/Sales.tmdl", "measure 'Gross Sales'", "measure 'gross Sales'", "[Formatting] First letter of objects must be capitalized"),
        ("tables/Time Intelligence.tmdl", "calculationItem Current = SELECTEDMEASURE()", "calculationItem Current =", "[Error Prevention] Expression-reliant objects must have an expression"),
    ],
)
def test_bpa_rules_fire(project: Path, relative: str, old: str, new: str, rule: str):
    mutate(project, relative, old, new)
    assert rule in rules(project), rules(project)


def test_every_rule_in_the_registry_has_a_test():
    registered = {r.name for r in tmdl_lint.RULES}
    source = Path(__file__).read_text(encoding="utf-8")
    untested = {name for name in registered if name not in source}
    assert untested == set()


def test_rule_names_match_official_bpa_catalogue():
    official = {
        "[Formatting] Provide format string for measures", "[Maintenance] Visible objects with no description",
        "[Formatting] Hide foreign keys", "[Formatting] Do not summarize numeric columns",
        "[Performance] Avoid excessive bi-directional or many-to-many relationships",
        "[Performance] Date/calendar tables should be marked as a date table",
        "[Performance] Do not use floating point data types", "[Error Prevention] Data columns must have a source column",
        "[Error Prevention] Relationship columns should be of the same data type",
        "[Formatting] Relationship columns should be of integer data type",
        "[Naming Conventions] Partition name should match table name for single partition tables",
        "[Maintenance] Calculation groups with no calculation items", '[Formatting] Provide format string for "Date" columns',
        "[Formatting] Mark primary keys", "[Formatting] Month (as a string) must be sorted",
        "[Formatting] Percentages should be formatted with thousands separators and 1 decimal",
        "[Formatting] Whole numbers should be formatted with thousands separators and no decimals",
        "[DAX Expressions] Use the DIVIDE function for division", "[DAX Expressions] Column references should be fully qualified",
        "[DAX Expressions] Measure references should be unqualified", "[Performance] Remove auto-date table",
        "[Formatting] Hide fact table columns", "[DAX Expressions] No two measures should have the same definition",
        "[DAX Expressions] Avoid using the IFERROR function", "[Formatting] First letter of objects must be capitalized",
        "[Error Prevention] Expression-reliant objects must have an expression", "[Naming Conventions] Trim object names",
    }
    assert {r.name for r in tmdl_lint.RULES} == official
