"""UrjaSetu flex lab v2: advisory-first neighbourhood flexibility (SIMULATION on SYNTHETIC inputs).

v2 rebuilds the advisory mechanism causally (reach -> delivery -> understanding -> engagement -> action), separates
demand curtailment (arm A) from critical-load-first backup guidance (arm B), and makes the utility shedding rule an
explicit, visible regime (fixed roster by default; quota credit only as a labelled hypothesis). The frozen v1 lab
(``urjasetu.flex``, flex-1.0) is reused read-only for the system context, the synthetic world and the gated
coordinated-charging comparator; none of its files are modified. See docs/prototype/15 and 03 Part II.
"""

FLEX2_ENGINE_VERSION = "flex-2.0"
ADVISORY_MODEL_VERSION = "advisory-v2"
SHEDDING_MODEL_VERSION = "shedding-regimes-v2"
ECON_VERSION = "flex-econ-1.1"
PROTOCOL_VERSION = "protocol-v2"
SIMULATION_LABEL = ("SIMULATED - synthetic households, calibrated synthetic system context, simulated messages; "
                    "no real household, SMS/IVR, utility or device was contacted")
