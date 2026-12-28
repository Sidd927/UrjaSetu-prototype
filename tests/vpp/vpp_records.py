"""One valid home. Tests change one field at a time."""

from __future__ import annotations

from urjasetu.vpp.config import Chemistry, Route, Sensing
from urjasetu.vpp.contracts import HomeRecord

GOOD = HomeRecord(
    household_id="T01-H001",
    transformer=0,
    neighbourhood="N1",
    feeder="F1",
    chemistry=Chemistry.TUBULAR,
    nominal_kwh=1.8,
    inverter_kw=0.756,
    circuit_rating_kw=1.24,
    route=Route.PLUG,
    sensing=Sensing.MONITOR,
    enrolled=True,
    opted_out=False,
    medical=False,
    available=True,
    reserve_pref=0.5,
    essential_kw=0.08,
    language="hi",
    backed_profile_kw=(0.20,) * 96,
    backed_error=0.15,
    soc=0.98,
    soc_sigma=0.05,
    soh=0.90,
    temp_c=34.0,
    fault=False,
    reading_age_min=5.0,
    quality=0.9,
    on_outage=False,
    minutes_since_outage=None,
    outage_risk=0.02,
    events_today=0,
    events_7d=0,
    events_365d=0,
    consecutive_days=0,
    days_since_event=None,
    efc_today=0.0,
)
