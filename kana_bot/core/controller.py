"""Runs a BrowserSession on a background thread and accepts commands from the GUI.

Playwright's sync API must stay on one thread, so every browser call happens
in `_worker`; the public methods only queue commands or set the stop flag.

States: offline → launching → logging_in → ready → waiting → running → ready
        (plus "stopping" and "error").
"""

from __future__ import annotations

import queue
import threading
from typing import Any, Dict, Optional

from kana_bot.core.events import EventBus, EventSink
from kana_bot.core.session import BrowserSession
from kana_bot.modes import get_mode

IDLE_STATES = ("offline", "ready", "error")


class _StateTrackingSink(EventSink):
    def __init__(self, controller: "BotController"):
        self.controller = controller

    def emit(self, event):
        if event["type"] == "state":
            self.controller.state = event["state"]
            event = dict(event, mode=self.controller.current_mode)
        self.controller.bus.emit(event)


class CommandError(Exception):
    pass


class BotController:
    def __init__(self, bus: EventBus):
        self.bus = bus
        self.state = "offline"
        self.current_mode: Optional[str] = None  # id of the mode being run
        self.sink = _StateTrackingSink(self)
        self._lock = threading.Lock()
        self._commands: "queue.Queue[tuple]" = queue.Queue()
        self._stop = threading.Event()
        self._session = BrowserSession(self.sink)
        self._thread = threading.Thread(target=self._worker, name="kana-bot-worker", daemon=True)
        self.sink.state("offline", "Browser not open")
        self._thread.start()

    # --- public API (any thread) ----------------------------------------
    def connect(self) -> None:
        with self._lock:
            if self.state not in IDLE_STATES:
                raise CommandError(f"Busy ({self.state}).")
            if self.state == "ready":
                return
            self._stop.clear()
            self.current_mode = None
            self.sink.state("launching", "Opening the browser")
            self._commands.put(("connect",))

    def start(self, mode_id: str, options: Optional[Dict[str, Any]]) -> None:
        try:
            mode = get_mode(mode_id)
        except KeyError:
            raise CommandError(f"Unknown mode: {mode_id}")
        with self._lock:
            if self.state not in IDLE_STATES:
                raise CommandError(f"Busy ({self.state}).")
            self._stop.clear()
            self.current_mode = mode.id
            self.sink.state("launching" if self.state != "ready" else "waiting", "Starting…")
            self._commands.put(("run", mode, options))

    def stop(self) -> None:
        with self._lock:
            if self.state in IDLE_STATES:
                return
            self._stop.set()
            self.sink.state("stopping", "Stopping…")

    def shutdown(self, timeout: float = 10) -> None:
        self._stop.set()
        self._commands.put(("quit",))
        self._thread.join(timeout)

    # --- worker thread -----------------------------------------------------
    def _worker(self):
        try:
            while True:
                try:
                    cmd = self._commands.get(timeout=1.5)
                except queue.Empty:
                    self._watch_browser()
                    continue
                if cmd[0] == "quit":
                    break
                try:
                    if cmd[0] == "connect":
                        self._do_connect()
                    elif cmd[0] == "run":
                        self._do_run(cmd[1], cmd[2])
                except Exception as e:  # keep the worker alive whatever happens
                    self.sink.log(f"Error: {e}", "error")
                    self.sink.state("error", str(e))
        finally:
            self._session.close()

    def _watch_browser(self):
        """Notice when the user closes the browser while nothing is running."""
        if self.state == "ready" and not self._session.alive():
            self._session.logged_in = False
            self.sink.log("The browser was closed.", "warn")
            self.sink.state("offline", "Browser closed")

    def _do_connect(self) -> bool:
        if self._session.login(self._stop):
            self.sink.state("ready", "Signed in — pick a mode and start")
            return True
        if self._stop.is_set():
            self.sink.log("Stopped.", "warn")
            self.sink.state("offline", "Sign-in cancelled")
        else:
            self.sink.state("error", "Sign-in failed — try again")
        return False

    def _do_run(self, mode, options):
        if not self._do_connect():
            return
        self.sink.log(f"Starting {mode.name}…")
        self.sink.state("waiting", "Preparing…")
        self._session.run_mode(mode, options, self._stop)
        if self._stop.is_set():
            self.sink.log("Stopped.", "warn")
        if self._session.alive():
            self.sink.state("ready", "Ready for another run")
        else:
            self._session.logged_in = False
            self.sink.state("offline", "Browser closed")
