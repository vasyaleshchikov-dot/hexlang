"""Hex-grid patterns, geometry, and number literals."""

from __future__ import annotations

import json
import math
from typing import Iterable


DIRECTIONS = (
    "north_east",
    "east",
    "south_east",
    "south_west",
    "west",
    "north_west",
)

_ALIASES = {
    "ne": "north_east",
    "e": "east",
    "se": "south_east",
    "sw": "south_west",
    "w": "west",
    "nw": "north_west",
    "north-east": "north_east",
    "south-east": "south_east",
    "south-west": "south_west",
    "north-west": "north_west",
}

# Axial coordinates for pointy-top hexes. The six directions are neighbours.
_AXIAL = {
    "east": (1, 0),
    "north_east": (1, -1),
    "north_west": (0, -1),
    "west": (-1, 0),
    "south_west": (-1, 1),
    "south_east": (0, 1),
}

# Angle letters are relative turns, matching Hex Casting's angle signatures.
_ANGLE_NAMES = {
    "w": "forward",
    "e": "right",
    "d": "right_back",
    "s": "back",
    "a": "left_back",
    "q": "left",
}

NUMBER_POSITIVE_BASE = "aqaa"
NUMBER_NEGATIVE_BASE = "dedd"
NUMBER_ANGLES = "wqead"

_NUMBER_OPS = {
    "w": lambda value: value + 1,
    "q": lambda value: value + 5,
    "e": lambda value: value + 10,
    "a": lambda value: value * 2,
    "d": lambda value: value / 2,
}

# Порядок операций при сборке целого числа: только «растущие» шаги.
# ``d`` (/2) в эту таблицу не входит — он всегда идёт в конце, чтобы
# получить дробную часть.
_GROW_STEPS = (("w", 1), ("q", 5), ("e", 10))

# Выше этого порога DP по всем числам становится дороже, чем выигрыш:
# для гигантских литералов используем быстрое двоичное разложение.
_DP_LIMIT = 2_000_000


def _integer_plan(target: int) -> str | None:
    """Breadth-first shortest path over ``x < y  =>  x+1, x+5, x+10, 2x``.

    All four operations are monotone, so a plain BFS over integers up to
    ``target`` gives the true shortest stroke sequence. ``8192`` lands in 14
    characters instead of 825; ``131072`` in 18 instead of 13113.
    """

    if target == 0:
        return ""
    parent: list[int] = [-1] * (target + 1)
    char: list[str] = [""] * (target + 1)
    seen = bytearray(target + 1)
    seen[0] = 1
    queue = [0]
    head = 0
    while head < len(queue):
        value = queue[head]
        head += 1
        candidates = (
            (value + 1, "w"),
            (value + 5, "q"),
            (value + 10, "e"),
            (value * 2, "a"),
        )
        for nxt, op in candidates:
            if nxt > target or seen[nxt]:
                continue
            seen[nxt] = 1
            parent[nxt] = value
            char[nxt] = op
            if nxt == target:
                head = len(queue)  # остановить внешний цикл
                queue.append(nxt)
                break
            queue.append(nxt)

    if not seen[target]:
        return None
    chars: list[str] = []
    node = target
    while node != 0:
        chars.append(char[node])
        node = parent[node]
    chars.reverse()
    return "".join(chars)


_INTEGER_PLANS: dict[int, str] = {}


def _integer_plan_cached(target: int) -> str | None:
    if target in _INTEGER_PLANS:
        return _INTEGER_PLANS[target]
    plan = _integer_plan(target)
    if plan is not None:
        _INTEGER_PLANS[target] = plan
    return plan


class PatternError(ValueError):
    """Raised when a pattern cannot be parsed or interpreted."""


_UNSET = object()

# Кеш декодирования: один и тот же узор встречается в цикле тысячи раз.
_NUMBER_CACHE: dict[str, float] = {}


def _decode_number_ops(rest: str) -> float:
    """Decode ``w/q/e/a/d`` ops into a number. Raises ValueError if invalid."""

    cached = _NUMBER_CACHE.get(rest)
    if cached is not None:
        return cached
    value = 0
    for ch in rest:
        if ch == "w":
            value += 1
        elif ch == "q":
            value += 5
        elif ch == "e":
            value += 10
        elif ch == "a":
            value *= 2
        elif ch == "d":
            value /= 2
        else:
            raise ValueError(ch)
    result = float(value)
    if len(_NUMBER_CACHE) < 4096:
        _NUMBER_CACHE[rest] = result
    return result


def _normalise_direction(text: str) -> str:
    key = text.strip().lower().replace(" ", "_")
    key = _ALIASES.get(key, key)
    if key not in _AXIAL:
        raise PatternError(
            f"unknown start direction {text!r}; expected one of {', '.join(DIRECTIONS)}"
        )
    return key


def rotate_axial(direction: tuple[int, int], angle: str) -> tuple[int, int]:
    """Rotate an axial direction by a Hex Casting angle."""

    q, r = direction
    if angle == "w":
        return q, r
    if angle == "q":  # left 60 degrees
        return q + r, -q
    if angle == "e":  # right 60 degrees
        return -r, q + r
    if angle == "a":  # left 120 degrees
        return rotate_axial(rotate_axial((q, r), "q"), "q")
    if angle == "d":  # right 120 degrees
        return rotate_axial(rotate_axial((q, r), "e"), "e")
    if angle == "s":  # back
        return -q, -r
    raise PatternError(f"unknown angle {angle!r}; expected one of w, q, e, a, d, s")


class Pattern:
    """A single stroke on the hex grid.

    ``start`` is one of :data:`DIRECTIONS`; ``angles`` is a string of relative
    turns (``w`` forward, ``q`` left, ``e`` right, ``a`` sharp left, ``d`` sharp
    right, ``s`` back). The first stroke is drawn in ``start`` and every angle
    turns the pen before the next stroke.

    Hand-written instead of ``@dataclass(frozen=True)``: ``dataclasses`` pulls
    in ``inspect``/``ast``/``typing`` (~17 ms) which dominated CLI startup.
    Instances are still immutable and hashable, same as before.
    """

    __slots__ = ("start", "angles", "per_world", "_number_cache")

    def __init__(self, start: str, angles: str = "", per_world: bool = False) -> None:
        object.__setattr__(self, "start", _normalise_direction(start))
        angles = angles.strip().lower()
        bad = sorted(set(angles) - set(_ANGLE_NAMES))
        if bad:
            raise PatternError(
                f"invalid angle character(s) {''.join(bad)!r}; "
                "expected w, q, e, a, d or s"
            )
        object.__setattr__(self, "angles", angles)
        object.__setattr__(self, "per_world", per_world)
        object.__setattr__(self, "_number_cache", _UNSET)

    # --- неизменяемость и равенство (замена frozen=True) -------------------
    def __setattr__(self, name: str, value: object) -> None:
        raise PatternError(
            f"Pattern is immutable; cannot set {name!r} (use object.__setattr__)"
        )

    def __delattr__(self, name: str) -> None:
        raise PatternError(f"Pattern is immutable; cannot delete {name!r}")

    def _key(self) -> tuple[str, str, bool]:
        return (self.start, self.angles, self.per_world)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Pattern):
            return self._key() == other._key()
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._key())

    def __repr__(self) -> str:
        return (
            f"Pattern(start={self.start!r}, angles={self.angles!r}, "
            f"per_world={self.per_world!r})"
        )

    # ------------------------------------------------------------------
    # text / json
    # ------------------------------------------------------------------
    @classmethod
    def from_text(cls, text: str) -> "Pattern":
        text = text.strip()
        if not text:
            raise PatternError("empty pattern")
        if ":" in text:
            start, angles = text.split(":", 1)
        else:
            parts = text.split()
            if len(parts) != 2:
                raise PatternError(
                    f"expected '<start> <angles>' or '<start>:<angles>', got {text!r}"
                )
            start, angles = parts
        return cls(start.strip(), angles.strip())

    def to_text(self, with_direction: bool = True) -> str:
        if with_direction:
            return f"{self.start} {self.angles}"
        return self.angles

    def to_dict(self) -> dict[str, object]:
        return {
            "start": self.start,
            "angles": self.angles,
            "per_world": self.per_world,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "Pattern":
        start = data.get("start", data.get("data-start"))
        angles = data.get("angles", data.get("data-string"))
        if not isinstance(start, str) or not isinstance(angles, str):
            raise PatternError("JSON pattern needs string 'start' and 'angles'")
        return cls(start, angles, bool(data.get("per_world", False)))

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)

    # ------------------------------------------------------------------
    # geometry
    # ------------------------------------------------------------------
    def points(self) -> list[tuple[int, int]]:
        """Return the vertices of the stroke in axial coordinates.

        This mirrors Hex Casting's stroke order: the first line is drawn in
        the start direction, then the pen turns and draws the next line.
        """

        q, r = 0, 0
        direction = _AXIAL[self.start]
        points = [(q, r)]
        for angle in self.angles:
            dq, dr = direction
            q, r = q + dq, r + dr
            points.append((q, r))
            direction = rotate_axial(direction, angle)
        dq, dr = direction
        points.append((q + dq, r + dr))
        return points

    @property
    def strokes(self) -> int:
        return len(self.angles) + 1

    def number_value(self) -> float | None:
        """Decode a numerical-reflection pattern, or return None.

        Called once per executed stroke, so it avoids rebuilding anything:
        the decoded value is memoised on the (frozen) pattern and the
        arithmetic runs over a translation table instead of a dict lookup
        and a lambda call per character.
        """

        cached = self._number_cache
        if cached is not _UNSET:
            return cached
        angles = self.angles
        if angles.startswith(NUMBER_POSITIVE_BASE):
            negative = False
            rest = angles[len(NUMBER_POSITIVE_BASE):]
        elif angles.startswith(NUMBER_NEGATIVE_BASE):
            negative = True
            rest = angles[len(NUMBER_NEGATIVE_BASE):]
        else:
            object.__setattr__(self, "_number_cache", None)
            return None
        try:
            value = _decode_number_ops(rest)
        except ValueError:
            object.__setattr__(self, "_number_cache", None)
            return None
        if negative:
            value = -value
        object.__setattr__(self, "_number_cache", value)
        return value

    def is_number_literal(self) -> bool:
        return self.number_value() is not None

    @classmethod
    def number_literal(cls, value: int | float | str) -> "Pattern":
        """Build a numerical-reflection pattern for a representable number.

        Only values whose fractional part is a multiple of 1/2**n can be
        represented, because the available fractional operation is ``/2``.

        The encoding is chosen to be the *shortest* found, because every
        character in the pattern is one interpreter step and one stack push.
        ``8192`` used to cost 825 characters (825 steps); it now costs 14.
        """

        from fractions import Fraction

        fraction = Fraction(str(value))
        negative = fraction < 0
        fraction = abs(fraction)
        halvings = 0
        while fraction.denominator != 1:
            if fraction.denominator % 2:
                raise ValueError(
                    f"{value!r} cannot be written with only +1,+5,+10,*2,/2"
                )
            fraction *= 2
            halvings += 1
            if halvings > 64:
                raise ValueError(f"{value!r} needs too many halvings")
        ops = cls._encode_integer(fraction.numerator) + "d" * halvings
        base = NUMBER_NEGATIVE_BASE if negative else NUMBER_POSITIVE_BASE
        return cls("north_east" if negative else "south_east", base + ops)

    @staticmethod
    def _encode_integer(target: int) -> str:
        """Shortest sequence of +1/+5/+10/*2 that builds ``target`` from 0."""

        if target <= 0:
            return ""
        if target <= _DP_LIMIT:
            shortest = _integer_plan_cached(target)
            if shortest is not None:
                return shortest
        # Быстрый путь для гигантских чисел: двоичное разложение.
        # 1 -> ... -> 2**k через k удвоений, остаток добирается жадным
        # разложением по 10/5/1 от старших битов.
        steps: list[str] = []
        value = 0
        for bit in bin(target)[2:]:
            if steps:
                steps.append("a")
                value *= 2
            if bit == "1":
                steps.append("w")
                value += 1
        return "".join(steps)

    # ------------------------------------------------------------------
    # ASCII
    # ------------------------------------------------------------------
    def to_ascii(self) -> str:
        points = self.points()
        cells: dict[tuple[int, int], str] = {}

        def screen(point: tuple[int, int]) -> tuple[int, int]:
            q, r = point
            return 2 * q + r, 2 * r

        def put(col: int, row: int, ch: str) -> None:
            if cells.get((col, row), " ").strip() == "" or ch not in " -/\\":
                cells[(col, row)] = ch

        for a, b in zip(points, points[1:]):
            ac, ar = screen(a)
            bc, br = screen(b)
            dc, dr = bc - ac, br - ar
            if dr == 0:
                step = 1 if dc > 0 else -1
                for col in range(ac + step, bc, step):
                    put(col, ar, "-")
            elif dc > 0 and dr < 0:
                put(ac, ar - 1, "/")
            elif dc < 0 and dr < 0:
                put(ac - 1, ar - 1, "\\")
            elif dc < 0 and dr > 0:
                put(ac - 1, ar + 1, "/")
            elif dc > 0 and dr > 0:
                put(ac, ar + 1, "\\")

        for col, row in (screen(p) for p in points):
            put(col, row, "*")
        start = screen(points[0])
        end = screen(points[-1])
        put(*start, "@")
        put(*end, "#")

        min_col = min(col for col, _ in cells)
        max_col = max(col for col, _ in cells)
        min_row = min(row for _, row in cells)
        max_row = max(row for _, row in cells)
        lines = []
        for row in range(min_row, max_row + 1):
            line = "".join(
                cells.get((col, row), " ") for col in range(min_col, max_col + 1)
            )
            lines.append(line.rstrip())
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # SVG
    # ------------------------------------------------------------------
    def _pixels(self) -> list[tuple[float, float]]:
        return [
            (math.sqrt(3) * (q + r / 2.0), 1.5 * r) for q, r in self.points()
        ]

    def to_svg(self, size: int = 320, margin: int = 28, title: str | None = None) -> str:
        pts = self._pixels()
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        width = max(xs) - min(xs) or 1.0
        height = max(ys) - min(ys) or 1.0
        scale = (size - 2 * margin) / max(width, height)
        ox = margin + (size - 2 * margin - width * scale) / 2 - min(xs) * scale
        oy = margin + (size - 2 * margin - height * scale) / 2 - min(ys) * scale
        xy = [(x * scale + ox, y * scale + oy) for x, y in pts]
        polyline = " ".join(f"{x:.2f},{y:.2f}" for x, y in xy)
        start_x, start_y = xy[0]
        end_x, end_y = xy[-1]
        label = ""
        if title is not False:
            label = (
                f"<text x='{size/2:.1f}' y='{size-8}' text-anchor='middle' "
                f"font-family='monospace' font-size='11' fill='#8b949e'>"
                f"{title or self.to_text()}</text>"
            )
        return (
            f"<svg xmlns='http://www.w3.org/2000/svg' width='{size}' height='{size}' "
            f"viewBox='0 0 {size} {size}'>\n"
            f"  <rect width='100%' height='100%' fill='#0d1117'/>\n"
            f"  <polyline points='{polyline}' fill='none' stroke='#58a6ff' "
            f"stroke-width='5' stroke-linecap='round' stroke-linejoin='round'/>\n"
            f"  <circle cx='{start_x:.2f}' cy='{start_y:.2f}' r='7' fill='#3fb950'/>\n"
            f"  <circle cx='{end_x:.2f}' cy='{end_y:.2f}' r='6' fill='#f85149'/>\n"
            f"  {label}\n"
            f"</svg>\n"
        )


def parse_patterns(lines: Iterable[str]) -> list[Pattern]:
    return [Pattern.from_text(line) for line in lines if line.strip()]
