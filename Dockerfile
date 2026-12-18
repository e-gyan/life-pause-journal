FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production \
    PORT=8000

WORKDIR /app

COPY requirements.txt pyproject.toml VERSION ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt asyncpg>=0.30.0

COPY app ./app
COPY config ./config
COPY static ./static
COPY templates ./templates
COPY LICENSE README.md ./

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/data /app/data/uploads \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
