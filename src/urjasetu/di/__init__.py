"""UrjaSetu Phase 5: di-5.0, an early-warning list for consumer-end supply problems (docs/phase5/05 protocol-v5).

The decision (05 A1): every week an O&M engineer can make a fixed number of extra preventive inspections of the LT
supply serving monitored premises. di-5.0 ranks the premises with no recent evening interruption (the "new problem"
list) and is compared with the best event-history method H* at the same budget.

Two tracks, never mixed:
- Track P: REAL PUBLIC DATA (Prayas ESMI minute-wise voltage). Frozen in 05 Part A and run once, after the owner
  downloads the files. Until then no real-data result exists.
- Track S: SYNTHETIC known-truth worlds (types I, N, G, IW). Every parameter is ASSUMED. A Track S result says only
  that the method behaves as designed on synthetic known truth; it is never an accuracy figure.

HONESTY NOTES
- Nothing here contacts a utility, a device or a person. No inspection is issued, simulated as completed or claimed:
  every recommendation is PROPOSED.
- ESMI locations are consumer premises, not distribution transformers or feeders. ESMI has no asset mapping, no
  load and no cause of an interruption; nothing here infers any of them.
- Synthetic location keys are SYN-<seed>-<nnn>. ESMI location names stay in git-ignored run directories.
"""

DI_ENGINE_VERSION = "di-5.0"
PROTOCOL_VERSION = "protocol-v5"
WORLD_VERSION = "world-v5.0"
SYNTHETIC_LABEL = ("SYNTHETIC - known-truth world, every parameter ASSUMED; not ESMI or utility data, no inspection "
                   "issued")
REAL_LABEL = ("REAL PUBLIC DATA - Prayas ESMI minute-wise voltage at monitored consumer premises (doi:10.7910/DVN/"
              "CLLZZM v2.0); labels DERIVED FROM REAL PUBLIC DATA; not DT or feeder data; no inspection issued")
ACTION_STATUS = {"recommendation": "PROPOSED", "simulated_action": "none", "authorised_action": "none",
                 "completed_field_action": "none"}
# Modules whose code can change a di-5.0 result (the CLI, API and report are excluded). The fingerprint also covers
# urjasetu/outage_risk.py (location-name normalisation) and urjasetu/grid_stress.py (IEX stress flags).
ENGINE_MODULES5 = ("__init__.py", "config.py", "seeds.py", "minutes.py", "esmi.py", "synth.py", "features.py",
                   "methods.py", "evaluate.py", "ledger.py", "experiment.py", "gate.py")
