#!/bin/sh
# Arranque del contenedor: prepara datos y certificados como root y lanza el
# servidor como el usuario sin privilegios "dojo".
set -eu
export DATA_DIR="${DATA_DIR:-/data}"
mkdir -p "$DATA_DIR/backups"
# Datos traídos del LXC u otra máquina: que sean del usuario de la app
chown -R dojo:dojo "$DATA_DIR"
sh /app/docker/certificados.sh || [ $? = 10 ]

# Revisa el certificado una vez al día. Si lo rehace, para el servidor y
# Docker lo vuelve a arrancar (restart: unless-stopped) con el nuevo.
(
  while sleep 86400; do
    sh /app/docker/certificados.sh >/dev/null 2>&1 && continue
    [ $? = 10 ] && kill -TERM 1
  done
) &

exec setpriv --reuid=dojo --regid=dojo --init-groups python3 -u /app/server.py
