FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 QL_HOME=/state
WORKDIR /opt/querylens
COPY requirements-platform.txt pyproject.toml README.md LICENSE alembic.ini ./
COPY src src
COPY migrations migrations
COPY docs docs
COPY results/ml results/ml
RUN python -m pip install --no-cache-dir -c requirements-platform.txt ".[platform]" && useradd --system --uid 10001 service && mkdir /state && chown service /state
USER service
CMD ["python","-m","uvicorn","querylens.api:create_app","--factory","--host","0.0.0.0","--no-access-log","--limit-concurrency","24"]
