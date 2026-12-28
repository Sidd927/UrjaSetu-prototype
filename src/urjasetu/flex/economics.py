"""Separated value streams and costs for one arm (ASSUMPTION-driven; docs/prototype/10).

Streams are kept apart and attributed to the party that receives them, so nothing is double counted:

* DISCOM - DFPO credit for verified demand flexibility (only if the DISCOM counts charge shifting: KT-4, unproven);
  avoided evening purchase (charging energy moved from gap blocks to solar hours x price spread); technical-loss proxy.
* Household - MSEDCL residential solar-hour ToD rebate on charging moved into 09:00-17:00 (a transfer from the DISCOM).
* Society - reliability: critical-load energy no longer unserved x VoLL (not cash to anyone).

Costs are per participating home per year. Simulated months are *stressed* months; annual values scale by an assumed
number of such months. Every number is an ASSUMPTION unless a claim id is given; none is a quotation or an offer.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

ECON_VERSION = "flex-econ-1.0"


class EconAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dfpo_inr_per_kw_yr: float = Field(2000.0, description="MERC DF/DSM Regs 2024: +/-Rs 0.20 cr/MW (R-R-001); counts "
                                      "only if MSEDCL accepts charge shifting (KT-4)")
    evening_price_inr_kwh: float = Field(10.0, description="Indicative evening purchase price (A-10)")
    solar_price_inr_kwh: float = Field(3.0, description="Indicative solar-hour price (A-10)")
    tod_rebate_inr_kwh: float = Field(0.80, description="MSEDCL residential ToD rebate 09:00-17:00, low end (R-E-003)")
    voll_inr_kwh: float = Field(60.0, description="Value of lost load, lab default (A-08); external range Rs 124-140")
    loss_cost_inr_kwh: float = Field(6.0, description="Average cost of supply for technical losses (ASSUMPTION)")
    stressed_months_per_year: float = Field(4.0, description="Months a year that resemble the simulated month (ASSUMPTION)")
    platform_inr_per_home_yr: float = Field(100.0, description="Cloud, M&V, support per participating home (ASSUMPTION)")
    oem_fee_inr_per_home_yr: float = Field(60.0, description="OEM API / cloud access per enrolled device (ASSUMPTION)")
    sms_inr_per_message: float = Field(0.20, description="Bulk SMS/IVR unit cost (ASSUMPTION)")
    messages_per_gap_day: float = Field(2.0, description="Advisory messages per reached home per forecast gap day")
    device_capex_inr: float = Field(0.0, description="No hardware: already-connected inverters only (KT-1)")


def evaluate(summary: dict[str, Any], arm: str, gap_days_per_month: float, n_homes: int,
             a: EconAssumptions | None = None) -> dict[str, Any]:
    """Annual value and cost *per participating home* for ``arm`` from an experiment summary (secondary diffs are
    arm - baseline per simulated month for the whole simulated group of ``n_homes``)."""
    a = a or EconAssumptions()
    sec = summary["secondary"]
    n_part = max(summary["participants_mean"], 1.0)
    months = a.stressed_months_per_year
    kw = max(summary["prospective_reduction_kw_per_participant"], 0.0)
    shifted_kwh = max(-sec["charge_kwh_rg"]["mean"], 0.0) / n_part * months
    into_solar = max(sec["charge_kwh_solar_window"]["mean"], 0.0) / n_part * months
    crit_kwh = max(-sec["critical_unserved_kwh"]["mean"], 0.0) / n_part * months
    loss_kwh = -sec["loss_proxy_kwh"]["mean"] / n_part * months
    discom = {
        "dfpo_credit_if_counted": kw * a.dfpo_inr_per_kw_yr,
        "avoided_evening_purchase": shifted_kwh * (a.evening_price_inr_kwh - a.solar_price_inr_kwh),
        "technical_loss_change": loss_kwh * a.loss_cost_inr_kwh,
        "tod_rebate_paid": -into_solar * a.tod_rebate_inr_kwh,
    }
    household = {"tod_rebate_received": into_solar * a.tod_rebate_inr_kwh}
    societal = {"reliability_voll": crit_kwh * a.voll_inr_kwh}
    device_arm = arm != "advisory"
    advisory_arm = arm in ("advisory", "hybrid")
    cost = {
        "platform": a.platform_inr_per_home_yr,
        "oem_fee": a.oem_fee_inr_per_home_yr if device_arm else 0.0,
        "messaging": a.sms_inr_per_message * a.messages_per_gap_day * gap_days_per_month * months if advisory_arm
        else 0.0,
        "device_capex_annualised": a.device_capex_inr / 5.0,
    }
    discom_net = sum(discom.values()) - sum(cost.values())
    return {
        "version": ECON_VERSION, "arm": arm, "per": "participating home per year",
        "participants_in_simulated_group": n_part, "simulated_group_homes": n_homes,
        "verified_kw_per_participant": kw, "kwh_shifted_out_of_gap_per_participant_yr": shifted_kwh,
        "discom": discom, "household": household, "societal": societal, "costs": cost,
        "discom_net_if_dfpo_counted": discom_net,
        "discom_net_without_dfpo": discom_net - discom["dfpo_credit_if_counted"],
        "societal_total": sum(discom.values()) + sum(household.values()) + sum(societal.values()) - sum(cost.values()),
        "assumptions": a.model_dump(),
        "label": "ASSUMPTION-driven economics on SIMULATED results; not a quotation, tariff or offer",
    }
