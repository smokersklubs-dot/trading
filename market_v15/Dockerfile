FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements-market-v8.lock .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements-market-v8.lock && pip check && useradd --uid 10015 --create-home paper && mkdir /state /reports && chown paper:paper /state /reports
COPY market_v8/ ./market_v8/
COPY market_v9/ ./market_v9/
COPY market_v10/ ./market_v10/
COPY market_v11/ ./market_v11/
COPY market_v13/ ./market_v13/
COPY market_v15/ ./market_v15/
COPY quant_studio/ ./quant_studio/
USER paper
ENTRYPOINT ["python","-m","market_v15"]
