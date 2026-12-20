"""Terminal flow (python main.py --cli): the same modes, asked for in the terminal."""

from __future__ import annotations

import threading

from kana_bot.core.events import ConsoleSink
from kana_bot.core.options import ChoiceOption, SliderOption, ToggleOption
from kana_bot.core.session import BrowserSession
from kana_bot.modes import list_modes


def prompt_int_in_range(prompt, low, high, default):
    raw = input(prompt).strip()
    if raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        print(f"'{raw}' isn't a number — using default {default}.")
        return default
    if value < low or value > high:
        print(f"{value} is out of range ({low}-{high}) — using default {default}.")
        return default
    return value


def prompt_yes_no(prompt, default=True):
    suffix = " [Y/n]: " if default else " [y/N]: "
    while True:
        raw = input(prompt + suffix).strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def ask_option(opt):
    if isinstance(opt, SliderOption):
        for value, caption in opt.marks.items():
            print(f"    {value}: {caption}")
        return prompt_int_in_range(
            f"{opt.label} ({opt.min}-{opt.max}{opt.unit}), blank for {opt.default}: ",
            opt.min,
            opt.max,
            opt.default,
        )
    if isinstance(opt, ChoiceOption):
        for i, (_, label) in enumerate(opt.choices, 1):
            print(f"    {i}: {label}")
        values = [v for v, _ in opt.choices]
        default_index = values.index(opt.default) + 1 if opt.default in values else 1
        i = prompt_int_in_range(f"{opt.label}, blank for {default_index}: ", 1, len(values), default_index)
        return values[i - 1]
    if isinstance(opt, ToggleOption):
        return prompt_yes_no(opt.label, opt.default)
    return opt.default


def choose_mode():
    modes = list_modes()
    if len(modes) == 1:
        return modes[0]
    for i, mode in enumerate(modes, 1):
        print(f"  {i}: {mode.name} — {mode.tagline}")
    return modes[prompt_int_in_range("Choose a mode, blank for 1: ", 1, len(modes), 1) - 1]


def ask_settings():
    mode = choose_mode()
    print(f"\n{mode.name}")
    return mode, {opt.key: ask_option(opt) for opt in mode.options}


def run_cli():
    sink = ConsoleSink()
    session = BrowserSession(sink)
    stop = threading.Event()
    mode, options = ask_settings()
    try:
        if not session.login(stop):
            raise SystemExit(1)
        while True:
            session.run_mode(mode, options, stop)
            if not session.alive():
                break
            if not prompt_yes_no("Start a new practice?"):
                break
            mode, options = ask_settings()
    except KeyboardInterrupt:
        print("Interrupted by user.")
    finally:
        print("Closing browser...")
        session.close()
