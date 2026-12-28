"""Command-line interface. Works fully offline; no frontend or network required.

Output safety (Stage 4 v1.3, REQ-PROV-04): every command writes only into NEW locations. The defaults are unique
directories under runs/ (runs/<run_id>/<UTC>-<hex>/, runs/benchmarks/<UTC>-<hex>/, runs/suites/<UTC>-<hex>/). An
explicit --out must be a new path outside every protected path (docs/, submission/, ...). There is no overwrite or
force option and no environment bypass; publishing a result into docs/ is a separate, reviewed, manual step.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import yaml

from .canonical_env import current_status
from .config import ScenarioConfig, list_presets, load_preset
from .provenance import BENCHMARK_VERSIONS, forecast_feature_versions, invocation_record, utc_now
from .report import validate_bundle, write_bundle
from .runner import replicate, run_scenario
from .safe_io import DEFAULT_RUNS_ROOT, ProtectedPathError, new_output_dir, write_new_file
from .study_report import StudyReportError, validate_study_report
from .time_features import DEFAULT_VERSION, HISTORICAL_VERSION, TIME_FEATURE_VERSIONS

ROOT = Path(__file__).resolve().parents[3]


def with_harmonic_features(cfg: ScenarioConfig, version: str | None) -> ScenarioConfig:
    """``cfg`` with its time-of-day feature version set to ``version`` (None: unchanged). Re-validated, so the result
    is exactly what a configuration file naming that version would give."""
    if version is None:
        return cfg
    data = cfg.model_dump(mode="json")
    data["forecast"] = {**data["forecast"], "harmonic_features": version}
    return ScenarioConfig.model_validate(data)


def feature_label(version: str) -> str:
    """How every command names the time-of-day feature version it runs (Stage 5M: all interfaces state it)."""
    if version == DEFAULT_VERSION:
        return f"{version} (default for new runs)"
    if version == HISTORICAL_VERSION:
        return f"{version} (historical v1, explicit legacy mode)"
    return version


def _load_cfg(args: argparse.Namespace) -> ScenarioConfig:
    if args.config:  # a scenario SPECIFICATION: without forecast.harmonic_features it runs the default (v2)
        raw = yaml.safe_load(Path(args.config).read_text())
        cfg = ScenarioConfig.model_validate(raw)
    else:
        cfg = load_preset(args.preset)
    if args.seed is not None:
        cfg = cfg.model_copy(update={"seed": args.seed})
    return with_harmonic_features(cfg, args.harmonic_features)


def _print_summary(b: dict[str, Any]) -> None:
    s, led = b["summary"], b["ledger"]
    print(f"run_id       {b['meta']['run_id']}   scenario {b['meta']['scenario']}   seed {b['meta']['seed']}")
    print(f"result_hash  {b['meta']['result_hash']}")
    print("mode         SIMULATION (synthetic data; no real devices)")
    print(f"features     {feature_label(b['meta']['versions']['forecast_harmonic_features'])}")
    print(f"homes        {s['simulated_homes']} simulated, {s['inverter_homes']} with inverters, "
          f"{s['participating_homes']} participating {s['participants_by_mechanism']}")
    print(f"forecast     model={s['forecast_model']}  event days={s['event_days']}  home-events={s['home_events_called']}")
    f = led["flexibility"]
    print(f"flexibility  requested {f['requested_kwh']:.1f} kWh -> delivered {f['delivered_kwh']:.1f} kWh "
          f"({f['delivery_ratio']:.0%}); rebound +{f['rebound_extra_import_kwh']:.1f} kWh; net import change "
          f"{f['net_import_change_kwh']:+.1f} kWh")
    h = s["headline"]
    print(f"reliability  {h['metric']}: baseline {h['baseline']:.2f} -> UrjaSetu {h['urjasetu']:.2f}  "
          f"(avoided {h['avoided']:+.2f})  VERDICT: {h['verdict']}")
    print(f"             unserved avoided {s['unserved_kwh_avoided']:+.2f} kWh, overload avoided "
          f"{s['overload_kwh_avoided']:+.2f} kWh, trips avoided {s['trips_avoided']:+d}, reserve breaches {s['reserve_breaches']}")
    e = b["economics"]["base"]["perspectives"]
    print(f"economics    ₹/yr  resource {e['resource_trc_like']:,.0f} | societal {e['societal']:,.0f} | "
          f"DISCOM {e['discom']:,.0f} | participant {e['participant']:,.0f}   (ASSUMPTIONS)")


def cmd_run(args: argparse.Namespace) -> int:
    from .safe_io import check_not_protected

    check_not_protected(Path(args.out))  # fail fast, before the simulation
    cfg = _load_cfg(args)
    t0 = time.perf_counter()
    b = run_scenario(cfg)
    d = write_bundle(b, Path(args.out))
    _print_summary(b)
    print(f"artefacts    {d}  ({time.perf_counter() - t0:.1f} s)")
    return 0


def cmd_benchmark(args: argparse.Namespace) -> int:
    presets = args.presets.split(",") if args.presets else list_presets()
    import platform as _platform

    import numpy as _np
    import sklearn as _sk

    from . import __version__
    from .runner import CODE_FINGERPRINT

    started = utc_now()  # F-14: the invocation's real start, captured before any work
    if args.out:  # validate the destination before spending minutes on the benchmark
        _check_new_file(Path(args.out))
    cfgs = {p: with_harmonic_features(load_preset(p), args.harmonic_features) for p in presets}
    versions = {c.forecast.harmonic_features for c in cfgs.values()}
    if len(versions) != 1:  # a benchmark is ONE implementation version (Stage 5L); never a mixture
        raise SystemExit(f"refused: the presets resolve to several time-of-day feature versions {sorted(versions)}; "
                         "pass --harmonic-features to run one version")
    features = forecast_feature_versions(cfgs[presets[0]])
    print(f"benchmark    {BENCHMARK_VERSIONS[features['forecast_harmonic_features']]}, features "
          f"{feature_label(features['forecast_harmonic_features'])}  (SIMULATED)", flush=True)
    # Stage 5L: the numerical environment as the running process reports it, and whether it is the canonical
    # execution profile (canonical_env.py). Recorded, never enforced here; a non-canonical benchmark says so.
    env_manifest, env_status = current_status(features["forecast_harmonic_features"])
    out: dict[str, Any] = {"seeds_per_preset": args.seeds, "base_seed": args.seed, "presets": {},
                           "note": "SIMULATED paired experiments; synthetic data; distributions over seeds",
                           "provenance": {"lab_version": __version__, "code_fingerprint": CODE_FINGERPRINT,
                                          "platform": f"{_platform.system()} {_platform.machine()}",
                                          "numpy": _np.__version__, "scikit_learn": _sk.__version__,
                                          "command": f"urjasetu benchmark --seeds {args.seeds}"
                                                     + (f" --seed {args.seed}" if args.seed is not None else "")
                                                     + (f" --presets {args.presets}" if args.presets else "")
                                                     + (f" --harmonic-features {args.harmonic_features}"
                                                        if args.harmonic_features else ""),
                                          # Stage 5L: which implementation version this benchmark is (not a new
                                          # experiment); absent in benchmarks written before Stage 5L (= v1)
                                          "benchmark_version": BENCHMARK_VERSIONS[features["forecast_harmonic_features"]],
                                          **features,
                                          "numerical_profile": env_status,
                                          "numerical_environment": env_manifest}}
    for p in presets:
        cfg = cfgs[p]
        if args.seed is not None:
            cfg = cfg.model_copy(update={"seed": args.seed})
        t0 = time.perf_counter()
        r = replicate(cfg, args.seeds)
        out["presets"][p] = {"description": cfg.description, "stats": r["stats"], "verdicts": r["verdicts"],
                             "seeds": r["seeds"], "rows": r["rows"],
                             "safety_uncertainty": r.get("safety_uncertainty")}
        st = r["stats"]
        print(f"{p:28s} crit-hh avoided mean {st['avoided_critical_interruption_household_hours']['mean']:8.2f} "
              f"[p10 {st['avoided_critical_interruption_household_hours']['p10']:7.2f}, p90 "
              f"{st['avoided_critical_interruption_household_hours']['p90']:7.2f}]  delivered "
              f"{st['delivered_kwh']['mean']:7.1f} kWh  resource ₹{st['resource_inr_per_year']['mean']:>10,.0f}  "
              f"{r['verdicts']}  ({time.perf_counter() - t0:.0f}s)", flush=True)
    out["provenance"]["invocation"] = invocation_record(started_utc=started)
    validate_study_report(out)  # INV-14: refuse to publish a study report without S02/S04 exposure
    text = json.dumps(out, indent=1, sort_keys=True)
    if args.out:
        path = write_new_file(Path(args.out), text, manifest={"command": out["provenance"]["command"]})
    else:
        with new_output_dir("benchmarks") as d:
            path = d.write_text("benchmark.json", text)
            d.write_manifest({"command": out["provenance"]["command"]})
    print(f"wrote {path}")
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.bundle).read_text())
    ok, msg = validate_bundle(data)
    print(("VALID: " if ok else "INVALID: ") + msg)
    return 0 if ok else 1


def cmd_suite(args: argparse.Namespace) -> int:
    from .suite import markdown, run_suite

    if args.out:
        _check_new_file(Path(args.out))
        _check_new_file(Path(args.out).with_suffix(".md"))
    t0 = time.perf_counter()
    hf = {"harmonic_features": args.harmonic_features} if args.harmonic_features else {}  # Stage 5L, only if given
    res = run_suite(seed=args.seed, **hf)
    if args.out:
        out = write_new_file(Path(args.out), json.dumps(res, indent=1, sort_keys=True, default=str))
        write_new_file(out.with_suffix(".md"), markdown(res) + "\n")
    else:
        with new_output_dir("suites") as d:
            out = d.write_text("scenario_suite.json", json.dumps(res, indent=1, sort_keys=True, default=str))
            d.write_text("scenario_suite.md", markdown(res) + "\n")
            d.write_manifest()
    print(f"features     {feature_label(res['forecast_harmonic_features'])}")
    for r in res["rows"]:
        print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['preset']:<28} {r['observed']}")
        for f in r["invariant_failures"]:
            print(f"        invariant: {f}")
    print(f"{res['passed']}/{res['total']} scenarios pass in {time.perf_counter() - t0:.0f} s -> {out} (+ .md)")
    return 0 if res["passed"] == res["total"] else 1


def _check_new_file(path: Path) -> None:
    """Fail fast (before any compute) if a requested output file is protected or already exists."""
    from .safe_io import OutputExistsError, check_not_protected

    check_not_protected(path)
    side = path.with_name(path.name + ".MANIFEST.json")
    for p in (path, side):
        if p.exists() or p.is_symlink():
            raise OutputExistsError(f"output file already exists (no overwrite): {p}")


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn
    uvicorn.run("urjasetu.server:app", host=args.host, port=args.port, log_level="info")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="urjasetu", description="UrjaSetu simulation-first prototype (SIMULATION ONLY)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list scenario presets")
    r = sub.add_parser("run", help="run one paired scenario and write artefacts")
    r.add_argument("--preset", default="normal")
    r.add_argument("--config", help="YAML/JSON scenario file (overrides --preset)")
    r.add_argument("--seed", type=int)
    r.add_argument("--out", default=str(DEFAULT_RUNS_ROOT),
                   help="output root; each run gets a NEW directory <out>/<run_id>/<UTC>-<hex>/ (never overwritten)")
    bm = sub.add_parser("benchmark", help="seeded multi-run benchmark across presets")
    bm.add_argument("--seeds", type=int, default=10)
    bm.add_argument("--seed", type=int)
    bm.add_argument("--presets", help="comma-separated preset names (default: all)")
    bm.add_argument("--out", default=None,
                    help="a NEW file path outside protected paths; default runs/benchmarks/<UTC>-<hex>/benchmark.json")
    su = sub.add_parser("suite", help="run every preset once and check its expected behaviour and invariants")
    su.add_argument("--seed", type=int)
    su.add_argument("--out", default=None,
                    help="a NEW file path outside protected paths; default runs/suites/<UTC>-<hex>/scenario_suite.json")
    v = sub.add_parser("validate", help="re-import a bundle.json and verify its result hash")
    v.add_argument("bundle")
    s = sub.add_parser("serve", help="start the unified server: landing page, simulator, operator console and both APIs")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    feature_help = (f"time-of-day forecast feature version. Default: the preset's own, which is {DEFAULT_VERSION} "
                    f"(the default for new runs since Stage 5M) unless the preset names another; {HISTORICAL_VERSION} "
                    "is the historical v1, an explicit legacy mode for reproducing historical results")
    for sp in (r, bm, su):
        sp.add_argument("--harmonic-features", choices=TIME_FEATURE_VERSIONS, default=None, help=feature_help)
    args = ap.parse_args(argv)
    if args.cmd == "list":
        for p in list_presets():
            print(p, "-", load_preset(p).description[:110])
        return 0
    try:
        return {"run": cmd_run, "benchmark": cmd_benchmark, "validate": cmd_validate, "serve": cmd_serve,
                "suite": cmd_suite}[args.cmd](args)
    except (ProtectedPathError, FileExistsError, StudyReportError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
