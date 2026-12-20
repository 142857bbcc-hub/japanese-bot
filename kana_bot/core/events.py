"""Events flow from the bot to whatever is watching it (GUI or terminal).

Every event is a plain JSON-friendly dict with a "type":
  state   {"state": str, "detail": str}
  log     {"level": "info"|"success"|"warn"|"error", "message": str, "ts": float}
  stats   {"values": {key: number}, "progress": float|None, "progress_label": str}
  summary {"mode": str, "values": {...}}
"""

from __future__ import annotations

import queue
import threading
import time
from collections import deque
from typing import Any, Callable, Dict, List


Event = Dict[str, Any]


class EventSink:
    """Something events can be sent to. Helpers keep call sites short."""

    def emit(self, event: Event) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def log(self, message: str, level: str = "info") -> None:
        self.emit({"type": "log", "level": level, "message": message, "ts": time.time()})

    def state(self, state: str, detail: str = "") -> None:
        self.emit({"type": "state", "state": state, "detail": detail})


class ConsoleSink(EventSink):
    """Prints events to the terminal (used by the CLI)."""

    PREFIX = {"info": "  ", "success": "✓ ", "warn": "! ", "error": "✗ "}

    def emit(self, event):
        kind = event.get("type")
        if kind == "log":
            print(self.PREFIX.get(event["level"], "  ") + event["message"])
        elif kind == "summary":
            values = ", ".join(f"{k}={v}" for k, v in event["values"].items())
            print(f"Summary: {values}")


class EventBus(EventSink):
    """Thread-safe fan-out to any number of subscribers.

    Keeps the latest state/stats and recent logs so a subscriber that joins
    late (e.g. a refreshed browser tab) sees the current picture at once.
    """

    def __init__(self, history: int = 300):
        self._lock = threading.Lock()
        self._subscribers: List["queue.Queue[Event]"] = []
        self._logs: deque = deque(maxlen=history)
        self._last: Dict[str, Event] = {}
        self._listeners: List[Callable[[Event], None]] = []

    def emit(self, event):
        with self._lock:
            if event["type"] == "log":
                self._logs.append(event)
            else:
                self._last[event["type"]] = event
            subscribers = list(self._subscribers)
            listeners = list(self._listeners)
        for q in subscribers:
            q.put(event)
        for fn in listeners:
            fn(event)

    def add_listener(self, fn: Callable[[Event], None]) -> None:
        """Call fn synchronously for each event (e.g. to mirror logs to stdout)."""
        with self._lock:
            self._listeners.append(fn)

    def subscribe(self) -> "queue.Queue[Event]":
        q: "queue.Queue[Event]" = queue.Queue()
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {"logs": list(self._logs), "last": dict(self._last)}
