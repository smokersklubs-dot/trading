FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements-market-v8.lock .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements-market-v8.lock && pip check && useradd --create-home --uid 10002 collector
COPY market_v8/ ./market_v8/
USER collector
ENTRYPOINT ["python","-m","market_v8"]
