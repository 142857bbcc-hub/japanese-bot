"""Local web control panel: a tiny stdlib HTTP server + Server-Sent Events.

  GET  /                 the UI (files in ui/web/)
  GET  /api/bootstrap    modes, current state, recent logs
  GET  /api/events       live event stream (SSE)
  POST /api/connect      open browser and sign in
  POST /api/start        {"mode": id, "options": {...}}
  POST /api/stop
  POST /api/quit

Bound to 127.0.0.1 only. POSTs must be JSON (so other websites can't send
them without a CORS preflight, which we never grant) and the Host header must
be local (guards against DNS rebinding).
"""

from __future__ import annotations

import json
import mimetypes
import queue
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from kana_bot import __version__
from kana_bot.core.controller import BotController, CommandError
from kana_bot.core.events import EventBus
from kana_bot.modes import list_modes

WEB_DIR = Path(__file__).resolve().parent / "web"
LOCAL_HOSTS = ("127.0.0.1", "localhost")


class _Handler(BaseHTTPRequestHandler):
    server: "ControlServer"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass

    # --- helpers ---------------------------------------------------------
    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        return host in LOCAL_HOSTS

    def _send(self, status, body: bytes, content_type: str, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status=HTTPStatus.OK):
        self._send(status, json.dumps(data).encode(), "application/json; charset=utf-8")

    # --- routes ------------------------------------------------------------
    def do_GET(self):
        if not self._host_ok():
            return self._json({"error": "forbidden"}, HTTPStatus.FORBIDDEN)
        path = self.path.split("?", 1)[0]
        if path == "/api/bootstrap":
            return self._json(self.server.bootstrap())
        if path == "/api/events":
            return self._stream_events()
        self._static(path)

    def do_POST(self):
        if not self._host_ok():
            return self._json({"error": "forbidden"}, HTTPStatus.FORBIDDEN)
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._json({"error": "JSON required"}, HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._json({"error": "bad JSON"}, HTTPStatus.BAD_REQUEST)

        ctl = self.server.controller
        try:
            if self.path == "/api/connect":
                ctl.connect()
            elif self.path == "/api/start":
                ctl.start(str(payload.get("mode", "")), payload.get("options") or {})
            elif self.path == "/api/stop":
                ctl.stop()
            elif self.path == "/api/quit":
                self._json({"ok": True})
                threading.Thread(target=self.server.quit, daemon=True).start()
                return
            else:
                return self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        except CommandError as e:
            return self._json({"error": str(e)}, HTTPStatus.CONFLICT)
        self._json({"ok": True})

    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        target = (WEB_DIR / path.lstrip("/")).resolve()
        if WEB_DIR not in target.parents or not target.is_file():
            return self._json({"error": "not found"}, HTTPStatus.NOT_FOUND)
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self._send(HTTPStatus.OK, target.read_bytes(), ctype)

    def _stream_events(self):
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q = self.server.bus.subscribe()
        try:
            while not self.server.closing.is_set():
                try:
                    event = q.get(timeout=10)
                    chunk = f"data: {json.dumps(event)}\n\n"
                except queue.Empty:
                    chunk = ": keepalive\n\n"
                self.wfile.write(chunk.encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.server.bus.unsubscribe(q)
            self.close_connection = True


class ControlServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int):
        self.bus = EventBus()
        self.closing = threading.Event()
        try:
            super().__init__(("127.0.0.1", port), _Handler)
        except OSError:
            super().__init__(("127.0.0.1", 0), _Handler)  # port busy: pick any
        self.controller = BotController(self.bus)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/"

    def bootstrap(self):
        snap = self.bus.snapshot()
        return {
            "version": __version__,
            "modes": [m.to_dict() for m in list_modes()],
            "state": snap["last"].get("state"),
            "running_mode": self.controller.current_mode,
            "stats": snap["last"].get("stats"),
            "summary": snap["last"].get("summary"),
            "logs": snap["logs"],
        }

    def quit(self):
        self.bus.log("Shutting down…")
        self.controller.shutdown()
        self.closing.set()
        self.shutdown()


def run_gui(port: int = 8765, open_browser: bool = True) -> None:
    server = ControlServer(port)

    def mirror(event):  # also show important lines in the terminal
        if event["type"] == "log" and event["level"] in ("success", "warn", "error"):
            print(f"[{event['level']}] {event['message']}")

    server.bus.add_listener(mirror)
    print(f"Kana Bot control panel: {server.url}")
    print("Press Ctrl+C here to quit.")
    if open_browser:
        threading.Timer(0.3, lambda: webbrowser.open(server.url)).start()
    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print("\nInterrupted — closing…")
        server.closing.set()
        server.controller.shutdown()
    finally:
        server.server_close()
