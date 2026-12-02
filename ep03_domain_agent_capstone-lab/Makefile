VENV := .venv
PY := $(VENV)/bin/python
PYTEST := $(VENV)/bin/pytest
ZENSICAL := $(VENV)/bin/zensical

.PHONY: venv up down test-unit test-rls test-guide test-all scorecard scorecard-matrix scorecard-vertex evals evals-drift guide clean

venv:
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -e ".[dev]"

up:
	docker compose up -d --wait

down:
	docker compose down -v

test-unit:
	$(PYTEST) -v tests/unit tests/test_snippet_sync.py

test-rls:
	$(PYTEST) -v tests/integration

test-guide:
	$(PYTEST) -v tests/test_guide.py

test-all: test-unit test-guide

scorecard:
	$(PY) -m evals.probes --profile $(or $(PROFILE),full)

scorecard-matrix:
	$(PY) -m evals.probes --matrix

scorecard-vertex:
	LLM_MODE=vertex $(PY) -m evals.probes --profile $(or $(PROFILE),full)

evals:
	$(PY) -m evals.pass_k_eval

evals-drift:
	$(PY) -m evals.pass_k_eval --inject-drift

guide:
	cd guide && ../$(ZENSICAL) build
	$(PY) docs/build_lab_page.py

clean:
	rm -rf .pytest_cache guide/site guide/.cache __pycache__
