"""Великие узоры (great patterns).

Большой узор — это блок кода, нарисованный на семи ячейках гекс-сетки:
центральная ячейка и шесть соседних. Какая ячейка занята — то и есть роль
блока, поэтому «как нарисовано, то и внутри».

    east        pre      подготовка до тела
    north_east  guard    условие; читает верх стека (истина/ложь)
    center      body     тело (ветка «да», если есть guard)
    south_west  else     ветка «нет»
    south_east  catch    перехват mishap, строка ошибки кладётся на стек
    north_west  finally  выполняется всегда
    west        repeat   повторить тело N раз (N берётся со стека)

Порядок исполнения:
    pre -> guard/body|else -> repeat(body) -> catch (при ошибке) -> finally

Блок собирается в плоский список операций (числа уже разобраны, действия
уже найдены в реестре), поэтому вызов блока не тратит время на разбор
узор-строк и поиск по словарю на каждый штрих.
"""

from __future__ import annotations

from .pattern import Pattern

# Слот -> фаза. Порядок ключей — канонический обход сетки.
PHASES = {
    "east": "pre",
    "north_east": "guard",
    "center": "body",
    "south_west": "else",
    "south_east": "catch",
    "north_west": "finally",
    "west": "repeat",
}

SLOTS = tuple(PHASES)
RING = tuple(slot for slot in SLOTS if slot != "center")

# Человеческие подписи для документации и сообщений об ошибках.
PHASE_HINTS = {
    "pre": "подготовка",
    "guard": "условие",
    "body": "тело",
    "else": "ветка «нет»",
    "catch": "перехват ошибки",
    "finally": "всегда",
    "repeat": "повтор тела",
}

# Кеш собранных операций живёт в блоке и привязан к конкретному реестру.
_CACHE_MISS = object()


class GreatBlockError(ValueError):
    """Ошибка в описании великого узора."""


class GreatBlock:
    """Блок кода великого узора.

    ``cells`` — слот -> кортеж узоров. Пустые ячейки просто отсутствуют.
    Объект неизменяем после разбора: ``__deepcopy__`` возвращает себя,
    потому что ``PushConstant`` копирует константы при каждом обращении.
    """

    __slots__ = ("name", "arity", "cells", "param_slots", "functions", "_ops")

    def __init__(
        self,
        name: str,
        arity: int,
        cells: dict[str, list[Pattern]],
    ) -> None:
        if not name:
            raise GreatBlockError("great pattern needs a name")
        if arity < 0:
            raise GreatBlockError(f"{name}: arity cannot be negative")
        if "center" not in cells:
            raise GreatBlockError(
                f"{name}: great pattern needs a center cell (the body)"
            )
        unknown = sorted(set(cells) - set(SLOTS))
        if unknown:
            raise GreatBlockError(
                f"{name}: unknown cell(s) {', '.join(unknown)}; "
                f"expected {', '.join(SLOTS)}"
            )
        self.name = name
        self.arity = arity
        self.cells = {slot: tuple(patterns) for slot, patterns in cells.items()}
        self.param_slots = tuple(range(arity))
        self.functions: list[object] = []
        self._ops = _CACHE_MISS

    # ------------------------------------------------------------------
    # представление
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        used = ", ".join(f"{slot}={len(pats)}" for slot, pats in self.cells.items())
        return f"GreatBlock({self.name!r}, arity={self.arity}, {used})"

    def __deepcopy__(self, memo: dict | None = None) -> "GreatBlock":
        return self

    def copy(self) -> "GreatBlock":
        return self

    def to_text(self) -> str:
        lines = [f"@great {self.name} {self.arity}".rstrip()]
        for slot in SLOTS:
            patterns = self.cells.get(slot)
            if not patterns:
                continue
            lines.append(f"  {slot}")
            lines.extend(f"    {pattern.to_text()}" for pattern in patterns)
        lines.append("@end")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # фазы
    # ------------------------------------------------------------------
    def phases(self) -> dict[str, tuple[Pattern, ...]]:
        """Фазы блока в порядке исполнения (пустые пропущены)."""

        result: dict[str, tuple[Pattern, ...]] = {}
        for slot, phase in PHASES.items():
            patterns = self.cells.get(slot)
            # ``west`` — это флаг «повторить тело N раз», ему не нужны
            # собственные штрихи: достаточно, чтобы ячейка была нарисована.
            if patterns or (phase == "repeat" and slot in self.cells):
                result[phase] = patterns or ()
        return result

    def description(self) -> str:
        parts = [
            f"{PHASE_HINTS[phase]}={len(patterns)}"
            for phase, patterns in self.phases().items()
        ]
        return f"{self.name}/{self.arity}: " + (", ".join(parts) or "пусто")

    # ------------------------------------------------------------------
    # компиляция в плоские операции
    # ------------------------------------------------------------------
    def ops(self, interpreter: "object") -> dict[str, list]:
        """Собрать (и закешировать) операции для всех фаз.

        Нужен только интерпретатор: он умеет превратить узор в число или
        в действие. Повторный вызов не пересобирает блок.
        """

        cache = self._ops
        if cache is not _CACHE_MISS and cache[0] is interpreter.registry:
            return cache[1]
        sections = {
            phase: interpreter._build_ops(patterns)
            for phase, patterns in self.phases().items()
        }
        self._ops = (interpreter.registry, sections)
        return sections
