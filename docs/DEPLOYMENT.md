# Deployment

_Status on 28 December 2026: **there is no public deployment.** No hosting is configured, no domain exists, and nothing in this
repository is live on the internet. The prototype is run locally, from source or from the container below._

## Local, from source (the documented demo path)
See `RUNNING.md`: `make setup && make web-install && make build && make serve`, then open http://127.0.0.1:8000.
Works offline after setup. No accounts, keys or environment variables are needed.

## Local, in a container (tested)
```bash
docker build -t urjasetu .                          # ~1.5 min; image ~1.3 GB (LightGBM, pandapower, numba)
docker run --rm -p 127.0.0.1:8000:8000 urjasetu     # publish on localhost only: there is no login
```
Checked on 28 December 2026 for `vpp-1.1` (Linux ARM image on Apple silicon): the image builds, the server becomes healthy, and all pages and APIs
answer. Of the 87 browser tests run against the container 86 passed and 1 failed, the known Linux difference
([limitation 51](vpp/KNOWN_LIMITATIONS.md)). The container has a `HEALTHCHECK` on `/api/ready` and runs as a non-root user.
Lab runs are written inside the container (`/app/runs`) and are lost when it stops; mount a volume there to keep them.

The real datasets are not in the image. To use them, mount `data/` (and `dataverse_files/` for ESMI preparation) into
`/app/data`, prepared as described in `docs/EARLIER_PROTOTYPES_GUIDE.md`, "Real data".

## Cross-platform results
Results are deterministic on a given platform. Across platforms the scenario lab's gradient-boosting forecaster
(scikit-learn `HistGradientBoostingRegressor`) differs at the floating-point level between the macOS and Linux builds; it
does not depend on thread count. That changes the headline value of some individual seeds (4 to 6 of 10 in the presets
compared), while preset means stay inside their 95% intervals and verdict counts move by at most one seed. The benchmark of
record (`docs/results/benchmark.json`) was generated on macOS arm64 and says so in its provenance; the comparison is in
`docs/FINAL_BENCHMARK_REPORT.md`. Stage 5K (2026-12-10) traced the cause, and it narrows two statements above:
- the difference starts in the platform's `sin`/`cos`, through the forecast's time-of-day features;
- on Linux x86_64, OpenBLAS's thread count *does* change the ridge model's floats (though no benchmark decision).

See `docs/provenance/STAGE5K_CROSS_PLATFORM_NUMERICAL_REPRODUCIBILITY_REPORT.md`.

## Before any public deployment (not done)
The server has no authentication, TLS or per-client rate limiting, and was designed for one local user. A public demo
would need, at minimum: a reverse proxy with TLS and rate limiting; authentication, or a read-only mode with the run
endpoints disabled; resource limits for simulations; log retention rules; and a fresh security review
(see `docs/SECURITY.md`). Do not deploy to paid infrastructure or expose the current server without those.
