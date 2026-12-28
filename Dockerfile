# UrjaSetu demo image: both front ends built, both engines, one server. SIMULATION ONLY.
# Build:  docker build -t urjasetu .
# Run:    docker run --rm -p 127.0.0.1:8000:8000 urjasetu      (publish on localhost only: there is no login)

FROM node:22-slim AS frontends
WORKDIR /build
COPY web/package.json web/package-lock.json web/
COPY console/package.json console/package-lock.json console/
RUN cd web && npm ci --no-audit --no-fund && cd ../console && npm ci --no-audit --no-fund
COPY web web
COPY console console
COPY docs/vpp/results /build/docs/vpp/results
RUN cd web && npm run build && cd ../console && npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# LightGBM needs the OpenMP runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 urjasetu
WORKDIR /app
COPY requirements.txt constraints.txt pyproject.toml README.md ./
RUN pip install -r requirements.txt -c constraints.txt
COPY src src
RUN pip install -e . --no-deps
COPY scenarios scenarios
COPY scripts scripts
COPY docs/results docs/results
COPY docs/vpp/results docs/vpp/results
COPY docs/prototype/results docs/prototype/results
COPY docs/phase4/results docs/phase4/results
COPY docs/phase5/results docs/phase5/results
COPY --from=frontends /build/web/dist web/dist
COPY --from=frontends /build/console/dist console/dist
RUN mkdir -p runs out && chown -R urjasetu:urjasetu runs out
USER urjasetu
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/ready', timeout=4).status == 200 else 1)"
# 0.0.0.0 inside the container so the published port reaches it; publish it on 127.0.0.1 on the host.
CMD ["python", "scripts/run_api.py", "--host", "0.0.0.0", "--port", "8000"]
