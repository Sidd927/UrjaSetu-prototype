"""Time-of-day harmonic forecast features, explicitly versioned (Stage 5L).

The day-ahead forecast (``forecast.feature_rows``) uses six time-of-day features per 15-minute block ``b`` (0..95):

    sin(2*pi*h*b/96) and cos(2*pi*h*b/96) for the harmonics h = 1, 2, 3

in the column order sin h=1, sin h=2, sin h=3, cos h=1, cos h=2, cos h=3 (forecast feature columns 7..12). The values
are a pure function of the block index, so they are a fixed 96 x 6 table. Two versions of that table exist:

``tod-harmonics-libm-v1`` (historical; the explicit legacy mode since Stage 5M)
    The original expression, evaluated at run time with ``np.sin``/``np.cos`` exactly as before Stage 5L. Its last bits
    depend on the platform's libm (Stage 5K, D2): one mathematical value lands on several nearby floats, 79..89 distinct
    floats per column instead of 49/25/17, and a different set on Apple libm, glibc and Apple's x86_64 libm.
    HistGradientBoosting bins these columns by their distinct values, so a 1-ULP libm difference changes its bins and
    every tree (Stage 5K, D4). Kept verbatim so every historical result can be reproduced and identified.

``tod-harmonics-canonical-v2`` (the default for every new run since Stage 5M)
    A fixed table of binary64 constants, no run-time ``sin``/``cos``. The 25 values sin(k*pi/48), k = 0..24 (one
    quarter wave) are written below as hexadecimal floating-point literals, each the binary64 value NEAREST to the real
    number (correctly rounded; derived and independently re-derived in tests/lab/test_stage5l_time_features.py). Every
    other value is derived from them by exact symmetry, which needs no arithmetic at all (only negation and indexing):

        S(m) = sin(2*pi*m/96), m = 0..95:   S(m) = Q(m)        for  0 <= m <= 24
                                            S(m) = Q(48 - m)   for 24 <= m <= 48
                                            S(m) = -Q(m - 48)  for 48 <  m <= 72   (S(48) = +0.0)
                                            S(m) = -Q(96 - m)  for 72 <= m <  96
        sin(2*pi*h*b/96) = S(h*b mod 96),   cos(2*pi*h*b/96) = S((h*b + 24) mod 96)

    So every mathematical value has exactly one float, odd/even symmetry and periodicity hold bit for bit, and each
    column has exactly its mathematical number of distinct values: 49, 25, 17, 49, 25, 17. The values are
    deterministic floating-point APPROXIMATIONS of irrational numbers (except 0, +-1/2 and +-1, which are exact); they
    are not exact representations, and sin^2 + cos^2 = 1 holds only to rounding. The table is the same bits on every
    platform: its SHA-256 is pinned (``CANONICAL_V2_SHA256``) and verified when this module is imported.

The model input dtype is float64 (the feature matrix is float64 and both the ridge model and HistGradientBoosting
consume float64), so the table enters the model without any conversion.

Which version runs (Stage 5M owner decision). Every NEW run uses ``DEFAULT_VERSION`` (v2) unless its configuration
explicitly requests the historical ``tod-harmonics-libm-v1``. v1 stays a supported compatibility mode so every historical
result can be reproduced and identified; it is never chosen implicitly. A SERIALISED configuration (a bundle's
``config``, a ``canonical_json``) without the key is, by the serialisation rule in ``config.ForecastConfig``, a v1
configuration: that is what every configuration written before Stage 5L is, and ``config.ScenarioConfig.from_record``
restores it as v1, never as the new default.

All forecast evaluation in this project is on SYNTHETIC data (SIMULATED); nothing here is real grid data.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Final

import numpy as np

PERIOD_BLOCKS: Final = 96          # blocks per day (config.BLOCKS_PER_DAY; asserted equal in the tests)
HARMONICS: Final = (1, 2, 3)
COLUMN_NAMES: Final = ("sin_h1", "sin_h2", "sin_h3", "cos_h1", "cos_h2", "cos_h3")
# Mathematical number of distinct values per column: sin/cos(2*pi*h*b/96) over b = 0..95 for h = 1, 2, 3.
EXPECTED_DISTINCT: Final = (49, 25, 17, 49, 25, 17)

LIBM_V1: Final = "tod-harmonics-libm-v1"
CANONICAL_V2: Final = "tod-harmonics-canonical-v2"
# Every version this code can produce, oldest first. The historical version is omitted from serialised
# configurations, so a SERIALISED configuration without the key is, by definition, a v1 configuration (all
# configurations written before Stage 5L). Since Stage 5M the canonical version is the default of
# ``config.ForecastConfig.harmonic_features`` for every new run; v1 must be requested explicitly.
TIME_FEATURE_VERSIONS: Final = (LIBM_V1, CANONICAL_V2)
HISTORICAL_VERSION: Final = LIBM_V1
DEFAULT_VERSION: Final = CANONICAL_V2
VERSION_DESCRIPTIONS: Final = {
    LIBM_V1: "historical (explicit legacy mode): np.sin/np.cos of 2*pi*h*b/96 evaluated at run time; last bits depend on the platform libm",
    CANONICAL_V2: "canonical (default for new runs): fixed binary64 table, correctly rounded quarter wave sin(k*pi/48) k=0..24 as hex "
                  "literals, all other values by exact symmetry; no run-time sin/cos",
}

# sin(k*pi/48) for k = 0..24, correctly rounded to binary64. Exact values: k=0 -> 0, k=8 -> 1/2, k=24 -> 1.
_QUARTER_WAVE_HEX: Final = (
    "0x0.0p+0",                # k=0
    "0x1.0be426d197a8bp-4",    # k=1
    "0x1.0b5150f6da2d1p-3",    # k=2
    "0x1.8f8b83c69a60bp-3",    # k=3
    "0x1.0907dc1930690p-2",    # k=4
    "0x1.49276d5c7bb48p-2",    # k=5
    "0x1.87de2a6aea963p-2",    # k=6
    "0x1.c4e7538f866fcp-2",    # k=7
    "0x1.0000000000000p-1",    # k=8   (1/2)
    "0x1.1c73b39ae68c8p-1",    # k=9
    "0x1.37af93f9513eap-1",    # k=10
    "0x1.5195c65137f0cp-1",    # k=11
    "0x1.6a09e667f3bcdp-1",    # k=12  (sqrt(2)/2)
    "0x1.80f125b1e8028p-1",    # k=13
    "0x1.963268b572492p-1",    # k=14
    "0x1.a9b66290ea1a3p-1",    # k=15
    "0x1.bb67ae8584caap-1",    # k=16  (sqrt(3)/2)
    "0x1.cb32e76b1d0f4p-1",    # k=17
    "0x1.d906bcf328d46p-1",    # k=18
    "0x1.e4d406a38e9abp-1",    # k=19
    "0x1.ee8dd4748bf15p-1",    # k=20
    "0x1.f6297cff75cb0p-1",    # k=21
    "0x1.fb9ea92ec689bp-1",    # k=22
    "0x1.fee75d62a9c46p-1",    # k=23
    "0x1.0000000000000p+0",    # k=24  (1)
)
# SHA-256 of the canonical table's bytes (see ``table_sha256``). A change to any constant, to the symmetry derivation
# or to the column order changes it, and importing this module then fails.
CANONICAL_V2_SHA256: Final = "fd59beebd1943a21c13b8006d1b11d34d3f1073465e7af247894b37d1341cb3b"


class TimeFeatureError(ValueError):
    """An unknown feature version, an invalid block index or a canonical table that fails its own checks."""


def quarter_wave() -> np.ndarray:
    """sin(k*pi/48), k = 0..24, as float64 (from the hexadecimal literals; no arithmetic)."""
    return np.array([float.fromhex(x) for x in _QUARTER_WAVE_HEX], dtype=np.float64)


def full_wave(q: np.ndarray | None = None) -> np.ndarray:
    """S(m) = sin(2*pi*m/96), m = 0..95, by exact symmetry of the quarter wave (indexing and negation only)."""
    q = quarter_wave() if q is None else q
    s = np.empty(PERIOD_BLOCKS, dtype=np.float64)
    for m in range(PERIOD_BLOCKS):
        if m <= 24:
            s[m] = q[m]
        elif m <= 48:
            s[m] = q[48 - m]           # S(48) = Q(0) = +0.0, never -0.0
        elif m <= 72:
            s[m] = -q[m - 48]
        else:
            s[m] = -q[96 - m]
    return s


def _canonical_table() -> np.ndarray:
    s = full_wave()
    m = np.arange(PERIOD_BLOCKS, dtype=np.int64)
    cols = [s[(h * m) % PERIOD_BLOCKS] for h in HARMONICS] + [s[(h * m + 24) % PERIOD_BLOCKS] for h in HARMONICS]
    return np.ascontiguousarray(np.column_stack(cols), dtype=np.float64)


def _libm_table() -> np.ndarray:
    """The historical (pre-Stage 5L) expression of forecast.feature_rows, verbatim: platform libm sin/cos."""
    b = np.arange(PERIOD_BLOCKS)
    return np.concatenate([np.sin(2 * np.pi * h * b / PERIOD_BLOCKS)[:, None] for h in (1, 2, 3)]
                          + [np.cos(2 * np.pi * h * b / PERIOD_BLOCKS)[:, None] for h in (1, 2, 3)], axis=1)


def check_version(version: str) -> str:
    if version not in TIME_FEATURE_VERSIONS:
        raise TimeFeatureError(f"unknown time-of-day feature version {version!r}; known: {list(TIME_FEATURE_VERSIONS)}")
    return version


@lru_cache(maxsize=len(TIME_FEATURE_VERSIONS))
def _table(version: str) -> np.ndarray:
    t = _canonical_table() if check_version(version) == CANONICAL_V2 else _libm_table()
    t.setflags(write=False)
    return t


def table(version: str) -> np.ndarray:
    """The read-only (96, 6) float64 table of ``version`` (rows: blocks 0..95; columns: ``COLUMN_NAMES``)."""
    return _table(check_version(version))


def table_bytes(t: np.ndarray) -> bytes:
    """Platform-independent serialisation: a header, then the values as little-endian binary64 in C order."""
    a = np.ascontiguousarray(t, dtype="<f8")
    return f"float64-le|{a.shape[0]}x{a.shape[1]}|".encode() + a.tobytes(order="C")


def table_sha256(version: str) -> str:
    """SHA-256 of the table of ``version``. Fixed for v2; for v1 it identifies this platform's libm harmonics."""
    return hashlib.sha256(table_bytes(table(version))).hexdigest()


def harmonic_features(blocks: np.ndarray, version: str) -> np.ndarray:
    """The six harmonic features of integer block indices ``blocks`` (any shape; result shape ``blocks.shape + (6,)``).

    A block index must be an integer in 0..95; a float, bool or out-of-range index fails with ``TimeFeatureError``
    (it is never wrapped, clipped or rounded)."""
    t = table(version)
    b = np.asarray(blocks)
    if b.dtype.kind not in "iu":
        raise TimeFeatureError(f"block indices must be integers, got dtype {b.dtype}")
    if b.size and (int(b.min()) < 0 or int(b.max()) >= PERIOD_BLOCKS):
        bad = b[(b < 0) | (b >= PERIOD_BLOCKS)].ravel()[:5].tolist()
        raise TimeFeatureError(f"block indices must be in 0..{PERIOD_BLOCKS - 1}; got {bad}")
    return t[b]


def day_block_features(version: str) -> np.ndarray:
    """The (96, 6) features of blocks 0..95 in order (what forecast.feature_rows stacks into every day)."""
    return harmonic_features(np.arange(PERIOD_BLOCKS), version)


def canonical_problems(t: np.ndarray) -> list[str]:
    """Every property the canonical table must have; empty when all hold. Exact (bitwise) checks only."""
    out: list[str] = []
    if t.dtype != np.float64 or t.shape != (PERIOD_BLOCKS, len(COLUMN_NAMES)):
        return [f"dtype/shape {t.dtype} {t.shape}, expected float64 (96, 6)"]
    bits = np.ascontiguousarray(t).view(np.uint64)
    if bool(np.any(bits == np.uint64(1 << 63))):
        out.append("a negative zero is present")
    counts = tuple(int(np.unique(t[:, j]).size) for j in range(t.shape[1]))
    if counts != EXPECTED_DISTINCT:
        out.append(f"distinct values per column {counts}, expected {EXPECTED_DISTINCT}")
    if not np.all(np.abs(t) <= 1.0):
        out.append("a value outside [-1, 1]")
    b = np.arange(PERIOD_BLOCKS)
    for i, h in enumerate(HARMONICS):
        sin_c, cos_c = t[:, i], t[:, 3 + i]
        hb = (h * b) % PERIOD_BLOCKS
        s = t[:, 0][hb]                                             # harmonic h = fundamental at h*b mod 96
        if not np.array_equal(sin_c.view(np.uint64), s.view(np.uint64)):
            out.append(f"sin h={h} is not the fundamental at h*b mod 96")
        if not np.array_equal(cos_c.view(np.uint64), t[:, 3][hb].view(np.uint64)):
            out.append(f"cos h={h} is not the fundamental at h*b mod 96")
    s1, c1 = t[:, 0], t[:, 3]
    neg = (-b) % PERIOD_BLOCKS
    zero_safe = np.where(s1 == 0.0, 0.0, -s1)                       # -(+0.0) is -0.0; compare values, then signs
    if not (np.array_equal(s1[neg], zero_safe) and np.array_equal(c1[neg], c1)):
        out.append("odd/even symmetry fails: sin(-x) != -sin(x) or cos(-x) != cos(x)")
    if not np.array_equal(s1[(48 - b) % PERIOD_BLOCKS], s1):
        out.append("sin(pi - x) != sin(x)")
    if not np.array_equal(c1, s1[(b + 24) % PERIOD_BLOCKS]):
        out.append("cos(x) != sin(x + pi/2)")
    exact = {0: 0.0, 8: 0.5, 24: 1.0, 48: 0.0, 72: -1.0}
    for m, v in exact.items():
        if s1[m] != v:
            out.append(f"sin(2*pi*{m}/96) = {s1[m]!r}, expected exactly {v!r}")
    pyth = np.abs(s1 * s1 + c1 * c1 - 1.0)
    if float(pyth.max()) > 4.0 * np.finfo(np.float64).eps:
        out.append(f"sin^2 + cos^2 deviates from 1 by {float(pyth.max())!r}")
    return out


def _self_check() -> None:
    t = _table(CANONICAL_V2)
    problems = canonical_problems(t)
    digest = hashlib.sha256(table_bytes(t)).hexdigest()
    if digest != CANONICAL_V2_SHA256:
        problems.append(f"table SHA-256 {digest} != pinned {CANONICAL_V2_SHA256}")
    if problems:
        raise TimeFeatureError("canonical time-of-day table fails its checks: " + "; ".join(problems))


_self_check()
