"""State, provenance and reports for the reliability investigation workbench (inv-1.0).

HONESTY NOTES
- One dataset is served: the SYNTHETIC fixture (``fixture.py``). Prayas ESMI v2.0 is listed with its real status
  (NOT_OBTAINED unless the Track P result is published). It is never loaded here; the Track P protocol reads it
  first (docs/phase5/05 Part C).
- Operator reviews live in this process's memory only. They are cleared by a reset or a restart and are never sent
  anywhere.
- Four clocks are kept apart:
  - observation time: the IST minute of a reading;
  - availability: the as-of cut, assuming a day's readings arrive at 06:00 IST the next day (ASSUMED);
  - ingestion: when this process loaded the fixture;
  - processing and report time: when a response or export was made (UTC).
  The report's ``content_sha256`` leaves out the wall-clock fields, so the same inputs always hash the same.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import threading
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from ..di.config import (
    BRIEF_MAX,
    BRIEF_MIN,
    FLATLINE_RUN,
    OBSERVED_MIN,
    SUSTAINED_MIN,
    V_IMPLAUSIBLE,
    V_LOW,
    V_NO_SUPPLY,
)
from ..di.interpret import TrackP, decide, track_s_caveats, track_s_state
from . import prioritise as pr
from .engine import (
    BRIDGE_MAX,
    CLASSIFICATION_RULES,
    EV_END,
    EV_START,
    F_CONFLICT,
    F_DUPLICATE,
    F_IMPLAUSIBLE,
    F_OFFLINE_MARKED,
    HOUR_FLAG_NAMES,
    LOW,
    LOW_EPISODE_MIN,
    MIN_PER_DAY,
    NO_SUPPLY,
    NORMAL,
    SUSPECT,
    UNKNOWN,
    Loaded,
    load_esmi_layout,
)
from .fixture import FIXTURE_SEED, FIXTURE_VERSION, N_DAYS, PERIOD_START, PROFILES, build_fixture

ENGINE_VERSION = "inv-1.0"
PKG = Path(__file__).resolve().parent
ROOT = PKG.parents[2]
RESULTS5 = ROOT / "docs" / "phase5" / "results"
HOLDOUT5 = RESULTS5 / "di_holdout_summary.json"
TRACK_P = RESULTS5 / "di_track_p_summary.json"
HOLDOUT4 = ROOT / "docs" / "phase4" / "results" / "flex4_holdout_summary.json"
MODULES = ("__init__.py", "fixture.py", "engine.py", "prioritise.py", "service.py", "api.py")
DATASET_ID = "syn-fixture"
ESMI_ID = "esmi-v2"
IST = "+05:30"
MAX_REVIEWS = 500

EVIDENCE_CLASSES = {
    "REAL PUBLIC DATA": "Published by its owner and obtained under its terms. None is loaded in this workbench yet.",
    "DERIVED FROM REAL PUBLIC DATA": "Computed from real public data. None exists here yet.",
    "SYNTHETIC": "Generated from a fixed seed. Not any real premises, utility or grid.",
    "ASSUMED": "A threshold, window or rule chosen by the team, not measured or regulated.",
    "PROPOSED": "A suggested next step. Nothing is sent, issued, authorised or done.",
    "UNVERIFIED": "Not tested against real data or real users.",
}
LABEL = ("SYNTHETIC: seeded demonstration data in the Prayas ESMI file layout. Not ESMI, not utility data, not any "
         "real premises. Every list is PROPOSED; nothing is sent anywhere.")
NEVER_CLAIMED = (
    "that any queue order predicts interruptions better than event history",
    "that consumer-premise voltage is transformer or feeder telemetry",
    "the cause of any interruption, or that renewable intermittency caused it",
    "that an investigation was carried out, or that any interruption was prevented",
    "any utility integration, pilot, user interview or commercial result",
)
LIMITATIONS = (
    "The data are a seeded SYNTHETIC fixture; no real reading has been loaded.",
    "Consumer premises only: no transformer, feeder or asset mapping exists, and none is inferred.",
    "No cause, planned-outage or rostering flag exists in the data.",
    "Low voltage is shown as context; ordering by it is not validated (Track S S-1 INCONCLUSIVE, SYNTHETIC).",
    "The evening window (18:00-22:00 IST) is time of day only. It does not show any link to renewable output.",
    "The retrospective comparison covers a handful of synthetic locations and weeks: illustration, not evidence.",
    "Operator reviews are kept in memory for this session only.",
    "The app has no authentication and must stay on localhost.",
)
DECISIONS = {
    "confirm_field_check": "Request a field check (through the subdivision's normal process)",
    "data_issue": "Data issue: refer to the data provider",
    "no_action": "No action",
    "defer": "Defer to next week",
}


def now_utc() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def code_fingerprint() -> str:
    h = hashlib.sha256()
    for name in MODULES:
        h.update(f"investigate/{name}".encode())
        h.update((PKG / name).read_bytes())
    return h.hexdigest()[:16]


def _read(path: Path) -> dict[str, Any] | None:
    try:
        data: dict[str, Any] = json.loads(path.read_text())
        return data
    except (OSError, ValueError):
        return None


# Names and roles as registered in docs/phase4/05_RANKING_AND_ACTION_MODEL.md (comparator table).
PHASE4_COMPARATORS: dict[str, tuple[str, str]] = {
    "H": ("Event history (recorded complaints)", "comparator"),
    "U": ("UrjaSetu risk model", "tested model"),
    "S": ("Simple physics rule, all hours", "comparator"),
    "G": ("Simple physics rule, gap windows only", "comparator"),
    "Q": ("Quarterly peak-load review", "comparator"),
    "B": ("Billed energy (weak baseline)", "comparator"),
    "R": ("Random", "comparator"),
    "U-allhours": ("UrjaSetu without the gap window", "ablation"),
    "U-risk": ("UrjaSetu risk list used as the visit plan", "ablation"),
    "O-stress": ("Oracle ranking bound (uses the simulated truth)", "oracle, not deployable"),
    "O-benefit": ("Oracle outcome bound (uses the simulated truth)", "oracle, not deployable"),
}


def research_reference() -> dict[str, Any]:
    """The registered results that justify ordering by event history, read from the published summaries."""
    s5 = _read(HOLDOUT5) or {}
    g5 = (s5.get("gate") or {}).get("gates") or {}
    s4 = _read(HOLDOUT4) or {}
    ctx = ((s4.get("headline") or {}).get("contexts") or {}).get("primary/D0") or {}
    g4 = (((s4.get("gate") or {}).get("criteria") or {}).get("G-R1") or {}).get("per_comparator", {}).get("H") or {}

    def gate(name: str) -> dict[str, Any]:
        g = g5.get(name) or {}
        return {"gate": name, "verdict": g.get("verdict"), "mean": g.get("mean"), "lo": g.get("lo"), "hi": g.get("hi")}

    return {
        "evidence": "SYNTHETIC",
        "track_s": {"source": "docs/phase5/results/di_holdout_summary.json", "label": s5.get("label"),
                    "verdict": (s5.get("headline") or {}).get("verdict"),
                    "gates": [gate(g) for g in ("S-1", "S-3a", "S-5")],
                    "reading": ("Voltage + history vs event history, 60 held-out synthetic worlds, 5% weekly budget: "
                                "S-1 below the +0.05 minimum practical effect (INCONCLUSIVE); no gap-specific value "
                                "(S-3a FAIL); S-5 FAIL as registered, matching the declared no-label null.")},
        "phase4": {"source": "docs/phase4/results/flex4_holdout_summary.json", "label": s4.get("label"),
                   "precision_at_12": ctx.get("p_at_12", {}),
                   "comparators": [{"code": k, "name": PHASE4_COMPARATORS.get(k, (k, "comparator"))[0],
                                    "role": PHASE4_COMPARATORS.get(k, (k, "comparator"))[1], "p_at_12": v}
                                   for k, v in sorted((ctx.get("p_at_12") or {}).items(),
                                                      key=lambda kv: ("oracle" in PHASE4_COMPARATORS.get(kv[0], ("", ""))[1],
                                                                      -float(kv[1])))],
                   "u_minus_h": {"mean": g4.get("mean"),
                                                                           "ci95": g4.get("ci95")},
                   "reading": "Transformer ranking on synthetic subdivisions: event history beat UrjaSetu's model."},
    }


def product_decision() -> dict[str, Any]:
    s5 = _read(HOLDOUT5) or {}
    st = track_s_state(s5.get("gate"))
    tp = TrackP.NOT_OBTAINED
    out = decide(st, tp, caveats=track_s_caveats(s5.get("gate")))
    return {"track_s_state": st.value, "track_p_state": tp.value, "code": out.code, "product": out.product,
            "meaning": out.meaning, "next_step": out.next_step,
            "source": "docs/phase5/results/p5_17_decision_table.json (05 Part C, A15b)",
            "track_p_published": TRACK_P.exists()}


def thresholds() -> list[dict[str, Any]]:
    reg = "REGISTERED (docs/phase5/05 A3, ESMI FAQ)"
    return [
        {"name": "No supply", "value": f"< {V_NO_SUPPLY:.0f} V", "basis": reg},
        {"name": "Low voltage", "value": f"{V_NO_SUPPLY:.0f} to < {V_LOW:.0f} V", "basis": reg},
        {"name": "Implausible", "value": f"> {V_IMPLAUSIBLE:.0f} V (set to unknown)", "basis": reg},
        {"name": "Dropout", "value": "1 minute (quality only)", "basis": reg},
        {"name": "Brief interruption", "value": f"{BRIEF_MIN}-{BRIEF_MAX} minutes", "basis": reg},
        {"name": "Sustained interruption", "value": f">= {SUSTAINED_MIN} minutes", "basis": reg},
        {"name": "Observed day", "value": f">= {OBSERVED_MIN} trusted minutes (80%)", "basis": reg},
        {"name": "Stuck sensor", "value": f">= {FLATLINE_RUN} identical supplied readings", "basis": reg},
        {"name": "Evening window", "value": f"{EV_START // 60:02d}:00-{EV_END // 60:02d}:00 IST",
         "basis": "REGISTERED (05 A2); time of day only"},
        {"name": "Gap bridging", "value": f"<= {BRIDGE_MAX} unknown minutes inside no supply", "basis": "ASSUMED"},
        {"name": "Low-voltage episode", "value": f">= {LOW_EPISODE_MIN} minutes", "basis": "ASSUMED"},
        {"name": "Ambiguity abstention", "value": f">= {pr.AMBIGUOUS_MIN} ambiguous runs, more than clear ones",
         "basis": "ASSUMED"},
        {"name": "Evening concentration", "value": f">= {pr.EVENING_CONCENTRATION:.0%} of interruption minutes",
         "basis": "ASSUMED"},
        {"name": "Low-voltage context", "value": f">= {pr.LOW_VOLTAGE_CONTEXT:.0%} of supplied evening minutes",
         "basis": "ASSUMED"},
        {"name": "Data availability", "value": "a day's readings at 06:00 IST the next day", "basis": "ASSUMED"},
    ]


def _ist(ld: Loaded, minute: int) -> str:
    t = datetime.combine(ld.start, datetime.min.time()) + timedelta(minutes=int(minute))
    return t.strftime("%Y-%m-%dT%H:%M") + IST


class Workbench:
    """The loaded fixture, cached snapshots per as-of cut, and this session's operator reviews."""

    def __init__(self, seed: int = FIXTURE_SEED) -> None:
        self.fixture = build_fixture(seed)
        self.loaded = load_esmi_layout(self.fixture.data_csv, self.fixture.locations_csv, PERIOD_START, N_DAYS)
        self.ingested_at = now_utc()
        self.fingerprint = code_fingerprint()
        self._snaps: dict[int, pr.Snapshot] = {}
        self._lock = threading.Lock()
        self.reviews: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()

    # ------------------------------------------------------------------ basics
    def snap(self, cut: int) -> pr.Snapshot:
        with self._lock:
            if cut not in self._snaps:
                self._snaps[cut] = pr.snapshot(self.loaded, cut)
            return self._snaps[cut]

    def provenance(self) -> dict[str, Any]:
        return {"engine": ENGINE_VERSION, "code_fingerprint": self.fingerprint, "dataset": DATASET_ID,
                "fixture_version": FIXTURE_VERSION, "seed": self.fixture.seed,
                "data_sha256": self.fixture.data_sha256, "locations_sha256": self.fixture.locations_sha256,
                "generator": "urjasetu.investigate.fixture.build_fixture", "evidence": "SYNTHETIC"}

    def datasets(self) -> list[dict[str, Any]]:
        ld = self.loaded
        pd_ = product_decision()
        return [
            {"id": DATASET_ID, "title": "Synthetic demonstration fixture (ESMI file layout)", "evidence": "SYNTHETIC",
             "status": "AVAILABLE", "period": {"from": ld.day_iso(0), "to": ld.day_iso(ld.n_days - 1)},
             "locations": len(ld.minutes), "rows": ld.file_stats["rows"], "seed": self.fixture.seed,
             "data_sha256": self.fixture.data_sha256, "locations_sha256": self.fixture.locations_sha256,
             "note": ("Seeded; 2025 dates outside the ESMI period on purpose. Built to contain gaps, a stuck sensor, "
                      "a retired monitor, duplicates, conflicts, implausible readings and bad timestamps.")},
            {"id": ESMI_ID, "title": "Prayas ESMI v2.0 minute-wise voltage (consumer premises)",
             "evidence": "REAL PUBLIC DATA", "status": "PUBLISHED_RESULT_ONLY" if pd_["track_p_published"]
             else pd_["track_p_state"],
             "period": {"from": "2014-11", "to": "2018-12"}, "locations": None, "rows": None, "seed": None,
             "data_sha256": None, "locations_sha256": None,
             "note": ("Not obtained. Period as the publisher describes it (November 2014 to December 2018); the "
                      "dates in the v2.0 files are verified only by the owner's audit (docs/phase5/03). The owner "
                      "downloads it through the Harvard Dataverse page and its terms (docs/phase5/12, 13). This "
                      "workbench will not open it before the registered Track P confirmatory run is published; "
                      "loading it here is PROPOSED, not built.")},
        ]

    def location_card(self, lid: str) -> dict[str, Any]:
        loc = self.loaded.locations[lid]
        prof = next((p for p in PROFILES if p.name == loc.name), None)
        return {"id": lid, "name": loc.name, "district": loc.district, "state": loc.state,
                "category": loc.category, "connection": loc.connection, "listed_from": loc.listed_from,
                "listed_to": loc.listed_to, "listed_offline": loc.listed_offline,
                "fixture_note": prof.note if prof else None,
                "asset_mapping": {"transformer": None, "feeder": None,
                                  "status": "NOT AVAILABLE: consumer premises only; no mapping is inferred"}}

    def times(self, p: pr.Params, cut: int) -> dict[str, Any]:
        ld = self.loaded
        return {"observation_period": {"from": ld.day_iso(0) + "T00:00" + IST,
                                       "to": ld.day_iso(ld.n_days - 1) + "T23:59" + IST},
                "as_of": p.as_of + "T06:00" + IST, "latest_day_used": ld.day_iso(cut - 1),
                "availability_rule": "ASSUMED: a day's readings are available at 06:00 IST the next day",
                "ingested_at": self.ingested_at, "processed_at": now_utc()}

    # ------------------------------------------------------------------ views
    def queue(self, p: pr.Params) -> dict[str, Any]:
        ld = self.loaded
        cut = pr.validate(ld, p)
        snap = self.snap(cut)
        q = pr.build_queue(ld, snap, p)
        after = self.snap(cut + 7) if cut + 7 <= ld.n_days else None
        cmp_ = pr.compare(ld, snap, after, p)
        weeks = []
        for o in pr.as_of_options(ld):
            if o["outcome"] and o["max_lookback"] >= p.lookback:
                wp = pr.Params(o["as_of"], p.lookback, p.budget, p.category, p.connection, p.district)
                c = pr.compare(ld, self.snap(o["cut_day"]), self.snap(o["cut_day"] + 7), wp)
                weeks.append({"as_of": o["as_of"], "eligible": c["eligible"], "positives": c["positives"],
                              "known": c["outcome_known"],
                              "hits": {m["method"]: m["hits"] for m in c["methods"]}})
        cmp_["weeks"] = weeks
        for it in q["items"] + q["abstentions"]:
            it["card"] = self.location_card(it["location"])
            r = self.reviews.get((it["location"], p.as_of))
            it["review"] = r
        return {"evidence": "SYNTHETIC", "label": LABEL, "params": _params(p), "times": self.times(p, cut),
                "queue": q, "comparison": cmp_, "research": research_reference(),
                "provenance": self.provenance()}

    def coverage(self, p: pr.Params) -> dict[str, Any]:
        ld = self.loaded
        cut = pr.validate(ld, p)
        snap = self.snap(cut)
        lo = cut - p.lookback
        rows = []
        for lid in pr.candidates(ld, p):
            ds = snap.days[lid]
            card = self.location_card(lid)
            fl = ld.hour_flags[lid][: cut * 24].reshape(cut, 24)
            days = []
            for d in range(cut):
                iso = ld.day_iso(d)
                share = round(float(ds.trusted_min[d]) / MIN_PER_DAY, 3)
                listed = (card["listed_from"] is None or iso >= card["listed_from"]) and (
                    card["listed_to"] is None or iso <= card["listed_to"])
                bits = int(np.bitwise_or.reduce(fl[d]))
                state = ("NOT_LISTED" if not listed and share == 0 else
                         "OFFLINE_MARKED" if bits & F_OFFLINE_MARKED else
                         "STUCK" if ds.suspect_min[d] > 0 else
                         "OBSERVED" if ds.trusted_min[d] >= OBSERVED_MIN else
                         "PARTIAL" if share > 0 else "MISSING")
                days.append({"day": iso, "state": state, "trusted_share": share, "in_window": d >= lo,
                             "no_supply_min": int(ds.no_supply_min[d]), "low_min": int(ds.low_min[d]),
                             "flags": [n for b, n in HOUR_FLAG_NAMES.items() if bits & b]})
            win = slice(lo, cut)
            rows.append({"location": lid, "name": card["name"], "district": card["district"],
                         "category": card["category"], "connection": card["connection"], "days": days,
                         "window_trusted_share": round(float(ds.trusted_min[win].sum()) / (p.lookback * MIN_PER_DAY),
                                                       3),
                         "parse": ld.stats.get(lid, {})})
        states = ("OBSERVED", "PARTIAL", "MISSING", "STUCK", "OFFLINE_MARKED", "NOT_LISTED")
        return {"evidence": "SYNTHETIC", "label": LABEL, "params": _params(p), "times": self.times(p, cut),
                "days": [ld.day_iso(d) for d in range(cut)], "window": {"from": ld.day_iso(lo),
                                                                        "to": ld.day_iso(cut - 1)},
                "states": list(states), "rows": rows, "file": ld.file_stats, "provenance": self.provenance()}

    def location(self, lid: str, p: pr.Params) -> dict[str, Any]:
        ld = self.loaded
        if lid not in ld.minutes:
            raise KeyError(lid)
        cut = pr.validate(ld, p)
        snap = self.snap(cut)
        lo, hi = cut - p.lookback, cut - 1
        f = pr.features(ld, snap, lid, lo, hi)
        ab = pr.abstentions(f)
        ds = snap.days[lid]
        eps = [e for e in snap.episodes[lid] if lo <= e["start"] // MIN_PER_DAY <= hi]
        days = []
        for d in range(lo, cut):
            day_eps = [e for e in eps if e["start"] // MIN_PER_DAY == d]
            days.append({"day": ld.day_iso(d), "trusted_share": round(float(ds.trusted_min[d]) / MIN_PER_DAY, 3),
                         "suspect_min": int(ds.suspect_min[d]), "no_supply_min": int(ds.no_supply_min[d]),
                         "low_min": int(ds.low_min[d]),
                         "counts": {k: sum(e["kind"] == k for e in day_eps) for k in CLASSIFICATION_RULES}})
        return {"evidence": "SYNTHETIC", "label": LABEL, "params": _params(p), "times": self.times(p, cut),
                "card": self.location_card(lid), "features": f.__dict__, "abstentions": ab,
                "reasons": [] if ab else pr.reasons(f), "caveats": pr.caveats(f, ld.stats.get(lid, {})),
                "days": days, "episodes": [self._episode(e) for e in eps], "parse": ld.stats.get(lid, {}),
                "review": self.reviews.get((lid, p.as_of)), **pr.known_unknown(f), "provenance": self.provenance()}

    def _episode(self, e: dict[str, Any]) -> dict[str, Any]:
        ld = self.loaded
        out = {k: v for k, v in e.items() if k not in ("start", "end")}
        out.update({"start": _ist(ld, e["start"]), "end": _ist(ld, e["end"]), "day": ld.day_iso(e["start"] // 1440),
                    "rule": CLASSIFICATION_RULES[e["kind"]], "start_minute": e["start"] % 1440})
        return out

    def day(self, lid: str, day_iso: str, p: pr.Params) -> dict[str, Any]:
        ld = self.loaded
        if lid not in ld.minutes:
            raise KeyError(lid)
        cut = pr.validate(ld, p)
        d = ld.day_index(day_iso)
        if not 0 <= d < cut:
            raise LookupError(f"{day_iso} is not before the as-of cut ({ld.day_iso(cut)}); readings after the cut are "
                              "not shown in an as-of view")
        snap = self.snap(cut)
        v = ld.minutes[lid][d * MIN_PER_DAY:(d + 1) * MIN_PER_DAY]
        c = snap.classes[lid][d * MIN_PER_DAY:(d + 1) * MIN_PER_DAY]
        letters = {UNKNOWN: "U", NO_SUPPLY: "N", LOW: "L", NORMAL: "O", SUSPECT: "S"}
        eps = [self._episode(e) for e in snap.episodes[lid]
               if e["start"] < (d + 1) * MIN_PER_DAY and e["end"] > d * MIN_PER_DAY]
        hf = ld.hour_flags[lid][d * 24:(d + 1) * 24]
        return {"evidence": "SYNTHETIC", "label": LABEL, "location": lid, "day": day_iso, "unit": "V",
                "resolution": "1 minute, IST", "values": [None if np.isnan(x) else int(x) for x in v],
                "classes": "".join(letters[int(x)] for x in c),
                "class_legend": {"U": "unknown (blank, conflicting or implausible)", "N": "no supply (< 131 V)",
                                 "L": "low voltage (131 to < 205 V)", "O": "normal (>= 205 V)",
                                 "S": "suspect (stuck sensor)"},
                "hour_flags": [[n for b, n in HOUR_FLAG_NAMES.items() if int(x) & b] for x in hf],
                "episodes": eps, "times": self.times(p, cut), "provenance": self.provenance()}

    # ------------------------------------------------------------------ reviews
    def add_review(self, lid: str, as_of: str, decision: str, note: str) -> dict[str, Any]:
        if lid not in self.loaded.minutes:
            raise KeyError(lid)
        if decision not in DECISIONS:
            raise ValueError(f"decision must be one of {list(DECISIONS)}")
        pr.validate(self.loaded, pr.Params(as_of=as_of, lookback=7))
        clean = "".join(ch for ch in note if ch.isprintable())[:280]
        key = (lid, as_of)
        with self._lock:
            if key not in self.reviews and len(self.reviews) >= MAX_REVIEWS:
                raise OverflowError(f"at most {MAX_REVIEWS} reviews per session; reset to clear")
            self.reviews.pop(key, None)
            self.reviews[key] = {"location": lid, "as_of": as_of, "decision": decision,
                                 "decision_label": DECISIONS[decision], "note": clean, "reviewed_at": now_utc(),
                                 "stored": "in memory for this session only", "evidence": "PROPOSED"}
            return self.reviews[key]

    def list_reviews(self, as_of: str | None = None) -> list[dict[str, Any]]:
        return [r for (_, a), r in self.reviews.items() if as_of is None or a == as_of]

    def reset(self) -> int:
        with self._lock:
            n = len(self.reviews)
            self.reviews.clear()
            return n

    # ------------------------------------------------------------------ report
    def report(self, p: pr.Params) -> dict[str, Any]:
        q = self.queue(p)
        times = q["times"]
        body = {
            "report": "UrjaSetu reliability investigation report", "engine": ENGINE_VERSION,
            "evidence": "SYNTHETIC", "label": LABEL, "evidence_classes": EVIDENCE_CLASSES,
            "params": q["params"],
            "times": {k: v for k, v in times.items() if k not in ("ingested_at", "processed_at")},
            "dataset": self.datasets()[0], "provenance": q["provenance"], "thresholds": thresholds(),
            "queue": q["queue"], "comparison": q["comparison"], "research": q["research"],
            "product_decision": product_decision(), "reviews": self.list_reviews(p.as_of),
            "limitations": list(LIMITATIONS), "never_claimed": list(NEVER_CLAIMED),
            "actions_taken": "none: this report is PROPOSED decision support; nothing was sent, issued or done",
        }
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        return {**body, "content_sha256": digest,
                "clock": {"ingested_at": times["ingested_at"], "processed_at": times["processed_at"],
                          "generated_at": now_utc(),
                          "note": "wall-clock times; excluded from content_sha256"}}

    def report_csv(self, p: pr.Params) -> str:
        rep = self.report(p)
        q = rep["queue"]
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(["evidence", "as_of", "window_from", "window_to", "rank", "status", "location", "name",
                    "district", "category", "connection", "sustained", "sustained_min", "brief", "ambiguous",
                    "lower_bound", "observed_days", "trusted_share", "evening_share", "evening_low_share",
                    "reasons", "caveats", "abstentions", "review", "review_note", "engine", "data_sha256",
                    "report_sha256"])
        for it in q["items"] + q["abstentions"]:
            f = it["features"]
            rv = it.get("review") or {}
            w.writerow(["SYNTHETIC", q["as_of"], q["window"]["from"], q["window"]["to"], it["rank"] or "",
                        it["status"], it["location"], it["card"]["name"], it["card"]["district"],
                        it["card"]["category"], it["card"]["connection"], f["n_sustained"], f["sustained_min"],
                        f["n_brief"], f["n_ambiguous"], f["n_lower_bound"], f["observed_days"], f["trusted_share"],
                        "" if f["evening_share"] is None else f["evening_share"],
                        "" if f["evening_low_share"] is None else f["evening_low_share"],
                        ";".join(r["code"] for r in it["reasons"]),
                        ";".join(c["code"] for c in it["caveats"]),
                        ";".join(a["code"] for a in it.get("abstentions", [])),
                        rv.get("decision", ""), rv.get("note", ""), ENGINE_VERSION,
                        self.fixture.data_sha256[:16], rep["content_sha256"][:16]])
        return buf.getvalue()


def _params(p: pr.Params) -> dict[str, Any]:
    return {"dataset": DATASET_ID, "as_of": p.as_of, "lookback": p.lookback, "budget": p.budget,
            "category": p.category, "connection": p.connection, "district": p.district, "q": p.q, "sort": p.sort}


def meta(wb: Workbench) -> dict[str, Any]:
    ld = wb.loaded
    opts = pr.as_of_options(ld)
    default = next(o for o in reversed(opts) if o["outcome"] and o["max_lookback"] >= 28)
    locs = [wb.location_card(lid) for lid in ld.minutes]
    return {
        "product": "UrjaSetu Reliability Investigation Workbench", "engine": ENGINE_VERSION, "evidence": "SYNTHETIC",
        "label": LABEL, "evidence_classes": EVIDENCE_CLASSES, "datasets": wb.datasets(),
        "as_of_options": opts, "lookbacks": list(pr.LOOKBACKS), "budget": {"min": pr.BUDGET_MIN, "max": pr.BUDGET_MAX},
        "sorts": list(pr.SORTS), "defaults": {"dataset": DATASET_ID, "as_of": default["as_of"], "lookback": 28,
                                              "budget": 3, "sort": "priority"},
        "filters": {"category": sorted({c["category"] for c in locs}),
                    "connection": sorted({c["connection"] for c in locs}),
                    "district": sorted({c["district"] for c in locs})},
        "statuses": pr.STATUS, "reasons": pr.REASONS, "caveats": pr.CAVEATS,
        "abstentions": {k: {"label": v[0], "next_step": v[1]} for k, v in pr.ABSTAIN.items()},
        "classification_rules": CLASSIFICATION_RULES, "thresholds": thresholds(), "decisions": DECISIONS,
        "methods": {k: {"label": v[0], "role": v[1], "evidence": v[2]} for k, v in pr.METHODS.items()},
        "product_decision": product_decision(), "research": research_reference(),
        "limitations": list(LIMITATIONS), "never_claimed": list(NEVER_CLAIMED),
        "integrations": "none: no utility, meter-data, SCADA, messaging or device system is connected",
        "provenance": wb.provenance(), "hour_flag_names": list(HOUR_FLAG_NAMES.values()),
        "flag_bits": {"DUPLICATE": F_DUPLICATE, "CONFLICT": F_CONFLICT, "IMPLAUSIBLE": F_IMPLAUSIBLE,
                      "OFFLINE_MARKED": F_OFFLINE_MARKED},
    }
