"""UrjaSetu Phase 4: renewable-gap-aware distribution-transformer stress prioritisation (SIMULATION, SYNTHETIC world).

One seed is one synthetic urban subdivision: 120 distribution transformers (DTs) on six 11 kV feeders, with MSEDCL
urban LT distribution boxes (per-circuit, per-phase MCCBs and incoming gG fuses), a calibrated synthetic system
context (the frozen v1 generator with the v2 calibration, imported read-only) and a synthetic shedding roster.

The question (docs/phase4/02 Part A): does a gap-aware watch-list, followed by the same field rule and budget as every
comparator, avoid more customer-interruption hours inside renewable-gap windows than simple transparent methods?

Nothing here contacts a utility, device or person. Asset IDs are synthetic. No result is a field result.
"""

FLEX4_ENGINE_VERSION = "flex-4.0"
PROTOCOL_VERSION = "protocol-v4"
GATE_VERSION = "gate-v4"
WORLD_VERSION = "world-v4.0"
SIMULATION_LABEL = ("SIMULATED - synthetic subdivision, synthetic loads and calibrated synthetic system context; "
                    "not MSEDCL data, not integrated with any utility system, no work order issued")
# Modules whose code can change a flex-4.0 result (the CLI, API and report are excluded).
ENGINE_MODULES4 = ("__init__.py", "config.py", "seeds.py", "world.py", "protection.py", "data.py", "ranking.py",
                   "actions.py", "metrics.py", "experiment.py", "gate.py")
