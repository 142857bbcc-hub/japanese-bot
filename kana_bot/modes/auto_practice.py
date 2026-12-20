"""Auto Practice: answers the site's kana drills at a chosen speed and accuracy."""

from __future__ import annotations

import random
import time

from playwright.sync_api import (
    TimeoutError as PlaywrightTimeoutError,
    Error as PlaywrightError,
)

from kana_bot.browser import (
    click_confirm_if_present,
    open_practice_setup,
    safe_click,
    wait_until_visible,
)
from kana_bot.config import APP_PRACTICE_LIMIT_SECONDS, BOT_LEVEL_DELAYS_MS
from kana_bot.core.options import SliderOption, Stat
from kana_bot.kana_map import ALL_ROMAJI_VALUES, KANA_MAP
from kana_bot.modes import register_mode
from kana_bot.modes.base import Mode, RunContext

LEVEL_NAMES = {1: "Relaxed", 2: "Steady", 3: "Brisk", 4: "Fast", 5: "Lightning"}


def _fmt_seconds(ms: int) -> str:
    return f"{ms / 1000:g}s"


def _level_marks():
    return {
        level: f"{LEVEL_NAMES.get(level, level)} · {_fmt_seconds(lo)}–{_fmt_seconds(hi)}"
        for level, (lo, hi) in BOT_LEVEL_DELAYS_MS.items()
    }


def get_wrong_answer(correct_romaji):
    candidates = [v for v in ALL_ROMAJI_VALUES if v != correct_romaji]
    return random.choice(candidates)


class AnswerPlanner:
    """Chooses right/wrong answers so the running accuracy tracks the target."""

    def __init__(self, correct_rate: int):
        self.correct_rate = correct_rate
        self.total = 0
        self.correct = 0

    def next_answer(self, correct_romaji):
        self.total += 1
        expected_rate = ((self.correct + 1) / self.total) * 100
        if expected_rate <= self.correct_rate:
            self.correct += 1
            return correct_romaji
        return get_wrong_answer(correct_romaji)

    def undo(self, was_correct):
        self.total -= 1
        if was_correct:
            self.correct -= 1

    @property
    def accuracy(self):
        return round(self.correct / self.total * 100) if self.total else 0


@register_mode
class AutoPracticeMode(Mode):
    id = "auto_practice"
    name = "Auto Practice"
    glyph = "あ"
    tagline = "Answers kana drills for you"
    description = (
        "Opens the practice setup in the browser. Pick your drill options there and "
        "press start: the bot reads each kana and types its romaji, at the speed and "
        f"accuracy you set, for {APP_PRACTICE_LIMIT_SECONDS // 60} minutes."
    )
    options = [
        SliderOption(
            "level",
            "Speed",
            default=5,
            min=min(BOT_LEVEL_DELAYS_MS),
            max=max(BOT_LEVEL_DELAYS_MS),
            marks=_level_marks(),
            help="Delay between answers.",
        ),
        SliderOption(
            "correct_rate",
            "Accuracy",
            default=100,
            min=0,
            max=100,
            unit="%",
            help="Share of answers given correctly. The rest are wrong on purpose.",
        ),
    ]
    stats = [
        Stat("answered", "Answered"),
        Stat("correct", "Correct", accent=True),
        Stat("accuracy", "Accuracy", format="percent"),
        Stat("remaining", "Time left", format="duration"),
    ]
    steps = ["Start drill in browser", "Answering"]

    def run(self, ctx: RunContext):
        page = ctx.page
        level = ctx.options["level"]
        planner = AnswerPlanner(ctx.options["correct_rate"])

        def report(remaining):
            ctx.stats(
                {
                    "answered": planner.total,
                    "correct": planner.correct,
                    "accuracy": planner.accuracy,
                    "remaining": max(0, int(remaining)),
                },
                progress=1 - remaining / APP_PRACTICE_LIMIT_SECONDS,
                progress_label="Session",
            )

        # Step 1: let the user configure and start the drill in the browser.
        if not open_practice_setup(page, ctx.sink):
            return {}
        ctx.status("waiting", "Choose drill options in the browser and press start")
        ctx.log("Choose your practice options in the browser and start the practice.")
        report(APP_PRACTICE_LIMIT_SECONDS)
        if not wait_until_visible(
            page, "#question-display", APP_PRACTICE_LIMIT_SECONDS, ctx.should_stop
        ):
            if not ctx.should_stop():
                ctx.log("Practice session start wasn't detected.", "warn")
            return {}

        # Step 2: answer until time runs out.
        ctx.status("running", f"Level {level} · target {planner.correct_rate}%")
        ctx.log(f"Drill started — level {level}, target accuracy {planner.correct_rate}%.", "success")
        end_time = time.time() + APP_PRACTICE_LIMIT_SECONDS
        low, high = BOT_LEVEL_DELAYS_MS[level]

        while time.time() < end_time and not ctx.should_stop():
            try:
                current_kana = page.locator("#question-display").inner_text(timeout=3000).strip()
            except PlaywrightTimeoutError:
                ctx.log("Question display not found — retrying.", "warn")
                ctx.sleep(500)
                continue
            except PlaywrightError as e:
                ctx.log(f"Lost connection to the page ({e}) — stopping.", "error")
                break

            correct_romaji = KANA_MAP.get(current_kana)
            if correct_romaji is None:
                ctx.log(f"Unrecognized character '{current_kana}' — re-checking.", "warn")
                ctx.sleep(500)
                continue

            answer = planner.next_answer(correct_romaji)
            was_correct = answer == correct_romaji
            try:
                page.locator("#answer-input").fill(answer, timeout=3000)
                safe_click(page.locator("#submit-answer-btn"), "submit answer", ctx.sink)
                click_confirm_if_present(page)
            except PlaywrightTimeoutError:
                ctx.log("Answer input/submit button not found — retrying.", "warn")
                planner.undo(was_correct)
            except PlaywrightError as e:
                ctx.log(f"Error submitting answer: {e} — retrying.", "warn")
                planner.undo(was_correct)

            report(end_time - time.time())
            ctx.sleep(random.randint(low, high))

        report(max(0, end_time - time.time()))
        ctx.log(
            f"Practice finished: {planner.correct}/{planner.total} answered correctly.",
            "success",
        )
        return {
            "answered": planner.total,
            "correct": planner.correct,
            "accuracy": planner.accuracy,
        }
