# About this repository

This is the final prototype of UrjaSetu (product `vpp-1.1`), copied from the team's private working repository as one commit, without its earlier history. In
the working repository the prototype has the tag `urjasetu-vpp-prototype-2026-12-27`. Names of branches, tags, commits and CI runs in the documents refer to it.

**All code and all tests are here, byte for byte, except two web page files and the `Dockerfile`** (see below), with the archived files and published results that they read. `PUBLIC_COPY_MANIFEST.sha256` lists every other file with its hash.

**Changed in this copy**
- The authors' home folder and host name are replaced by `<user>` and `<host>` in 3 files: two archived run records and one old report. No number, result or
  test was changed. `evidence/PUBLIC_COPY.json` gives the hash of each archived file before and after. If an old document quotes a hash of the two run records, it is the hash before.
- `README.md`, `RUNNING.md` and a few current documents no longer point to files that are left out. The clone command has no address.
- `web/src/landing/Closing.tsx`, the end of the older landing page `/stage5m`, linked to the private repository. It now names the documents instead. The old link to an architecture document that is not
  in this copy is gone.
- `web/src/vpp/pages/Settlement.tsx`, the settlement page: one sentence said "One dependable kilowatt needs about". It now says "One kilowatt of average simulated contribution, not proven capacity, needs
  about". No number, calculation or other text of the page was changed.
- `Dockerfile`: five `COPY` lines for published results were added. Without them the image did not build.
- One old report and the source of one old deck no longer give the address of the private repository.
- What full runs on Linux and in Docker showed was added, in `docs/vpp/`, to `KNOWN_LIMITATIONS.md` (point 51), `FINAL_RELEASE.md` and `FINAL_VERIFICATION.md`, and to `docs/DEPLOYMENT.md`.
- `docs/vpp/SETTLEMENT_AND_ECONOMICS.md` and point 14 of `KNOWN_LIMITATIONS.md` no longer say "dependable kilowatt". The kW in the cost figures is a simulated average, not proven capacity. No number
  was changed.
- Links to left-out files and into the private repository became plain text in: `docs/ECONOMICS.md`, `docs/VALIDATION_REPORT.md`, `docs/planning/CLAIM_SOURCE_ASSUMPTION_LEDGER.md`, `docs/vpp/FINAL_RELEASE.md`, `docs/vpp/FINAL_VERIFICATION.md`.

- Prepared for publication on 28 December 2026: a new `README.md`; `RUNNING.md` now covers the product only, and the instructions for older prototypes moved, unshortened, to
  `docs/EARLIER_PROTOTYPES_GUIDE.md`; `docs/README.md` and `scripts/check_documents.py` are new; the README's pictures in `docs/assets/readme/` are cropped, compressed copies of the
  submission's screenshots. `.github/workflows/ci.yml` was rewritten, `linux-full-suite.yml` is new, and four workflows of finished studies are gone, because they read files that are not
  here. No product code, test, protocol, experiment or result was changed for this.
- Added after publication, also on 28 December 2026: `docs/DEVELOPMENT_HISTORY.md`, and a note in `docs/EARLIER_WORK.md` on three known faults of the older reliability workbench. Its code was not changed.

**Two tests are known to fail on Linux.** Ten of 200 published evenings come out different there, because the sine and cosine of the two systems
differ in the last digit. The totals do not change ([limitation 51](docs/vpp/KNOWN_LIMITATIONS.md), where both tests are named). The tests were left strict. On the team's Mac no test fails.
The main automatic check runs the complete suites on macOS. The complete Linux suite is a separate workflow that is expected to fail on those two tests.

**Left out**
- 220 older documents and pictures: plans, research notes, pitches, screenshots and status reports of earlier products. [`docs/EARLIER_WORK.md`](docs/EARLIER_WORK.md) says in one page what
  the team tried before and how each test ended. The protocols and results themselves are here, also the failed ones. They may still name a left-out document.
- 949 of 979 files in `evidence/`: raw logs that no test reads.
- The team's own administration (dates, drafts of letters, form preparation) in `docs/phase4/00` and `09`, `docs/phase5/03`, `08`, `12` and `13`, the claims ledger in `docs/planning/`, and the registers in
  `submission/`. The steps and questions that the software refers to are still in `docs/phase5/12`. No experiment, protocol or result was changed.
- Internal notes: the first project brief `docs/URJASETU_MASTER_CONTEXT.md`, `docs/process/`, `CLAUDE.md`, the drafts of the portal answers and of the video, the older version of the deck, and the speaker notes, source and PowerPoint file
  of the final one.
- The record of how the final branch was put together in the working repository, and a ZIP that held the same 17 screenshots a second time.
- The demonstration film. It is hosted separately because of its size.
