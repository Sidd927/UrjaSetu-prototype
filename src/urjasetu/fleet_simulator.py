"""Deterministic, seeded household battery fleet simulator.

All values produced here are SYNTHETIC: no public dataset of Indian home-inverter battery telemetry was
found, and none will exist for this project until the bench rig runs. `simulate_fleet_timeseries` shapes SOC
as a diurnal curve. `simulate_fleet_from_outages` is more honest: SOC follows a simple battery energy balance
driven by a supply-outage series, which may be real. The battery response is still modelled, not measured.
"""

from __future__ import annotations

import hashlib

import numpy as np

from urjasetu.schemas import BatteryChemistry, BatteryState, Household

CHEMISTRY_CHOICES = (BatteryChemistry.LEAD_ACID, BatteryChemistry.LITHIUM)


def generate_fleet(n_households: int, seed: int) -> list[Household]:
    """Generate a static, deterministic fleet of n_households for a given seed."""
    rng = np.random.default_rng(seed)
    households: list[Household] = []
    for i in range(n_households):
        capacity = round(float(rng.uniform(1.2, 2.4)), 3)
        age = round(float(rng.uniform(0.5, 6.0)), 2)
        chemistry = CHEMISTRY_CHOICES[int(rng.integers(0, len(CHEMISTRY_CHOICES)))]
        opted_in = bool(rng.uniform() > 0.10)  # ~10% opted out
        households.append(
            Household(
                household_id=f"hh_{i:03d}",
                battery_capacity_kwh=capacity,
                battery_age_years=age,
                chemistry=chemistry,
                opted_in=opted_in,
            )
        )
    return households


def _diurnal_soc_fraction(rng: np.random.Generator, timestep: int, steps_per_day: int) -> float:
    """Shape SOC as a smooth diurnal curve: charges by midday, dips through the evening."""
    phase = (timestep % steps_per_day) / steps_per_day  # 0..1 across one day
    # Peaks near midday (phase ~0.5), troughs overnight/evening.
    base = 0.55 + 0.35 * np.sin(2 * np.pi * (phase - 0.25))
    noise = rng.normal(0, 0.03)
    return float(np.clip(base + noise, 0.05, 0.98))


def battery_params(h: Household, seed: int) -> tuple[float, float, float, float]:
    """Assumed per-home values, not measurements: backed-up load (kW), charge rate (fraction of capacity per hour),
    cut-off SOC and starting SOC."""
    rng = np.random.default_rng(int.from_bytes(hashlib.sha256(f"{seed}:{h.household_id}".encode()).digest()[:4], "big"))
    lead_acid = h.chemistry == BatteryChemistry.LEAD_ACID
    return (
        float(rng.uniform(0.10, 0.35)),
        0.10 if lead_acid else 0.20,
        0.20 if lead_acid else 0.10,
        float(rng.uniform(0.7, 1.0)),
    )


class ClosedLoopFleet:
    """Hourly energy balance: batteries carry the backed-up load through outages and recharge afterwards, and a call
    really drains them.

    Assumed parameters, not measurements: backed-up load 0.10-0.35 kW per home, 85% inverter efficiency, 80%
    charging efficiency, charging at C/10 (lead-acid) or C/5 (lithium), cut-off at 20% / 10% SOC. Reported SOC
    is true SOC plus noise. After a call, a home waits for recharge_hours unless it falls below reserve or is flagged.
    """

    def __init__(
        self,
        households: list[Household],
        zone_of: dict[str, str],
        seed: int,
        recharge_hours: tuple[int, ...] | None = None,
        reserve_fraction: float = 0.5,
        stale_telemetry_rate: float = 0.05,
        low_confidence_rate: float = 0.05,
    ) -> None:
        self.households = households
        self.zone_of = zone_of
        self.seed = seed
        self.recharge_hours = recharge_hours
        self.reserve_fraction = reserve_fraction
        self.stale_telemetry_rate = stale_telemetry_rate
        self.low_confidence_rate = low_confidence_rate
        self.params = {}
        self.true_soc = {}
        for h in households:
            load_kw, charge_rate, cutoff, start_soc = battery_params(h, seed)
            self.params[h.household_id] = (load_kw, charge_rate, cutoff)
            self.true_soc[h.household_id] = start_soc
        self.hold_steps = dict.fromkeys(self.true_soc, 0)

    def step(self, zone_outage: dict[str, bool], report_t: int | None = None, flagged: frozenset[str] | set[str] = frozenset()) -> tuple[list[BatteryState], dict[str, float]]:
        """Advance one hour. Returns telemetry when report_t is given, and the energy each home drew to charge."""
        states: list[BatteryState] = []
        charged: dict[str, float] = {}
        for h in self.households:
            hid = h.household_id
            load_kw, charge_rate, cutoff = self.params[hid]
            outage = bool(zone_outage[self.zone_of[hid]])
            waiting = self.hold_steps[hid] > 1 and self.true_soc[hid] >= self.reserve_fraction and hid not in flagged
            if self.hold_steps[hid] > 0:
                self.hold_steps[hid] -= 1
            if outage:
                self.true_soc[hid] = max(cutoff, self.true_soc[hid] - load_kw / 0.85 / h.battery_capacity_kwh)
            elif not waiting:
                before = self.true_soc[hid]
                self.true_soc[hid] = min(1.0, before + charge_rate * 0.80)
                charged[hid] = (self.true_soc[hid] - before) * h.battery_capacity_kwh / 0.80
            if report_t is None:
                continue
            digest = hashlib.sha256(f"{self.seed}:{report_t}:{hid}".encode()).digest()
            rng = np.random.default_rng(int.from_bytes(digest[:4], "big"))
            is_stale = bool(rng.uniform() < self.stale_telemetry_rate)
            is_low_confidence = bool(rng.uniform() < self.low_confidence_rate)
            states.append(
                BatteryState(
                    household_id=hid,
                    timestep=report_t,
                    soc_fraction=float(np.clip(self.true_soc[hid] + rng.normal(0, 0.02), 0.0, 1.0)),
                    telemetry_age_minutes=float(rng.uniform(40, 180)) if is_stale else float(rng.uniform(0, 15)),
                    telemetry_confidence=float(rng.uniform(0.1, 0.55)) if is_low_confidence else float(rng.uniform(0.75, 1.0)),
                    grid_outage_active=outage,
                )
            )
        return states, charged

    def discharge(self, household: Household, kwh: float, hour: int) -> float:
        """A called home covers kwh of its own load from its battery, down to its cut-off. Returns what it delivered."""
        hid = household.household_id
        _, _, cutoff = self.params[hid]
        delivered = min(kwh, max(self.true_soc[hid] - cutoff, 0.0) * household.battery_capacity_kwh * 0.85)
        self.true_soc[hid] -= delivered / 0.85 / household.battery_capacity_kwh
        if self.recharge_hours:
            self.hold_steps[hid] = min((h - hour - 1) % 24 + 1 for h in self.recharge_hours)
        return delivered


def simulate_fleet_from_outages(
    households: list[Household],
    zone_of: dict[str, str],
    outage_by_step: list[dict[str, bool]],
    seed: int,
    spinup_steps: int = 0,
    stale_telemetry_rate: float = 0.05,
    low_confidence_rate: float = 0.05,
) -> dict[int, list[BatteryState]]:
    """ClosedLoopFleet with no calls. grid_outage_active comes from the outage series. The first spinup_steps hours only
    settle the batteries; returned timesteps start at 0 after them."""
    fleet = ClosedLoopFleet(households, zone_of, seed, stale_telemetry_rate=stale_telemetry_rate, low_confidence_rate=low_confidence_rate)
    result: dict[int, list[BatteryState]] = {}
    for step, zone_outage in enumerate(outage_by_step):
        report_t = step - spinup_steps if step >= spinup_steps else None
        states, _ = fleet.step(zone_outage, report_t)
        if report_t is not None:
            result[report_t] = states
    return result


def simulate_fleet_timeseries(
    households: list[Household],
    n_timesteps: int,
    seed: int,
    steps_per_day: int = 24,
    stale_telemetry_rate: float = 0.05,
    low_confidence_rate: float = 0.05,
    outage_rate: float = 0.01,
) -> dict[int, list[BatteryState]]:
    """Simulate per-timestep telemetry for the fleet.

    Returns a mapping timestep -> list[BatteryState], one entry per household.
    Deterministic for a fixed seed; independent of call order.
    """
    result: dict[int, list[BatteryState]] = {}
    for timestep in range(n_timesteps):
        states: list[BatteryState] = []
        for household in households:
            # Per-(household, timestep) sub-stream keeps determinism independent of
            # household iteration order, process hash seed, and how many timesteps
            # were requested. Python's built-in hash() is randomized per-process for
            # strings, so we derive the sub-seed from a stable digest instead.
            digest = hashlib.sha256(f"{seed}:{timestep}:{household.household_id}".encode()).digest()
            sub_seed = int.from_bytes(digest[:4], "big")
            rng = np.random.default_rng(sub_seed)

            soc = _diurnal_soc_fraction(rng, timestep, steps_per_day)
            is_stale = bool(rng.uniform() < stale_telemetry_rate)
            telemetry_age = float(rng.uniform(40, 180)) if is_stale else float(rng.uniform(0, 15))
            is_low_confidence = bool(rng.uniform() < low_confidence_rate)
            confidence = float(rng.uniform(0.1, 0.55)) if is_low_confidence else float(rng.uniform(0.75, 1.0))
            outage = bool(rng.uniform() < outage_rate)

            states.append(
                BatteryState(
                    household_id=household.household_id,
                    timestep=timestep,
                    soc_fraction=soc,
                    telemetry_age_minutes=telemetry_age,
                    telemetry_confidence=confidence,
                    grid_outage_active=outage,
                )
            )
        result[timestep] = states
    return result
