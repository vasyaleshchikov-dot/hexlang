"""Values used by the Hexlang stack."""

from __future__ import annotations

from .pattern import Pattern


class Garbage:
    """A deliberately invalid value.

    Hex Casting pushes Garbage for some mishaps. Hexlang is stricter by default,
    but keeps the type so a future ``--compat`` mode can reuse it.
    """

    _instance: "Garbage | None" = None

    def __new__(cls) -> "Garbage":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "Garbage"


def format_number(value: float) -> str:
    if abs(value) < 1e-12:
        return "0"
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.6f}".rstrip("0").rstrip(".")


def format_iota(value: object) -> str:
    if isinstance(value, bool):
        return "True" if value else "False"
    if value is None:
        return "Null"
    if isinstance(value, Garbage):
        return "Garbage"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return format_number(float(value))
    if isinstance(value, str):
        return repr(value)
    if isinstance(value, Pattern):
        return f"Pattern({value.start}, {value.angles!r})"
    if isinstance(value, list):
        return "[" + ", ".join(format_iota(item) for item in value) + "]"
    if isinstance(value, tuple):
        return "(" + ", ".join(format_iota(item) for item in value) + ")"
    if isinstance(value, dict):
        return "{" + ", ".join(
            f"{format_iota(key)}: {format_iota(item)}" for key, item in value.items()
        ) + "}"
    return repr(value)
