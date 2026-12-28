"""The investigation queue: event-history order, reason codes, abstention and baselines at one budget (inv-1.0).

HONESTY NOTES
- The queue is ordered by event history because no method tested in this repository has beaten it:
  - Phase 4: H 0.967 vs U 0.915 Precision@12 (SYNTHETIC);
  - Track S: S-1 INCONCLUSIVE (SYNTHETIC).
  Voltage appears as context and in one comparison ordering labelled UNVALIDATED. It never moves an item up the queue.
- The queue is PROPOSED. Nothing is sent, issued, authorised or done. No utility, device or consumer is contacted.
- Abstention thresholds reuse registered Phase 5 values where one exists (``di.config``, ``di.interpret``). The
  ambiguity rule and the reason-code cut-offs are ASSUMED and shown in the export.
- The retrospective comparison uses the week after the as-of cut, which the queue never sees. On the fixture it is a
  handful of SYNTHETIC locations and weeks: it shows how the comparison works, not whether any method is better.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from ..di.config import INCOMPLETE_MIN_OBS, LABEL_MIN_DAYS, SEVERE_EV_MIN, STALE_DAYS
from ..di.interpret import Q_F_MAX_FLAGGED_DAY_SHARE, Q_T_MAX_CONFLICT_HOUR_SHARE
from .engine import (
    F_CONFLICT,
    F_DUPLICATE,
    F_IMPLAUSIBLE,
    F_OFFLINE_MARKED,
    MIN_PER_DAY,
    DayStats,
    Loaded,
    classify,
    cut_minutes,
    day_stats,
    episodes,
    observed_days,
)

LOOKBACKS = (7, 14, 28)
BUDGET_MIN, BUDGET_MAX = 1, 8
EVENING_CONCENTRATION = 0.5          # ASSUMED: half the interruption minutes in a 4-hour window (1/6 of the day)
REPEAT_SUSTAINED = 3                 # ASSUMED
BRIEF_CLUSTER_PER_28D = 10           # ASSUMED, scaled to the window
LOW_VOLTAGE_CONTEXT = 0.10           # ASSUMED: share of supplied evening minutes below 205 V
AMBIGUOUS_MIN = 3                    # ASSUMED

ABSTAIN = {
    "A_OFFLINE_MARKED": ("Monitor marked offline by the source",
                         "Ask the data provider whether the monitor was retired or moved. Do not rank it until "
                         "that is confirmed."),
    "A_STALE": ("No trusted reading in the last 3 days",
                "Verify the monitor's status with the data provider before reading anything into the gap."),
    "A_STUCK_SENSOR": ("Readings stuck at one value",
                       "Request a sensor check. Readings in the stuck period are treated as unknown, so "
                       "interruptions in that period cannot be seen."),
    "A_LOW_COVERAGE": ("Too few observed days",
                       "Wait for more observed days, or compare with the DISCOM register for this premises."),
    "A_AMBIGUOUS_EVIDENCE": ("Interruption evidence mostly touches data gaps",
                             "Obtain the DISCOM register for these dates: the readings cannot tell brief from "
                             "sustained interruptions."),
    "A_CONFLICTING_ROWS": ("Conflicting duplicate rows",
                           "Ask the data provider which of the conflicting rows is correct."),
}
REASONS = {
    "R_REPEAT_SUSTAINED": "Repeated sustained interruptions",
    "R_SUSTAINED": "Sustained interruption recorded",
    "R_LONG_INTERRUPTION": "Long interruption (2 h or more)",
    "R_RECENT": "Sustained interruption in the last 7 days",
    "R_EVENING_CONCENTRATION": "Interruptions concentrated 18:00-22:00",
    "R_BRIEF_CLUSTER": "Many brief interruptions",
    "X_LOW_VOLTAGE": "Evening low voltage (context only)",
}
CAVEATS = {
    "C_LOWER_BOUND": "Some durations are lower bounds",
    "C_AMBIGUOUS": "Ambiguous no-supply runs not counted",
    "C_PARTIAL_COVERAGE": "Partial coverage",
    "C_DUPLICATES": "Identical duplicate rows kept once",
    "C_CONFLICTS": "Some hours unknown after conflicting rows",
    "C_IMPLAUSIBLE": "Implausible readings removed",
    "C_SOME_STUCK": "Some stuck-sensor minutes",
    "C_BAD_TIME": "Rows with unreadable timestamps dropped",
    "C_NO_ASSET_MAP": "No transformer or feeder mapping",
}
STATUS = {"INVESTIGATE": "Investigate this week (PROPOSED)", "WATCH": "Watch", "NO_RECENT": "No recent interruption",
          "ABSTAIN": "Abstain: evidence insufficient"}
SORTS = ("priority", "interruptions", "minutes", "coverage", "evening", "name")
METHODS = {
    "H": ("Event history: sustained count, then minutes", "operating order", "SYNTHETIC"),
    "Hmin": ("Event history: interruption minutes", "baseline variant", "SYNTHETIC"),
    "V": ("Voltage-informed: mean rank of count and low-voltage minutes", "UNVALIDATED alternative", "UNVERIFIED"),
    "R": ("Random order (expected value)", "no-skill reference", "SYNTHETIC"),
}


@dataclass
class Snapshot:
    """Everything derived from the minutes known at one as-of cut."""

    cut_day: int
    classes: dict[str, np.ndarray]
    episodes: dict[str, list[dict[str, Any]]]
    days: dict[str, DayStats]


def snapshot(ld: Loaded, cut_day: int) -> Snapshot:
    cl: dict[str, np.ndarray] = {}
    ep: dict[str, list[dict[str, Any]]] = {}
    ds: dict[str, DayStats] = {}
    for lid, v in ld.minutes.items():
        vc = cut_minutes(v, cut_day)
        c = classify(vc)
        cl[lid], ep[lid] = c, episodes(vc, c)
        ds[lid] = day_stats(vc, c, ld.hour_flags[lid][: cut_day * 24])
    return Snapshot(cut_day, cl, ep, ds)


def as_of_options(ld: Loaded) -> list[dict[str, Any]]:
    """Mondays whose cut leaves at least 7 days of data before it. ``outcome`` says whether the following week is in
    the period (a retrospective check is possible)."""
    out = []
    for i in range(7, ld.n_days + 1):
        d = ld.start.toordinal() + i
        if d % 7 == 1:                                   # Monday (date.toordinal: 1 is a Monday)
            out.append({"as_of": ld.day_iso(i), "cut_day": i, "max_lookback": i,
                        "outcome": i + 7 <= ld.n_days})
    return out


@dataclass
class Features:
    days: int
    observed_days: int
    trusted_share: float
    stale: bool
    offline_hours: int
    conflict_hours: int
    duplicate_hours: int
    implausible_hours: int
    stuck_days: int
    n_sustained: int
    sustained_min: int
    n_lower_bound: int
    n_brief: int
    n_ambiguous: int
    n_dropout: int
    n_low_episodes: int
    longest_min: int
    interruption_min: int
    evening_interruption_min: int
    evening_share: float | None
    low_min: int
    evening_low_share: float | None
    recent_sustained: bool
    last_sustained: str | None


def features(ld: Loaded, snap: Snapshot, lid: str, lo: int, hi: int) -> Features:
    ds, fl = snap.days[lid], ld.hour_flags[lid][lo * 24:(hi + 1) * 24]
    sl = slice(lo, hi + 1)
    days = hi - lo + 1
    win = [e for e in snap.episodes[lid] if lo <= e["start"] // MIN_PER_DAY <= hi]
    sus = [e for e in win if e["kind"] == "SUSTAINED"]
    brief = [e for e in win if e["kind"] == "BRIEF"]
    ints = sus + brief
    int_min = sum(e["minutes"] for e in ints)
    ev_int = sum(e["evening_minutes"] for e in ints)
    ev_sup = int(ds.ev_supplied_min[sl].sum())
    recent_lo = max(lo, hi - 6)
    return Features(
        days=days, observed_days=int(observed_days(ds)[sl].sum()),
        trusted_share=round(float(ds.trusted_min[sl].sum()) / (days * MIN_PER_DAY), 4),
        stale=bool(ds.trusted_min[max(lo, hi - STALE_DAYS + 1): hi + 1].sum() == 0),
        offline_hours=int(((fl & F_OFFLINE_MARKED) > 0).sum()), conflict_hours=int(((fl & F_CONFLICT) > 0).sum()),
        duplicate_hours=int(((fl & F_DUPLICATE) > 0).sum()), implausible_hours=int(((fl & F_IMPLAUSIBLE) > 0).sum()),
        stuck_days=int((ds.suspect_min[sl] > 0).sum()),
        n_sustained=len(sus), sustained_min=sum(e["minutes"] for e in sus),
        n_lower_bound=sum(e["confidence"] == "lower bound" for e in sus), n_brief=len(brief),
        n_ambiguous=sum(e["kind"] == "AMBIGUOUS" for e in win), n_dropout=sum(e["kind"] == "DROPOUT" for e in win),
        n_low_episodes=sum(e["kind"] == "LOW_VOLTAGE" for e in win),
        longest_min=max((e["minutes"] for e in ints), default=0), interruption_min=int_min,
        evening_interruption_min=ev_int, evening_share=round(ev_int / int_min, 3) if int_min else None,
        low_min=int(ds.low_min[sl].sum()),
        evening_low_share=round(float(ds.ev_low_min[sl].sum()) / ev_sup, 3) if ev_sup else None,
        recent_sustained=any(e["start"] // MIN_PER_DAY >= recent_lo for e in sus),
        last_sustained=ld.day_iso(sus[-1]["start"] // MIN_PER_DAY) if sus else None,
    )


def _code(code: str, label: str, detail: str, ordering: bool | None = None,
          next_step: str | None = None) -> dict[str, Any]:
    return {"code": code, "label": label, "detail": detail, "ordering": ordering, "next_step": next_step}


def abstentions(f: Features) -> list[dict[str, Any]]:
    out = []
    if f.offline_hours:
        out.append(_code("A_OFFLINE_MARKED", ABSTAIN["A_OFFLINE_MARKED"][0],
                         f"{f.offline_hours} hours in the window carry the source's [Offline] name.",
                         next_step=ABSTAIN["A_OFFLINE_MARKED"][1]))
    if f.stale:
        out.append(_code("A_STALE", ABSTAIN["A_STALE"][0],
                         f"No trusted minute in the {STALE_DAYS} days before the as-of cut.",
                         next_step=ABSTAIN["A_STALE"][1]))
    if f.stuck_days / f.days > Q_F_MAX_FLAGGED_DAY_SHARE:
        out.append(_code("A_STUCK_SENSOR", ABSTAIN["A_STUCK_SENSOR"][0],
                         f"{f.stuck_days} of {f.days} days have a run of 600+ identical readings "
                         f"(limit {Q_F_MAX_FLAGGED_DAY_SHARE:.0%} of days).", next_step=ABSTAIN["A_STUCK_SENSOR"][1]))
    need = math.ceil(f.days * INCOMPLETE_MIN_OBS / 7)
    if f.observed_days < need:
        out.append(_code("A_LOW_COVERAGE", ABSTAIN["A_LOW_COVERAGE"][0],
                         f"{f.observed_days} of {f.days} days observed (80% of minutes trusted); {need} needed.",
                         next_step=ABSTAIN["A_LOW_COVERAGE"][1]))
    if f.n_ambiguous >= AMBIGUOUS_MIN and f.n_ambiguous > f.n_sustained + f.n_brief:
        out.append(_code("A_AMBIGUOUS_EVIDENCE", ABSTAIN["A_AMBIGUOUS_EVIDENCE"][0],
                         f"{f.n_ambiguous} ambiguous no-supply runs vs {f.n_sustained + f.n_brief} with both ends "
                         "observed.", next_step=ABSTAIN["A_AMBIGUOUS_EVIDENCE"][1]))
    if f.conflict_hours > Q_T_MAX_CONFLICT_HOUR_SHARE * f.days * 24:
        out.append(_code("A_CONFLICTING_ROWS", ABSTAIN["A_CONFLICTING_ROWS"][0],
                         f"{f.conflict_hours} conflicting hours (limit {Q_T_MAX_CONFLICT_HOUR_SHARE:.0%} of hours).",
                         next_step=ABSTAIN["A_CONFLICTING_ROWS"][1]))
    return out


def reasons(f: Features) -> list[dict[str, Any]]:
    out = []
    if f.n_sustained >= REPEAT_SUSTAINED:
        out.append(_code("R_REPEAT_SUSTAINED", REASONS["R_REPEAT_SUSTAINED"],
                         f"{f.n_sustained} sustained interruptions, {f.sustained_min} min in total.", ordering=True))
    elif f.n_sustained:
        out.append(_code("R_SUSTAINED", REASONS["R_SUSTAINED"],
                         f"{f.n_sustained} sustained interruption(s), {f.sustained_min} min.", ordering=True))
    if f.longest_min >= SEVERE_EV_MIN:
        out.append(_code("R_LONG_INTERRUPTION", REASONS["R_LONG_INTERRUPTION"],
                         f"Longest observed: {f.longest_min} min.", ordering=False))
    if f.recent_sustained:
        out.append(_code("R_RECENT", REASONS["R_RECENT"], f"Most recent sustained: {f.last_sustained}.",
                         ordering=False))
    if f.evening_share is not None and f.evening_share >= EVENING_CONCENTRATION and f.n_sustained + f.n_brief >= 2:
        out.append(_code("R_EVENING_CONCENTRATION", REASONS["R_EVENING_CONCENTRATION"],
                         f"{f.evening_share:.0%} of interruption minutes fell 18:00-22:00 IST, a window that is "
                         "one sixth of the day. Time of day only: no cause is known.", ordering=False))
    brief_cut = max(3, round(BRIEF_CLUSTER_PER_28D * f.days / 28))
    if f.n_brief >= brief_cut:
        out.append(_code("R_BRIEF_CLUSTER", REASONS["R_BRIEF_CLUSTER"],
                         f"{f.n_brief} brief interruptions (2-15 min); cut-off {brief_cut} for {f.days} days.",
                         ordering=f.n_sustained == 0))
    if f.evening_low_share is not None and f.evening_low_share >= LOW_VOLTAGE_CONTEXT:
        out.append(_code("X_LOW_VOLTAGE", REASONS["X_LOW_VOLTAGE"],
                         f"{f.evening_low_share:.0%} of supplied evening minutes below 205 V. Shown as context: "
                         "a voltage-informed order is not validated (Track S S-1 INCONCLUSIVE).", ordering=False))
    return out


def caveats(f: Features, st: dict[str, int]) -> list[dict[str, Any]]:
    out = []
    if f.n_lower_bound:
        out.append(_code("C_LOWER_BOUND", CAVEATS["C_LOWER_BOUND"],
                         f"{f.n_lower_bound} sustained interruption(s) touch a data gap or the cut; their true "
                         "length may be longer."))
    if f.n_ambiguous:
        out.append(_code("C_AMBIGUOUS", CAVEATS["C_AMBIGUOUS"],
                         f"{f.n_ambiguous} short no-supply run(s) touch a data gap. They could be brief or sustained, "
                         "so they are not counted as interruptions either way."))
    if f.trusted_share < 0.8:
        out.append(_code("C_PARTIAL_COVERAGE", CAVEATS["C_PARTIAL_COVERAGE"],
                         f"{f.trusted_share:.0%} of minutes in the window are trusted."))
    if f.duplicate_hours:
        out.append(_code("C_DUPLICATES", CAVEATS["C_DUPLICATES"], f"{f.duplicate_hours} hours repeated identically."))
    if f.conflict_hours:
        out.append(_code("C_CONFLICTS", CAVEATS["C_CONFLICTS"],
                         f"{f.conflict_hours} hours had two different rows and are treated as unknown."))
    if f.implausible_hours:
        out.append(_code("C_IMPLAUSIBLE", CAVEATS["C_IMPLAUSIBLE"],
                         f"Readings above 400 V in {f.implausible_hours} hours were set to unknown."))
    if f.stuck_days:
        out.append(_code("C_SOME_STUCK", CAVEATS["C_SOME_STUCK"], f"{f.stuck_days} day(s) with stuck readings."))
    if st.get("bad_time_rows"):
        out.append(_code("C_BAD_TIME", CAVEATS["C_BAD_TIME"],
                         f"{st['bad_time_rows']} rows for this location had an unreadable date or hour and were "
                         "dropped (whole period; their window cannot be known)."))
    out.append(_code("C_NO_ASSET_MAP", CAVEATS["C_NO_ASSET_MAP"],
                     "Consumer premises only. Which transformer or feeder serves it is not in the data and is "
                     "not inferred."))
    return out


def _h_key(lid: str, f: Features) -> tuple[Any, ...]:
    return (-f.n_sustained, -f.sustained_min, -f.n_brief, lid)


def _order(method: str, items: dict[str, Features]) -> list[str]:
    ids = sorted(items)
    if method == "H":
        return sorted(ids, key=lambda i: _h_key(i, items[i]))
    if method == "Hmin":
        return sorted(ids, key=lambda i: (-items[i].interruption_min, -items[i].n_sustained, i))
    if method == "V":
        def ranks(vals: list[float]) -> dict[str, float]:
            order = sorted(range(len(ids)), key=lambda j: -vals[j])
            r = np.empty(len(ids))
            i = 0
            while i < len(order):                         # average ranks for ties
                j = i
                while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
                    j += 1
                r[[order[k] for k in range(i, j + 1)]] = (i + j) / 2 + 1
                i = j + 1
            return {ids[k]: float(r[k]) for k in range(len(ids))}
        rc = ranks([float(items[i].n_sustained) for i in ids])
        rv = ranks([float(items[i].low_min) for i in ids])
        return sorted(ids, key=lambda i: ((rc[i] + rv[i]) / 2, i))
    raise ValueError(method)


def next_steps(status: str, f: Features) -> list[str]:
    if status == "INVESTIGATE":
        steps = ["Compare these episodes with the DISCOM interruption register for the same dates.",
                 "Request the consumer-to-transformer mapping for this premises from the DISCOM (not held here)."]
        if f.n_lower_bound:
            steps.append("Check the register for the true end of the interruptions that touch a data gap.")
        steps.append("If the register confirms them, ask the subdivision for an authorised reading or inspection.")
        return steps
    if status == "WATCH":
        return ["Re-check at the next weekly cut.", "Compare with the DISCOM register if capacity allows."]
    return ["No action proposed."]


def known_unknown(f: Features) -> dict[str, list[str]]:
    known = [f"{f.n_sustained} sustained, {f.n_brief} brief, {f.n_ambiguous} ambiguous no-supply runs in {f.days} "
             "days", f"{f.observed_days} of {f.days} days observed; {f.trusted_share:.0%} of minutes trusted"]
    if f.evening_share is not None:
        known.append(f"{f.evening_share:.0%} of interruption minutes in 18:00-22:00 IST")
    unknown = ["Cause, and whether any interruption was planned or rostered",
               "Which transformer or feeder serves the premises", "Whether neighbouring premises were affected"]
    if f.n_lower_bound or f.n_ambiguous:
        unknown.append("The true length of runs that touch a data gap")
    return {"known": known, "unknown": unknown,
            "evidence_needed": ["DISCOM interruption register for the same dates",
                                "Consumer-to-transformer mapping (DISCOM asset data)",
                                "Monitor health log from the data provider"]}


@dataclass(frozen=True)
class Params:
    as_of: str
    lookback: int = 28
    budget: int = 3
    category: str | None = None
    connection: str | None = None
    district: str | None = None
    q: str | None = None
    sort: str = "priority"


def validate(ld: Loaded, p: Params) -> int:
    """The cut day for ``p``, or ValueError with a user-facing message."""
    opts = {o["as_of"]: o for o in as_of_options(ld)}
    if p.as_of not in opts:
        raise ValueError(f"as_of must be one of {sorted(opts)}")
    if p.lookback not in LOOKBACKS:
        raise ValueError(f"lookback must be one of {list(LOOKBACKS)}")
    if p.lookback > opts[p.as_of]["max_lookback"]:
        raise ValueError(f"lookback {p.lookback} days reaches before the data period for as_of {p.as_of}")
    if not BUDGET_MIN <= p.budget <= BUDGET_MAX:
        raise ValueError(f"budget must be {BUDGET_MIN}-{BUDGET_MAX}")
    if p.sort not in SORTS:
        raise ValueError(f"sort must be one of {list(SORTS)}")
    return int(opts[p.as_of]["cut_day"])


def candidates(ld: Loaded, p: Params) -> list[str]:
    """Locations in scope for the filters. Search does not change the ranking, only what is shown."""
    out = []
    for lid, loc in ld.locations.items():
        if lid not in ld.minutes:
            continue
        if p.category and loc.category != p.category:
            continue
        if p.connection and loc.connection != p.connection:
            continue
        if p.district and loc.district != p.district:
            continue
        out.append(lid)
    return out


def build_queue(ld: Loaded, snap: Snapshot, p: Params) -> dict[str, Any]:
    cut = snap.cut_day
    lo, hi = cut - p.lookback, cut - 1
    scope = candidates(ld, p)
    feats = {lid: features(ld, snap, lid, lo, hi) for lid in scope}
    abst = {lid: abstentions(feats[lid]) for lid in scope}
    eligible = {lid: feats[lid] for lid in scope if not abst[lid]}
    order = _order("H", eligible)
    items: list[dict[str, Any]] = []
    for pos, lid in enumerate(order, 1):
        f = feats[lid]
        status = ("INVESTIGATE" if pos <= p.budget and f.n_sustained >= 1
                  else "WATCH" if f.n_sustained or f.n_brief >= 3 or f.n_ambiguous else "NO_RECENT")
        items.append({"location": lid, "rank": pos, "status": status, "status_label": STATUS[status],
                      "reasons": reasons(f), "caveats": caveats(f, ld.stats.get(lid, {})), "abstentions": [],
                      "features": asdict(f), "next_steps": next_steps(status, f), **known_unknown(f)})
    held = [{"location": lid, "rank": None, "status": "ABSTAIN", "status_label": STATUS["ABSTAIN"],
             "abstentions": abst[lid], "reasons": [], "caveats": caveats(feats[lid], ld.stats.get(lid, {})),
             "features": asdict(feats[lid]), "next_steps": [a["next_step"] for a in abst[lid]],
             **known_unknown(feats[lid])} for lid in sorted(scope) if abst[lid]]
    q = (p.q or "").strip().lower()

    def shown(it: dict[str, Any]) -> bool:
        loc = ld.locations[it["location"]]
        return not q or q in it["location"] or q in loc.name.lower() or q in loc.district.lower()

    sort_key = {
        "priority": lambda it: it["rank"],
        "interruptions": lambda it: (-it["features"]["n_sustained"], it["rank"]),
        "minutes": lambda it: (-it["features"]["interruption_min"], it["rank"]),
        "coverage": lambda it: (it["features"]["trusted_share"], it["rank"]),
        "evening": lambda it: (-(it["features"]["evening_share"] or 0.0), it["rank"]),
        "name": lambda it: ld.locations[it["location"]].name,
    }[p.sort]
    visible = sorted([it for it in items if shown(it)], key=sort_key)
    investigate = sum(it["status"] == "INVESTIGATE" for it in items)
    return {
        "as_of": p.as_of, "cut_day": cut, "window": {"from": ld.day_iso(lo), "to": ld.day_iso(hi), "days": p.lookback},
        "budget": p.budget, "in_scope": len(scope), "eligible": len(eligible), "abstained": len(held),
        "investigate": investigate,
        "budget_note": (None if investigate == p.budget else
                        f"Only {investigate} eligible location(s) had a sustained interruption in the window; the "
                        f"budget of {p.budget} is not filled with weaker cases."),
        "items": visible, "abstentions": [h for h in held if shown(h)], "hidden_by_search": len(items) - len(visible),
        "order_method": "H",
    }


def outcome(ld: Loaded, snap_after: Snapshot, lid: str, cut: int) -> bool | None:
    """Retrospective: a sustained interruption starting in the 7 days from the cut, if at least LABEL_MIN_DAYS of
    them are observed; else None (unknown). ``snap_after`` must be cut at ``cut + 7``."""
    ds = snap_after.days[lid]
    if int(observed_days(ds)[cut:cut + 7].sum()) < LABEL_MIN_DAYS:
        return None
    return any(e["kind"] == "SUSTAINED" and cut <= e["start"] // MIN_PER_DAY < cut + 7
               for e in snap_after.episodes[lid])


def compare(ld: Loaded, snap: Snapshot, snap_after: Snapshot | None, p: Params) -> dict[str, Any]:
    """Each method's top-k among the same eligible locations at the same budget, scored on the next week."""
    cut = snap.cut_day
    if snap_after is None:
        return {"available": False, "why": "The week after this as-of cut is outside the data period.",
                "methods": [], "overlap_H_V": None}
    lo, hi = cut - p.lookback, cut - 1
    scope = candidates(ld, p)
    feats = {lid: features(ld, snap, lid, lo, hi) for lid in scope}
    eligible = {lid: f for lid, f in feats.items() if not abstentions(f)}
    out = {lid: outcome(ld, snap_after, lid, cut) for lid in eligible}
    known = [lid for lid, o in out.items() if o is not None]
    pos = sum(bool(out[lid]) for lid in known)
    k = min(p.budget, len(eligible))
    methods = []
    tops: dict[str, list[str]] = {}
    for m in ("H", "Hmin", "V"):
        top = _order(m, eligible)[:k]
        tops[m] = top
        hits = sum(out[lid] is True for lid in top)
        unk = sum(out[lid] is None for lid in top)
        methods.append({"method": m, "label": METHODS[m][0], "role": METHODS[m][1], "evidence": METHODS[m][2],
                        "top": top, "hits": hits, "unknown": unk, "k": k,
                        "precision": round(hits / (k - unk), 3) if k - unk else None})
    prev = pos / len(known) if known else None
    methods.append({"method": "R", "label": METHODS["R"][0], "role": METHODS["R"][1], "evidence": METHODS["R"][2],
                    "top": [], "hits": round(k * prev, 2) if prev is not None else None, "unknown": 0, "k": k,
                    "precision": round(prev, 3) if prev is not None else None})
    return {"available": True, "outcome_week": {"from": ld.day_iso(cut), "to": ld.day_iso(cut + 6)},
            "eligible": len(eligible), "outcome_known": len(known), "positives": pos,
            "outcomes": {lid: out[lid] for lid in sorted(out)},
            "methods": methods, "overlap_H_V": len(set(tops["H"]) & set(tops["V"])),
            "note": (f"SYNTHETIC fixture: {len(eligible)} eligible locations, one week. This shows how the comparison "
                     "is made; it is far too small to say any method is better.")}
