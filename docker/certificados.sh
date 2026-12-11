#!/bin/sh
# Crea la CA local de Home Dojo y el certificado HTTPS del servidor (versión Docker).
#  - La CA se crea una sola vez (es lo que se instala en los móviles) y se guarda
#    en DATA_DIR/tls. Si traes una carpeta tls existente, se reutiliza y los móviles
#    no tienen que instalar nada nuevo.
#  - La CA está limitada: solo puede firmar IP privadas y nombres locales
#    (.local, .lan, .home, .home.arpa, .internal), así que aunque alguien se
#    hiciera con ella no serviría para suplantar webs de Internet en los móviles.
#  - El certificado del servidor se rehace si cambian las IP o nombres, o si le
#    quedan menos de 60 días.
# Variables:
#  DATA_DIR   carpeta de datos (por defecto /data)
#  TLS_IPS    IP privadas del host Docker por las que entraréis (ej. "192.168.1.20")
#  TLS_NAMES  nombres locales extra (ej. "dojo.lan")
# Sale con código 10 si ha rehecho el certificado del servidor.
set -eu
DIR="${DATA_DIR:-/data}/tls"
mkdir -p "$DIR"
cd "$DIR"
umask 077

if [ ! -s ca.key ] || [ ! -s ca.crt ]; then
  echo "==> Creando la CA local (solo esta vez)"
  openssl req -x509 -newkey rsa:3072 -nodes -sha256 -days 7300 \
    -keyout ca.key -out ca.crt \
    -subj "/CN=Home Dojo CA/O=Home Dojo" \
    -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -addext "nameConstraints=critical,permitted;IP:10.0.0.0/255.0.0.0,permitted;IP:172.16.0.0/255.240.0.0,permitted;IP:192.168.0.0/255.255.0.0,permitted;IP:127.0.0.0/255.0.0.0,permitted;DNS:localhost,permitted;DNS:local,permitted;DNS:lan,permitted;DNS:home,permitted;DNS:home.arpa,permitted;DNS:internal" \
    2>/dev/null >/dev/null
  rm -f server.crt
fi

# Nombres y direcciones que tendrá el certificado
SAN="DNS:localhost,IP:127.0.0.1"
for ip in ${TLS_IPS:-}; do
  case "$ip" in   # solo IPv4 privadas (las que la CA puede firmar)
    10.*|192.168.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*) SAN="$SAN,IP:$ip" ;;
    *) echo "  (omito $ip: solo IP privadas)" ;;
  esac
done
for extra in ${TLS_NAMES:-}; do
  case "$extra" in
    *.local|*.lan|*.home|*.home.arpa|*.internal) SAN="$SAN,DNS:$extra" ;;
    *) echo "  (omito $extra: la CA local solo firma nombres .local, .lan, .home, .home.arpa o .internal)" ;;
  esac
done
[ -z "${TLS_IPS:-}" ] && echo "  AVISO: TLS_IPS está vacío; la app por HTTPS solo funcionará con nombres de TLS_NAMES"

rehacer=0
if [ ! -s server.crt ] || [ ! -s server.key ]; then
  rehacer=1
elif [ "$(cat san.txt 2>/dev/null)" != "$SAN" ]; then
  rehacer=1
elif ! openssl x509 -in server.crt -noout -checkend $((60*86400)) >/dev/null 2>&1; then
  rehacer=1
fi

if [ "$rehacer" = 1 ]; then
  echo "==> Certificado del servidor para: $SAN"
  openssl req -newkey rsa:2048 -nodes -sha256 -keyout server.key -out server.csr \
    -subj "/CN=Home Dojo" 2>/dev/null
  printf '%s\n' "basicConstraints=CA:FALSE" "keyUsage=critical,digitalSignature,keyEncipherment" \
    "extendedKeyUsage=serverAuth" "subjectAltName=$SAN" > server.ext
  openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
    -days 825 -sha256 -extfile server.ext -out server.crt >/dev/null 2>&1
  rm -f server.csr server.ext
  printf '%s' "$SAN" > san.txt
fi

chmod 755 "$DIR"
chmod 644 ca.crt server.crt
chmod 600 ca.key
chown root:root ca.key ca.srl 2>/dev/null || true
chown dojo:dojo server.key server.crt ca.crt san.txt
chmod 600 server.key
echo "    CA:          $DIR/ca.crt"
echo "    Servidor:    válido hasta $(openssl x509 -in server.crt -noout -enddate | cut -d= -f2)"
[ "$rehacer" = 1 ] && exit 10
exit 0
