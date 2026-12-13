"""Optional Studio transport for the A/B receiver. No access to the client secret."""
import hmac
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
import threading
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bundle
import receiver
from layout import MAX_UPLOAD

STUDIO = 8000
PORT = 8445
writer = threading.Lock()


def dispatch(req, stream):
    # Even status mounts BOOT. Serialize it with activation and staging.
    if not writer.acquire(blocking=False):
        raise BlockingIOError("Update in progress")
    try:
        return receiver.command(req, stream)
    finally:
        writer.release()


def authenticated(cookie, csrf):
    if not cookie or not csrf or len(csrf) < 24 or not csrf.isascii():
        return False
    conn = HTTPConnection("127.0.0.1", STUDIO, timeout=4)
    try:
        conn.request("GET", "/api/session", headers={"Cookie": cookie})
        response = conn.getresponse()
        if response.status != 200:
            return False
        session = json.loads(response.read(4096))
        return session.get("ok") is True and hmac.compare_digest(session["csrf"], csrf)
    finally:
        conn.close()


class Portal(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        if self.server.tls and self.request.recv(1, socket.MSG_PEEK) == b"\x16":
            self.request = self.server.tls.wrap_socket(self.request, server_side=True)
        super().setup()

    def trusted(self):
        host = self.headers.get("Host", "").lower()
        name = socket.gethostname().lower()
        if host not in {f"{h}:{self.server.server_port}" for h in
                        (name, name + ".local", self.connection.getsockname()[0])}:
            return False
        scheme = "https" if isinstance(self.connection, ssl.SSLSocket) else "http"
        self.origin = f"{scheme}://{host.split(':')[0]}:{STUDIO}"
        return self.headers.get_all("Origin") == [self.origin]

    def reply(self, status, **data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", self.origin)
        self.send_header("Access-Control-Allow-Credentials", "true")
        self.send_header("Access-Control-Allow-Methods", "GET, POST")
        self.send_header("Access-Control-Allow-Headers", "X-CSRF, Content-Type")
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        if not self.trusted():
            return self.send_error(403)
        self.reply(200)

    def do_GET(self):
        if not self.trusted() or self.path != "/capability":
            return self.send_error(404)
        self.reply(200, protocol="duck-ota-v1")

    def do_POST(self):
        if not self.trusted():
            return self.send_error(403)
        lengths = self.headers.get_all("Content-Length", [])
        if (self.headers.get("Transfer-Encoding") is not None or len(lengths) != 1
                or not re.fullmatch(r"[0-9]{1,11}", lengths[0])):
            return self.reply(400, error="size")
        size = int(lengths[0])
        try:
            if not authenticated(self.headers.get("Cookie"), self.headers.get("X-CSRF")):
                return self.reply(403, error="login")
            if self.path == "/status" and size == 0:
                request = {"op": "status"}
            elif self.path in ("/activate", "/activate-clean", "/restart") and size == 64:
                digest = self.rfile.read(64)
                if not re.fullmatch(b"[0-9a-f]{64}", digest):
                    return self.reply(400, error="invalid")
                request = {"op": self.path[1:], "digest": digest.decode()}
            elif self.path in ("/stage", "/stage-clean") and bundle.HEADER < size <= MAX_UPLOAD + bundle.HEADER:
                try:
                    request = bundle.verify(self.rfile.read(bundle.HEADER), size, receiver.CONFIG / "client.pem")
                except (ValueError, subprocess.SubprocessError):
                    return self.reply(400, error="signature")
                if self.path == "/stage-clean":
                    request["op"] = "stage-clean"
                self.connection.settimeout(120)
            else:
                return self.reply(400, error="size")
            result = dispatch(request, self.rfile)
        except BlockingIOError:
            return self.reply(409, error="busy")
        except Exception as exc:
            traceback.print_exc()
            code = {"Insufficient staging space": "space", "Upload checksum mismatch": "checksum",
                    "Not idle": "idle", "Incompatible calibration defaults": "compatibility",
                    "Image exceeds inactive slot": "capacity", "No matching staged update": "stale"}.get(str(exc), "failed")
            return self.reply(502, error=code)
        self.reply(200, ok=True, **result)


class Server(ThreadingHTTPServer):
    tls = None

    def __init__(self, address, handler):
        super().__init__(address, handler)
        self.workers = threading.BoundedSemaphore(6)

    def process_request(self, request, client_address):
        if not self.workers.acquire(blocking=False):
            return self.shutdown_request(request)
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.workers.release()


def serve_studio():
    with Server(("0.0.0.0", PORT), Portal) as server:
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain("/etc/microduck/tls/duck.crt", "/etc/microduck/tls/duck.key")
            server.tls = ctx
        except OSError:
            traceback.print_exc()
        server.serve_forever()


if __name__ == "__main__":
    receiver.devices()
    serve_studio()
