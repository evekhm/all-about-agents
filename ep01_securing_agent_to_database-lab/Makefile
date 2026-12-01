PYTHON ?= .venv/bin/python
PYTEST ?= .venv/bin/pytest

.PHONY: guide guide-serve help test test-unit test-snippet-sync test-guide destroy-dry-run

help:
	@echo "Targets:"
	@echo "  test               Run all local unit, snippet-sync, and guide tests"
	@echo "  test-unit          Run Phase 1 unit tests (no cloud resources)"
	@echo "  test-snippet-sync  Verify Episode 01 HTML snippets match tested code"
	@echo "  test-guide         Verify Zensical docs site and single-page HTML are in sync"
	@echo "  guide              Rebuild step diagrams, Zensical site, and single-page index.html"
	@echo "  guide-serve        Preview the Zensical lab guide locally"
	@echo "  destroy-dry-run    Preview full lab teardown order (scripts/cleanup.sh --dry-run)"

test:
	$(PYTEST) -q tests

test-unit:
	$(PYTEST) tests/unit

test-snippet-sync:
	$(PYTEST) tests/test_snippet_sync.py

test-guide:
	$(PYTEST) tests/test_guide.py

destroy-dry-run:
	./scripts/cleanup.sh --dry-run

guide:
	$(PYTHON) docs/render_step_images.py
	cd guide && ../.venv/bin/zensical build
	$(PYTHON) docs/build_lab_page.py

guide-serve:
	cd guide && ../.venv/bin/zensical serve
