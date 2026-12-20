"""Mode registry.

To add a mode:
  1. Create kana_bot/modes/my_mode.py with a Mode subclass decorated by
     @register_mode (see auto_practice.py).
  2. Import it at the bottom of this file.
The GUI and CLI pick it up automatically. Modules are imported explicitly
(not discovered) so PyInstaller bundles them.
"""

from __future__ import annotations

from typing import Dict, List, Type

from kana_bot.modes.base import Mode, RunContext

_REGISTRY: Dict[str, Type[Mode]] = {}


def register_mode(cls: Type[Mode]) -> Type[Mode]:
    if not cls.id:
        raise ValueError(f"{cls.__name__} needs an id")
    if cls.id in _REGISTRY:
        raise ValueError(f"Duplicate mode id: {cls.id}")
    _REGISTRY[cls.id] = cls
    return cls


def get_mode(mode_id: str) -> Type[Mode]:
    return _REGISTRY[mode_id]


def list_modes() -> List[Type[Mode]]:
    return list(_REGISTRY.values())


__all__ = ["Mode", "RunContext", "register_mode", "get_mode", "list_modes"]

# --- built-in modes (import order = display order) -------------------------
from kana_bot.modes import auto_practice  # noqa: E402,F401
