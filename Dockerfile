FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY survivor_tracker ./survivor_tracker
COPY seasons_meta.yaml ./
RUN pip install --no-cache-dir . && useradd --system --uid 10001 app && mkdir -p /data && chown app /data
COPY --from=web /web/dist /app/frontend/dist
ENV SURVIVOR_DATA_DIR=/data SURVIVOR_META=/app/seasons_meta.yaml SURVIVOR_FRONTEND=/app/frontend/dist
VOLUME /data
USER app
EXPOSE 8200
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8200/healthz', timeout=4)" || exit 1
CMD ["survivor-tracker", "serve"]
