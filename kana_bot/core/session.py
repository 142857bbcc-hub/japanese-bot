"""Owns Playwright, the browser window and the login. Not thread-safe:
use it from one thread only (the controller's worker, or the CLI's main thread).
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional, Type

from playwright.sync_api import sync_playwright, Error as PlaywrightError

from kana_bot.browser import wait_for_login
from kana_bot.core.events import EventSink
from kana_bot.core.options import parse_options
from kana_bot.modes.base import Mode, RunContext


class BrowserSession:
    def __init__(self, sink: EventSink):
        self.sink = sink
        self._pw = None
        self.browser = None
        self.page = None
        self.logged_in = False

    # --- browser lifecycle ---------------------------------------------
    def alive(self) -> bool:
        """True if the browser and page still respond (also pumps Playwright events)."""
        if self.browser is None or self.page is None:
            return False
        try:
            if not self.browser.is_connected() or self.page.is_closed():
                return False
            self.page.title()
            return True
        except PlaywrightError:
            return False

    def ensure_browser(self) -> None:
        if self.alive():
            return
        self.logged_in = False
        if self.browser is not None:
            try:
                if self.browser.is_connected():
                    # Browser is open but our tab was closed: open a new one.
                    self.page = self.browser.new_page()
                    return
            except PlaywrightError:
                pass
        if self._pw is None:
            self._pw = sync_playwright().start()
        self.sink.state("launching", "Opening the browser")
        self.browser = self._pw.chromium.launch(headless=False)
        self.page = self.browser.new_page()

    def login(self, stop_event: threading.Event) -> bool:
        self.ensure_browser()
        if self.logged_in:
            return True
        self.sink.state("logging_in", "Sign in with Google in the browser window")
        self.sink.log("Waiting for you to sign in in the browser window…")
        self.logged_in = wait_for_login(self.page, self.sink, stop_event.is_set)
        if self.logged_in:
            self.sink.log("Signed in.", "success")
        return self.logged_in

    def close(self) -> None:
        try:
            if self.browser is not None and self.browser.is_connected():
                self.browser.close()
        except PlaywrightError:
            pass
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass
        self._pw = self.browser = self.page = None
        self.logged_in = False

    # --- modes -----------------------------------------------------------
    def run_mode(
        self,
        mode_cls: Type[Mode],
        raw_options: Optional[Dict[str, Any]],
        stop_event: threading.Event,
    ) -> Dict[str, Any]:
        options = parse_options(mode_cls.options, raw_options)
        ctx = RunContext(page=self.page, options=options, sink=self.sink, stop_event=stop_event)
        summary: Dict[str, Any] = {}
        try:
            summary = mode_cls().run(ctx) or {}
        except PlaywrightError as e:
            if self.alive():
                self.sink.log(f"Unexpected Playwright error: {e}", "error")
            else:
                self.sink.log("The browser was closed.", "warn")
        if summary:
            self.sink.emit({"type": "summary", "mode": mode_cls.id, "values": summary})
        return summary
