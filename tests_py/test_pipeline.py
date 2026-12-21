"""Pipeline-level checks: generator determinism, PBIP files, exports, reconciliation and the story."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "data_gen"))
sys.path.insert(0, str(ROOT / "scripts"))

import generate  # noqa: E402
import reconcile_measures  # noqa: E402
import tmdl_lint  # noqa: E402

WAREHOUSE = ROOT / "thornvale.duckdb"
KPIS = ROOT / "docs" / "kpis.json"
needs_build = pytest.mark.skipif(not WAREHOUSE.exists(), reason="run `dbt build` first")


def digest(folder: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(folder.glob("*.csv")):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()


def test_generator_is_deterministic(tmp_path: Path):
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    generate.generate(42, a)
    generate.generate(42, b)
    generate.generate(7, c)
    assert digest(a) == digest(b)
    assert digest(a) != digest(c)


def test_generator_embeds_the_story(tmp_path: Path):
    generate.generate(42, tmp_path)
    assignments = (tmp_path / "supplier_assignments.csv").read_text(encoding="utf-8")
    assert "Northfrost Insulation Co." in assignments and "Glacierline Materials,2026-09-01" in assignments
    assert (tmp_path / "invoices.csv").read_text(encoding="utf-8").count("\n") > 20_000


def test_pbip_project_files_exist_and_point_at_each_other():
    project = ROOT / "powerbi"
    pbip = json.loads((project / "Thornvale.pbip").read_text(encoding="utf-8"))
    assert (project / pbip["artifacts"][0]["report"]["path"]).is_dir()
    pbir = json.loads((project / "Thornvale.Report" / "definition.pbir").read_text(encoding="utf-8"))
    assert (project / "Thornvale.Report" / pbir["datasetReference"]["byPath"]["path"]).resolve().is_dir()
    pbism = json.loads((project / "Thornvale.SemanticModel" / "definition.pbism").read_text(encoding="utf-8"))
    assert float(pbism["version"]) >= 4.0


def test_every_partition_reads_an_exported_mart():
    from export_marts import MARTS

    model = tmdl_lint.load_model(ROOT / "powerbi" / "Thornvale.SemanticModel" / "definition")
    sources = " ".join(p.props.get("source", "") for t in model.tables.values() for p in t.kids("partition"))
    for mart in MARTS:
        assert f"\\{mart}.parquet" in sources, f"no partition reads {mart}"


def test_reconcile_measure_list_matches_the_model():
    model = tmdl_lint.load_model(ROOT / "powerbi" / "Thornvale.SemanticModel" / "definition")
    in_model = set(model.all_measures())
    assert set(reconcile_measures.MEASURES) <= in_model
    assert in_model == set(reconcile_measures.MEASURES)


def test_compare_detects_mismatches():
    report = {"measures": {"Net Sales": {"value": 100.0, "kind": "money"}, "Invoices": {"value": 5, "kind": "count"}}}
    assert reconcile_measures.compare(report, {"Net Sales": 100.004, "Invoices": 5}) == []
    problems = reconcile_measures.compare(report, {"Net Sales": 101.0})
    assert len(problems) == 2


@needs_build
def test_exports_round_trip(tmp_path: Path):
    import duckdb
    import export_marts

    counts = export_marts.export(WAREHOUSE, tmp_path)
    assert set(counts) == set(export_marts.MARTS)
    con = duckdb.connect()
    for mart, n in counts.items():
        assert con.execute(f"select count(*) from read_parquet('{(tmp_path / (mart + '.parquet')).as_posix()}')").fetchone()[0] == n


@needs_build
def test_expected_totals_are_internally_consistent():
    import duckdb

    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    values, _ = reconcile_measures.compute(con)
    assert values["Net Sales"] == pytest.approx(values["Invoiced Sales"] - values["Returns"], abs=0.01)
    assert values["Gross Margin"] == pytest.approx(values["Net Sales"] - values["Cost of Goods"], abs=0.01)
    assert values["Gross Margin %"] == pytest.approx(values["Gross Margin"] / values["Net Sales"])
    assert set(values) == set(reconcile_measures.MEASURES)


@pytest.mark.skipif(not KPIS.exists(), reason="run scripts/kpis.py first")
def test_story_is_in_kpis_json():
    story = json.loads(KPIS.read_text(encoding="utf-8"))["story"]
    assert round(story["margin_change_pp"], 1) == -3.1
    assert story["family"] == "Cold-Chain Packaging" and story["region"] == "Southwest"
    assert story["segment_return_rate_last"] > 10 * story["segment_return_rate_prior"]
    assert abs(story["rest_margin_change_pp"]) < 0.5
    assert abs(story["segment_effect_pp"]) > 2.8
