FROM python:3.11-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY pyproject.toml README.md ./

# Dependencies install in their own layer, keyed only on pyproject.toml, so a
# backend code change doesn't trigger a full pandas/numpy/anthropic rebuild.
RUN python -c "import tomllib; print('\n'.join(tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']))" > /tmp/reqs.txt \
    && pip install --no-cache-dir --prefix=/install -r /tmp/reqs.txt

COPY backend ./backend
RUN pip install --no-cache-dir --prefix=/install --no-deps .

# The visitor-country database (analytics/geo.py): DB-IP IP-to-Country Lite, CC BY 4.0,
# published monthly. Placed after the backend layer, so every backend deploy fetches the
# current month's copy instead of reusing a cached one. A failed download doesn't fail the
# build: the country is optional.
RUN python backend/volatility_explainer/analytics/geo.py /geo/dbip-country-lite.mmdb

FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080 \
    GEOIP_DB_PATH=/app/geo/dbip-country-lite.mmdb

WORKDIR /app

COPY --from=builder /install /usr/local
COPY --from=builder /geo /app/geo

RUN useradd --no-create-home --uid 1000 appuser \
    && chown -R appuser /app
USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import urllib.request, os; urllib.request.urlopen(f'http://localhost:{os.environ.get(\"PORT\", \"8080\")}/v1/health')" || exit 1

# Cloud Run injects PORT; shell form lets the env var expand.
CMD exec uvicorn volatility_explainer.api.app:app --host 0.0.0.0 --port "$PORT"
