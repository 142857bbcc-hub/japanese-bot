"""Declarative option and stat specs.

A mode lists the options it needs; the GUI renders a form from them and the
CLI asks for them in the terminal. Add a new Option subclass here (and a
renderer in ui/web/app.js) to support a new kind of input.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class Option:
    key: str
    label: str
    default: Any
    help: str = ""

    kind = "base"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "key": self.key,
            "label": self.label,
            "default": self.default,
            "help": self.help,
        }

    def parse(self, raw: Any) -> Any:
        """Validate a submitted value; fall back to the default when invalid."""
        return self.default


@dataclass
class SliderOption(Option):
    min: int = 0
    max: int = 100
    step: int = 1
    unit: str = ""
    # Optional caption per value, e.g. {1: "Relaxed", 5: "Lightning"}.
    marks: Dict[int, str] = field(default_factory=dict)

    kind = "slider"

    def to_dict(self):
        d = super().to_dict()
        d.update(
            min=self.min,
            max=self.max,
            step=self.step,
            unit=self.unit,
            marks={str(k): v for k, v in self.marks.items()},
        )
        return d

    def parse(self, raw):
        try:
            value = int(raw)
        except (TypeError, ValueError):
            return self.default
        if value < self.min or value > self.max:
            return self.default
        return value


@dataclass
class ChoiceOption(Option):
    # (value, label) pairs.
    choices: List[Tuple[str, str]] = field(default_factory=list)

    kind = "choice"

    def to_dict(self):
        d = super().to_dict()
        d["choices"] = [{"value": v, "label": l} for v, l in self.choices]
        return d

    def parse(self, raw):
        values = [v for v, _ in self.choices]
        return raw if raw in values else self.default


@dataclass
class ToggleOption(Option):
    kind = "toggle"

    def parse(self, raw):
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            return raw.strip().lower() in ("1", "true", "yes", "y", "on")
        return self.default


def parse_options(specs: List[Option], raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    raw = raw or {}
    return {spec.key: spec.parse(raw.get(spec.key, spec.default)) for spec in specs}


@dataclass
class Stat:
    """A live number a mode reports while running (shown as a card in the GUI)."""

    key: str
    label: str
    # "number", "percent" or "duration" (seconds -> m:ss).
    format: str = "number"
    accent: bool = False

    def to_dict(self):
        return {
            "key": self.key,
            "label": self.label,
            "format": self.format,
            "accent": self.accent,
        }
