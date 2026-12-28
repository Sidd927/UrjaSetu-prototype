"""UrjaSetu flex lab: renewable-gap-aware coordination of household inverter charging (SIMULATION ONLY).

A separate engine from the fingerprinted scenario lab (``urjasetu.lab``), so the historical v1/v2 benchmarks, run
identities and regression tiers are untouched. Everything here is SIMULATED on SYNTHETIC inputs; the system context is
calibrated to published monthly summary statistics (MSLDC, September 2026) and is not a reproduction of any real trace.
No household, inverter, transformer or utility is contacted or controlled. The "OEM adapter" is a simulator.
"""

FLEX_ENGINE_VERSION = "flex-1.0"
SIMULATION_LABEL = "SIMULATED · SYNTHETIC inputs calibrated to published summary statistics · not field data"
