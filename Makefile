.PHONY: setup generate build export lint test reconcile kpis assets all clean

PYTHON ?= python
DBT ?= dbt

setup:
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r requirements.txt

generate:
	$(PYTHON) data_gen/generate.py --seed 42 --output-dir seeds

build:
	$(DBT) build --profiles-dir . --target duckdb

export:
	$(PYTHON) scripts/export_marts.py --warehouse thornvale.duckdb --output-dir data/exports

lint:
	$(PYTHON) scripts/tmdl_lint.py powerbi/Thornvale.SemanticModel/definition

test:
	$(PYTHON) -m pytest -q tests_py

reconcile:
	$(PYTHON) scripts/reconcile_measures.py --warehouse thornvale.duckdb --output docs/expected_measure_totals.json

kpis:
	$(PYTHON) scripts/kpis.py --warehouse thornvale.duckdb --manifest target/manifest.json --output docs/kpis.json

assets:
	$(PYTHON) scripts/render_readme_assets.py --kpis docs/kpis.json --output-dir docs/assets

all: generate build export lint test reconcile kpis assets

clean:
	rm -rf target logs dbt_packages thornvale.duckdb thornvale.duckdb.wal seeds/*.csv data/exports/*.parquet
