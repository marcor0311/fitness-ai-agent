"""Callback OAuth en 127.0.0.1: atiende una única redirección y devuelve sus parámetros."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import time
from urllib.parse import parse_qs, urlparse
import webbrowser

from .private import CoachError

PAGE = ("<!doctype html><meta charset=utf-8><title>Fitness AI Agent</title>"
        "<body style='font-family:-apple-system,sans-serif;background:#0b0d10;color:#e8e6e1;display:grid;"
        "place-items:center;height:100vh;margin:0'><div><h2 style='font-weight:500'>{}</h2>"
        "<p style='color:#8a8f98'>Podés cerrar esta pestaña y volver a la terminal.</p></div>")


def wait_for_callback(port, path, authorize_url, timeout=300):
    """Abre el navegador y espera la redirección. `port=0` elige un puerto libre."""
    result = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            if url.path != path:
                self.send_response(404)
                self.end_headers()
                return
            result.update({k: v[0] for k, v in parse_qs(url.query).items()})
            message = "Autorización recibida." if "code" in result else "La autorización no se completó."
            body = PAGE.format(message).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # No registrar la URL: contiene el código de un solo uso.
            pass

    try:
        server = HTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        raise CoachError(f"El puerto {port} de 127.0.0.1 está ocupado; cerrá el proceso que lo usa.") from None
    server.timeout = 1
    actual = server.server_address[1]
    url = authorize_url(f"http://127.0.0.1:{actual}{path}")
    print("Abriendo el navegador para autorizar. Si no se abre, visitá:\n" + url, flush=True)
    webbrowser.open(url)
    deadline = time.monotonic() + timeout
    try:
        while not result and time.monotonic() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    if not result:
        raise CoachError("Se agotó el tiempo de autorización (5 minutos).")
    return result, f"http://127.0.0.1:{actual}{path}"
