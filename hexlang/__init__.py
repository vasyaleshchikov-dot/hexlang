"""Hexlang: a small stack language whose source is drawn on a hex grid.

Hexlang borrows the *look* of Hex Casting patterns (start direction + angle
signature) but is an independent language: there is no Minecraft integration,
no media cost, and no SNBT compatibility.

The public names are resolved lazily (PEP 562), so ``import hexlang`` costs
almost nothing and the CLI starts without compiling the whole VM.
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "Action",
    "DIRECTIONS",
    "Garbage",
    "GreatBlock",
    "GreatBlockError",
    "Interpreter",
    "Mishap",
    "Pattern",
    "PatternError",
    "default_registry",
    "format_iota",
    "parse_source",
]

__version__ = "0.4.0"

# Примитивы hexlib (turtle, tkinter, pyautogui) и импорт .hl-модулей.
# Подключается лениво, чтобы `import hexlang` оставался быстрым.
def boot() -> None:
    from .bootstrap import boot as _boot

    _boot()

_LAZY = {
    "Garbage": (".iota", "Garbage"),
    "format_iota": (".iota", "format_iota"),
    "DIRECTIONS": (".pattern", "DIRECTIONS"),
    "Pattern": (".pattern", "Pattern"),
    "PatternError": (".pattern", "PatternError"),
    "Action": (".runtime", "Action"),
    "GreatBlock": (".great", "GreatBlock"),
    "GreatBlockError": (".great", "GreatBlockError"),
    "Interpreter": (".runtime", "Interpreter"),
    "Mishap": (".runtime", "Mishap"),
    "default_registry": (".runtime", "default_registry"),
    "parse_source": (".runtime", "parse_source"),
}


def __getattr__(name: str) -> Any:
    target = _LAZY.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    import importlib

    module = importlib.import_module(target[0], __name__)
    value = getattr(module, target[1])
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
