"""Tkinter desktop UI. Default when tkinter is available (python main.py).

Like the web panel, it only talks to BotController and reads events from the
EventBus, and it builds each mode's form and stat tiles from the mode's
declared options and stats, so new modes need no UI changes.
"""

from __future__ import annotations

import json
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from kana_bot import __version__
from kana_bot.core.controller import BotController, CommandError
from kana_bot.core.events import EventBus
from kana_bot.core.options import ChoiceOption, SliderOption, ToggleOption, parse_options
from kana_bot.modes import list_modes
from kana_bot.ui.tk_widgets import (
    ACCENT, BG, CARD, ERR, FAINT, INFO, LINE, MUTED, OK, TEXT, TILE, WARN,
    Card, Fonts, GlyphTile, ModeItem, Pill, PillButton, ProgressRing, Segmented,
    Slider, StatusPill, Stepper, Toast, Toggle, label, mix,
)

STATE_TEXT = {
    "offline": "Offline",
    "launching": "Opening browser",
    "logging_in": "Signing in",
    "ready": "Ready",
    "waiting": "Waiting",
    "running": "Running",
    "stopping": "Stopping",
    "error": "Error",
}
BUSY = {"launching", "logging_in", "waiting", "running", "stopping"}
HINTS = {
    "offline": "Start opens a browser window — sign in with Google there first.",
    "error": "Something went wrong. Check the activity log, then try again.",
    "launching": "Opening the browser…",
    "logging_in": "Sign in with Google in the browser window.",
    "ready": "Signed in. Adjust the options, then start.",
    "running": "Keep the browser window open. You can stop at any time.",
    "stopping": "Finishing the current step…",
}
LOG_MARKS = {"info": ("•", FAINT), "success": ("✓", OK), "warn": ("!", WARN), "error": ("✕", ERR)}
PREFS_PATH = Path.home() / ".kana_bot" / "settings.json"


def fmt(value, format):
    if value is None or value == "":
        return "—"
    if format == "percent":
        return f"{value}%"
    if format == "duration":
        s = max(0, int(round(value)))
        return f"{s // 60}:{s % 60:02d}"
    return f"{value:,}" if isinstance(value, int) else str(value)


class Prefs:
    """Selected mode and per-mode options, remembered between launches."""

    def __init__(self):
        try:
            self.data = json.loads(PREFS_PATH.read_text("utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def save(self):
        try:
            PREFS_PATH.parent.mkdir(parents=True, exist_ok=True)
            PREFS_PATH.write_text(json.dumps(self.data, indent=2), "utf-8")
        except OSError:
            pass

    def options_for(self, mode):
        return parse_options(mode.options, self.data.get("options", {}).get(mode.id))

    def set_option(self, mode, key, value):
        self.data.setdefault("options", {}).setdefault(mode.id, {})[key] = value
        self.save()


class KanaBotApp:
    def __init__(self):
        if sys.platform == "win32":  # crisp text on high-DPI Windows screens
            try:
                import ctypes

                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                pass

        self.root = tk.Tk()
        self.root.title("Kana Bot")
        self.root.configure(bg=BG)
        self.root.geometry("1320x820")
        self.root.minsize(1260, 740)
        self.fonts = Fonts(self.root)

        self.bus = EventBus()
        self.events = self.bus.subscribe()
        self.controller = BotController(self.bus)
        self.prefs = Prefs()

        self.modes = list_modes()
        saved = self.prefs.data.get("mode")
        self.mode = next((m for m in self.modes if m.id == saved), self.modes[0])
        self.state, self.detail, self.running_mode = "offline", "", None
        self.values, self.progress, self.progress_label = {}, None, ""
        self.finished, self.closing = False, False
        self.option_widgets = []
        self.stat_labels = {}

        self._build()
        self._render_all()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        if sys.platform == "darwin":  # ⌘Q / Quit menu: close the browser cleanly too
            self.root.createcommand("tk::mac::Quit", self._on_close)
        self.root.after(40, self._poll)
        self.root.after(50, self._animate)

    # ------------------------------------------------------------ layout
    def _build(self):
        f = self.fonts
        root = self.root

        top = tk.Frame(root, bg=BG)
        top.pack(fill="x", padx=28, pady=(16, 14))
        brand = tk.Frame(top, bg=BG)
        brand.pack(side="left")
        GlyphTile(brand, f, size=40, radius=12, glyph="か", font_size=22).pack(side="left")
        names = tk.Frame(brand, bg=BG)
        names.pack(side="left", padx=12)
        label(names, "Kana Bot", f.ui(16, "bold")).pack(anchor="w")
        label(names, f"practice autopilot  v{__version__}", f.ui(12), MUTED).pack(anchor="w")

        self.quit_btn = PillButton(top, f, "Quit", self._on_close, style="ghost", height=34,
                                   radius=10, font_size=13, padx=16)
        self.quit_btn.pack(side="right")
        self.status = StatusPill(top, f)
        self.status.pack(side="right", padx=12)
        tk.Frame(root, bg=LINE, height=1).pack(fill="x")

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=28, pady=24)
        body.columnconfigure(0, minsize=250)
        body.columnconfigure(1, minsize=440)
        body.columnconfigure(2, weight=1)
        body.rowconfigure(0, weight=1)

        # sidebar
        side = tk.Frame(body, bg=BG, width=250)
        side.grid(row=0, column=0, sticky="nsew", padx=(0, 22))
        label(side, "MODES", f.ui(11, "bold"), FAINT).pack(anchor="w", padx=4, pady=(2, 12))
        self.mode_items = {}
        for m in self.modes:
            item = ModeItem(side, f, m.glyph, m.name, m.tagline, command=lambda m=m: self._select_mode(m))
            item.pack(fill="x", pady=(0, 10))
            self.mode_items[m.id] = item
        ModeItem(side, f, "+", "Your mode here",
                 "Add a file to kana_bot/modes/ and it appears in this list.",
                 placeholder=True).pack(fill="x")

        # control card
        self.control = Card(body, pad=26, width=440)
        self.control.grid(row=0, column=1, sticky="new", padx=(0, 22))
        c = self.control.body
        head = tk.Frame(c, bg=CARD)
        head.pack(fill="x")
        self.hero = GlyphTile(head, f, size=72, radius=22)
        self.hero.pack(side="left")
        titles = tk.Frame(head, bg=CARD)
        titles.pack(side="left", padx=16, fill="x", expand=True)
        label(titles, "MODE", f.ui(11, "bold"), FAINT).pack(anchor="w")
        self.title = label(titles, "", f.ui(24, "bold"))
        self.title.pack(anchor="w")
        self.tagline = label(titles, "", f.ui(13), MUTED, justify="left")
        self.tagline.pack(anchor="w")

        self.description = label(c, "", f.ui(13), MUTED, justify="left", anchor="w")
        self.description.pack(fill="x", pady=(18, 0))
        c.bind("<Configure>", lambda e: self.description.configure(wraplength=max(100, e.width)), add="+")

        self.stepper = Stepper(c, f)
        self.stepper.pack(fill="x", pady=(22, 0))
        self.options_frame = tk.Frame(c, bg=CARD)
        self.options_frame.pack(fill="x", pady=(24, 0))

        actions = tk.Frame(c, bg=CARD)
        actions.pack(fill="x", pady=(26, 0))
        self.primary = PillButton(actions, f, "Start", self._on_primary, icon="▶", height=50,
                                  font_size=15, auto_width=False)
        self.primary.pack(side="left", fill="x", expand=True)
        self.connect_btn = PillButton(actions, f, "Sign in only", self._on_connect,
                                      style="secondary", height=50, font_size=14)
        self.connect_btn.pack(side="left", padx=(10, 0))
        self.hint = label(c, "", f.ui(12), FAINT, justify="left", anchor="w")
        self.hint.pack(fill="x", pady=(12, 0))
        c.bind("<Configure>", lambda e: self.hint.configure(wraplength=max(100, e.width)), add="+")

        # live column
        live = tk.Frame(body, bg=BG)
        live.grid(row=0, column=2, sticky="nsew")
        self.live_card = Card(live, pad=22)
        self.live_card.pack(fill="x")
        lc = self.live_card.body
        lh = tk.Frame(lc, bg=CARD)
        lh.pack(fill="x")
        label(lh, "Live session", f.ui(13, "bold"), MUTED).pack(side="left")
        self.chip = Pill(lh, f, "idle", FAINT, size=11, upper=True)
        self.chip.pack(side="right")
        content = tk.Frame(lc, bg=CARD)
        content.pack(fill="x", pady=(16, 0))
        self.ring = ProgressRing(content, f)
        self.ring.pack(side="left")
        self.stats_frame = tk.Frame(content, bg=CARD)
        self.stats_frame.pack(side="left", fill="both", expand=True, padx=(22, 0))

        self.log_card = Card(live, pad=22, fill_height=True, height=280)
        self.log_card.pack(fill="both", expand=True, pady=(22, 0))
        gc = self.log_card.body
        gh = tk.Frame(gc, bg=CARD)
        gh.pack(fill="x")
        label(gh, "Activity", f.ui(13, "bold"), MUTED).pack(side="left")
        PillButton(gh, f, "Clear", self._clear_log, style="link", height=26, radius=8,
                   font_size=12, padx=10).pack(side="right")
        self.log = tk.Text(
            gc, bg=CARD, fg=TEXT, bd=0, highlightthickness=0, wrap="word", font=f.ui(13),
            padx=2, pady=4, spacing1=5, spacing3=5, cursor="arrow", insertwidth=0,
            selectbackground=mix(CARD, ACCENT, 0.3), state="disabled",
        )
        self.log.pack(fill="both", expand=True, pady=(10, 0))
        indent = f.measure(f.code(11), "00:00:00") + f.measure(f.ui(13), "   ✓   ")
        self.log.tag_configure("line", lmargin2=indent)
        self.log.tag_configure("time", font=f.code(11), foreground=FAINT)
        for level, (_, color) in LOG_MARKS.items():
            self.log.tag_configure(f"mark-{level}", foreground=color)
        self.log.tag_configure("msg-error", foreground=ERR)
        self.log.tag_configure("empty", foreground=FAINT, justify="center", spacing1=60)
        self._clear_log()

        self.toast = Toast(root, f)

    # ------------------------------------------------------------ rendering
    def busy(self):
        return self.state in BUSY

    def _render_all(self):
        self._render_modes()
        self._render_mode_info()
        self._render_options()
        self._render_stats_grid()
        self._render_stats()
        self._render_stepper()
        self._render_status()

    def _render_modes(self):
        for mid, item in self.mode_items.items():
            item.selected = mid == self.mode.id
            item.enabled = not self.busy() or mid == self.mode.id
            item._draw()

    def _render_mode_info(self):
        m = self.mode
        self.hero.set(m.glyph)
        self.title.configure(text=m.name)
        self.tagline.configure(text=m.tagline)
        self.description.configure(text=m.description)
        self.root.title(f"{m.name} · Kana Bot")

    def _render_options(self):
        for child in self.options_frame.winfo_children():
            child.destroy()
        self.option_widgets = []
        values = self.prefs.options_for(self.mode)
        for i, opt in enumerate(self.mode.options):
            box = tk.Frame(self.options_frame, bg=CARD)
            box.pack(fill="x", pady=(0 if i == 0 else 20, 0))
            self._build_option(box, opt, values[opt.key])
        self._set_options_enabled(not self.busy())

    def _build_option(self, box, opt, value):
        f, mode = self.fonts, self.mode

        def changed(v):
            self.prefs.set_option(mode, opt.key, v)
            if badge is not None:
                badge.set(caption(v))

        def caption(v):
            mark = getattr(opt, "marks", {}).get(v)
            return f"{v} · {mark}" if mark else f"{v}{getattr(opt, 'unit', '')}"

        head = tk.Frame(box, bg=CARD)
        head.pack(fill="x", pady=(0, 8))
        label(head, opt.label, f.ui(14, "bold")).pack(side="left")
        badge = None
        if isinstance(opt, SliderOption):
            badge = Pill(head, f, caption(value))
            badge.pack(side="right")
            widget = Slider(box, f, opt.min, opt.max, opt.step, value, changed, opt.marks)
            widget.pack(fill="x")
        elif isinstance(opt, ChoiceOption):
            widget = Segmented(box, f, opt.choices, value, changed)
            widget.pack(fill="x")
        elif isinstance(opt, ToggleOption):
            widget = Toggle(head, value, changed)
            widget.pack(side="right")
        else:
            return
        self.option_widgets.append(widget)
        if opt.help:
            help_label = label(box, opt.help, f.ui(12), FAINT, justify="left", anchor="w")
            help_label.pack(fill="x", pady=(6, 0))
            box.bind("<Configure>", lambda e: help_label.configure(wraplength=max(100, e.width)), add="+")

    def _set_options_enabled(self, enabled):
        for w in self.option_widgets:
            w.set_enabled(enabled)

    def _render_stats_grid(self):
        for child in self.stats_frame.winfo_children():
            child.destroy()
        self.stat_labels = {}
        cols = 2
        for c in range(cols):
            self.stats_frame.columnconfigure(c, weight=1, uniform="stat")
        for i, stat in enumerate(self.mode.stats):
            tile = Card(self.stats_frame, fill=TILE, outline=LINE, radius=14, pad=14, width=120)
            tile.grid(row=i // cols, column=i % cols, sticky="ew",
                      padx=(0 if i % cols == 0 else 6, 6 if i % cols == 0 else 0),
                      pady=(0 if i < cols else 6, 6 if i < cols else 0))
            label(tile.body, stat.label, self.fonts.ui(12), MUTED).pack(anchor="w")
            value = label(tile.body, "—", self.fonts.ui(24, "bold"), ACCENT if stat.accent else TEXT)
            value.pack(anchor="w")
            self.stat_labels[stat.key] = (value, stat)

    def _render_stats(self):
        for key, (lbl, stat) in self.stat_labels.items():
            lbl.configure(text=fmt(self.values.get(key), stat.format))
        self.ring.set(self.progress, self.progress_label)

    def _render_stepper(self):
        steps = ["Sign in", *self.mode.steps]
        active, done = -1, 0
        if self.state in ("launching", "logging_in"):
            active = 0
        elif self.state == "waiting":
            active, done = 1, 1
        elif self.state in ("running", "stopping"):
            active = done = len(steps) - 1
        elif self.state == "ready":
            done = len(steps) if self.finished else 1
        self.stepper.set(steps, active, done)

    def _render_status(self):
        busy = self.busy()
        self.status.set(self.state, STATE_TEXT.get(self.state, self.state), self.detail)

        if self.state == "running":
            self.chip.set("live", ACCENT)
        elif self.finished and self.state == "ready":
            self.chip.set("finished", OK)
        elif busy:
            self.chip.set(STATE_TEXT[self.state], INFO)
        else:
            self.chip.set("idle", FAINT)

        if self.state == "stopping":
            self.primary.update_button("Stopping…", "stop", "■", enabled=False)
        elif busy:
            self.primary.update_button("Stop", "stop", "■", enabled=True)
        else:
            self.primary.update_button(f"Start {self.mode.name}", "primary", "▶", enabled=True)

        if self.state in ("offline", "error"):
            if not self.connect_btn.winfo_ismapped():
                self.connect_btn.pack(side="left", padx=(10, 0))
        else:
            self.connect_btn.pack_forget()

        self.hint.configure(text=self.detail if self.state == "waiting" else HINTS.get(self.state, ""))

    # ------------------------------------------------------------ log
    def _clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("end", "Nothing yet. Press start to begin.", "empty")
        self.log.configure(state="disabled")
        self._log_empty = True

    def _add_log(self, event):
        level = event.get("level", "info")
        mark, _ = LOG_MARKS.get(level, LOG_MARKS["info"])
        stamp = time.strftime("%H:%M:%S", time.localtime(event.get("ts") or time.time()))
        at_bottom = self.log.yview()[1] > 0.98
        self.log.configure(state="normal")
        if self._log_empty:
            self.log.delete("1.0", "end")
            self._log_empty = False
        else:
            self.log.insert("end", "\n")
        start = self.log.index("end-1c")
        self.log.insert("end", stamp, "time")
        self.log.insert("end", f"   {mark}   ", f"mark-{level}")
        self.log.insert("end", event["message"], "msg-error" if level == "error" else ())
        self.log.tag_add("line", start, "end-1c")
        lines = int(self.log.index("end-1c").split(".")[0])
        if lines > 500:
            self.log.delete("1.0", f"{lines - 500}.0")
        self.log.configure(state="disabled")
        if at_bottom:
            self.log.see("end")

    # ------------------------------------------------------------ events
    def _poll(self):
        try:
            while True:
                event = self.events.get_nowait()
                try:
                    self._handle(event)
                except Exception as e:  # never let one bad event stop the UI
                    print(f"UI error handling {event.get('type')}: {e!r}", file=sys.stderr)
        except queue.Empty:
            pass
        if not self.closing:
            self.root.after(40, self._poll)

    def _animate(self):
        self.status.tick()
        self.stepper.tick()
        self.ring.tick()
        if not self.closing:
            self.root.after(33, self._animate)

    def _handle(self, event):
        kind = event.get("type")
        if kind == "state":
            prev = self.state
            self.state, self.detail = event["state"], event.get("detail", "")
            if event.get("mode"):
                self.running_mode = event["mode"]
            if prev != "launching" and self.state == "launching":
                self.finished, self.values, self.progress = False, {}, None
                self._render_stats()
            if (prev in BUSY) != self.busy():
                if self.busy() and self.running_mode and self.running_mode != self.mode.id:
                    self.mode = next(m for m in self.modes if m.id == self.running_mode)
                    self._render_all()
                else:
                    self._render_modes()
                    self._set_options_enabled(not self.busy())
            self._render_stepper()
            self._render_status()
        elif kind == "log":
            self._add_log(event)
        elif kind == "stats":
            self.values.update(event.get("values", {}))
            self.progress = event.get("progress")
            self.progress_label = event.get("progress_label", "")
            self._render_stats()
        elif kind == "summary":
            self.finished = True
            mode = next((m for m in self.modes if m.id == event.get("mode")), self.mode)
            parts = [f"{s.label} {fmt(event['values'][s.key], s.format)}"
                     for s in mode.stats if s.key in event["values"]]
            self.toast.show("Run complete — " + " · ".join(parts))
            self._render_stepper()
            self._render_status()

    # ------------------------------------------------------------ actions
    def _select_mode(self, mode):
        if self.busy() or mode.id == self.mode.id:
            return
        self.mode = mode
        self.values, self.progress, self.finished = {}, None, False
        self.prefs.data["mode"] = mode.id
        self.prefs.save()
        self._render_all()

    def _on_primary(self):
        try:
            if self.busy():
                self.controller.stop()
            else:
                self.controller.start(self.mode.id, self.prefs.options_for(self.mode))
        except CommandError as e:
            self.toast.show(str(e), "error")

    def _on_connect(self):
        try:
            self.controller.connect()
        except CommandError as e:
            self.toast.show(str(e), "error")

    def _on_close(self):
        if self.closing:
            return
        if self.busy() and not messagebox.askyesno(
            "Quit Kana Bot?", "A session is running. Quit anyway?", parent=self.root
        ):
            return
        self.closing = True
        self.status.set("stopping", "Closing", "closing the browser")
        self.primary.update_button(enabled=False)
        worker = threading.Thread(target=self.controller.shutdown, daemon=True)
        worker.start()

        def wait():
            if worker.is_alive():
                self.root.after(100, wait)
            else:
                self.root.destroy()

        wait()

    def run(self):
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            pass
        finally:
            if not self.closing:
                self.controller.shutdown()


def run_tk():
    KanaBotApp().run()
