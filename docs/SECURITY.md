# Security, privacy and operational boundaries

_Reviewed 2026-11-03 for the earlier prototypes; the server's protections apply to the current product too. A proportionate review of a local, simulation-only
prototype. It is not a penetration test, an audit or a certification; none has been done._

## What this software is, for security purposes
- A **local demonstration server** (`make serve`, bound to `127.0.0.1`) serving two web front ends and two JSON APIs over
  simulated data. It controls no device, sends no message, moves no money and stores no personal data.
- It has **no authentication by design**. Adding a login to a single-user local demo would be security theatre. If it is
  ever exposed beyond the machine, it needs real authentication, TLS and rate limiting in front of it first. Nothing in
  this repository makes it safe to expose publicly.

## Checks run (all reproducible)
| Check | Command | Result |
| --- | --- | --- |
| Python dependency advisories | `pip-audit -r requirements.txt` (OSV/PyPI) | No known vulnerabilities |
| Web app dependency advisories | `cd web && npm audit` | 0 vulnerabilities (production and dev) |
| Console dependency advisories | `cd console && npm audit` | 0 after upgrading its dev toolchain (Vite 5 to 8, Vitest 2 to 5). Before the upgrade, dev-only advisories (esbuild dev-server exposure, tinypool, @vitest/mocker) were present; none were in the shipped build |
| Secrets in the tree and in all git history | regex scan for cloud keys, tokens and private keys | None found; no `.env`, `.pem` or key files are tracked |
| Accessibility (adjacent quality gate) | Playwright + axe, see `docs/FINAL_VERIFICATION_REPORT.md` | No serious or critical violations on 9 pages |

## Protections in the server (`src/urjasetu/server.py`, `src/urjasetu/lab/api/app.py`)
| Risk | Control | Test |
| --- | --- | --- |
| Oversized requests | Request bodies over 64 kB are refused with 413 before any work, whether declared in `Content-Length` or streamed in chunks; reading stops at the limit | `tests/test_server.py::test_oversized_bodies_are_refused_before_any_work`, `test_a_chunked_body_cannot_slip_past_the_limit`, `test_the_body_limit_stops_reading_and_never_calls_the_app` |
| CPU exhaustion by repeated simulation requests | At most 2 simulation runs at once, simulated replies included; a third gets 429 `busy`. A real keypress is never refused, but reruns are coalesced: a burst of replies shares one rerun | `test_concurrent_simulations_are_capped`, `test_replies_share_the_simulation_cap`, `tests/test_api.py::test_a_burst_of_replies_shares_one_rerun` |
| Secrets and phone numbers in logs | The call flow's secret (`?key=`) and the caller's number arrive in the query string, so the access log drops every query string | `test_access_logs_never_carry_a_query_string` |
| Simulations too large for a demo | Lab runs are limited to 2,000 homes and 60 days; configs are validated by Pydantic with hard safety ceilings | `tests/lab/test_lab_api.py`, `test_lab_config_synth.py` |
| Unsafe scenario overrides (for example a reserve floor below 0.2) | Rejected with 422 problem+json naming the field | `test_invalid_requests_are_problem_json` |
| Path traversal through run IDs or static paths | Run IDs must match `run_` + 16 hex characters; static files are served only from inside the two build directories | `test_unknown_run_and_oversized_body`, `test_no_escape_from_the_build_directories` |
| Information disclosure in errors | Errors are problem+json with a title and a safe detail; unhandled errors return a generic 500 with no stack trace; missing-data errors show repository-relative paths, never local absolute paths | review; `test_unknown_api_paths_are_404_not_the_spa` |
| Clickjacking, MIME sniffing, referrer leakage | `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` | `test_security_headers_and_gzip` |
| Script injection | `Content-Security-Policy`: scripts, fonts and connections are same-origin only; no inline scripts in either build. `/docs` (Swagger UI from a CDN) is exempt | `test_csp_on_pages_but_not_on_api_docs`; E2E fails on any console error |
| Cross-origin calls | CORS allows only the console's local dev server (`localhost:5173`) | review |
| Tampered result bundles | Result hash over the whole bundle plus a hash-chained audit trail with a recorded head and count; `urjasetu validate` re-checks both on import | `tests/lab/test_lab_econ_fair_report.py` |

**Limits of the audit trail.** It is tamper-*evident*, not tamper-proof. The hashes are not keyed or signed, so someone who
rewrites a whole bundle can recompute them. Non-repudiation would need the head hash anchored somewhere the writer cannot
change, such as a signed log or an external timestamp. How it would be anchored: sign each run's head hash with the
operator's key, lodge it with an RFC 3161 timestamping service or a public transparency log (for example Sigstore's
Rekor), and have `urjasetu validate` check the signature and the timestamp. That is not built.

## Privacy
- All households are synthetic, with pseudonymous IDs (`hh_…`). No names, phone numbers or addresses exist anywhere. A test
  checks exports for phone and email patterns.
- Real datasets (Prayas eMARC and ESMI, IEX prices, Open-Meteo weather) are downloaded by each user under their publishers'
  licences and are git-ignored. eMARC homes are anonymised by the publisher; this project uses them only as load shapes.
- Calls and texts are planned and previewed, never sent, by the demo, the server and the console. A live Exotel path
  exists only in `scripts/notify_send.py`, behind a send gate (a live switch, recorded consent, calling hours and a
  per-run cap); it has never placed a real call or text. Phone numbers live only in the git-ignored
  `data/notify/contacts.json` and never in a log.

## Configuration
- No secrets are needed to run, test or demonstrate anything. Only a live call or text needs Exotel credentials and
  `URJASETU_WEBHOOK_SECRET`, read from the environment (`docs/EARLIER_PROTOTYPES_GUIDE.md`, "Notifications"). `.env` files are git-ignored and
  kept out of the Docker build context. `.env.example` lists the optional overrides: ports, the dev proxy target and E2E
  settings.
- The server binds to `127.0.0.1` unless `--host` is passed deliberately.

## Not done (would be needed before any real deployment)
Authentication and authorisation; TLS; per-client rate limiting; persistent logging with retention rules; dependency
pinning with hash checking (`pip install --require-hashes`); a threat-model review of any real device or telephony
integration; and electrical safety certification of any hardware path. See `docs/planning/SECURITY_PRIVACY_AND_THREAT_MODEL.md`
for the Phase 0 threat model.
