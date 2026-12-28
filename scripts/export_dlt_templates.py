"""Write every SMS template, in English, Hindi and Marathi, in the form the DLT portal takes, ready to register.

Registering is done by hand on an operator's DLT portal, with the team's entity ID and sender header, and takes days. This
script only prepares the text. Hindi and Marathi need a native speaker's review before they are registered.

Run:
    python scripts/export_dlt_templates.py
"""

from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from urjasetu.notify import dlt_rows

OUT_ROOT = Path(__file__).resolve().parent.parent / "out"


def main() -> None:
    from urjasetu.lab.safe_io import new_output_dir

    rows = dlt_rows()
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    with new_output_dir("dlt_templates", root=OUT_ROOT) as d:  # a NEW directory each run; never overwrites
        out = d.write_text("dlt_templates.csv", buf.getvalue())
    print(f"{len(rows)} templates written to {out}. Hindi and Marathi are drafts awaiting review; nothing is registered.")


if __name__ == "__main__":
    main()
