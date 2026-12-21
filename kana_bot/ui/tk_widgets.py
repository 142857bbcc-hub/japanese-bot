"""Canvas-drawn widgets for the Tk UI (sumi ink + vermilion theme).

Native Tk buttons ignore colors on macOS, so everything that needs to look
styled (cards, buttons, sliders, pills, the progress ring) is drawn on a Canvas.
"""

from __future__ import annotations

import math
import sys
import tkinter as tk
import tkinter.font as tkfont

# ---------- theme ----------
BG = "#0e0d12"
CARD = "#1a1821"
TILE = "#23202b"
LINE = "#2c2935"
LINE_STRONG = "#3b3745"
TEXT = "#f2efe9"
MUTED = "#9a95a3"
FAINT = "#6b6675"
ACCENT = "#ff5a47"
ACCENT_2 = "#ff9a4d"
OK = "#3ecf8e"
INFO = "#7c8cff"
WARN = "#f5b544"
ERR = "#ff5d6c"
WHITE = "#ffffff"

STATE_COLORS = {
    "offline": FAINT,
    "launching": WARN,
    "logging_in": WARN,
    "stopping": WARN,
    "ready": OK,
    "waiting": INFO,
    "running": ACCENT,
    "error": ERR,
}


def mix(a: str, b: str, t: float) -> str:
    """Blend hex colors: t=0 -> a, t=1 -> b."""
    a, b = a.lstrip("#"), b.lstrip("#")
    ca = [int(a[i : i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b[i : i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb))


class Fonts:
    """Font tuples that look alike on macOS, Windows and Linux."""

    def __init__(self, root):
        families = set(tkfont.families(root))
        self.sans = tkfont.nametofont("TkDefaultFont", root).actual("family")
        if sys.platform == "win32" and "Segoe UI" in families:
            self.sans = "Segoe UI"
        self.mono = next(
            (f for f in ("SF Mono", "Menlo", "Consolas", "DejaVu Sans Mono") if f in families),
            "TkFixedFont",
        )
        self.serif = next(
            (
                f
                for f in ("Hiragino Mincho ProN", "Yu Mincho", "MS Mincho", "Noto Serif JP", "Noto Serif CJK JP")
                if f in families
            ),
            self.sans,
        )
        # Tk points render larger off macOS; scale so sizes read like the mac UI.
        self._scale = 1.0 if sys.platform == "darwin" else 0.8

    def _size(self, size):
        return max(7, round(size * self._scale))

    def ui(self, size=13, weight="normal"):
        return (self.sans, self._size(size), weight)

    def code(self, size=11):
        return (self.mono, self._size(size))

    def kana(self, size=24):
        return (self.serif, self._size(size))

    def measure(self, font, text):
        return tkfont.Font(font=font).measure(text)


def rounded_rect(canvas, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [
        x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r,
        x2, y2 - r, x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, **kw)


def label(parent, text="", font=None, fg=TEXT, **kw):
    return tk.Label(parent, text=text, font=font, fg=fg, bg=parent.cget("bg"), bd=0, **kw)


class _CanvasBase(tk.Canvas):
    def __init__(self, parent, **kw):
        kw.setdefault("bg", parent.cget("bg"))
        super().__init__(parent, highlightthickness=0, bd=0, **kw)


# ---------- containers ----------
class Card(_CanvasBase):
    """Rounded panel. Put children in `card.body`.

    Height follows the content, unless fill_height=True (then the card takes
    whatever height its geometry manager gives it).
    """

    def __init__(self, parent, fill=CARD, outline=LINE, radius=18, pad=20, fill_height=False, **kw):
        kw.setdefault("width", 300)
        kw.setdefault("height", 2 * pad + 10)
        super().__init__(parent, **kw)
        self.fill, self.outline, self.radius, self.pad = fill, outline, radius, pad
        self.fill_height = fill_height
        self.body = tk.Frame(self, bg=fill)
        self._win = self.create_window(pad, pad, window=self.body, anchor="nw")
        self.bind("<Configure>", self._on_resize)
        if not fill_height:
            self.body.bind("<Configure>", self._fit, add="+")

    def _fit(self, _e=None):
        h = self.body.winfo_reqheight() + 2 * self.pad
        if int(float(self.cget("height"))) != h:
            self.configure(height=h)

    def set_outline(self, color):
        self.outline = color
        self.itemconfigure("bg", outline=color or self.fill)

    def _on_resize(self, e):
        self.delete("bg")
        rounded_rect(
            self, 1, 1, e.width - 1, e.height - 1, self.radius,
            fill=self.fill, outline=self.outline or self.fill, tags="bg",
        )
        self.tag_lower("bg")
        self.itemconfigure(self._win, width=max(1, e.width - 2 * self.pad))
        if self.fill_height:
            self.itemconfigure(self._win, height=max(1, e.height - 2 * self.pad))


# ---------- buttons & badges ----------
class PillButton(_CanvasBase):
    STYLES = {
        "primary": dict(fill=ACCENT, hover=mix(ACCENT, WHITE, 0.12), fg=WHITE, outline=None, icon=WHITE),
        "secondary": dict(fill=LINE, hover=LINE_STRONG, fg=TEXT, outline=None, icon=TEXT),
        "ghost": dict(fill=None, hover=TILE, fg=MUTED, outline=LINE_STRONG, icon=MUTED),
        "stop": dict(fill=TILE, hover=mix(TILE, ERR, 0.10), fg=TEXT, outline=mix(CARD, ERR, 0.55), icon=ERR),
        "link": dict(fill=None, hover=TILE, fg=FAINT, outline=None, icon=FAINT),
    }

    def __init__(self, parent, fonts, text, command, style="primary", icon="", height=44,
                 radius=14, font_size=14, auto_width=True, padx=20):
        super().__init__(parent, height=height, width=60, cursor="hand2", takefocus=1)
        self.fonts, self.text, self.command, self.style, self.icon = fonts, text, command, style, icon
        self.radius, self.font = radius, fonts.ui(font_size, "bold")
        self.auto_width, self.padx = auto_width, padx
        self.enabled, self.hover, self.pressed = True, False, False
        for seq, fn in (
            ("<Enter>", lambda e: self._set(hover=True)),
            ("<Leave>", lambda e: self._set(hover=False, pressed=False)),
            ("<ButtonPress-1>", lambda e: self._set(pressed=True)),
            ("<ButtonRelease-1>", self._release),
            ("<Configure>", lambda e: self._draw()),
            ("<FocusIn>", lambda e: self._draw()),
            ("<FocusOut>", lambda e: self._draw()),
            ("<Return>", lambda e: self._invoke()),
            ("<space>", lambda e: self._invoke()),
        ):
            self.bind(seq, fn)
        self._resize()

    def update_button(self, text=None, style=None, icon=None, enabled=None):
        if text is not None:
            self.text = text
        if style is not None:
            self.style = style
        if icon is not None:
            self.icon = icon
        if enabled is not None:
            self.enabled = enabled
            self.configure(cursor="hand2" if enabled else "arrow")
        self._resize()
        self._draw()

    def _label(self):
        return f"{self.icon}  {self.text}" if self.icon else self.text

    def _resize(self):
        if self.auto_width:
            self.configure(width=self.fonts.measure(self.font, self._label()) + 2 * self.padx)

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self._draw()

    def _release(self, e):
        inside = 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
        self._set(pressed=False)
        if inside:
            self._invoke()

    def _invoke(self):
        if self.enabled and self.command:
            self.command()

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 4:
            return
        s = self.STYLES[self.style]
        bg = self.cget("bg")
        fill = s["hover"] if (self.hover and self.enabled) else (s["fill"] or bg)
        if self.pressed and self.enabled:
            fill = mix(fill, BG, 0.15)
        fg, icon_fg, outline = s["fg"], s["icon"], s["outline"]
        if not self.enabled:
            fill, fg, icon_fg = mix(fill, bg, 0.55), mix(fg, bg, 0.55), mix(icon_fg, bg, 0.55)
            outline = outline and mix(outline, bg, 0.5)
        if self.focus_get() is self and self.enabled:
            outline = ACCENT
        rounded_rect(self, 1, 1, w - 1, h - 1, self.radius, fill=fill, outline=outline or fill)
        if self.icon:
            text_w = self.fonts.measure(self.font, self._label())
            x = (w - text_w) / 2
            self.create_text(x, h / 2, text=self.icon, font=self.font, fill=icon_fg, anchor="w")
            self.create_text(x + self.fonts.measure(self.font, self.icon + "  "), h / 2,
                             text=self.text, font=self.font, fill=fg, anchor="w")
        else:
            self.create_text(w / 2, h / 2, text=self.text, font=self.font, fill=fg)


class Pill(_CanvasBase):
    """Small rounded badge with text (value badges, chips)."""

    def __init__(self, parent, fonts, text="", fg=ACCENT, size=12, padx=10, height=24, upper=False):
        super().__init__(parent, height=height, width=40)
        self.fonts, self.font, self.padx, self.upper = fonts, fonts.ui(size, "bold"), padx, upper
        self.set(text, fg)

    def set(self, text, fg=None):
        self.text = text.upper() if self.upper else text
        if fg:
            self.fg = fg
        w = self.fonts.measure(self.font, self.text) + 2 * self.padx
        h = int(float(self.cget("height")))
        self.configure(width=w)
        self.delete("all")
        bg = self.cget("bg")
        rounded_rect(self, 0, 0, w, h, h / 2, fill=mix(bg, self.fg, 0.16), outline="")
        self.create_text(w / 2, h / 2, text=self.text, font=self.font, fill=self.fg)


class StatusPill(_CanvasBase):
    def __init__(self, parent, fonts):
        super().__init__(parent, height=34, width=120)
        self.fonts = fonts
        self.state, self.label_text, self.detail, self.phase = "offline", "Starting…", "", 0.0
        self._draw()

    def set(self, state, label_text, detail=""):
        self.state, self.label_text = state, label_text
        self.detail = detail if len(detail) <= 46 else detail[:45] + "…"
        self._draw()

    def tick(self):
        if self.state in ("launching", "logging_in", "waiting", "running", "stopping"):
            self.phase = (self.phase + 0.04) % 1.0
            self._draw()
        elif self.phase:
            self.phase = 0.0
            self._draw()

    def _draw(self):
        self.delete("all")
        c = STATE_COLORS.get(self.state, FAINT)
        bg = self.cget("bg")
        bold, small = self.fonts.ui(13, "bold"), self.fonts.ui(13)
        lw = self.fonts.measure(bold, self.label_text)
        dw = self.fonts.measure(small, "  ·  " + self.detail) if self.detail else 0
        w = 34 + lw + dw + 16
        h = 34
        self.configure(width=w)
        fill = mix(bg, c, 0.13)
        rounded_rect(self, 1, 1, w - 1, h - 1, h / 2, fill=fill, outline=mix(bg, c, 0.38))
        cx, cy = 18, h / 2
        if self.phase:
            r = 4 + self.phase * 7
            self.create_oval(cx - r, cy - r, cx + r, cy + r, outline="", fill=mix(c, fill, self.phase))
        self.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill=c, outline="")
        self.create_text(32, cy, text=self.label_text, font=bold, fill=c, anchor="w")
        if self.detail:
            self.create_text(32 + lw, cy, text="  ·  ", font=small, fill=FAINT, anchor="w")
            self.create_text(32 + lw + self.fonts.measure(small, "  ·  "), cy,
                             text=self.detail, font=small, fill=MUTED, anchor="w")


class GlyphTile(_CanvasBase):
    def __init__(self, parent, fonts, size=68, radius=20, glyph="", font_size=None):
        super().__init__(parent, width=size, height=size)
        self.fonts, self.size, self.radius = fonts, size, radius
        self.font = fonts.kana(font_size or int(size * 0.55))
        self.set(glyph)

    def set(self, glyph):
        self.delete("all")
        s = self.size
        rounded_rect(self, 0, 0, s, s, self.radius, fill=ACCENT, outline="")
        # soft highlight on the top half for depth
        rounded_rect(self, 0, 0, s, s * 0.55, self.radius, fill=mix(ACCENT, ACCENT_2, 0.35), outline="")
        rounded_rect(self, 0, s * 0.3, s, s, self.radius, fill=ACCENT, outline="")
        self.create_text(s / 2, s / 2 + 1, text=glyph, font=self.font, fill=WHITE)


class ModeItem(_CanvasBase):
    """A mode entry in the sidebar."""

    def __init__(self, parent, fonts, glyph, name, tagline, command=None, placeholder=False):
        super().__init__(parent, height=74, width=250, cursor="arrow" if placeholder else "hand2")
        self.fonts, self.glyph, self.name, self.tagline = fonts, glyph, name, tagline
        self.command, self.placeholder = command, placeholder
        self.selected, self.enabled, self.hover = False, True, False
        self.bind("<Configure>", lambda e: self._draw())
        if not placeholder:
            self.bind("<Enter>", lambda e: self._set(hover=True))
            self.bind("<Leave>", lambda e: self._set(hover=False))
            self.bind("<ButtonRelease-1>", lambda e: self.enabled and self.command and self.command())

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10:
            return
        bg = self.cget("bg")
        if self.placeholder:
            fill, outline, dash = bg, LINE_STRONG, (4, 3)
        elif self.selected:
            fill, outline, dash = mix(CARD, ACCENT, 0.10), mix(BG, ACCENT, 0.55), None
        else:
            fill = mix(CARD, WHITE, 0.03) if (self.hover and self.enabled) else CARD
            outline, dash = (LINE_STRONG if self.hover and self.enabled else LINE), None
        kw = {"dash": dash} if dash else {}
        rounded_rect(self, 1, 1, w - 1, h - 1, 16, fill=fill, outline=outline, **kw)

        name_fg = MUTED if self.placeholder else (TEXT if self.enabled else FAINT)
        self.create_text(74, 15, text=self.name, font=self.fonts.ui(14, "bold"), fill=name_fg, anchor="nw")
        tag = self.create_text(74, 36, text=self.tagline, font=self.fonts.ui(12), fill=MUTED if self.enabled else FAINT,
                               anchor="nw", width=max(40, w - 88))
        need = max(74, int(self.bbox(tag)[3]) + 15)
        if need != h:
            self.configure(height=need)
            return

        ty = (h - 44) / 2
        if self.placeholder:
            rounded_rect(self, 15, ty, 59, ty + 44, 12, fill=bg, outline=LINE_STRONG, dash=(3, 3))
            self.create_text(37, ty + 22, text="+", font=self.fonts.ui(20), fill=FAINT)
        else:
            tile = ACCENT if self.selected else LINE
            rounded_rect(self, 15, ty, 59, ty + 44, 12, fill=tile, outline="")
            self.create_text(37, ty + 23, text=self.glyph, font=self.fonts.kana(22),
                             fill=WHITE if self.selected else TEXT)


# ---------- inputs ----------
class Slider(_CanvasBase):
    PAD = 12

    def __init__(self, parent, fonts, minimum, maximum, step, value, on_change, marks=None):
        self.marks = {int(k): v for k, v in (marks or {}).items()}
        super().__init__(parent, height=50 if self.marks else 28, width=200, takefocus=1)
        self.fonts, self.min, self.max, self.step = fonts, minimum, maximum, max(1, step)
        self.value, self.on_change = value, on_change
        self.enabled, self.hover, self.dragging = True, False, False
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", lambda e: self.enabled and self._set_from_x(e.x))
        self.bind("<ButtonRelease-1>", lambda e: self._set(dragging=False))
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False))
        self.bind("<Left>", lambda e: self._nudge(-1))
        self.bind("<Right>", lambda e: self._nudge(1))
        self.bind("<FocusIn>", lambda e: self._draw())
        self.bind("<FocusOut>", lambda e: self._draw())

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self._draw()

    def _x_for(self, v):
        span = (self.max - self.min) or 1
        return self.PAD + (v - self.min) / span * (self.winfo_width() - 2 * self.PAD)

    def _press(self, e):
        if not self.enabled:
            return
        self.focus_set()
        self.dragging = True
        self._set_from_x(e.x)

    def _set_from_x(self, x):
        usable = max(1, self.winfo_width() - 2 * self.PAD)
        frac = min(1, max(0, (x - self.PAD) / usable))
        raw = self.min + frac * (self.max - self.min)
        self._update(self.min + round((raw - self.min) / self.step) * self.step)

    def _nudge(self, d):
        if self.enabled:
            self._update(min(self.max, max(self.min, self.value + d * self.step)))

    def _update(self, v):
        if v != self.value:
            self.value = v
            self.on_change(v)
        self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        if w < 30:
            return
        bg = self.cget("bg")
        y = 14
        accent = ACCENT if self.enabled else mix(ACCENT, bg, 0.5)
        x0, x1, xv = self.PAD, w - self.PAD, self._x_for(self.value)
        self.create_line(x0, y, x1, y, width=6, fill=LINE_STRONG, capstyle="round")
        self.create_line(x0, y, xv, y, width=6, fill=accent, capstyle="round")
        ring = 13 if (self.hover or self.dragging or self.focus_get() is self) and self.enabled else 11
        self.create_oval(xv - ring, y - ring, xv + ring, y + ring, fill=mix(bg, accent, 0.35), outline="")
        thumb = WHITE if self.enabled else mix(WHITE, bg, 0.4)
        self.create_oval(xv - 8.5, y - 8.5, xv + 8.5, y + 8.5, fill=thumb, outline="")
        for v in self.marks:
            on = v == self.value
            self.create_text(self._x_for(v), 40, text=str(v),
                             font=self.fonts.ui(12, "bold" if on else "normal"),
                             fill=accent if on else FAINT)


class Toggle(_CanvasBase):
    def __init__(self, parent, value, on_change):
        super().__init__(parent, width=46, height=28, cursor="hand2")
        self.value, self.on_change, self.enabled = bool(value), on_change, True
        self.bind("<ButtonRelease-1>", lambda e: self._flip())
        self._draw()

    def set_enabled(self, enabled):
        self.enabled = enabled
        self._draw()

    def _flip(self):
        if self.enabled:
            self.value = not self.value
            self.on_change(self.value)
            self._draw()

    def _draw(self):
        self.delete("all")
        bg = self.cget("bg")
        fill = ACCENT if self.value else LINE_STRONG
        if not self.enabled:
            fill = mix(fill, bg, 0.5)
        rounded_rect(self, 1, 1, 45, 27, 13, fill=fill, outline="")
        x = 31 if self.value else 15
        self.create_oval(x - 10, 4, x + 10, 24, fill=WHITE, outline="")


class Segmented(_CanvasBase):
    def __init__(self, parent, fonts, choices, value, on_change):
        super().__init__(parent, height=38, width=200, cursor="hand2")
        self.fonts, self.choices, self.value, self.on_change = fonts, choices, value, on_change
        self.enabled = True
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<ButtonRelease-1>", self._click)

    def set_enabled(self, enabled):
        self.enabled = enabled
        self._draw()

    def _click(self, e):
        if not self.enabled or not self.choices:
            return
        i = min(len(self.choices) - 1, int(e.x / (self.winfo_width() / len(self.choices))))
        self.value = self.choices[i][0]
        self.on_change(self.value)
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or not self.choices:
            return
        rounded_rect(self, 0, 0, w, h, 12, fill=LINE, outline="")
        seg = (w - 8) / len(self.choices)
        for i, (val, text) in enumerate(self.choices):
            x = 4 + i * seg
            on = val == self.value
            if on:
                rounded_rect(self, x, 4, x + seg, h - 4, 9, fill=TILE, outline="")
            fg = TEXT if on else MUTED
            if not self.enabled:
                fg = FAINT
            self.create_text(x + seg / 2, h / 2, text=text, font=self.fonts.ui(13, "bold" if on else "normal"), fill=fg)


# ---------- displays ----------
class Stepper(_CanvasBase):
    def __init__(self, parent, fonts):
        super().__init__(parent, height=44, width=300)
        self.fonts, self.steps, self.active, self.done, self.phase = fonts, [], -1, 0, 0.0
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, steps, active, done):
        self.steps, self.active, self.done = steps, active, done
        self._draw()

    def tick(self):
        if self.active >= 0:
            self.phase = (self.phase + 0.025) % 1.0
            self._draw()

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        n = len(self.steps)
        if w < 20 or not n:
            return
        gap = 8
        seg = (w - gap * (n - 1)) / n
        bottom = 0
        for i, name in enumerate(self.steps):
            x = i * (seg + gap)
            if i == self.active:
                color, fg, weight = ACCENT, TEXT, "bold"
            elif i < self.done:
                color, fg, weight = OK, MUTED, "normal"
            else:
                color, fg, weight = LINE_STRONG, FAINT, "normal"
            self.create_line(x + 2, 3, x + seg - 2, 3, width=4, fill=color, capstyle="round")
            if i == self.active:  # a sheen sweeping along the active bar
                sx = x + 2 + self.phase * (seg - 4)
                self.create_line(max(x + 2, sx - 18), 3, min(x + seg - 2, sx + 18), 3,
                                 width=4, fill=ACCENT_2, capstyle="round")
            t = self.create_text(x, 14, text=f"{i + 1}. {name}", anchor="nw", width=max(20, seg),
                                 font=self.fonts.ui(12, weight), fill=fg)
            bottom = max(bottom, self.bbox(t)[3])
        if int(float(self.cget("height"))) != bottom + 2:
            self.configure(height=bottom + 2)


class ProgressRing(_CanvasBase):
    def __init__(self, parent, fonts, size=168):
        super().__init__(parent, width=size, height=size)
        self.fonts, self.size = fonts, size
        self.target, self.shown, self.value_text, self.caption = None, 0.0, "—", "progress"
        self._draw()

    def set(self, progress, caption):
        self.target = None if progress is None else min(1.0, max(0.0, progress))
        self.caption = caption or "progress"
        self.value_text = "—" if self.target is None else f"{round(self.target * 100)}%"
        self._draw()

    def tick(self):
        goal = self.target or 0.0
        if abs(goal - self.shown) > 0.001:
            self.shown += (goal - self.shown) * 0.18
            self._draw()

    def _draw(self):
        self.delete("all")
        s, wd = self.size, 10
        m = wd / 2 + 2
        self.create_oval(m, m, s - m, s - m, outline=LINE_STRONG, width=wd)
        p = self.shown
        if p > 0.002:
            ext = -min(359.9, p * 360)
            self.create_arc(m, m, s - m, s - m, start=90, extent=ext, style="arc", outline=ACCENT, width=wd)
            r = (s - 2 * m) / 2
            for ang in (90, 90 + ext):  # round caps
                a = math.radians(ang)
                cx, cy = s / 2 + r * math.cos(a), s / 2 - r * math.sin(a)
                color = ACCENT if ang == 90 else mix(ACCENT, ACCENT_2, min(1, p * 1.4))
                self.create_oval(cx - wd / 2, cy - wd / 2, cx + wd / 2, cy + wd / 2, fill=color, outline="")
        self.create_text(s / 2, s / 2 - 8, text=self.value_text, font=self.fonts.ui(28, "bold"), fill=TEXT)
        self.create_text(s / 2, s / 2 + 20, text=self.caption, font=self.fonts.ui(12), fill=MUTED)


class Toast(_CanvasBase):
    LEVEL_COLORS = {"success": OK, "warn": WARN, "error": ERR, "info": INFO}

    def __init__(self, root, fonts):
        super().__init__(root, height=46, width=200, bg=BG)
        self.fonts, self._job = fonts, None

    def show(self, text, level="success", ms=5200):
        font = self.fonts.ui(14)
        w = self.fonts.measure(font, text) + 56
        self.configure(width=w)
        self.delete("all")
        rounded_rect(self, 1, 1, w - 1, 45, 14, fill=TILE, outline=LINE_STRONG)
        self.create_oval(18, 19, 26, 27, fill=self.LEVEL_COLORS.get(level, OK), outline="")
        self.create_text(36, 23, text=text, font=font, fill=TEXT, anchor="w")
        self.place(relx=0.5, rely=1.0, y=-26, anchor="s")
        tk.Misc.lift(self)  # Canvas.lift would raise canvas items, not the widget
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(ms, self.place_forget)
