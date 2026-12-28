"""Start the unified UrjaSetu server on this machine only.

Serves the landing page (/), the scenario simulator (/app), the operator console (/console/), the real-data
pipeline API (/api/*) and the scenario-lab API (/api/lab/*). The first pipeline run happens at startup
(a few seconds on synthetic data, about 15 seconds on real data).

Run:
    python scripts/run_api.py [--port 8000]
Docs: http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu.server import app

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1", help="interface to bind; keep 127.0.0.1 unless you know why")
    a = ap.parse_args()
    uvicorn.run(app, host=a.host, port=a.port)
