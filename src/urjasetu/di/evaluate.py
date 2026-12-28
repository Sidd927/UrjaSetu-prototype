"""One dataset, every method, the same lists (docs/phase5/05 A5, A7-A9): metrics, the deferral policy, abstention,
subgroups, the exclusion-integrity counts and the hash-chained decision ledger.

HONESTY NOTES
- Every method gets the same eligible set E_w, quiet set Q_w and budget K_w, computed at as_of from available days.
- H* is chosen on the inner-validation weeks before any evaluation week is scored, and is then frozen.
- A pick is a PROPOSED inspection. A "true positive" means the location had an evening interruption in the week
  after the list was made; it does not mean an inspection would have found or prevented anything.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import ACTION_STATUS, DI_ENGINE_VERSION
from .config import (
    BAND_REFITS,
    BUDGET_SENSITIVITIES,
    BUDGET_SHARE,
    EXCLUSION_CODES,
    H_STAR_CANDIDATES,
    LABEL_KNOWN_LAG_WEEKS,
    LEAD_OK_HOURS,
    S5_NULL_PERMUTATIONS,
    SUBGROUP_MIN_POSITIVES,
    SUGGESTED_INSPECTION,
    SYN_EVAL,
    SYN_INNER,
    SYN_TRAIN,
    SYN_UNUSED,
    TRAIL_WEEKS,
    WIDE_BAND,
    config_hash,
)
from .features import FEATURES, Dataset, Panel, build_panel
from .methods import (
    RULE_REASON,
    RULES,
    LRModel,
    bootstrap_band,
    fit_lr,
    inputs,
    matrix,
    order_by,
    reason_codes,
    rule_order,
    rule_score,
)
from .synth import rng_for

LISTS = ("new", "full")
RULE_METHODS = ("R", "H7", "H28", "H84", "Hall28", "Hrec", "S", "Vrule", "Oracle")
LR_METHODS = ("H-LR", "V-LR", "G-LR", "M", "HS-LR", "HG-LR", "MG", "Full")
G_METHODS = ("G-LR", "HG-LR", "MG", "Full")
TALLY_FIELDS = ("picks", "picks_known", "tp", "pos_known", "n_known", "sev_pos", "sev_tp")


@dataclass(frozen=True)
class Split:
    train: tuple[int, ...]
    inner: tuple[int, ...]
    evaluate: tuple[int, ...]
    unused: tuple[int, ...] = ()

    def early(self) -> tuple[int, ...]:
        return tuple(w for w in self.train if w not in set(self.inner))


SYN_SPLIT = Split(SYN_TRAIN, SYN_INNER, SYN_EVAL, SYN_UNUSED)


def population(panel: Panel, i: int, kind: str) -> np.ndarray:
    return panel.Q[i] if kind == "new" else panel.E[i]


def list_size(panel: Panel, i: int, kind: str, share: float = BUDGET_SHARE) -> int:
    k = max(1, math.ceil(share * int(panel.E[i].sum())))
    return int(min(k, int(population(panel, i, kind).sum())))


def _rows(panel: Panel, weeks: tuple[int, ...], kind: str, target: np.ndarray, extra: np.ndarray | None = None
          ) -> tuple[np.ndarray, np.ndarray]:
    ii, ll = [], []
    for w in weeks:
        i = panel.index(w)
        m = population(panel, i, kind) & np.isfinite(target[i])
        if extra is not None:
            m = m & extra
        loc = np.flatnonzero(m)
        ii.append(np.full(loc.size, i))
        ll.append(loc)
    return np.concatenate(ii).astype(np.int64), np.concatenate(ll).astype(np.int64)


def _feats(panel: Panel, ii: np.ndarray, ll: np.ndarray, features: tuple[str, ...]) -> np.ndarray:
    if not features:
        return np.zeros((ii.size, 0))
    return np.column_stack([panel.X[f][ii, ll] for f in features])


def _week_X(panel: Panel, i: int) -> dict[str, np.ndarray]:
    return {f: panel.X[f][i] for f in FEATURES}


@dataclass
class Context:
    ds: Dataset
    panel: Panel
    split: Split
    hashes: np.ndarray
    group_a: np.ndarray
    lr_methods: tuple[str, ...]
    models: dict[tuple[str, str, str], LRModel] = field(default_factory=dict)   # (method, list, "early"|"full")


def fit_models(ctx: Context) -> None:
    """A7 fits on group-A training rows of each list's population: "early" (before the inner-validation weeks, for
    choosing H* and for the inner-week predictions of the trailing window) and "full" (the whole training period)."""
    p = ctx.panel
    for kind in LISTS:
        for stage, weeks in (("early", ctx.split.early()), ("full", ctx.split.train)):
            for m in (*ctx.lr_methods, "M-all"):
                if stage == "early" and m not in ("H-LR", "M", "M-all"):
                    continue
                target = p.y_all if m == "M-all" else p.y
                ii, ll = _rows(p, weeks, kind, target, ctx.group_a)
                feats = inputs(m, kind)
                ctx.models[(m, kind, stage)] = fit_lr(_feats(p, ii, ll, feats), target[ii, ll], feats)
            # H-LR fitted on all-hours labels, for H*_all
            ii, ll = _rows(p, weeks, kind, p.y_all, ctx.group_a)
            feats = inputs("H-LR", kind)
            ctx.models[("H-LR-all", kind, stage)] = fit_lr(_feats(p, ii, ll, feats), p.y_all[ii, ll], feats)


def ranking(ctx: Context, method: str, i: int, kind: str, stage: str = "full") -> tuple[np.ndarray, np.ndarray]:
    """(order, score): population indices best first, and one score per location (for AUPRC)."""
    p = ctx.panel
    X = _week_X(p, i)
    pop = population(p, i, kind)
    if method in RULES:
        return rule_order(method, X, pop, ctx.hashes), rule_score(method, X)
    if method == "R":
        rng = rng_for("di-5.0", "R", ctx.ds.name, kind, int(p.weeks[i]))
        order = rng.permutation(np.flatnonzero(pop))
        score = np.zeros(ctx.ds.n_loc)
        score[order] = np.linspace(1.0, 0.0, order.size)
        return order, score
    if method == "Oracle":   # known positives first, then unknown labels, then known negatives (an upper bound)
        y = np.where(np.isfinite(p.y[i]), p.y[i], 0.5)
        return order_by(pop, ctx.hashes, y), y
    model = ctx.models[(method, kind, stage)]
    prob = model.predict(matrix(X, model.features))
    return order_by(pop, ctx.hashes, prob), prob


def _new_tally(n: int) -> dict[str, Any]:
    t: dict[str, Any] = {f: np.zeros(n, np.int64) for f in TALLY_FIELDS}
    t.update({"leads": [], "earliness": [], "scores": [], "labels": [], "probs": [], "plabels": [], "refs": []})
    return t


def _add(t: dict[str, Any], picks: np.ndarray, pop: np.ndarray, y: np.ndarray, sev: np.ndarray, lead: np.ndarray,
         score: np.ndarray, prob: np.ndarray | None, ref: float | None, early: np.ndarray | None) -> None:
    known = np.isfinite(y)
    pos = known & (y == 1)
    t["picks"] += picks
    t["picks_known"] += picks & known
    tp = picks & pos
    t["tp"] += tp
    t["pos_known"] += pop & pos
    t["n_known"] += pop & known
    t["sev_pos"] += pop & (sev == 1)
    t["sev_tp"] += picks & (sev == 1)
    t["leads"] += [float(x) for x in lead[tp]]
    if early is not None:
        t["earliness"] += [int(x) for x in early[tp]]
    sel = pop & known
    t["scores"].append(score[sel])
    t["labels"].append(y[sel])
    if prob is not None and ref is not None:
        t["probs"].append(prob[sel])
        t["plabels"].append(y[sel])
        t["refs"].append(np.full(int(sel.sum()), ref))


def _calibration(p: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Slope and intercept of a logistic recalibration of y on logit(p)."""
    if p.size < 10 or len(np.unique(y)) < 2:
        return float("nan"), float("nan")
    from sklearn.linear_model import LogisticRegression

    lp = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    clf = LogisticRegression(penalty=None, solver="lbfgs", max_iter=2000).fit(lp[:, None], y.astype(int))
    return float(clf.coef_[0][0]), float(clf.intercept_[0])


def summarise(t: dict[str, Any]) -> dict[str, Any]:
    from sklearn.metrics import average_precision_score

    s = {f: int(np.sum(t[f])) for f in TALLY_FIELDS}

    def div(a: float, b: float) -> float | None:
        return round(a / b, 6) if b else None

    out: dict[str, Any] = dict(s)
    out["p_at_k"] = div(s["tp"], s["picks_known"])
    out["recall"] = div(s["tp"], s["pos_known"])
    out["prevalence"] = div(s["pos_known"], s["n_known"])
    out["false_alerts_per_100"] = round(100.0 * (s["picks_known"] - s["tp"]) / s["n_known"], 4) if s["n_known"] else None
    out["severe_recall"] = div(s["sev_tp"], s["sev_pos"])
    out["visits_per_finding"] = round(s["picks_known"] / s["tp"], 3) if s["tp"] else None
    out["visits_per_severe"] = round(s["picks_known"] / s["sev_tp"], 3) if s["sev_tp"] else None
    labels = np.concatenate(t["labels"]) if t["labels"] else np.zeros(0)
    scores = np.concatenate(t["scores"]) if t["scores"] else np.zeros(0)
    out["auprc"] = (round(float(average_precision_score(labels, scores)), 6)
                    if labels.size and 0 < labels.sum() < labels.size else None)
    leads = np.array(t["leads"], float)
    out["lead_h"] = ({"n": int(leads.size), "median": round(float(np.median(leads)), 2),
                      "p10": round(float(np.percentile(leads, 10)), 2), "p90": round(float(np.percentile(leads, 90)), 2),
                      "share_ge48": round(float((leads >= LEAD_OK_HOURS).mean()), 4)} if leads.size else {"n": 0})
    ear = np.array(t["earliness"], float)
    out["earliness_weeks"] = ({"n": int(ear.size), "mean": round(float(ear.mean()), 3),
                               "share_ge1": round(float((ear >= 1).mean()), 4)} if ear.size else {"n": 0})
    if t["probs"]:
        pr, yl, rf = np.concatenate(t["probs"]), np.concatenate(t["plabels"]), np.concatenate(t["refs"])
        if pr.size:
            brier, ref = float(np.mean((pr - yl) ** 2)), float(np.mean((rf - yl) ** 2))
            slope, icpt = _calibration(pr, yl)
            out.update({"brier": round(brier, 6), "brier_ref": round(ref, 6),
                        "bss": round(1.0 - brier / ref, 6) if ref > 0 else None,
                        "se_sum": float(np.sum((pr - yl) ** 2)), "se_ref_sum": float(np.sum((rf - yl) ** 2)),
                        "cal_slope": None if math.isnan(slope) else round(slope, 4),
                        "cal_intercept": None if math.isnan(icpt) else round(icpt, 4)})
    return out


def _earliness(picked_hist: list[np.ndarray], current: np.ndarray) -> np.ndarray:
    """For each location, consecutive earlier evaluation weeks on the same list."""
    run = np.zeros(current.size, np.int64)
    alive = np.ones(current.size, bool)
    for prev in reversed(picked_hist):
        alive &= prev
        run += alive
    return run


def choose_h_star(ctx: Context, kind: str, target_name: str = "y") -> tuple[str, dict[str, float | None]]:
    """A7: the best event-history candidate by precision on the inner-validation weeks (ties: the earlier one)."""
    p = ctx.panel
    target = p.y if target_name == "y" else p.y_all
    scores: dict[str, float | None] = {}
    for cand in H_STAR_CANDIDATES[kind]:
        tp = known = 0
        for w in ctx.split.inner:
            i = p.index(w)
            m = cand
            if cand == "H-LR" and target_name == "y_all":
                m = "H-LR-all"
            order, _ = ranking(ctx, m, i, kind, stage="early")
            pick = order[: list_size(p, i, kind)]
            y = target[i][pick]
            known += int(np.isfinite(y).sum())
            tp += int((y == 1).sum())
        scores[cand] = round(tp / known, 6) if known else None
    best = max(H_STAR_CANDIDATES[kind], key=lambda c: (scores[c] if scores[c] is not None else -1.0,
                                                        -H_STAR_CANDIDATES[kind].index(c)))
    return best, scores


def evaluate_dataset(ds: Dataset, split: Split = SYN_SPLIT, keep_detail: bool = False, ledger: bool = False,
                     tallies: bool = False, band: bool = True) -> dict[str, Any]:
    """Run 05 A5-A9 on one dataset. Returns JSON-able results (and, on request, the detail and ledger entries)."""
    weeks_all = tuple(sorted(set(split.train) | set(split.inner) | set(split.evaluate)))
    panel = build_panel(ds, weeks_all)
    group_b = ds.group_b()
    has_g = ds.stress_share is not None
    lr_methods = tuple(m for m in LR_METHODS if has_g or m not in G_METHODS)
    ctx = Context(ds, panel, split, ds.hashes(), ~group_b, lr_methods)
    fit_models(ctx)
    hstar = {kind: choose_h_star(ctx, kind) for kind in LISTS}
    hstar_all = {kind: choose_h_star(ctx, kind, "y_all") for kind in LISTS}

    def as_method(name: str, all_hours: bool = False) -> str:
        return "H-LR-all" if (name == "H-LR" and all_hours) else name

    methods = (*RULE_METHODS, *lr_methods)
    tally = {(m, k): _new_tally(ds.n_loc) for m in methods for k in LISTS}
    tally_all = {(m, k): _new_tally(ds.n_loc) for m in ("M-all", "H*all") for k in LISTS}
    sys_tally = _new_tally(ds.n_loc)
    sens = {(share, m, k): _new_tally(ds.n_loc) for share in BUDGET_SENSITIVITIES for m in ("M", "H*", "system")
            for k in LISTS if not (m == "system" and k == "full")}
    picked_hist: dict[tuple[str, str], list[np.ndarray]] = {(m, k): [] for m in (*methods, "system") for k in LISTS}
    integrity = {"excluded_on_list": 0, "decisions_without_code": 0, "excluded_rows_without_code": 0,
                 "list_size_errors": 0}

    # --- the trailing window for DEFER_TO_HISTORY and CALIBRATION_DEGRADED, first filled from inner weeks
    hist: dict[int, dict[str, float]] = {}

    def week_stats(i: int, stage: str, hname: str) -> tuple[dict[str, float], np.ndarray, np.ndarray, np.ndarray]:
        k = list_size(panel, i, "new")
        om, pm = ranking(ctx, "M", i, "new", stage)
        oh, _ = ranking(ctx, hname, i, "new", stage)
        y = panel.y[i]
        pm_pick, ph_pick = om[:k], oh[:k]
        q = panel.Q[i] & np.isfinite(y)
        ref = ctx.models[("M", "new", stage)].prevalence
        stats = {"tp_m": float(np.sum(y[pm_pick] == 1)), "tp_h": float(np.sum(y[ph_pick] == 1)),
                 "se_m": float(np.sum((pm[q] - y[q]) ** 2)), "se_ref": float(np.sum((ref - y[q]) ** 2))}
        return stats, om, oh, pm

    hname_new = hstar["new"][0]
    for w in split.inner:
        hist[w] = week_stats(panel.index(w), "early", hname_new)[0]
    predicted_weeks = sorted(set(split.inner) | set(split.evaluate))

    # --- per-location checks for M (A8): band and OUT_OF_RANGE, on every evaluation row of each population
    bands: dict[str, dict[int, tuple[np.ndarray, np.ndarray]]] = {k: {} for k in LISTS}
    if band:
        for kind in LISTS:
            ii, ll = _rows(panel, split.train, kind, panel.y, ctx.group_a)
            feats = inputs("M", kind)
            Xtr, ytr = _feats(panel, ii, ll, feats), panel.y[ii, ll]
            ei, el = [], []
            for w in split.evaluate:
                i = panel.index(w)
                locs = np.flatnonzero(population(panel, i, kind))
                ei.append(np.full(locs.size, i))
                el.append(locs)
            e_i, e_l = np.concatenate(ei).astype(np.int64), np.concatenate(el).astype(np.int64)
            rng = rng_for("di-5.0", "band", ds.name, kind)
            p10, p90 = bootstrap_band(Xtr, ytr, ll, feats, _feats(panel, e_i, e_l, feats), BAND_REFITS, rng)
            for i in np.unique(e_i):
                sel = e_i == i
                lo_arr, hi_arr = np.full(ds.n_loc, np.nan), np.full(ds.n_loc, np.nan)
                lo_arr[e_l[sel]], hi_arr[e_l[sel]] = p10[sel], p90[sel]
                bands[kind][int(i)] = (lo_arr, hi_arr)

    weekly: list[dict[str, Any]] = []
    detail_weeks: dict[int, dict[str, Any]] = {}
    ledger_rows: list[dict[str, Any]] = []
    abst = {c: 0 for c in EXCLUSION_CODES}
    abst.update({"rows": 0, "E": 0, "Q": 0, "wide_band_q": 0, "oor_q": 0, "wide_band_pick": 0, "oor_pick": 0,
                 "sys_picks": 0, "q_rows_banded": 0})
    m_full_new = ctx.models[("M", "new", "full")]

    for w in split.evaluate:
        i = panel.index(w)
        y, ya, sev, lead = panel.y[i], panel.y_all[i], panel.severe[i], panel.lead_h[i]
        stats, _, _, pm = week_stats(i, "full", hname_new)
        hist[w] = stats
        window = [v for v in predicted_weeks if v <= w - LABEL_KNOWN_LAG_WEEKS and v in hist][-TRAIL_WEEKS:]
        tp_m = sum(hist[v]["tp_m"] for v in window)
        tp_h = sum(hist[v]["tp_h"] for v in window)
        defer = bool(tp_m <= tp_h)
        cal_deg = bool(sum(hist[v]["se_m"] for v in window) > sum(hist[v]["se_ref"] for v in window))
        orders: dict[tuple[str, str], np.ndarray] = {}
        for kind in LISTS:
            pop = population(panel, i, kind)
            k = list_size(panel, i, kind)
            if k > int(pop.sum()) or (kind == "full" and k != min(panel.K[i], int(pop.sum()))):
                integrity["list_size_errors"] += 1
            for m in methods:
                order, score = ranking(ctx, m, i, kind)
                orders[(m, kind)] = order
                picks = np.zeros(ds.n_loc, bool)
                picks[order[:k]] = True
                code_any = np.zeros(ds.n_loc, bool)
                for c in EXCLUSION_CODES:
                    code_any |= panel.codes[c][i]
                integrity["excluded_on_list"] += int((picks & (~pop | code_any)).sum())
                prob = score if m in lr_methods else None
                ref = ctx.models[(m, kind, "full")].prevalence if m in lr_methods else None
                early = _earliness(picked_hist[(m, kind)], picks)
                _add(tally[(m, kind)], picks, pop, y, sev, lead, score, prob, ref, early)
                picked_hist[(m, kind)].append(picks)
            # all-hours comparison (descriptive): M-all and H* chosen on Y_all
            for name, real in (("M-all", "M-all"), ("H*all", as_method(hstar_all[kind][0], True))):
                order, score = ranking(ctx, real, i, kind)
                picks = np.zeros(ds.n_loc, bool)
                picks[order[:k]] = True
                prob = score if real in ("M-all", "H-LR-all") else None
                ref = ctx.models[(real, kind, "full")].prevalence if prob is not None else None
                _add(tally_all[(name, kind)], picks, pop, ya, np.full(ds.n_loc, np.nan), np.full(ds.n_loc, np.nan),
                     score, prob, ref, None)
            # budget sensitivities
            for share in BUDGET_SENSITIVITIES:
                ks = list_size(panel, i, kind, share)
                for name in ("M", "H*", "system"):
                    if name == "system" and kind == "full":
                        continue
                    src = "M" if name == "M" else hstar[kind][0]
                    if name == "system":
                        src = hstar["new"][0] if defer else "M"
                    o = orders[(src, kind)]
                    picks = np.zeros(ds.n_loc, bool)
                    picks[o[:ks]] = True
                    _add(sens[(share, name, kind)], picks, pop, y, sev, lead, np.zeros(ds.n_loc), None, None, None)

        # --- the system policy on the new-problem list
        k_new = list_size(panel, i, "new")
        sys_order = orders[(hname_new, "new")] if defer else orders[("M", "new")]
        sys_picks = np.zeros(ds.n_loc, bool)
        sys_picks[sys_order[:k_new]] = True
        early = _earliness(picked_hist[("system", "new")], sys_picks)
        _add(sys_tally, sys_picks, panel.Q[i], y, sev, lead, np.zeros(ds.n_loc), None, None, early)
        picked_hist[("system", "new")].append(sys_picks)
        lo_b, hi_b = bands["new"].get(i, (np.full(ds.n_loc, np.nan), np.full(ds.n_loc, np.nan)))
        wide = (hi_b - lo_b) > WIDE_BAND
        oor = m_full_new.out_of_range(matrix(_week_X(panel, i), m_full_new.features))
        q = panel.Q[i]
        abst["rows"] += ds.n_loc
        abst["E"] += int(panel.E[i].sum())
        abst["Q"] += int(q.sum())
        for c in EXCLUSION_CODES:
            abst[c] += int(panel.codes[c][i].sum())
        abst["q_rows_banded"] += int((q & np.isfinite(lo_b)).sum())
        abst["wide_band_q"] += int((q & wide).sum())
        abst["oor_q"] += int((q & oor).sum())
        abst["wide_band_pick"] += int((sys_picks & wide).sum())
        abst["oor_pick"] += int((sys_picks & oor).sum())
        abst["sys_picks"] += int(sys_picks.sum())
        code_any = np.zeros(ds.n_loc, bool)
        for c in EXCLUSION_CODES:
            code_any |= panel.codes[c][i]
        integrity["excluded_rows_without_code"] += int((~panel.E[i] & ~code_any & ~_no_recent_data(panel, i)).sum())
        reasons: dict[int, list[str]] = {}
        Xw = _week_X(panel, i)
        hmodel = ctx.models.get((hname_new, "new", "full"))
        for loc in np.flatnonzero(sys_picks):
            if defer:
                codes = (reason_codes(hmodel, matrix(Xw, hmodel.features)[loc]) if hmodel is not None
                         else [RULE_REASON[hname_new]])
            else:
                codes = reason_codes(m_full_new, matrix(Xw, m_full_new.features)[loc])
            reasons[int(loc)] = codes
            if not codes:
                integrity["decisions_without_code"] += 1
        weekly.append({"week": int(w), "E": int(panel.E[i].sum()), "Q": int(q.sum()), "K": int(panel.K[i]),
                       "k_new": k_new, "defer": defer, "calibration_degraded": cal_deg, "window_weeks": len(window),
                       "tp_m_window": tp_m, "tp_h_window": tp_h,
                       "sys_tp": int(np.sum((y == 1) & sys_picks)), "sys_known": int(np.sum(np.isfinite(y) & sys_picks))})
        if keep_detail:
            detail_weeks[int(w)] = {"i": i, "orders": {f"{m}|{k}": o for (m, k), o in orders.items()},
                                    "sys_order": sys_order, "k_new": k_new, "k_full": list_size(panel, i, "full"),
                                    "defer": defer, "calibration_degraded": cal_deg, "p_m": pm,
                                    "band": (lo_b, hi_b), "wide": wide, "oor": oor, "reasons": reasons,
                                    "window": window, "tp_m_window": tp_m, "tp_h_window": tp_h}
        if ledger:
            ledger_rows += _ledger_week(ds, panel, i, w, defer, cal_deg, hname_new, sys_order, k_new, pm, lo_b, hi_b,
                                        wide, oor, reasons, orders[("M", "full")][: list_size(panel, i, "full")])

    if ledger:
        ledger_rows = _interleave_outcomes(ds, panel, split, ledger_rows)

    # --- the S-5 control: M fitted on permuted training labels. Erratum E1 (05 Part B): the gate permutes across all
    # training rows; the registered within-week permutation keeps the between-week (seasonal) link between features
    # and labels, which a model may use legitimately, so it is reported as descriptive only.
    ii, ll = _rows(panel, split.train, "new", panel.y, ctx.group_a)
    feats = inputs("M", "new")
    Xtr = _feats(panel, ii, ll, feats)
    ytr = panel.y[ii, ll]
    controls: dict[str, dict[str, Any]] = {}
    for variant in ("all_rows", "within_weeks"):
        prng = rng_for("di-5.0", "S-5", variant, ds.name)
        yperm = ytr.copy()
        if variant == "all_rows":
            yperm = yperm[prng.permutation(yperm.size)]
        else:
            for wi in np.unique(ii):
                sel = np.flatnonzero(ii == wi)
                yperm[sel] = yperm[sel][prng.permutation(sel.size)]
        mperm = fit_lr(Xtr, yperm, feats)
        ctl = _new_tally(ds.n_loc)
        for w in split.evaluate:
            i = panel.index(w)
            prob = mperm.predict(matrix(_week_X(panel, i), mperm.features))
            order = order_by(panel.Q[i], ctx.hashes, prob)
            picks = np.zeros(ds.n_loc, bool)
            picks[order[: list_size(panel, i, "new")]] = True
            _add(ctl, picks, panel.Q[i], panel.y[i], panel.severe[i], panel.lead_h[i], prob, None, None, None)
        controls[variant] = summarise(ctl)
    # Erratum E2 (05 Part B), descriptive only: the no-label null of the S-5 statistic. A model fitted on permuted
    # labels ranks along a random direction of informative inputs, and that beats a random order on average when
    # risk is skewed, so its expected precision is above the prevalence even without leakage.
    null_pak = []
    for j in range(S5_NULL_PERMUTATIONS):
        prng = rng_for("di-5.0", "S-5-null", ds.name, j)
        mnull = fit_lr(Xtr, ytr[prng.permutation(ytr.size)], feats)
        null_pak.append(_pooled_p_at_k(panel, split, ctx.hashes, mnull))
    controls["no_label_null"] = {"permutations": S5_NULL_PERMUTATIONS,
                                 "p_at_k_mean": float(np.nanmean(null_pak)) if null_pak else None}

    res_methods = {m: {k: summarise(tally[(m, k)]) for k in LISTS} for m in methods}
    res_methods["H*"] = {k: dict(res_methods[hstar[k][0]][k], method=hstar[k][0]) for k in LISTS}
    sys_s = summarise(sys_tally)
    n_eval = len(split.evaluate)
    out: dict[str, Any] = {
        "dataset": {"name": ds.name, "track": ds.track, "label": ds.label, "n_loc": ds.n_loc, "n_days": ds.n_days,
                    "group_b": int(group_b.sum()), **{k: v for k, v in ds.meta.items() if k in ("seed",
                                                                                                "world_type")}},
        "engine": DI_ENGINE_VERSION, "config_hash": config_hash(), "action_status": ACTION_STATUS,
        "split": {"train": [split.train[0], split.train[-1]], "inner": [split.inner[0], split.inner[-1]],
                  "evaluate": [split.evaluate[0], split.evaluate[-1]], "unused": list(split.unused)},
        "sizes": {"weeks": n_eval, "E_mean": round(abst["E"] / n_eval, 3), "Q_mean": round(abst["Q"] / n_eval, 3),
                  "q_share": round(abst["Q"] / abst["E"], 4) if abst["E"] else None,
                  "K_mean": round(float(np.mean([r["K"] for r in weekly])), 3),
                  "k_new_mean": round(float(np.mean([r["k_new"] for r in weekly])), 3)},
        "h_star": {k: {"method": hstar[k][0], "inner_p_at_k": hstar[k][1]} for k in LISTS},
        "h_star_all": {k: {"method": hstar_all[k][0], "inner_p_at_k": hstar_all[k][1]} for k in LISTS},
        "methods": res_methods,
        "system": {"new": sys_s, "defer_weeks": round(float(np.mean([r["defer"] for r in weekly])), 4),
                   "calibration_degraded_weeks": round(float(np.mean([r["calibration_degraded"] for r in weekly])), 4)},
        "all_hours": {name: {k: summarise(tally_all[(name, k)]) for k in LISTS} for name in ("M-all", "H*all")},
        "sensitivity": {f"K{share * 100:g}%": {name: {k: summarise(sens[(share, name, k)]) for k in LISTS
                                                      if not (name == "system" and k == "full")}
                                               for name in ("M", "H*", "system")} for share in BUDGET_SENSITIVITIES},
        "control": _control(controls, res_methods["R"]["new"]["prevalence"]),
        "subgroups": _subgroups(ds, panel, tally, sys_tally, hstar),
        "abstention": _abstention(abst, weekly),
        "integrity": integrity,
        "models": {f"{m}|{k}": ctx.models[(m, k, "full")].summary() for m in ("M", "H-LR", "MG") for k in LISTS
                   if (m, k, "full") in ctx.models},
        "weekly": weekly,
        "methods_run": list(methods), "methods_not_run": [m for m in LR_METHODS if m not in lr_methods],
    }
    if not has_g:
        out["methods_not_run_reason"] = "not run: no IEX file (gap context unavailable)"
    if tallies:
        out["tallies"] = {f"{m}|{k}": {f: tally[(m, k)][f].tolist() for f in TALLY_FIELDS}
                          for m in methods for k in LISTS}
        out["tallies"]["system|new"] = {f: sys_tally[f].tolist() for f in TALLY_FIELDS}
        for m in ("M", "H*", "system"):
            for lk in LISTS:
                if (m, lk) == ("system", "full"):
                    continue
                for share in BUDGET_SENSITIVITIES:
                    out["tallies"][f"{m}|{lk}|K{share * 100:g}%"] = {f: sens[(share, m, lk)][f].tolist()
                                                                      for f in TALLY_FIELDS}
        for name in ("M-all", "H*all"):
            for lk in LISTS:
                out["tallies"][f"{name}|{lk}"] = {f: tally_all[(name, lk)][f].tolist() for f in TALLY_FIELDS}
        out["calibration_rows"] = _calibration_rows(ctx, tally)
        out["subgroup_of_location"] = {a: [str(x) for x in v] for a, v in _subgroup_attrs(ds, panel).items()}
        out["group_b_mask"] = group_b.tolist()
    if keep_detail:
        out["_detail"] = {"ctx": ctx, "weeks": detail_weeks, "hstar": hstar}
    if ledger:
        out["_ledger"] = ledger_rows
    return out


def _pooled_p_at_k(panel: Panel, split: Split, hashes: np.ndarray, model: LRModel) -> float:
    """P@K of one fitted model on the new-problem list, pooled over the evaluation weeks (as ``summarise``)."""
    tp = known = 0
    for w in split.evaluate:
        i = panel.index(w)
        prob = model.predict(matrix(_week_X(panel, i), model.features))
        picks = order_by(panel.Q[i], hashes, prob)[: list_size(panel, i, "new")]
        yk = panel.y[i][picks]
        tp += int(np.sum(yk == 1))
        known += int(np.sum(np.isfinite(yk)))
    return tp / known if known else float("nan")


def _control(controls: dict[str, dict[str, Any]], prev: float | None) -> dict[str, Any]:
    def delta(c: dict[str, Any]) -> float | None:
        return round(c["p_at_k"] - prev, 6) if c["p_at_k"] is not None and prev is not None else None

    null = controls["no_label_null"]
    null_delta = (round(null["p_at_k_mean"] - prev, 6)
                  if null["p_at_k_mean"] is not None and np.isfinite(null["p_at_k_mean"]) and prev is not None
                  else None)
    gate_delta = delta(controls["all_rows"])
    return {"prevalence_new": prev, "M_permuted_all_rows_new": controls["all_rows"],
            "M_permuted_within_weeks_new": controls["within_weeks"], "delta_vs_R": gate_delta,
            "delta_vs_R_within_weeks_descriptive": delta(controls["within_weeks"]),
            "no_label_null": {"permutations": null["permutations"], "delta_vs_R_mean": null_delta,
                              "gate_minus_null": (round(gate_delta - null_delta, 6)
                                                  if gate_delta is not None and null_delta is not None else None)},
            "note": "S-5 uses labels permuted across all training rows (erratum E1, 05 Part B); the registered "
                    "within-week permutation is descriptive only. no_label_null (erratum E2, descriptive) is the "
                    "mean over further all-rows permutations: the S-5 statistic's expected value without leakage"}


def _no_recent_data(panel: Panel, i: int) -> np.ndarray:
    return panel.codes["STALE"][i]


def _calibration_rows(ctx: Context, tally: dict[tuple[str, str], dict[str, Any]]) -> dict[str, Any]:
    """Per-location squared-error sums for M on the new-problem list (Track P cluster bootstrap of BSS)."""
    p = ctx.panel
    model = ctx.models[("M", "new", "full")]
    se = np.zeros(ctx.ds.n_loc)
    se_ref = np.zeros(ctx.ds.n_loc)
    for w in ctx.split.evaluate:
        i = p.index(w)
        q = p.Q[i] & np.isfinite(p.y[i])
        prob = model.predict(matrix(_week_X(p, i), model.features))
        se[q] += (prob[q] - p.y[i][q]) ** 2
        se_ref[q] += (model.prevalence - p.y[i][q]) ** 2
    return {"se": se.tolist(), "se_ref": se_ref.tolist()}


def _subgroup_attrs(ds: Dataset, panel: Panel) -> dict[str, np.ndarray]:
    out: dict[str, np.ndarray] = {}
    for a in ("area", "region", "connection", "category", "state", "connection_type"):
        if a in ds.attrs:
            out[a] = np.asarray(ds.attrs[a]).astype(str)
    from .minutes import ev_observed

    share = ev_observed(ds.daily).mean(axis=1)
    cuts = np.quantile(share, [1 / 3, 2 / 3])
    out["coverage_tercile"] = np.where(share <= cuts[0], "low", np.where(share <= cuts[1], "mid", "high"))
    return out


def _subgroups(ds: Dataset, panel: Panel, tally: dict[tuple[str, str], dict[str, Any]], sys_tally: dict[str, Any],
               hstar: dict[str, tuple[str, dict[str, float | None]]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    src = {"M": tally[("M", "new")], "H*": tally[(hstar["new"][0], "new")], "system": sys_tally}
    for attr, vals in _subgroup_attrs(ds, panel).items():
        groups: dict[str, Any] = {}
        for g in sorted(set(vals.tolist())):
            m = vals == g
            pos = int(src["M"]["pos_known"][m].sum())
            row: dict[str, Any] = {"locations": int(m.sum()), "positives": pos,
                                   "reported": pos >= SUBGROUP_MIN_POSITIVES}
            if pos >= SUBGROUP_MIN_POSITIVES:
                for name, t in src.items():
                    pk, tp = int(t["picks_known"][m].sum()), int(t["tp"][m].sum())
                    row[name] = {"picks_known": pk, "tp": tp, "p_at_k": round(tp / pk, 6) if pk else None,
                                 "recall": round(tp / pos, 6)}
            groups[g] = row
        out[attr] = groups
    return out


def _abstention(a: dict[str, int], weekly: list[dict[str, Any]]) -> dict[str, Any]:
    rows = max(a["rows"], 1)
    return {"rates_of_location_weeks": {c: round(a[c] / rows, 5) for c in EXCLUSION_CODES},
            "eligible_share": round(a["E"] / rows, 5), "quiet_share": round(a["Q"] / rows, 5),
            "wide_band_share_q": round(a["wide_band_q"] / a["q_rows_banded"], 5) if a["q_rows_banded"] else None,
            "out_of_range_share_q": round(a["oor_q"] / a["Q"], 5) if a["Q"] else None,
            "wide_band_share_picks": round(a["wide_band_pick"] / a["sys_picks"], 5) if a["sys_picks"] else None,
            "out_of_range_share_picks": round(a["oor_pick"] / a["sys_picks"], 5) if a["sys_picks"] else None,
            "defer_to_history_weeks": round(float(np.mean([r["defer"] for r in weekly])), 4),
            "calibration_degraded_weeks": round(float(np.mean([r["calibration_degraded"] for r in weekly])), 4)}


def _when(ds: Dataset, day: int) -> str:
    if ds.day0 is not None:
        return str(np.datetime64(int(ds.day0) + int(day), "D")) + "T00:00+05:30"
    return f"SYN-day-{int(day)}"


def _ledger_week(ds: Dataset, panel: Panel, i: int, w: int, defer: bool, cal_deg: bool, hname: str,
                 sys_order: np.ndarray, k_new: int, pm: np.ndarray, lo_b: np.ndarray, hi_b: np.ndarray,
                 wide: np.ndarray, oor: np.ndarray, reasons: dict[int, list[str]], full_picks: np.ndarray
                 ) -> list[dict[str, Any]]:
    rank = {int(loc): r + 1 for r, loc in enumerate(sys_order[:k_new])}
    full = set(int(x) for x in full_picks)
    rows = []
    for loc in range(ds.n_loc):
        codes = [c for c in EXCLUSION_CODES if panel.codes[c][i][loc]]
        if ds.track == "P":
            codes.append("MAPPING_UNKNOWN")
        if np.isfinite(lo_b[loc]) and wide[loc]:
            codes.append("WIDE_BAND")
        if oor[loc]:
            codes.append("OUT_OF_RANGE")
        if cal_deg:
            codes.append("CALIBRATION_DEGRADED")
        if defer:
            codes.append("DEFER_TO_HISTORY")
        rows.append({"kind": "decision", "week": int(w), "as_of": _when(ds, int(panel.as_of[i])),
                     "D": _when(ds, int(panel.D[i])), "location": ds.keys[loc],
                     "method": f"H*={hname}" if defer else "M", "engine": DI_ENGINE_VERSION,
                     "config_hash": config_hash(), "score": round(float(pm[loc]), 6),
                     "band": None if not np.isfinite(lo_b[loc]) else [round(float(lo_b[loc]), 6),
                                                                       round(float(hi_b[loc]), 6)],
                     "eligible": bool(panel.E[i][loc]), "quiet": bool(panel.Q[i][loc]), "codes": codes,
                     "reason_codes": reasons.get(loc, []), "rank_new": rank.get(loc),
                     "lists": {"new": loc in rank, "full": loc in full},
                     "recommendation": SUGGESTED_INSPECTION if loc in rank else None,
                     "status": ACTION_STATUS["recommendation"] if loc in rank else None})
    return rows


def _interleave_outcomes(ds: Dataset, panel: Panel, split: Split, decisions: list[dict[str, Any]]
                         ) -> list[dict[str, Any]]:
    """Decisions in time order; each week's outcomes are appended when they become known (as_of of week w + 2).
    Nothing is overwritten: an outcome is a new entry that refers to its decision week."""
    by_week: dict[int, list[dict[str, Any]]] = {}
    for r in decisions:
        by_week.setdefault(r["week"], []).append(r)
    out: list[dict[str, Any]] = []
    weeks = sorted(by_week)
    pending: list[int] = []
    for w in weeks:
        for pw in [p for p in pending if p <= w - LABEL_KNOWN_LAG_WEEKS]:
            out += _outcomes(ds, panel, pw, w)
            pending.remove(pw)
        out += by_week[w]
        pending.append(w)
    for pw in pending:
        out += _outcomes(ds, panel, pw, pw + LABEL_KNOWN_LAG_WEEKS)
    return out


def _outcomes(ds: Dataset, panel: Panel, week: int, recorded_week: int) -> list[dict[str, Any]]:
    i = panel.index(week)
    rows = []
    for loc in range(ds.n_loc):
        y, sev = panel.y[i][loc], panel.severe[i][loc]
        rows.append({"kind": "outcome", "week": int(week), "recorded_at": _when(ds, 7 * recorded_week),
                     "location": ds.keys[loc], "label_known": bool(np.isfinite(y)),
                     "evening_interruption": None if not np.isfinite(y) else bool(y == 1),
                     "severe": None if not np.isfinite(sev) else bool(sev == 1),
                     "first_event_hours_after_as_of": (None if not np.isfinite(panel.lead_h[i][loc])
                                                       else round(float(panel.lead_h[i][loc]), 2))})
    return rows
