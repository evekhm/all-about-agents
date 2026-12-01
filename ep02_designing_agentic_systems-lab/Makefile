PYTHON ?= .venv/bin/python
PYTEST ?= .venv/bin/pytest

.PHONY: help venv up down logs test-unit test-snippet-sync test-guide test-chaos scorecard evals rollout guide guide-serve

help:
	@echo "Episode 02 Chaos Lab targets:"
	@echo "  venv               Create .venv and install dependencies"
	@echo "  up                 Start local Docker Compose stack (Pub/Sub, Postgres, Git/PR, Sandbox)"
	@echo "  down               Stop and remove Docker Compose stack and volumes"
	@echo "  test-unit          Run unit tests (no Docker required)"
	@echo "  test-snippet-sync  Verify Episode 02 #appendix-adk matches workflow.py"
	@echo "  test-guide         Verify guide pages, nav, images, and single-page HTML"
	@echo "  test-chaos         Run Docker chaos suite (TIME_SCALE=0.05)"
	@echo "  scorecard          Run machine-readable chaos scorecard (PROFILE=naive|full)"
	@echo "  evals              Run 20+ golden-set replay (pass@1 and pass@3)"
	@echo "  rollout            Run autonomy-tier promotion/demotion simulator"
	@echo "  guide              Build Zensical docs site and single-page index.html"
	@echo "  guide-serve        Serve Zensical docs site locally"

venv:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -e ".[dev]"

up:
	docker compose up -d --build

down:
	docker compose down -v

logs:
	docker compose logs -f

test-unit:
	$(PYTEST) -v tests/unit

test-snippet-sync:
	$(PYTEST) -v tests/test_snippet_sync.py

test-guide:
	$(PYTEST) -v tests/test_guide.py

test-chaos:
	TIME_SCALE=0.05 $(PYTEST) -v tests/chaos

scorecard:
	$(PYTHON) -m chaos.scenarios --profile $(or $(PROFILE),full)

evals:
	$(PYTHON) -m chaos.replay_eval

rollout:
	$(PYTHON) -m chaos.rollout_sim

guide:
	cd guide && ../.venv/bin/zensical build
	$(PYTHON) docs/build_lab_page.py

guide-serve:
	cd guide && ../.venv/bin/zensical serve
