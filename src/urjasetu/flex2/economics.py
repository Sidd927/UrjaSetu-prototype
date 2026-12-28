"""flex-econ-1.1: separated perspectives and correctly attributed unit costs (ASSUMPTION-driven; docs/prototype/10).

Correction of flex-econ-1.0 (kept frozen as buggy legacy): 1.0 charged the OEM fee to every participant of any
non-advisory arm (``device_arm = arm != "advisory"``), so in the hybrid arm SMS-only homes paid an OEM fee. 1.1 counts
populations separately and charges the OEM fee only to device-enrolled homes in an arm that actually uses device
control; messaging is charged per simulated message sent, by channel.

Perspectives (never summed twice): DISCOM cash, household cash, programme/operator cost, societal (resource-cost and
reliability value; transfers such as bill savings vs lost DISCOM revenue, or a DFPO credit, cancel and are excluded).
Every price is an ASSUMPTION or a cited planning value - none is a quotation or an offer.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from . import ECON_VERSION

DEVICE_CONTROL_ARMS = frozenset({"coordinated"})


class EconAssumptions11(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dfpo_inr_per_kw_yr: float = Field(2000.0, description="MERC DF/DSM Regs 2024 +/-Rs 0.20 cr/MW (R-R-001); a "
                                      "transfer that counts only if the DISCOM adopts and verifies advisory DR (KT-4)")
    evening_price_inr_kwh: float = Field(10.0, description="Indicative evening purchase price (A-10)")
    offpeak_price_inr_kwh: float = Field(4.0, description="Purchase price when rebound energy returns (ASSUMPTION)")
    residential_tariff_inr_kwh: float = Field(7.0, description="Average residential energy charge, range 4-12 "
                                              "(ASSUMPTION; verify against the MERC tariff order)")
    voll_inr_kwh: float = Field(60.0, description="Value of lost load, lab default (A-08); external range Rs 124-140")
    stressed_months_per_year: float = Field(4.0, description="Months a year like the simulated month (ASSUMPTION)")
    platform_inr_per_home_yr: float = Field(100.0, description="Cloud, M&V, support per programme home (ASSUMPTION)")
    oem_fee_inr_per_device_yr: float = Field(60.0, description="OEM API / cloud access per device-enrolled home "
                                             "(ASSUMPTION; no OEM agreement exists)")
    sms_inr_per_message: float = Field(0.20, description="Bulk SMS unit cost (ASSUMPTION)")
    ivr_inr_per_call: float = Field(1.00, description="Outbound IVR call incl. one retry (ASSUMPTION)")
    device_capex_inr: float = Field(0.0, description="No hardware is added (already-connected inverters only)")


def population_counts(arm: str, homes_messaged: float, homes_device_enrolled: float, device_control_users: float,
                      sms_sent: float, ivr_sent: float, delivered: float) -> dict[str, float]:
    """Distinct fee units. SMS/IVR-only homes are messaged homes that are not device-enrolled *in this arm*."""
    device = homes_device_enrolled if arm in DEVICE_CONTROL_ARMS else 0.0
    return {"programme_homes": homes_messaged + (device if homes_messaged == 0 else 0.0),
            "sms_ivr_only_homes": homes_messaged, "device_enrolled_homes": device,
            "device_control_users": device_control_users if arm in DEVICE_CONTROL_ARMS else 0.0,
            "sms_sent": sms_sent, "ivr_calls": ivr_sent, "messages_delivered": delivered}


def evaluate11(arm: str, counts: dict[str, float], curtailed_kwh: float, rebound_kwh: float, kw_reduction: float,
               critical_kwh_improvement: float, advice_days: float, a: EconAssumptions11 | None = None
               ) -> dict[str, Any]:
    """Annual economics for the simulated group (all inputs are per simulated month for the whole group)."""
    a = a or EconAssumptions11()
    m = a.stressed_months_per_year
    net_kwh = (curtailed_kwh - rebound_kwh) * m
    avoided_purchase = (curtailed_kwh * a.evening_price_inr_kwh - rebound_kwh * a.offpeak_price_inr_kwh) * m
    bill_saving = net_kwh * a.residential_tariff_inr_kwh
    dfpo = max(kw_reduction, 0.0) * a.dfpo_inr_per_kw_yr
    discom = {"avoided_purchase": avoided_purchase, "lost_retail_revenue": -bill_saving,
              "dfpo_credit_if_counted": dfpo}
    household = {"bill_saving": bill_saving, "comfort_cost": None}
    costs = {
        "platform": a.platform_inr_per_home_yr * counts["programme_homes"],
        "messaging": (counts["sms_sent"] * a.sms_inr_per_message + counts["ivr_calls"] * a.ivr_inr_per_call) * m,
        "oem_fee": a.oem_fee_inr_per_device_yr * counts["device_enrolled_homes"],
        "device_capex_annualised": a.device_capex_inr / 5.0 * counts["device_enrolled_homes"],
    }
    total_cost = sum(costs.values())
    reliability = max(critical_kwh_improvement, 0.0) * m * a.voll_inr_kwh
    societal = {"resource_cost_saving": avoided_purchase, "reliability_voll": reliability,
                "programme_cost": -total_cost}
    discom_net_without_dfpo = avoided_purchase - bill_saving - total_cost
    events = advice_days * m
    return {
        "version": ECON_VERSION, "arm": arm, "per": "simulated group per year", "counts": counts,
        "discom": discom, "household": household, "programme_costs": costs, "programme_cost_total": total_cost,
        "societal": societal, "societal_net": avoided_purchase + reliability - total_cost,
        "discom_net_if_discom_pays_programme_without_dfpo": discom_net_without_dfpo,
        "discom_net_if_discom_pays_programme_with_dfpo": discom_net_without_dfpo + dfpo,
        "cost_per_event": total_cost / events if events > 0 else None,
        "cost_per_programme_home": total_cost / counts["programme_homes"] if counts["programme_homes"] > 0 else None,
        "cost_per_kw": total_cost / kw_reduction if kw_reduction > 1e-9 else None,
        "assumptions": a.model_dump(),
        "transfers_excluded_from_societal": ["bill_saving vs lost_retail_revenue", "dfpo_credit_if_counted"],
        "label": "ASSUMPTION-driven economics on SIMULATED results; not a quotation, tariff or offer",
    }


class CostTierAssumptions(BaseModel):
    """Planning ranges (low, central, high) for pilot and scale cost estimates. Every value is an ASSUMPTION chosen
    for transparency, not a vendor quotation; replace each with a dated quote before any budget is submitted."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    pilot_months: float = Field(4.0, description="One stressed season (ASSUMPTION)")
    pilot_dts: int = Field(4, description="Transformers in the pilot area, as simulated")
    sms_inr: tuple[float, float, float] = Field((0.12, 0.20, 0.30), description="Per bulk SMS (ASSUMPTION)")
    ivr_inr: tuple[float, float, float] = Field((0.60, 1.00, 1.50), description="Per outbound IVR call (ASSUMPTION)")
    platform_inr_per_home_yr: tuple[float, float, float] = Field((50.0, 100.0, 200.0), description="Hosting, "
                                                                 "support, M&V tooling per programme home (ASSUMPTION)")
    field_staff_inr_per_month: tuple[float, float, float] = Field((25_000.0, 40_000.0, 60_000.0), description=(
        "One field coordinator: consent, grievances, comprehension checks (ASSUMPTION)"))
    survey_inr_per_home: tuple[float, float, float] = Field((50.0, 100.0, 200.0), description="Pre/post survey to "
                                                            "measure understanding and action (ASSUMPTION)")
    dt_metering_inr_per_dt: tuple[float, float, float] = Field((0.0, 15_000.0, 40_000.0), description=(
        "Zero if the DISCOM shares DT meter data, else a temporary logger per DT (ASSUMPTION)"))
    scale_ops_inr_per_home_yr: tuple[float, float, float] = Field((12.0, 24.0, 48.0), description=(
        "Operations team and grievance handling per programme home at scale (ASSUMPTION)"))


def cost_tiers(programme_homes: float, sms_per_month: float, ivr_per_month: float,
               a: CostTierAssumptions | None = None, stressed_months_per_year: float = 4.0) -> dict[str, Any]:
    """Prototype spend, pilot estimate and scale estimate, kept apart (mission §9.3). Message volumes come from the
    simulated month for the programme homes; nothing here is a quote."""
    a = a or CostTierAssumptions()
    homes = max(programme_homes, 0.0)

    def tier(i: int) -> dict[str, float]:
        msgs = (sms_per_month * a.sms_inr[i] + ivr_per_month * a.ivr_inr[i]) * a.pilot_months
        items = {"messaging": msgs, "platform": a.platform_inr_per_home_yr[i] * homes * a.pilot_months / 12.0,
                 "field_staff": a.field_staff_inr_per_month[i] * a.pilot_months,
                 "household_survey": a.survey_inr_per_home[i] * homes,
                 "dt_metering": a.dt_metering_inr_per_dt[i] * a.pilot_dts, "device_hardware": 0.0}
        return {**items, "total": sum(items.values())}

    per_home_msgs_yr = (sms_per_month, ivr_per_month)
    scale = []
    for i in range(3):
        msg_cost = ((per_home_msgs_yr[0] * a.sms_inr[i] + per_home_msgs_yr[1] * a.ivr_inr[i])
                    * stressed_months_per_year / homes) if homes > 0 else 0.0
        per_home = a.platform_inr_per_home_yr[i] + a.scale_ops_inr_per_home_yr[i] + msg_cost
        scale.append({"messaging_per_home_yr": msg_cost, "platform_per_home_yr": a.platform_inr_per_home_yr[i],
                      "operations_per_home_yr": a.scale_ops_inr_per_home_yr[i], "total_per_home_yr": per_home,
                      "per_100k_homes_yr": per_home * 100_000})
    return {
        "prototype_actual_spend": {"status": "not itemised", "note": "No receipts or spend records were provided. "
                                   "This build used local compute and open-source tools and bought no SMS, IVR, "
                                   "cloud, API or hardware service; the owner must confirm any other spend."},
        "pilot_estimate": {"scope": f"{homes:.0f} programme homes, {a.pilot_dts} DTs, {a.pilot_months:g} months",
                           "low": tier(0), "central": tier(1), "high": tier(2)},
        "scale_estimate": {"scope": "per programme home per year (no statewide benefit is implied)",
                           "low": scale[0], "central": scale[1], "high": scale[2]},
        "assumptions": a.model_dump(), "version": ECON_VERSION,
        "label": "ASSUMPTION ranges, not quotations; replace with dated quotes before budgeting",
    }
