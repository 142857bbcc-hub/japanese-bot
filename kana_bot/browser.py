"""Low-level page helpers for the kana learning site.

Every long wait polls in short steps and checks `should_stop`, so the GUI's
Stop button (or a closed browser) interrupts it promptly.
"""

from __future__ import annotations

import time
from typing import Callable

from playwright.sync_api import (
    TimeoutError as PlaywrightTimeoutError,
    Error as PlaywrightError,
)

from kana_bot.config import LOGIN_URL, MAIN_URL, LOGIN_TIMEOUT_SECONDS
from kana_bot.core.events import EventSink

StopCheck = Callable[[], bool]

POLL_MS = 250


def safe_click(locator, description, sink: EventSink, timeout=5000):
    try:
        locator.click(timeout=timeout)
        return True
    except PlaywrightTimeoutError:
        sink.log(f"Could not find/click '{description}' in time — skipping.", "warn")
    except PlaywrightError as e:
        sink.log(f"Error clicking '{description}': {e}", "error")
    return False


def click_confirm_if_present(page):
    try:
        confirm_btn = page.get_by_role("button", name="確認", exact=False)
        if confirm_btn.is_visible(timeout=100):
            confirm_btn.click(timeout=1000)
    except PlaywrightError:
        pass


def wait_until_visible(page, selector, timeout_s, should_stop: StopCheck) -> bool:
    """Poll until `selector` is visible. False on timeout or stop."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if should_stop():
            return False
        try:
            if page.locator(selector).first.is_visible():
                return True
        except PlaywrightError:
            pass
        page.wait_for_timeout(POLL_MS)
    return False


def wait_for_login(page, sink: EventSink, should_stop: StopCheck) -> bool:
    page.goto(LOGIN_URL)
    deadline = time.time() + LOGIN_TIMEOUT_SECONDS

    while time.time() < deadline:
        if should_stop():
            return False
        try:
            welcome = page.locator("#welcome-message")
            if welcome.count() and (welcome.text_content(timeout=500) or "").strip():
                return True

            if page.locator("#modal").is_visible():
                modal_message = page.locator("#modal-message").text_content(timeout=500)
                if modal_message and "登入失敗" in modal_message:
                    sink.log(f"Google login failed: {modal_message.strip()}", "error")
                    return False
        except PlaywrightError:
            pass
        page.wait_for_timeout(POLL_MS * 2)

    sink.log("Google login timed out.", "error")
    return False


def open_practice_setup(page, sink: EventSink) -> bool:
    """Go to the main menu and open the practice setup screen."""
    try:
        page.goto(MAIN_URL)
    except PlaywrightError as e:
        sink.log(f"Error navigating to main menu: {e}", "error")
        return False

    if not safe_click(page.get_by_role("button", name="開始練習"), "開始練習 (start)", sink):
        sink.log("Could not open the practice setup screen.", "error")
        return False
    return True


def exit_practice(page, sink: EventSink):
    if not safe_click(
        page.get_by_role("button", name="暫停並退出"), "暫停並退出 (pause and exit)", sink
    ):
        return False
    click_confirm_if_present(page)
    return True
