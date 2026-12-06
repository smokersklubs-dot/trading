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
COPY --from=frontend /build/dist ./terminal/dist
USER terminal
EXPOSE 8000
CMD ["uvicorn","terminal_api:app","--host","0.0.0.0","--port","8000","--workers","1","--no-proxy-headers","--limit-concurrency","32","--timeout-keep-alive","5"]
