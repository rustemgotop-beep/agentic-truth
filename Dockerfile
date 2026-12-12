FROM node:24-bookworm-slim AS web
WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1 AT_CONTAINER=1
COPY frontend/package*.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 QDRANT_PATH=/data/qdrant AT_DATABASE_URL=/data/history.sqlite3 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/* && useradd --create-home --uid 10001 app \
    && mkdir /data && chown app:app /data
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt
COPY --from=web /usr/local/bin/node /usr/local/bin/node
COPY --from=web --chown=app:app /web/.next/standalone ./frontend/
COPY --from=web --chown=app:app /web/.next/static ./frontend/.next/static/
COPY main.py ./
COPY agents ./agents
COPY backend ./backend
COPY core ./core
COPY data ./data
COPY rag ./rag
COPY reports ./reports
COPY tools ./tools
COPY scripts/serve.py ./scripts/serve.py
USER app
EXPOSE 3000
CMD ["python", "scripts/serve.py"]
