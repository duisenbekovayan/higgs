PY ?= python3
SUITE ?= cases
OUT ?= runs/latest

.PHONY: help install test fixture-score suite single diff viewer clean

help:
	@echo "Common targets:"
	@echo "  make install         install Python deps"
	@echo "  make test            run pytest (offline; no API calls)"
	@echo "  make fixture-score   replay committed fixture traces and score them"
	@echo "  make suite           run the full suite against the live agent"
	@echo "  make single CASE=... run a single case against the live agent"
	@echo "  make diff A=... B=... produce a regression diff between two runs"

install:
	$(PY) -m pip install -r requirements.txt

test:
	DRLEVAL_OFFLINE_JUDGE=1 $(PY) -m pytest -q

fixture-score:
	DRLEVAL_OFFLINE_JUDGE=1 $(PY) -m drleval.cli score \
	    --suite $(SUITE) \
	    --traces fixtures/traces \
	    --out fixtures/runs/latest

suite:
	$(PY) -m drleval.cli run --suite $(SUITE) --out $(OUT) --concurrency 4

single:
	$(PY) -m drleval.cli run --suite $(SUITE) --case $(CASE) --out $(OUT)

diff:
	$(PY) -m drleval.cli diff --a $(A) --b $(B)

clean:
	rm -rf runs __pycache__ .pytest_cache
	find . -type d -name __pycache__ -exec rm -rf {} +
