"""Pure-stdlib local demo HTTP server powering `httpchat --demo`."""

from __future__ import annotations

import json
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

_MINIMAL_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>\nendobj\n"
    b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
)


class _DemoHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        # Suppress stderr access logs so TUI rendering stays clean.
        return

    def _send_json(
        self,
        status: int,
        payload: object,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        raw = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def _read_body(self) -> bytes:
        length_hdr = self.headers.get("Content-Length")
        if not length_hdr:
            return b""
        try:
            length = max(0, int(length_hdr))
        except ValueError:
            return b""
        return self.rfile.read(length)

    def do_GET(self) -> None:
        path = urlparse(self.path).path

        if path == "/":
            self._send_json(
                HTTPStatus.OK,
                {
                    "service": "httpchat-demo-api",
                    "endpoints": {
                        "POST /login": "Authenticate and receive Set-Cookie + JWT token",
                        "GET /profile": "Protected route requiring Bearer token or sid cookie",
                        "GET /large": "120-item JSON payload showcasing collapsible bubbles",
                        "GET /report.pdf": "Binary PDF download showcasing Save / Discard card",
                        "POST /upload": "Multipart or binary upload echo endpoint",
                        "GET /status/<code>": "Return arbitrary HTTP status code",
                        "GET /slow": "350ms delayed response demonstrating non-blocking TUI",
                    },
                },
            )
            return

        if path == "/profile":
            auth = self.headers.get("Authorization", "")
            cookie = self.headers.get("Cookie", "")
            if auth.startswith("Bearer ") or "sid=" in cookie:
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "user": "alice",
                        "role": "maintainer",
                        "auth_method": "bearer" if auth.startswith("Bearer ") else "cookie",
                    },
                )
            else:
                self._send_json(
                    HTTPStatus.UNAUTHORIZED,
                    {"error": "Missing Bearer token or sid session cookie"},
                )
            return

        if path == "/large":
            items = [{"id": i, "name": f"record-{i:03d}", "active": i % 2 == 0} for i in range(120)]
            self._send_json(HTTPStatus.OK, {"count": len(items), "items": items})
            return

        if path == "/report.pdf":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/pdf")
            self.send_header(
                "Content-Disposition",
                'attachment; filename="quarterly-report.pdf"',
            )
            self.send_header("Content-Length", str(len(_MINIMAL_PDF)))
            self.end_headers()
            self.wfile.write(_MINIMAL_PDF)
            return

        if path.startswith("/status/"):
            code_str = path.split("/status/", 1)[1].strip("/")
            try:
                code = int(code_str)
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid status code"})
                return
            if not (200 <= code <= 599):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Code must be 200-599"})
                return
            self._send_json(code, {"status": code})
            return

        if path == "/slow":
            time.sleep(0.35)
            self._send_json(HTTPStatus.OK, {"status": "ok", "delayed_ms": 350})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown route: {path}"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        raw_body = self._read_body()

        if path == "/login":
            username = "alice"
            if raw_body:
                try:
                    data = json.loads(raw_body.decode("utf-8"))
                    if isinstance(data, dict) and isinstance(data.get("user"), str):
                        username = data["user"]
                except (UnicodeDecodeError, json.JSONDecodeError):
                    pass

            self._send_json(
                HTTPStatus.OK,
                {
                    "token": "eyJhbGciOiJIUzI1NiJ9.demo_payload.sig",
                    "user": username,
                    "expires_in": 3600,
                },
                extra_headers={"Set-Cookie": "sid=demo_session_abc123; Path=/; HttpOnly"},
            )
            return

        if path == "/upload":
            ctype = self.headers.get("Content-Type", "application/octet-stream")
            self._send_json(
                HTTPStatus.OK,
                {
                    "uploaded_bytes": len(raw_body),
                    "content_type": ctype,
                },
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown route: {path}"})


class DemoServer:
    """In-process threaded HTTP demo server with clean context-manager lifecycle."""

    def __init__(self, host: str = "127.0.0.1", port: int = 8765) -> None:
        self.host = host
        self.requested_port = port
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        if self._httpd is None:
            return self.requested_port
        return int(self._httpd.server_address[1])

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def start(self) -> DemoServer:
        """Start the demo server on a background daemon thread."""
        try:
            self._httpd = ThreadingHTTPServer((self.host, self.requested_port), _DemoHandler)
        except OSError:
            self._httpd = ThreadingHTTPServer((self.host, 0), _DemoHandler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        """Shut down the demo server cleanly."""
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def __enter__(self) -> DemoServer:
        return self.start()

    def __exit__(self, *args: object) -> None:
        self.stop()
