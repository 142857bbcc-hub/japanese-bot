"""The Mode contract. Subclass Mode and decorate it with @register_mode."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from playwright.sync_api import Error as PlaywrightError

from kana_bot.core.events import EventSink
from kana_bot.core.options import Option, Stat


@dataclass
class RunContext:
    """Everything a running mode may use. Passed to Mode.run()."""

    page: Any  # playwright.sync_api.Page
    options: Dict[str, Any]
    sink: EventSink
    stop_event: threading.Event = field(default_factory=threading.Event)

    # --- control ---------------------------------------------------------
    def should_stop(self) -> bool:
        if self.stop_event.is_set():
            return True
        try:
            return not self.page.context.browser.is_connected()
        except PlaywrightError:
            return True

    def sleep(self, ms: int) -> bool:
        """Wait `ms` milliseconds in small steps. Returns False if stopped."""
        end = time.time() + ms / 1000
        while True:
            if self.should_stop():
                return False
            left = end - time.time()
            if left <= 0:
                return True
            try:
                self.page.wait_for_timeout(min(200, int(left * 1000) + 1))
            except PlaywrightError:
                return False

    # --- reporting -------------------------------------------------------
    def log(self, message: str, level: str = "info") -> None:
        self.sink.log(message, level)

    def status(self, state: str, detail: str = "") -> None:
        """Change the headline state. Use 'waiting' or 'running'."""
        self.sink.state(state, detail)

    def stats(
        self,
        values: Dict[str, Any],
        progress: Optional[float] = None,
        progress_label: str = "",
    ) -> None:
        self.sink.emit(
            {
                "type": "stats",
                "values": values,
                "progress": progress,
                "progress_label": progress_label,
            }
        )


class Mode:
    """Base class for a bot mode.

    Class attributes describe the mode to the UI; `run` does the work.
    """

    id: str = ""
    name: str = ""
    glyph: str = "?"  # one character shown as the mode's icon
    tagline: str = ""
    description: str = ""
    options: List[Option] = []
    stats: List[Stat] = []
    # Steps shown in the GUI while this mode runs (after "Log in").
    steps: List[str] = ["Run"]

    def run(self, ctx: RunContext) -> Dict[str, Any]:
        """Do the work. Return summary values (shown when the run ends)."""
        raise NotImplementedError

    @classmethod
    def to_dict(cls) -> Dict[str, Any]:
        return {
            "id": cls.id,
            "name": cls.name,
            "glyph": cls.glyph,
            "tagline": cls.tagline,
            "description": cls.description,
            "options": [o.to_dict() for o in cls.options],
            "stats": [s.to_dict() for s in cls.stats],
            "steps": list(cls.steps),
        }
