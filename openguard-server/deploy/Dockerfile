FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY openguard-shared /tmp/openguard-shared
COPY openguard-server/requirements.txt /tmp/requirements.txt

RUN pip install --upgrade pip \
    && pip install /tmp/openguard-shared \
    && pip install -r /tmp/requirements.txt \
    && rm -rf /tmp/openguard-shared /tmp/requirements.txt

COPY openguard-server /app

RUN groupadd -r openguard \
    && useradd -r -g openguard -u 10001 -m openguard \
    && mkdir -p /app/data /app/certs \
    && chown -R openguard:openguard /app

USER openguard

EXPOSE 8443

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import ssl, urllib.request; ctx = ssl._create_unverified_context(); urllib.request.urlopen('https://127.0.0.1:8443/health', context=ctx)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8443", "--ssl-certfile", "/app/certs/server.crt", "--ssl-keyfile", "/app/certs/server.key"]
