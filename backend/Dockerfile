# API only. No browsers are installed: scraping runs on GitHub Actions
# (.github/workflows/scrape.yml), so this fits in a small server.
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    RELOAD=false \
    SCRAPER_RUNS_ENABLED=false \
    FORWARDED_ALLOW_IPS=*
# FORWARDED_ALLOW_IPS: rate limits need the visitor's address, not the proxy's.
# Safe only behind a proxy that overwrites X-Forwarded-For, as Railway's does.

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install -r requirements.txt

COPY backend/ .

EXPOSE 8000

CMD ["python", "run_server.py"]
