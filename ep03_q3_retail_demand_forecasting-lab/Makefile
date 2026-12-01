PYTHON ?= .venv/bin/python
PYTEST ?= .venv/bin/pytest

.PHONY: help venv notebook test

help:
	@echo "Episode 03 Q3 Forecasting Notebook targets:"
	@echo "  venv      Create .venv and install dependencies"
	@echo "  notebook  Generate retail_demand_forecasting_lab.ipynb"
	@echo "  test      Run pytest verification suite (fixed seeds)"

venv:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -e ".[dev]"

notebook:
	$(PYTHON) scripts/build_notebook.py

test:
	$(PYTEST) -v tests
