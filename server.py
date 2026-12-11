#!/usr/bin/env python3
"""Home Dojo: servidor mínimo (solo biblioteca estándar de Python 3).

Sirve la PWA de ./public y guarda el estado en un JSON.
Variables de entorno:
  HOST      (por defecto 0.0.0.0)
  PORT      (por defecto 8080)
  DATA_DIR  (por defecto ./data)
  APP_PIN   (opcional; si se define, hace falta para guardar cambios)
  TLS_PORT  (por defecto 8443; HTTPS con la CA local si existen los certificados)
  PUBLIC_TLS_PORT (opcional; puerto HTTPS que ven los móviles si Docker lo
                   publica en otro distinto de TLS_PORT)

Los certificados los crea certificados.sh en DATA_DIR/tls.
"""
import hmac
import json
import os
import shutil
import signal
import ssl
import threading
import time
from datetime import date
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
PUBLIC = BASE / "public"
DATA = Path(os.environ.get("DATA_DIR") or BASE / "data")
FILE = DATA / "state.json"
BACKUPS = DATA / "backups"
PIN = os.environ.get("APP_PIN", "").strip()
MAX_BODY = 5 * 1024 * 1024
KEEP_BACKUPS = 30
TLS = DATA / "tls"
TLS_PORT = int(os.environ.get("TLS_PORT", "8443"))
PUBLIC_TLS_PORT = int(os.environ.get("PUBLIC_TLS_PORT") or TLS_PORT)
LOCK = threading.Lock()

DATA.mkdir(parents=True, exist_ok=True)
BACKUPS.mkdir(parents=True, exist_ok=True)


def load():
    try:
        return json.loads(FILE.read_text("utf-8"))
    except FileNotFoundError:
        return {"version": 0, "state": None}


def store(doc):
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False), "utf-8")
    os.replace(tmp, FILE)
    daily = BACKUPS / f"state-{date.today().isoformat()}.json"
    shutil.copyfile(FILE, daily)
    old = sorted(BACKUPS.glob("state-*.json"))[:-KEEP_BACKUPS]
    for f in old:
        f.unlink(missing_ok=True)


def valid_state(st):
    return (
        isinstance(st, dict)
        and isinstance(st.get("kids"), list)
        and isinstance(st.get("events"), list)
        and isinstance(st.get("behaviors"), list)
        and isinstance(st.get("rewards"), list)
    )


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".webmanifest": "application/manifest+json",
        ".js": "text/javascript",
        ".svg": "image/svg+xml",
    }

    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(PUBLIC), **k)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path):  # sin listados de carpetas
        self.send_error(404)
        return None

    def send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def authed(self):
        return not PIN or hmac.compare_digest(self.headers.get("X-PIN", "").encode(), PIN.encode())

    def route(self):
        return self.path.split("?", 1)[0]

    def do_GET(self):
        p = self.route()
        if p == "/api/state":
            with LOCK:
                doc = load()
            doc["pinRequired"] = bool(PIN)
            doc["canWrite"] = self.authed()
            return self.send_json(200, doc)
        if p == "/api/auth":
            ok = self.authed()
            return self.send_json(200 if ok else 401, {"ok": ok})
        if p == "/healthz":
            return self.send_json(200, {"ok": True})
        if p == "/api/info":
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            https = f"https://{host}:{PUBLIC_TLS_PORT}/" if https_ready() and host else ""
            return self.send_json(200, {"https": https, "secure": isinstance(self.connection, ssl.SSLSocket)})
        if p in ("/ca.crt", "/home-dojo-ca.crt", "/puntos-de-casa-ca.crt"):
            ca = TLS / "ca.crt"
            if not ca.exists():
                return self.send_error(404)
            body = ca.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/x-x509-ca-cert")
            self.send_header("Content-Disposition", 'attachment; filename="home-dojo-ca.crt"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return None
        return super().do_GET()

    def do_HEAD(self):
        if self.route().startswith("/api/"):
            return self.send_error(405)
        return super().do_HEAD()

    def do_PUT(self):
        if self.route() != "/api/state":
            return self.send_json(404, {"error": "not_found"})
        if not self.authed():
            return self.send_json(401, {"error": "pin"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > MAX_BODY:
            return self.send_json(413, {"error": "size"})
        try:
            body = json.loads(self.rfile.read(n))
            st = body["state"]
            base = int(body.get("version", 0))
            if not valid_state(st):
                raise ValueError
        except Exception:
            return self.send_json(400, {"error": "bad_request"})
        with LOCK:
            cur = load()
            if base != cur.get("version", 0):
                return self.send_json(409, cur)
            new = {"version": cur.get("version", 0) + 1, "state": st, "updated": time.time()}
            store(new)
        return self.send_json(200, {"version": new["version"]})

    def log_message(self, fmt, *args):
        if self.route().startswith("/api/") or os.environ.get("VERBOSE"):
            super().log_message(fmt, *args)


def https_ready():
    return (TLS / "server.crt").exists() and (TLS / "server.key").exists()


class TLSServer(ThreadingHTTPServer):
    """HTTPS: el apretón TLS se hace en el hilo de cada conexión, no en el que acepta."""

    def __init__(self, addr, handler, ctx):
        self.ctx = ctx
        super().__init__(addr, handler)

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(15)
            request = self.ctx.wrap_socket(request, server_side=True)
            request.settimeout(None)
        except (ssl.SSLError, OSError):
            self.shutdown_request(request)
            return
        super().process_request_thread(request, client_address)


def main():
    # En Docker el servidor es el proceso 1: sin esto ignoraría SIGTERM
    def stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8080"))
    srv = ThreadingHTTPServer((host, port), Handler)
    print(f"Home Dojo en http://{host}:{port}  datos: {FILE}  PIN: {'sí' if PIN else 'no'}", flush=True)
    if https_ready():
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(TLS / "server.crt", TLS / "server.key")
        tls = TLSServer((host, TLS_PORT), Handler, ctx)
        threading.Thread(target=tls.serve_forever, daemon=True).start()
        print(f"HTTPS en https://{host}:{TLS_PORT}  (CA local: /ca.crt)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
