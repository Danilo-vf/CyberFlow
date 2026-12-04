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

# Trocar /incidentes por /health depois que o PR do Gui entrar
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/incidentes', timeout=3)"

CMD ["sh", "-c", "python -c 'import app; app.init_db()' && exec gunicorn --bind 0.0.0.0:5000 --workers 2 app:app"]
