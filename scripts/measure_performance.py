"""Measure the demo server under realistic local conditions and write performance.json into a NEW run directory.

Starts the unified server in a subprocess on a free port, then measures: time to ready, a cold and a cached
scenario-lab run, a pipeline rerun, latency and transfer size of the heaviest responses, 20 concurrent requests,
and the server's resident memory. Standard library only. Numbers depend on the machine; the host is recorded.

Output (Stage 4 v1.3, REQ-PROV-04): runs/performance/<UTC>-<hex>/performance.json via the safe writer. The script
never writes into docs/ (protected); publishing a new measurement is a separate, reviewed step that adds a new file.

Run:  .venv/bin/python scripts/measure_performance.py
"""

from __future__ import annotations

import gzip
import json
import platform
import socket
import statistics
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def request(base: str, path: str, body: dict | None = None, gz: bool = True) -> tuple[int, float, int, bytes]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method="POST" if body is not None else "GET",
                                 headers={"Content-Type": "application/json", **({"Accept-Encoding": "gzip"} if gz else {})})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=300) as r:
        raw = r.read()
        status = r.status
        enc = r.headers.get("Content-Encoding")
    dt = time.perf_counter() - t0
    payload = gzip.decompress(raw) if enc == "gzip" else raw
    return status, dt, len(raw), payload


def rss_mb(pid: int) -> float:
    out = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return round(int(out) / 1024, 1) if out else float("nan")


def main() -> int:
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    t0 = time.perf_counter()
    proc = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "run_api.py"), "--port", str(port)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while True:
            try:
                if request(base, "/api/ready")[0] == 200:
                    break
            except Exception:
                pass
            if time.perf_counter() - t0 > 180:
                raise SystemExit("server did not become ready in 180 s")
            time.sleep(0.25)
        ready_s = time.perf_counter() - t0
        res: dict = {"host": {"platform": platform.platform(), "python": platform.python_version(),
                              "machine": platform.machine()},
                     "startup_to_ready_s": round(ready_s, 2), "rss_mb_after_startup": rss_mb(proc.pid)}

        seed = int(time.time()) % 100000 + 50_000_000  # an uncached seed, so the first run is genuinely cold
        cold = request(base, "/api/lab/runs", {"preset": "normal", "seed": seed})
        warm = request(base, "/api/lab/runs", {"preset": "normal", "seed": seed})
        run_id = json.loads(cold[3])["run_id"]
        res["lab_run_cold_s"] = round(cold[1], 2)
        res["lab_run_cached_s"] = round(warm[1], 3)
        b = request(base, f"/api/lab/runs/{run_id}")
        b_plain = request(base, f"/api/lab/runs/{run_id}", gz=False)
        res["lab_bundle"] = {"latency_s": round(b[1], 3), "gzip_bytes": b[2], "uncompressed_bytes": b_plain[2]}
        exp = request(base, f"/api/lab/runs/{run_id}/export/json")
        res["lab_export_json"] = {"latency_s": round(exp[1], 3), "uncompressed_bytes": len(exp[3])}
        rerun = request(base, "/api/runs", {"load": "synthetic", "outages": "synthetic", "prices": "none"})
        res["pipeline_rerun_s"] = round(rerun[1], 2)
        tl = request(base, "/api/timeline")
        res["pipeline_timeline"] = {"latency_s": round(tl[1], 3), "gzip_bytes": tl[2], "uncompressed_bytes": len(tl[3])}

        with ThreadPoolExecutor(max_workers=20) as pool:
            lat = list(pool.map(lambda _: request(base, f"/api/lab/runs/{run_id}")[1], range(20)))
        res["concurrent_20_bundle_gets"] = {"p50_s": round(statistics.median(lat), 3), "max_s": round(max(lat), 3)}
        for i in range(3):
            request(base, "/api/lab/runs", {"preset": "weak_transformers", "seed": seed + 1 + i})
        res["rss_mb_after_5_lab_runs"] = rss_mb(proc.pid)
        sizes = {}
        for d in ("web/dist/assets", "console/dist/assets"):
            js = sorted((ROOT / d).glob("*.js"))
            sizes[d] = {f.name: {"bytes": f.stat().st_size, "gzip_bytes": len(gzip.compress(f.read_bytes(), 9))} for f in js}
        res["frontend_js"] = sizes
        from urjasetu.lab.safe_io import new_output_dir

        with new_output_dir("performance") as d:
            out = d.write_text("performance.json", json.dumps(res, indent=1))
            d.write_manifest()
        print(json.dumps({k: v for k, v in res.items() if k != "frontend_js"}, indent=1))
        print(f"wrote {out}")
        return 0
    finally:
        proc.terminate()
        proc.wait(10)


if __name__ == "__main__":
    raise SystemExit(main())
