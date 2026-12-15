FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY terminal/package.json terminal/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY terminal/ ./
RUN npm run build
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements-v5.lock ./
RUN pip install --no-cache-dir -r requirements-v5.lock && pip check && useradd --create-home --uid 10001 terminal
COPY paper_engine.py terminal_api.py warehouse_f05.py kraken_f06.py research_f06.py ./
COPY quant_studio/ ./quant_studio/
# Read-only V20 results and reports: pure-stdlib modules only (no acquisition/network helper).
COPY market_v18/__init__.py market_v18/alpha.py ./market_v18/
COPY market_v20/__init__.py market_v20/rules.py market_v20/data.py market_v20/tournament.py market_v20/evidence.py market_v20/fixtures.py ./market_v20/
COPY reporting/__init__.py reporting/report.py ./reporting/
COPY trader/__init__.py trader/config.py trader/market.py trader/portfolio.py trader/risk.py trader/news.py trader/learning.py trader/store.py trader/engine.py trader/execution.py trader/decision.py trader/__main__.py ./trader/
COPY --from=frontend /build/dist ./terminal/dist
RUN mkdir -p /data/trader && chown terminal:terminal /data/trader && chmod 700 /data/trader
USER terminal
EXPOSE 8000
CMD ["uvicorn","terminal_api:app","--host","0.0.0.0","--port","8000","--workers","1","--no-proxy-headers","--limit-concurrency","32","--timeout-keep-alive","5"]
