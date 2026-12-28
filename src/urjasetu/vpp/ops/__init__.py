"""What the product adds around the registered engine: the grid check, the state of each home, the accounts, the evenings.

The planner, the simulator and the 38 safety rules are the ones that the registered experiment VPP-1 tested, unchanged. Code
here may hold a home back, explain or add up. It never adds a home and never loosens a limit. The experiment did not use
it, so the experiment says nothing about it (docs/vpp/PHASE_CONSTRAINTS_AND_GRID_VALIDATION.md).
"""

PRODUCT_VERSION = "vpp-1.1"  # the product: engine vpp-1.0 plus this package
# The evening the demonstration opens with, the typical one, and the one that went worst. Both were chosen by the rules of
# docs/vpp/SCENARIO_PROTOCOL.md; tests/vpp/test_vpp_evenings.py keeps them equal to docs/vpp/results/demo_evenings.json.
DEFAULT_SEED = 987071
ADVERSE_SEED = 987002
