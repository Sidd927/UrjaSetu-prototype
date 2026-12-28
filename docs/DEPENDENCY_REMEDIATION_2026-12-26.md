# npm dependency remediation, 2026-12-26

Base: `feature/final-prototype-hardening` at `b3601cc`. Result: `npm audit` went from 3 affected packages in `web/` and
1 in `console/` to **0 in both**, with and without development dependencies. No application code changed.

## Advisories

| Package | Advisory | Affected range here | Apps | Before → after | Type |
|---|---|---|---|---|---|
| vite | [GHSA-p4f5-76q4-ffq7](https://github.com/advisories/GHSA-p4f5-76q4-ffq7), CVE-2026-140097, critical | 8.3.0 to 8.3.6 | web, console | 8.3.5 → 8.3.7 | Direct, development |
| es-toolkit | [GHSA-mc5p-3gj7-h877](https://github.com/advisories/GHSA-mc5p-3gj7-h877), CVE-2026-144776, high | 1.26.0 to before 1.53.1 | web | 1.52.0 → 1.53.1 | Transitive (recharts), runtime |
| parse5 | [GHSA-wp8c-jm64-5g84](https://github.com/advisories/GHSA-wp8c-jm64-5g84), CVE-2026-133245, high | 7.0.0 to before 8.1.1 | web | 8.1.0 → 8.1.1 | Transitive (jsdom), development |

## Exposure before the patch

- **vite:** remote code execution, only when the dev server is exposed to a network (`--host` or `server.host`). Neither
  Vite config sets `server.host`, and no npm script or documented `npm run dev` command passes `--host`. FastAPI serves
  the production build, not Vite. The flaw is in the Rolldown binary; Vite 8.3.7 relies on the fix in Rolldown 1.2.17,
  and the lockfiles now hold 1.2.19.
- **es-toolkit:** code injection through untrusted options passed to `template` in `es-toolkit/compat`. The app does not
  import es-toolkit. The `es-toolkit/compat` subpaths found in recharts do not include `template`, and its
  `sourceURL` marker was absent from the built bundles before and after the patch. No reachable path was found.
- **parse5:** a crash on malformed input. It is used only by jsdom in unit tests, on the project's own markup.

## Changes

- `web/package.json`, `console/package.json`: `vite` `^8.3.5` → `^8.3.7`, so the vulnerable versions are out of range.
- Both `package-lock.json` files: the versions above, plus what Vite 8.3.7 brings in. That is Rolldown 1.2.19 (from
  1.2.14 in web, 1.2.16 in console) with its platform bindings and optional WASI packages. In web only, it also includes
  postcss 8.5.35, source-map-js 1.3.0 and @oxc-project/types 0.156.0.
- es-toolkit and parse5 are patched in the lockfile only; recharts and jsdom already allow the patched versions.
- Each package was set to its first patched release on the current line. `npm audit fix` was not used, forced or
  otherwise, and there are no overrides or audit suppressions.

## Verification

Run on macOS arm64 from clean `npm ci` installs: Node 26.13.1 with npm 11.20.0 in the worktree, and Node 22.24.0 with npm
10.9.11 in a temporary copy.

| Check | web | console |
|---|---|---|
| `npm ci`, `npm ls --all` | Passed on both | Passed on both |
| `npm audit`, `npm audit --omit=dev` | 0 vulnerabilities on both | 0 vulnerabilities on both |
| `npm audit signatures` | Passed on both | Passed on both |
| `npm run lint` | Passed on both; same warning count as the baseline | Passed on both; same warning count as the baseline |
| `npm run typecheck` | Passed on both | Not applicable: plain JSX, no TypeScript |
| `npm test` | 46 passed on both | 36 passed on both |
| `npm run build` | Passed; output identical on both | Passed; output identical on both |

- Playwright, on Node 26 against the new builds: 48 passed (three parallel groups, each with its own server).
- `pytest tests/test_server.py`: 13 passed. The rest of the Python suite was not rerun, because no Python changed.

## Remaining risks

- GitHub Actions was not run, so Linux is unverified for this change. Playwright was not run under Node 22.
- An audit covers only advisories published by the day it runs; repeat it before release.
- Vite's dev server should still never be exposed to a network.

## Node requirement corrected

`RUNNING.md` and the README said Node 20 or newer. jsdom 30.1.3 declares `^22.22.2 || ^24.15.0 || >=26.0.0`, the
strictest range in either lockfile, so both now state that. The mismatch predates this change. Node 24 was not tested.
