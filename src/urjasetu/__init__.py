"""UrjaSetu: can the inverter batteries already in homes make a stressed neighbourhood feeder more reliable?

Two engines, one question:

- the real-data pipeline (modules in this package): real Pune load, outages, weather and IEX prices when prepared,
  a quantile load forecast, an outage-risk model, safety-constrained dispatch, a closed-loop reliability study and an
  unbalanced power-flow feeder twin on an assumed network;
- the scenario lab (``urjasetu.lab``): controlled, paired stress tests on a synthetic feeder with fault injection,
  an independent safety gate, a reliability ledger and economics.

Everything is a SIMULATION. No module talks to real hardware, performs grid export, or claims field-validated results.
"""

__version__ = "0.2.0"
