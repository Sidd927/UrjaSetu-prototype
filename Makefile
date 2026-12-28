# UrjaSetu developer and demo commands. SIMULATION ONLY: no real devices are controlled. See RUNNING.md.
PY ?= $(shell command -v python3.12 || command -v python3.11 || command -v python3)
VENV := .venv
BIN := $(VENV)/bin
PORT ?= 8000

.PHONY: setup doctor test lint typecheck check web-install build web-test web-lint e2e serve demo lab-run benchmark suite flex-calibrate flex-dev flex-holdout flex-demo flex2-calibrate flex2-dev flex2-holdout flex2-demo flex3-diagnose flex3-dev flex3-limiters flex3-holdout flex4-calibrate flex4-dev flex4-holdout flex4-demo flex4-screenshots di-calibrate di-dev di-holdout di-demo di-esmi-audit di-esmi-confirm di-screenshots inv-demo inv-screenshots vpp-screenshots submission clean

setup:            ## venv + pinned Python dependencies (runtime and dev tools), then a dependency check
	$(PY) -m venv $(VENV)
	$(BIN)/pip install --upgrade pip
	$(BIN)/pip install -r requirements-dev.txt -c constraints.txt
	$(BIN)/pip install -e . --no-deps
	@$(MAKE) --no-print-directory doctor

doctor:           ## check the native libraries the pipeline needs
	@$(BIN)/python -c "import lightgbm, pandapower; print('ok: lightgbm', lightgbm.__version__, '/ pandapower', pandapower.__version__)" \
	  || (echo "LightGBM could not load. On macOS run: brew install libomp" && exit 1)

test:             ## Python test suite (both engines)
	$(BIN)/pytest

lint:
	$(BIN)/ruff check src tests scripts

typecheck:
	$(BIN)/mypy

check: lint typecheck test   ## everything CI runs for Python

web-install:      ## npm ci for the web app and the operator console
	cd web && npm ci
	cd console && npm ci

build:            ## production builds served by the unified server
	cd web && npm run build
	cd console && npm run build

web-test:         ## frontend unit tests (web app and console)
	cd web && npm test
	cd console && npm test

web-lint:         ## oxlint for the web app and the console
	cd web && npm run lint
	cd console && npm run lint

e2e:              ## browser end-to-end + accessibility tests against a real server (needs `make build`)
	cd web && npx playwright test

serve:            ## landing page, simulator, operator console and both APIs on http://127.0.0.1:$(PORT)
	$(BIN)/python scripts/run_api.py --port $(PORT)

demo:             ## real-data pipeline in the terminal (falls back to synthetic data)
	$(BIN)/python scripts/run_demo.py

lab-run:          ## one paired scenario-lab run -> new dir runs/<run_id>/<UTC>-<hex>/ (PRESET=normal)
	$(BIN)/urjasetu run --preset $${PRESET:-normal}

benchmark:        ## seeded scenario-lab benchmark across all presets -> new dir runs/benchmarks/<UTC>-<hex>/ (never docs/)
	$(BIN)/urjasetu benchmark --seeds $${SEEDS:-10}

suite:            ## every lab preset once, expected behaviour + invariants -> new dir runs/suites/<UTC>-<hex>/
	$(BIN)/urjasetu suite

flex-calibrate:   ## LEGACY flex lab v1 (frozen): synthetic context statistics vs MSLDC Sep-2026 targets, JSON on stdout
	$(BIN)/python -m urjasetu.flex.cli calibrate

flex-dev:         ## LEGACY flex lab v1 (frozen): paired experiment, all scenarios, dev seeds 910001-910020 -> new dir runs/flex/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex.cli experiment --seeds dev --all --tag dev

flex-holdout:     ## LEGACY flex lab v1 (frozen; its holdout already ran once, see docs/prototype/08): seeds 920001- -> runs/flex/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex.cli experiment --seeds holdout --all --tag holdout

flex-demo:        ## LEGACY flex lab v1 (frozen): one-seed paired bundle as JSON on stdout
	$(BIN)/python -m urjasetu.flex.cli demo --seed $${SEED:-910001}

flex2-calibrate:  ## flex v2: deterministic context calibration (seeds 941001-, check 942001-) -> new dir runs/flex2/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex2.cli calibrate

flex2-dev:        ## flex v2: full development suite, dev seeds 943001- (about 6 min on 8 workers) -> new dir runs/flex2/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex2.cli suite --seeds dev --tag dev

flex2-holdout:    ## flex v2: protocol-v2 holdout, run ONCE from the clean frozen commit (seeds 949001-) -> new dir runs/flex2/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex2.cli suite --seeds holdout --confirm-holdout --tag holdout

flex2-demo:       ## flex v2: one-seed advisory-first bundle (the /flex page's data) as JSON on stdout
	$(BIN)/python -m urjasetu.flex2.cli demo --seed $${SEED:-943001}

flex3-diagnose:   ## Phase 3: diagnosis of the frozen v2 advisory (seeds 951001-951040, about 1 min) -> new dir runs/flex3/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex3.cli diagnose

flex3-dev:        ## Phase 3: protocol-v3 suite on development seeds 952001-952040 (about 6 min, 8 workers) -> new dir runs/flex3/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex3.cli dev

flex3-limiters:   ## Phase 3: why G-5(b) fails, one limiter lifted at a time (dev seeds 952001-952040, about 3 min) -> new dir runs/flex3/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex3.cli limiters

flex3-holdout:    ## Phase 3: protocol-v3 holdout, ONCE, from the clean registered commit (seeds 959001-) -> new dir runs/flex3/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex3.cli holdout --confirm-holdout

flex4-calibrate:  ## Phase 4: world calibration of rho_med, no-action outcomes only (seeds 960001-960010) -> new dir runs/flex4/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex4.cli calibrate

flex4-dev:        ## Phase 4: protocol-v4 matrix on development seeds 961001-961040 -> new dir runs/flex4/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex4.cli dev

flex4-holdout:    ## Phase 4: protocol-v4 holdout, ONCE, from the clean registered commit (seeds 969001-969060) -> new dir runs/flex4/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex4.cli holdout --confirm-holdout

flex4-demo:       ## Phase 4: the /watchlist report for one demonstration subdivision (SEED=965001-965010) -> new dir runs/flex4/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.flex4.cli demo --seed $${SEED:-965001}

flex4-screenshots: ## Phase 4: /watchlist screenshots, index and ZIP -> deliverables/phase4/ (needs `make serve` running)
	cd web && node scripts/render-watchlist.mjs --base http://127.0.0.1:$(PORT)

di-calibrate:     ## Phase 5: base-hazard check on SYNTHETIC calibration worlds, decision-time sets and labels only (seeds 970001-970010) -> new dir runs/di/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.di.cli calibrate

di-dev:           ## Phase 5: protocol-v5 Track S on SYNTHETIC development worlds (seeds 971001-971040) -> new dir runs/di/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.di.cli dev

di-holdout:       ## Phase 5: protocol-v5 Track S holdout, ONCE, from the clean registered commit (seeds 979001-979060) -> new dir runs/di/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.di.cli holdout --confirm-holdout

di-demo:          ## Phase 5: the /earlywarning workbench report for one SYNTHETIC demonstration world (SEED=975001-975004) -> new dir runs/di/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.di.cli demo --seed $${SEED:-975001}

di-esmi-audit:    ## Phase 5 Track P: identity, layout, quality and quality-gate audit of the owner-downloaded ESMI v2.0 files in dataverse_files/ (computes no result) -> new dir runs/di-esmi-audit/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.di.cli esmi-audit --dataset-version 2.0

di-esmi-confirm:  ## Phase 5 Track P: the ONE confirmatory ESMI run (di-5.0.1 point-in-time path, docs/phase5/05 Part C), from the clean registered commit, after di-esmi-audit -> new dir runs/di-track-p/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.di.cli esmi-confirm --confirm-track-p

di-screenshots:   ## Phase 5: /earlywarning screenshots, index and ZIP -> deliverables/phase5/ (needs `make serve` running)
	cd web && node scripts/render-earlywarning.mjs --base http://127.0.0.1:$(PORT)

inv-demo:         ## Workbench: the default investigation report for the SYNTHETIC fixture (AS_OF=2025-06-30 LOOKBACK=28 BUDGET=3) -> new dir runs/investigate/<UTC>-<hex>/
	$(BIN)/python -m urjasetu.investigate.cli demo --as-of $${AS_OF:-2025-06-30} --lookback $${LOOKBACK:-28} --budget $${BUDGET:-3}

inv-screenshots:  ## Workbench: /, /workbench and /research screenshots, index and ZIP -> deliverables/workbench/ (needs `make serve` running)
	cd web && node scripts/render-workbench.mjs --base http://127.0.0.1:$(PORT)

vpp-screenshots:  ## Virtual power plant: one SIMULATED evening from forecast to report, index and ZIP -> deliverables/vpp/ (needs `make serve` running)
	cd web && node scripts/render-vpp.mjs --base http://127.0.0.1:$(PORT)

submission:       ## Phase 2 deck PDF, screenshot ZIP + index, architecture SVG/PNG/PDF -> deliverables/phase2-v2/ (needs `make serve` running; ARGS=--copy-to-docs also refreshes docs/prototype/)
	cd web && node scripts/render-submission.mjs --base http://127.0.0.1:$(PORT) $(ARGS)

clean:
	rm -rf runs out .pytest_cache .mypy_cache .ruff_cache .hypothesis web/dist console/dist
