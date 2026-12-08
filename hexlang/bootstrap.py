"""Подключение встроенных примитивов hexlib (turtle, tkinter, ...).

Импортируется один раз при загрузке пакета hexlang: `import hexlang` →
встроенные функции пополняются примитивами из `hexlang/native.py`, а
импорт `.hl`-модулей включается автоматически.
"""

from __future__ import annotations

_booted = False


def boot() -> None:
    """Идемпотентно подключить примитивы hexlib (turtle, tkinter, ...)."""
    global _booted
    if _booted:
        return

    from .highlevel import BUILTINS
    from . import native

    native.install(BUILTINS)
    _booted = True


def is_booted() -> bool:
    return _booted
