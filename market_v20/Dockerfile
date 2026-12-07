FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --uid 10020 --create-home paper20 && mkdir /state /reports && chown paper20:paper20 /state /reports && chmod 0700 /state
COPY market_v18/ ./market_v18/
COPY market_v20/ ./market_v20/
USER paper20
ENTRYPOINT ["python","-m","market_v20.paper_service"]
