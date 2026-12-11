FROM python:3.13-slim

# La imagen slim ya trae openssl y setpriv: no hace falta instalar nada
RUN useradd --system --uid 1000 --home-dir /app --shell /usr/sbin/nologin dojo

WORKDIR /app
COPY server.py ./
COPY public ./public
COPY docker ./docker
RUN chmod -R a+rX /app && chmod 755 /app/docker/*.sh

ENV HOST=0.0.0.0 \
    PORT=8080 \
    TLS_PORT=8443 \
    DATA_DIR=/data \
    PYTHONDONTWRITEBYTECODE=1

VOLUME /data
EXPOSE 8080 8443

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python3 -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:%s/healthz'%os.environ.get('PORT','8080'),timeout=4)"

ENTRYPOINT ["/app/docker/entrypoint.sh"]
