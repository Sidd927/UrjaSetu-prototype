"""Worker functions for the multi-process output-safety tests (Stage 5B, F-04/F-08).

They live in their own module, importing only ``urjasetu``, because ``spawn`` children re-import the module that
defines a worker. Defining them in a test module made each child re-import that test module and its ``conftest``
imports, which in a full-suite session can resolve differently and leave the pool waiting forever.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def crash_mid_write(path: str) -> None:
    from urjasetu.lab import safe_io

    d = safe_io.SafeDir(Path(path))
    d.write_text("bundle.json", "{\"partial\": tru")
    os._exit(1)  # hard crash: no cleanup, no publication


def concurrent_writer(args: tuple[str, int, Any]) -> str:
    """Every worker waits on a shared barrier (Stage 5D), then publishes at the same moment: the writes genuinely race."""
    from urjasetu.lab import safe_io

    path, i, barrier = args
    data = str(i) * 200_000
    barrier.wait(timeout=120)
    try:
        safe_io.write_new_file(Path(path), data)
        return f"won:{i}"
    except safe_io.OutputExistsError:
        return "refused"


def concurrent_dir(root: str) -> str:
    from urjasetu.lab import safe_io

    with safe_io.new_output_dir("k", root=Path(root)) as d:
        d.write_text("x.txt", "x" * 100_000)
    return str(d.path)
