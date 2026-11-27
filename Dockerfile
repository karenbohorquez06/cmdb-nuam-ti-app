# Imagen OPCIONAL para hosts Linux con Docker. El despliegue de la POC en Windows Server 2019
# usa el servicio de Windows + IIS (deploy/windows); Windows Server 2019 no ejecuta contenedores
# Linux de forma soportada. Ver docs/02-manual-instalacion-despliegue.md, anexo Docker.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    APP_ENV=testing \
    APP_HOST=0.0.0.0 \
    APP_PORT=8501 \
    LOG_DIR=/app/logs

WORKDIR /app
COPY requirements-lock.txt .
RUN pip install --no-cache-dir -r requirements-lock.txt

COPY . .
RUN useradd --system --uid 10001 --home /app validador \
    && mkdir -p /app/logs && chown -R validador /app/logs
USER validador

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=4).read()==b'ok' else 1)"
CMD ["python", "run_server.py"]
