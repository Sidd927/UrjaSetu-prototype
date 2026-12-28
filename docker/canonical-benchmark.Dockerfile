# Canonical benchmark environment, execution profile urjasetu-canonical-linux-amd64-2 (src/urjasetu/lab/canonical_env.py).
# Stage 5M: -2 refines the Stage 5L -1 by also pinning the mathematical library the running process resolves sin, cos, exp
# and log to (glibc libm.so.6, hashed); the image, wheels and settings are unchanged. NON-PRODUCTION: it runs SIMULATED benchmarks on synthetic data and is not a deployment image; the
# deployment architecture is a separate, undecided matter.
#
# The image alone is NOT the numerical pin (Stage 5K): the profile is the image digest below AND the hash-pinned wheels
# AND numpy's CPU dispatch AND the OpenBLAS kernel AND the thread counts, all of which canonical_env.profile_status
# checks in the running process (a host CPU without the x86-64-v3 instructions is reported as incompatible).
# The source tree is NOT baked in: it is mounted read-write at /work at run time, so one image serves every commit and
# every benchmark records the commit it ran.
#
# Build (from the repository root):  docker build --platform linux/amd64 -f docker/canonical-benchmark.Dockerfile \
#                                       -t urjasetu-canonical:1 docker
# Run:   docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" -v "$PWD:/work" -e GITHUB_SHA \
#          urjasetu-canonical:1 python -m urjasetu.lab.cli benchmark --seeds 10 \
#          --harmonic-features tod-harmonics-canonical-v2

# python:3.12-slim (Debian trixie, glibc 2.41, CPython 3.12.16), linux/amd64 manifest, resolved 2026-12-10;
# multi-arch index sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
FROM docker.io/library/python:3.12-slim@sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217

ENV URJASETU_CANONICAL_PROFILE=urjasetu-canonical-linux-amd64-2 \
    URJASETU_CANONICAL_IMAGE=docker.io/library/python:3.12-slim \
    URJASETU_CANONICAL_IMAGE_DIGEST=sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217 \
    NPY_DISABLE_CPU_FEATURES="X86_V4 AVX512_ICL AVX512_SPR" \
    OPENBLAS_CORETYPE=Haswell \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    PYTHONHASHSEED=0 \
    PYTHONPATH=/work/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/tmp

COPY canonical-requirements.txt /opt/urjasetu/canonical-requirements.txt
RUN python -m pip install --require-hashes --only-binary=:all: --no-deps \
        -r /opt/urjasetu/canonical-requirements.txt \
    && python -m pip check \
    && python -m pip freeze > /opt/urjasetu/pip-freeze.txt

WORKDIR /work
