FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

RUN apt-get update \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir gunicorn==23.0.0 \
    && pip uninstall -y setuptools wheel

COPY app.py .
COPY patterns/ ./patterns/

RUN groupadd --system app \
    && useradd --system --gid app --no-create-home app \
    && mkdir -p /data \
    && chown app:app /data

USER app

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/health', timeout=3)"

# 1 worker + threads: as métricas do Prometheus ficam em memória, então um único
# processo mantém a contagem de /metrics correta (com 2 workers cada scrape
# pegaria só a contagem de um deles).
CMD ["sh", "-c", "python -c 'import app; app.init_db()' && exec gunicorn --bind 0.0.0.0:5000 --workers 1 --threads 4 app:app"]
