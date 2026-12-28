"""UrjaSetu Phase 3: transformer-targeted advisory viability (SIMULATION on SYNTHETIC inputs).

Phase 3 asks one question: can advice aimed only at the distribution transformers (DTs) forecast to approach their
protection limits avoid physical overload trips, without the household harm that failed the broad v2 advisory on weak
DTs (docs/prototype/08 Part II, H7)? It also prices that answer against the alternative of doing nothing on the
household side at all (operator decision support).

The frozen v1 (``urjasetu.flex``, fingerprint 1a7692718da31eec) and v2 (``urjasetu.flex2``, fingerprint
b7b2498206a6416b) packages are imported read-only. None of their files are modified, and the tests recompute both
fingerprints. Utility shedding stays exogenous (fixed roster or clock slots): no quota response exists in flex-3.0.
"""

FLEX3_ENGINE_VERSION = "flex-3.0"
PROTOCOL_VERSION = "protocol-v3"
GATE_VERSION = "gate-v3"
DIAGNOSTIC_VERSION = "diagnostic-v3"
SIMULATION_LABEL = ("SIMULATED - synthetic households and transformers, simulated messages; no real household, "
                    "SMS/IVR, utility or device was contacted")
