# Home Dojo

Tablero de puntos estilo ClassDojo para usar en casa: un monstruito por niño, puntos por lo que hacen bien (y, si queréis, por lo que hay que mejorar), premios que cada uno canjea con sus puntos y una **meta familiar que solo existe cuando la encendéis**.

- Servidor: un único `server.py` con la biblioteca estándar de Python 3 (sin `pip`, sin base de datos).
- Datos: `state.json` + copia diaria en `backups/` (se guardan 30 días) + certificados en `tls/`, todo en el volumen `/data`.
- Cliente: app instalable en Android desde Chrome (PWA), con HTTPS propio para la red de casa. Funciona sin conexión y sincroniza al volver.
- Pensada para la red de casa: no la publiques en Internet.

## 1. Desplegar en Portainer

**Stacks → Add stack → Repository**

| Campo | Valor |
|---|---|
| Name | `homedojo` |
| Repository URL | `https://github.com/hombrelobo2/homedojo` |
| Repository reference | `refs/heads/main` |
| Compose path | `docker-compose.yml` |

En **Environment variables** añade:

| Variable | Ejemplo | Para qué |
|---|---|---|
| `TLS_IPS` | `192.168.1.5` | **IP del host Docker** en tu red (por defecto `192.168.1.5`). Va dentro del certificado HTTPS; sin ella la app instalada no abre. Puedes poner varias separadas por espacios. |
| `APP_PIN` | `4821` | PIN de padres. Vacío = cualquier dispositivo puede editar. |
| `DATA_PATH` | `/opt/homedojo/data` | Carpeta del host donde se guardan los datos (este es el valor por defecto). |
| `HTTP_PORT` / `HTTPS_PORT` | `8080` / `8443` | Puertos publicados (por defecto 8080 y 8443). |
| `TLS_NAMES` | `dojo.lan` | Opcional: nombres locales extra para el certificado (solo `.local`, `.lan`, `.home`, `.home.arpa` o `.internal`). |

**Deploy the stack.** Portainer construye la imagen desde el repo. Para actualizar tras un cambio en GitHub: en el stack, **Pull and redeploy** (marca *Re-pull image and redeploy*). Los datos, el PIN y el certificado no se tocan.

Direcciones:

| Dirección | Para qué |
|---|---|
| `http://IP:8080` | En el navegador |
| `https://IP:8443` | La app instalada (HTTPS con el certificado de casa) |
| `http://IP:8080/instalar.html` | Guía paso a paso para instalarla en cada móvil |

## 2. Traer los datos desde el LXC 114

Así se conservan puntos, premios, historial **y el certificado** (los móviles no tienen que volver a instalarlo).

En el LXC 114:

```sh
systemctl stop puntos-casa
tar czf /root/homedojo-datos.tgz -C /var/lib/puntos-casa .
grep APP_PIN /etc/default/puntos-casa     # apunta el PIN para Portainer
```

Copia `homedojo-datos.tgz` al host Docker (WinSCP) y allí, **antes de desplegar el stack**:

```sh
mkdir -p /opt/homedojo/data
tar xzf homedojo-datos.tgz -C /opt/homedojo/data
```

Despliega el stack. El contenedor ajusta los permisos solo. Cuando compruebes que funciona, apaga la versión del LXC (CestaOLA sigue igual):

```sh
systemctl disable --now puntos-casa puntos-casa-cert.timer
```

Si el host Docker tiene una IP distinta de `192.168.1.14`, la app instalada en los móviles apunta a la dirección antigua: bórrala, abre `https://IP-NUEVA:8443` en Chrome, **Instalar aplicación** y vuelve a escribir el PIN. El certificado de CA ya instalado sirve igual.

## 3. Instalarla como app en Android (solo en casa)

Chrome solo instala una web como app si va por HTTPS, así que el contenedor crea su propio **certificado de casa**:

1. En el móvil, con la wifi de casa, abre `http://IP:8080/instalar.html`.
2. **Descargar certificado** e instálalo en *Ajustes → Seguridad → Cifrado y credenciales → Instalar un certificado → Certificado de CA*.
3. **Abrir Home Dojo** (`https://IP:8443`). Debe abrirse sin avisos.
4. Chrome → ⋮ → **Instalar aplicación**.
5. Si usáis PIN, escríbelo una vez en Ajustes: la app instalada cuenta como un dispositivo nuevo.

Sobre el certificado:
- La clave de la CA se queda en `DATA_PATH/tls/ca.key` (solo root) y está **limitada a IP privadas y nombres locales**: aunque alguien se hiciera con ella, no serviría para suplantar webs de Internet.
- El certificado del servidor dura 825 días. El contenedor lo revisa cada día y lo rehace si le quedan menos de 60 días o si cambias `TLS_IPS`/`TLS_NAMES`; entonces se reinicia solo para cargarlo.

## Cómo se usa

- **Tablero:** toca a un niño → elige lo que ha hecho (+1, +2…) o lo que hay que mejorar (−1…). Nota opcional. «Deshacer» durante 5 s.
- **Elegir varios / Toda la familia:** dar el mismo punto a varios a la vez.
- **Premios:** cada niño canjea con sus propios puntos.
- **Meta familiar:** en Ajustes. Apagada por defecto; cuenta los puntos positivos de todos desde que se enciende.
- **Historial:** todo lo apuntado, por días, con resumen de los últimos 7 días.
- **Ajustes → Personalizar** (en cada niño): 8 colores, 10 formas, 5 ojos, 5 bocas y 10 complementos.
- **Copias:** además de `backups/`, en Ajustes → «Copiar datos» lo copias todo como texto y con «Restaurar» lo recuperas.

## Probar en local

```sh
docker compose up --build        # o: DATA_DIR=./data python3 server.py
```
