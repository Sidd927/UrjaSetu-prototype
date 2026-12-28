"""UrjaSetu neighbourhood virtual power plant (final-round product engine).

SIMULATION ONLY. An event is behind-the-meter load substitution: a home's own inverter battery carries the home's own
backed-up circuit for a limited time, so the home imports less. Nothing here exports power, commands a device, sends a
message or contacts a person.

Order of the workflow, one module per step:

    fleet, telemetry   SENSE     who is there, and what is known about each battery (with age, error and gaps)
    forecast           FORECAST  when supply or a transformer will be short
    eligibility        DECIDE    what one home can safely give
    dispatch           DECIDE    which homes, for how long, and why
    safety             DECIDE    independent check of every chosen home; shares no code with the two above
    notifications      ACT       simulated calls, texts and replies
    twin               ACT       simulated batteries, transformers, supply gap, recharge
    settlement         SETTLE    delivered energy against a baseline, losses, credits
    economics          SETTLE    programme cost model with sourced and assumed prices
    events, service    the event life cycle and the API behind the website
"""

VPP_VERSION = "vpp-1.0"
