"""Hexlang stack machine and action registry."""

from __future__ import annotations

import copy
import inspect
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from .great import GreatBlock, GreatBlockError, PHASES, SLOTS
from .highlevel import HexFunction, _FSTRING_LITERAL, fstring_part
from .iota import format_iota
from .pattern import (
    DIRECTIONS,
    NUMBER_POSITIVE_BASE,
    Pattern,
    PatternError,
    _integer_plan_cached,
)


def _whole(value: object) -> object:
    """float с целым значением -> int (числовые узоры несут только float)."""
    if isinstance(value, float) and not isinstance(value, bool) and value.is_integer():
        return int(value)
    return value


def _whole_deep(value: object) -> object:
    """Рекурсивно приводит целые float к int внутри dict/list."""
    if isinstance(value, float) and not isinstance(value, bool):
        return _whole(value)
    if isinstance(value, dict):
        return {key: _whole_deep(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_whole_deep(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_whole_deep(item) for item in value)
    return value


class Mishap(Exception):
    """A runtime error with a stack snapshot."""

    def __init__(
        self,
        message: str,
        pattern: Pattern | None = None,
        stack: list[object] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.pattern = pattern
        self.stack = list(stack or [])

    def __str__(self) -> str:
        if self.pattern is None:
            return self.message
        return f"{self.message} (at {self.pattern.to_text()})"


@dataclass(frozen=True)
class Action:
    name: str
    signature: str
    arity: int
    func: Callable[["Interpreter"], None]
    doc: str = ""

    @property
    def start(self) -> str:
        return self.signature.split(":", 1)[0]

    @property
    def angles(self) -> str:
        return self.signature.split(":", 1)[1]


@dataclass(frozen=True)
class BoundMethod:
    """A hexlang function bound to the instance that owns it."""

    owner: object
    function: object
    name: str = ""


def _action(name: str, signature: str, arity: int, doc: str = "") -> Callable:
    def decorate(func: Callable[["Interpreter"], None]) -> Action:
        return Action(name, signature, arity, func, doc)

    return decorate


def _truthy(value: object) -> bool:
    if isinstance(value, (bool, int, float)) and not isinstance(value, bool):
        return value != 0
    return bool(value)


def _safe_copy(value: object) -> object:
    """Copy mutable containers but keep modules/functions by reference."""
    if isinstance(value, (str, bytes, int, float, bool, type(None))):
        return value
    if isinstance(value, list):
        return [_safe_copy(item) for item in value]
    if isinstance(value, dict):
        return {key: _safe_copy(item) for key, item in value.items()}
    try:
        return copy.deepcopy(value)
    except (TypeError, copy.Error):
        return value


def _type_name(value: object) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "list"
    if isinstance(value, Pattern):
        return "pattern"
    if value is None:
        return "null"
    return type(value).__name__


def _default_actions() -> list[Action]:
    actions: list[Action] = []

    def add(action: Action) -> None:
        actions.append(action)

    # Arithmetic -------------------------------------------------------
    @_action("Additive Distillation", "north_east:waaw", 2, "a + b")
    def _add(i: "Interpreter") -> None:
        b, a = i.pop2()
        if isinstance(a, list) and isinstance(b, list):
            i.push(a + b)
        elif isinstance(a, str) or isinstance(b, str):
            i.push(str(a) + str(b))
        else:
            a = i.require_number(a)
            b = i.require_number(b)
            i.push(a + b)

    add(_add)

    @_action("Subtractive Distillation", "north_west:wddw", 2, "a - b")
    def _sub(i: "Interpreter") -> None:
        b, a = i.pop2()
        i.push(i.require_number(a) - i.require_number(b))

    add(_sub)

    @_action("Multiplicative Distillation", "south_east:waqaw", 2, "a * b")
    def _mul(i: "Interpreter") -> None:
        b, a = i.pop2()
        # str * int и list * int есть в Python и нужны постоянно.
        if isinstance(a, str) and isinstance(b, (int, float)):
            i.push(a * int(b))
        elif isinstance(b, str) and isinstance(a, (int, float)):
            i.push(b * int(a))
        elif isinstance(a, list) and isinstance(b, (int, float)):
            i.push(a * int(b))
        elif isinstance(b, list) and isinstance(a, (int, float)):
            i.push(b * int(a))
        else:
            i.push(i.require_number(a) * i.require_number(b))

    add(_mul)

    @_action("Division Distillation", "north_east:wdedw", 2, "a / b")
    def _div(i: "Interpreter") -> None:
        b, a = i.pop2()
        if isinstance(a, Path) and isinstance(b, str):
            i.push(a / b)
            return
        b = i.require_number(b)
        if b == 0:
            raise i.mishap("division by zero")
        i.push(i.require_number(a) / b)

    add(_div)

    @_action("Power Distillation", "north_west:wedew", 2, "a ** b")
    def _pow(i: "Interpreter") -> None:
        b, a = i.pop2()
        try:
            value = i.require_number(a) ** i.require_number(b)
        except (OverflowError, ValueError, ZeroDivisionError) as exc:
            raise i.mishap(f"power error: {exc}") from exc
        if isinstance(value, complex):
            raise i.mishap("power produced a complex number")
        i.push(float(value))

    add(_pow)

    @_action("Modulus Distillation", "north_east:addwaad", 2, "a mod b")
    def _mod(i: "Interpreter") -> None:
        b, a = i.pop2()
        if isinstance(a, str):
            # "%s-%s" % (x, y) — форматирование строки, как в Python.
            try:
                i.push(a % (tuple(b) if isinstance(b, list) else b))
            except (TypeError, ValueError) as exc:
                raise i.mishap(f"cannot format: {exc}") from exc
            return
        b = i.require_number(b)
        if b == 0:
            raise i.mishap("modulo by zero")
        i.push(i.require_number(a) % b)

    add(_mod)

    # Logic ------------------------------------------------------------
    @_action("Conjunction Distillation", "north_east:wdw", 2, "a and b")
    def _and(i: "Interpreter") -> None:
        b, a = i.pop2()
        i.push(_truthy(a) and _truthy(b))

    add(_and)

    @_action("Disjunction Distillation", "south_east:waw", 2, "a or b")
    def _or(i: "Interpreter") -> None:
        b, a = i.pop2()
        i.push(_truthy(a) or _truthy(b))

    add(_or)

    @_action("Negation Purification", "north_west:dw", 1, "not a")
    def _not(i: "Interpreter") -> None:
        i.push(not _truthy(i.pop()))

    add(_not)

    @_action("Equality Distillation", "east:ad", 2, "a == b")
    def _equals(i: "Interpreter") -> None:
        b, a = i.pop2()
        # Раньше требовалось строгое совпадение типов: число, введённое
        # пользователем (int), не считалось равным числу из узора (float),
        # поэтому 1 == 1 давало False и калькулятор не выбирал действие.
        # Теперь bool сравнивается отдельно, а числа — по значению.
        if isinstance(a, bool) or isinstance(b, bool):
            i.push(isinstance(a, bool) and isinstance(b, bool) and a == b)
            return
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            i.push(float(a) == float(b))
            return
        i.push(a == b)

    add(_equals)

    @_action("Inequality Distillation", "east:da", 2, "a != b")
    def _not_equals(i: "Interpreter") -> None:
        b, a = i.pop2()
        if isinstance(a, bool) or isinstance(b, bool):
            i.push(not (isinstance(a, bool) and isinstance(b, bool) and a == b))
            return
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            i.push(float(a) != float(b))
            return
        i.push(a != b)

    add(_not_equals)

    @_action("Maximus Distillation", "south_east:e", 2, "a > b")
    def _greater(i: "Interpreter") -> None:
        b, a = i.pop2()
        i.push(i.require_number(a) > i.require_number(b))

    add(_greater)

    @_action("Minimus Distillation", "south_west:q", 2, "a < b")
    def _less(i: "Interpreter") -> None:
        b, a = i.pop2()
        i.push(i.require_number(a) < i.require_number(b))

    add(_less)

    @_action("Maximus Distillation II", "south_east:ee", 2, "a >= b")
    def _greater_eq(i: "Interpreter") -> None:
        b, a = i.pop2()
        i.push(i.require_number(a) >= i.require_number(b))

    add(_greater_eq)

    @_action("BitOr", "north_east:wqwe", 2, "a | b")
    def _bit_or(i: "Interpreter") -> None:
        b, a = i.pop2()
        if isinstance(a, set) and isinstance(b, set):
            i.push(a | b)
        else:
            i.push(int(i.require_number(a)) | int(i.require_number(b)))

    add(_bit_or)

    @_action("BitAnd", "north_east:ewqw", 2, "a & b")
    def _bit_and(i: "Interpreter") -> None:
        b, a = i.pop2()
        if isinstance(a, set) and isinstance(b, set):
            i.push(a & b)
        else:
            i.push(int(i.require_number(a)) & int(i.require_number(b)))

    add(_bit_and)

    @_action("BitXor", "north_east:qewq", 2, "a ^ b")
    def _bit_xor(i: "Interpreter") -> None:
        b, a = i.pop2()
        if isinstance(a, set) and isinstance(b, set):
            i.push(a ^ b)
        else:
            i.push(int(i.require_number(a)) ^ int(i.require_number(b)))

    add(_bit_xor)

    @_action("ShiftLeft", "north_east:wwq", 2, "a << b")
    def _shift_left(i: "Interpreter") -> None:
        b, a = i.pop2()
        i.push(int(i.require_number(a)) << int(i.require_number(b)))

    add(_shift_left)

    @_action("ShiftRight", "north_east:qqwq", 2, "a >> b")
    def _shift_right(i: "Interpreter") -> None:
        b, a = i.pop2()
        i.push(int(i.require_number(a)) >> int(i.require_number(b)))

    add(_shift_right)

    @_action("Floor Divide", "north_east:eeq", 2, "a // b")
    def _floor_div(i: "Interpreter") -> None:
        b, a = i.pop2()
        divisor = i.require_number(b)
        if divisor == 0:
            raise i.mishap("integer division or modulo by zero")
        i.push(float(int(i.require_number(a) // divisor)))

    add(_floor_div)

    @_action("MatMul", "north_east:qqww", 2, "a @ b")
    def _matmul(i: "Interpreter") -> None:
        b, a = i.pop2()
        try:
            i.push(a @ b)
        except TypeError as exc:
            raise i.mishap(f"cannot multiply: {exc}") from exc

    add(_matmul)

    @_action("Bind F-String", "north_east:ewwq", 1, "склеить f-строку из N частей")
    def _build_fstring(i: "Interpreter") -> None:
        count = int(i.require_number(i.pop()))
        parts = [i.pop() for _ in range(count)]
        out: list[str] = []
        index = 0
        while index < len(parts):
            item = parts[index]
            # Каждая часть — литерал (строка) или пара «спека, значение»:
            # компилятор кладёт спеку раньше значения, чтобы стек отдал их
            # в правильном порядке.
            if item is _FSTRING_LITERAL:
                out.append(str(parts[index + 1]))
                index += 2
                continue
            spec = str(item)
            value = parts[index + 1] if index + 1 < len(parts) else ""
            out.append(fstring_part(value, spec))
            index += 2
        i.push("".join(out))

    add(_build_fstring)

    @_action("Decorated Distillation", "north_east:ewqwq", 2, "decorator(function)")
    def _decorate(i: "Interpreter") -> None:
        decorator = i.pop()
        function = i.pop()
        # Декоратор может быть как функцией hexlang, так и Python-callable.
        i.push(i.invoke(decorator, [function]))

    add(_decorate)

    @_action("Empty Dictionary", "north_east:wew", 0, "push {}")
    def _new_dict(i: "Interpreter") -> None:
        i.push({})

    add(_new_dict)

    @_action("Inherit Methods", "north_east:wwe", 2, "class_dict <- base methods")
    def _class_inherit(i: "Interpreter") -> None:
        base = i.pop()
        target = i.pop()
        if not isinstance(target, dict):
            raise i.mishap("inheritance target must be a class")
        if not isinstance(base, dict):
            raise i.mishap("base must be a class")
        for key, value in base.items():
            if key.startswith("__"):
                continue
            target.setdefault(key, value)
        bases = target.setdefault("__bases__", [])
        bases.append(base)
        i.push(target)

    add(_class_inherit)

    @_action("Yield Append", "north_east:wqe", 2, "yields.append(value)")
    def _yield_append(i: "Interpreter") -> None:
        slot = int(i.require_number(i.pop()))
        value = i.pop()
        container = i.variables.get(slot)
        if not isinstance(container, list):
            container = []
            i.variables[slot] = container
        container.append(value)
        # yield — это выражение-высказывание: компилятор ждёт значение на
        # стеке, иначе следующие инструкции сдвигаются (раньше это ломало
        # цикл for по генератору через сдвиг стека).
        i.push(None)

    add(_yield_append)

    @_action("Containment Distillation", "north_east:wqw", 2, "a in b")
    def _contains(i: "Interpreter") -> None:
        container = i.pop()
        item = i.pop()
        try:
            i.push(item in container)
        except TypeError as exc:
            raise i.mishap(f"cannot test containment: {exc}") from exc

    add(_contains)

    @_action("Absence Distillation", "north_east:qwq", 2, "a not in b")
    def _not_contains(i: "Interpreter") -> None:
        container = i.pop()
        item = i.pop()
        try:
            i.push(item not in container)
        except TypeError as exc:
            raise i.mishap(f"cannot test containment: {exc}") from exc

    add(_not_contains)

    @_action("Minimus Distillation II", "south_west:qq", 2, "a <= b")
    def _less_eq(i: "Interpreter") -> None:
        b, a = i.pop2()
        i.push(i.require_number(a) <= i.require_number(b))

    add(_less_eq)

    # Stack ------------------------------------------------------------
    @_action("Gemini Decomposition", "east:aadaa", 1, "dup")
    def _duplicate(i: "Interpreter") -> None:
        i.push(copy.deepcopy(i.peek()))

    add(_duplicate)

    @_action("Jester's Gambit", "east:aawdd", 2, "swap")
    def _swap(i: "Interpreter") -> None:
        b, a = i.pop2()
        i.push(b)
        i.push(a)

    add(_swap)

    @_action("Bookkeeper's Gambit", "east:aaeaaa", 1, "drop")
    def _drop(i: "Interpreter") -> None:
        i.pop()

    add(_drop)

    @_action("Rotation Gambit II", "east:aaedd", 2, "over")
    def _over(i: "Interpreter") -> None:
        if len(i.stack) < 2:
            raise i.mishap("over needs two iotas")
        i.push(copy.deepcopy(i.stack[-2]))

    add(_over)

    @_action("Rotation Gambit", "east:aaeaa", 3, "rot")
    def _rotate(i: "Interpreter") -> None:
        if len(i.stack) < 3:
            raise i.mishap("rot needs three iotas")
        c = i.pop()
        b = i.pop()
        a = i.pop()
        i.push(b)
        i.push(c)
        i.push(a)

    add(_rotate)

    # Lists ------------------------------------------------------------
    @_action("Speaker's Distillation", "south_east:ddewedd", 2, "append item to list")
    def _construct(i: "Interpreter") -> None:
        item, seq = i.pop2()
        if not isinstance(seq, list):
            raise i.mishap(f"expected list, got {_type_name(seq)}")
        i.push(seq + [item])

    add(_construct)

    @_action("Selection Distillation", "north_west:deeed", 2, "list[index]")
    def _index(i: "Interpreter") -> None:
        index, seq = i.pop2()
        if not isinstance(seq, list):
            raise i.mishap(f"expected list, got {_type_name(seq)}")
        index = int(i.require_number(index))
        try:
            i.push(copy.deepcopy(seq[index]))
        except IndexError as exc:
            raise i.mishap(f"list index {index} out of range") from exc

    add(_index)

    @_action("Integration Distillation", "south_west:edqde", 2, "list + item")
    def _append(i: "Interpreter") -> None:
        item, seq = i.pop2()
        if not isinstance(seq, list):
            raise i.mishap(f"expected list, got {_type_name(seq)}")
        i.push(seq + [item])

    add(_append)

    @_action("Locator's Distillation", "east:dedqde", 2, "list.index(item)")
    def _index_of(i: "Interpreter") -> None:
        item, seq = i.pop2()
        if not isinstance(seq, list):
            raise i.mishap(f"expected list, got {_type_name(seq)}")
        try:
            i.push(float(seq.index(item)))
        except ValueError:
            i.push(None)

    add(_index_of)

    @_action("Excisor's Distillation", "south_west:edqdewaqa", 2, "remove list[index]")
    def _remove_from(i: "Interpreter") -> None:
        index, seq = i.pop2()
        if not isinstance(seq, list):
            raise i.mishap(f"expected list, got {_type_name(seq)}")
        index = int(i.require_number(index))
        try:
            del seq[index]
        except IndexError as exc:
            raise i.mishap(f"list index {index} out of range") from exc
        i.push(seq)

    add(_remove_from)

    # Constants --------------------------------------------------------
    @_action("True Reflection", "north_east:wd", 0, "push True")
    def _true(i: "Interpreter") -> None:
        i.push(True)

    add(_true)

    @_action("False Reflection", "north_east:dq", 0, "push False")
    def _false(i: "Interpreter") -> None:
        i.push(False)

    add(_false)

    @_action("Null Reflection", "north_east:qd", 0, "push Null")
    def _null(i: "Interpreter") -> None:
        i.push(None)

    add(_null)

    # Variables and control flow --------------------------------------
    @_action("Load", "north_east:we", 1, "push variable[index]")
    def _load(i: "Interpreter") -> None:
        index = int(i.require_number(i.pop()))
        # Values are references, like Python names: mutating a loaded list or
        # dict must be visible through the variable afterwards.
        i.push(i.variables.get(index, None))

    add(_load)

    @_action("Store", "north_east:ew", 2, "variable[index] = value")
    def _store(i: "Interpreter") -> None:
        index = int(i.require_number(i.pop()))
        i.variables[index] = i.pop()

    add(_store)

    @_action("Jump", "north_east:ww", 1, "jump to instruction index")
    def _jump(i: "Interpreter") -> None:
        i.jump(int(i.require_number(i.pop())))

    add(_jump)

    @_action("JumpIfZero", "north_east:ewe", 2, "jump if condition is false")
    def _jump_if_zero(i: "Interpreter") -> None:
        target = int(i.require_number(i.pop()))
        condition = i.pop()
        if not _truthy(condition):
            i.jump(target)

    add(_jump_if_zero)

    @_action("JumpIfNotZero", "north_east:eww", 2, "jump if condition is true")
    def _jump_if_not_zero(i: "Interpreter") -> None:
        target = int(i.require_number(i.pop()))
        condition = i.pop()
        if _truthy(condition):
            i.jump(target)

    add(_jump_if_not_zero)

    @_action("Halt", "north_east:qqw", 0, "stop the program")
    def _halt(i: "Interpreter") -> None:
        i.halt()

    add(_halt)

    # Значения и вызовы ------------------------------------------------
    @_action("Character Glyph", "north_east:www", 1, "chr(a) — число в символ")
    def _character(i: "Interpreter") -> None:
        """Превратить код символа в символ.

        В `.hex` нет строковых литералов: узор умеет положить только число.
        Без этой операции «Hello, World!» на низком уровне не собрать —
        именно её не хватало. Использует встроенный ``chr``.
        """
        value = i.pop()
        if isinstance(value, str):
            # Уже строка — оставляем как есть, чтобы узор был безопасен
            # при повторном применении.
            i.push(value)
            return
        code = int(i.require_number(value))
        try:
            i.push(chr(code))
        except (ValueError, OverflowError) as exc:
            raise i.mishap(f"не символ: {code} ({exc})") from exc

    add(_character)

    @_action("Query Number", "north_east:qqq", 0, "спросить число у пользователя")
    def _query_number(i: "Interpreter") -> None:
        """Прочитать число из ввода.

        Без этого узора калькулятор на .hex невозможен: программы
        работают только с уже заданными числами. Здесь читается строка
        и превращается в число (целое или дробное).
        """
        reader = getattr(i, "input", None) or input
        try:
            raw = reader()
        except (EOFError, KeyboardInterrupt):
            # Нет ввода (запуск из файла/теста) — не роняем программу.
            i.push(0)
            return
        text = str(raw).strip().replace(",", ".")
        try:
            value = int(text)
        except ValueError:
            try:
                value = float(text)
            except ValueError:
                raise i.mishap(f"это не число: {text!r}") from None
        i.push(value)

    add(_query_number)

    @_action("Truth To Number", "north_east:eqw", 1, "True->1, False->0")
    def _truth_to_number(i: "Interpreter") -> None:
        """Привести логическое значение к числу.

        Сравнения на стеке дают `True`/`False`, а арифметика (`*`, `+`)
        принимает только числа. Без этого узора нельзя умножить результат
        сравнения, то есть собрать выбор действия без условных переходов.
        """
        value = i.pop()
        if isinstance(value, bool):
            i.push(1 if value else 0)
        elif isinstance(value, (int, float)):
            i.push(value)
        else:
            raise i.mishap(f"ожидалось логическое значение, получено {type(value).__name__}")

    add(_truth_to_number)

    @_action("Reveal If Nonzero", "north_east:eew", 1, "напечатать, если не ноль")
    def _reveal_if_nonzero(i: "Interpreter") -> None:
        """Напечатать значение, только если оно не ноль.

        Нужно калькулятору: выбираем действие без условных переходов,
        несовпавшие ветки дают 0, и печатать их не надо. Иначе на экране
        пять нулей вместо одного ответа.
        """
        value = i.pop()
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value == 0:
            return
        i.output(value if isinstance(value, str) else format_iota(value))

    add(_reveal_if_nonzero)

    @_action("Concat Strings", "north_east:wee", 2, "a + b как строки")
    def _concat(i: "Interpreter") -> None:
        """Склеить два значения как строки.

        Обычный `+` складывает числа, а нам нужно именно склеивание
        символов в слово. Нечисловые значения приводятся к строке.
        """
        b, a = i.pop2()
        i.push(str(a) + str(b))

    add(_concat)

    @_action("PushConstant", "north_east:qe", 1, "push constants[index]")
    def _push_constant(i: "Interpreter") -> None:
        index = int(i.require_number(i.pop()))
        try:
            i.push(copy.deepcopy(i.constants[index]))
        except IndexError as exc:
            raise i.mishap(f"constant index {index} out of range") from exc

    add(_push_constant)

    @_action("BuildList", "north_east:eq", 1, "build a list from the top n values")
    def _build_list(i: "Interpreter") -> None:
        count = int(i.require_number(i.pop()))
        if count < 0 or count > len(i.stack):
            raise i.mishap(f"cannot build a list of {count} items")
        items = i.stack[-count:] if count else []
        if count:
            del i.stack[-count:]
        i.push(list(items))

    add(_build_list)

    @_action("BuildSet", "north_east:qee", 1, "build a set from the top n values")
    def _build_set(i: "Interpreter") -> None:
        count = int(i.require_number(i.pop()))
        if count < 0 or count > len(i.stack):
            raise i.mishap(f"cannot build a set of {count} items")
        items = i.stack[-count:] if count else []
        if count:
            del i.stack[-count:]
        try:
            i.push(set(items))
        except TypeError as exc:
            raise i.mishap(f"set items must be hashable: {exc}") from exc

    add(_build_set)

    @_action("BuildDict", "north_east:qeq", 1, "build a dict from n key/value pairs")
    def _build_dict(i: "Interpreter") -> None:
        count = int(i.require_number(i.pop()))
        if count < 0 or 2 * count > len(i.stack):
            raise i.mishap(f"cannot build a dict of {count} pairs")
        values = i.stack[-2 * count:] if count else []
        if count:
            del i.stack[-2 * count:]
        result: dict[object, object] = {}
        for index in range(0, len(values), 2):
            # Числовые узоры несут float: целые приводим обратно к int,
            # иначе json.dumps отдаёт {"n": 8192.0} и ломает API-запросы.
            result[values[index]] = _whole(values[index + 1])
        i.push(result)

    add(_build_dict)

    @_action("GetItem", "north_east:wq", 2, "obj[key]")
    def _get_item(i: "Interpreter") -> None:
        key = i.pop()
        obj = i.pop()
        if isinstance(obj, (list, tuple, str)) and isinstance(key, float) and key.is_integer():
            key = int(key)
        try:
            i.push(obj[key])
        except (KeyError, IndexError, TypeError) as exc:
            raise i.mishap(f"cannot index {_type_name(obj)} with {key!r}: {exc}") from exc

    add(_get_item)

    @_action("SetItem", "north_east:qw", 3, "obj[key] = value")
    def _set_item(i: "Interpreter") -> None:
        value = i.pop()
        key = i.pop()
        obj = i.pop()
        if isinstance(obj, list) and isinstance(key, float) and key.is_integer():
            key = int(key)
        try:
            obj[key] = value
        except (KeyError, IndexError, TypeError) as exc:
            raise i.mishap(f"cannot assign {_type_name(obj)}[{key!r}]: {exc}") from exc

    add(_set_item)

    @_action("MergeDict", "north_east:qwwq", 2, "{**a, **b}")
    def _merge_dict(i: "Interpreter") -> None:
        right = i.pop()
        left = i.pop()
        if not isinstance(left, dict) or not isinstance(right, dict):
            raise i.mishap("dict unpacking needs two dicts")
        merged = dict(left)
        merged.update(right)
        i.push(merged)

    add(_merge_dict)

    @_action("GetAttribute", "north_east:weq", 2, "obj.name")
    def _get_attribute(i: "Interpreter") -> None:
        name = i.pop()
        obj = i.pop()
        if name == "__dict__" and isinstance(obj, dict):
            # Class instances are dicts, so __dict__ is the instance itself.
            i.push(obj)
            return
        if isinstance(obj, dict) and name in obj:
            value = obj[name]
            # A function stored on a class instance is a method: bind the
            # receiver so `obj.method(a)` passes `obj` as the first argument.
            if isinstance(value, HexFunction) and "__class__" in obj:
                i.push(BoundMethod(obj, value, str(name)))
                return
            i.push(value)
            return
        try:
            attribute = getattr(obj, str(name))
        except AttributeError as exc:
            raise i.mishap(f"{_type_name(obj)} has no attribute {name!r}") from exc
        if isinstance(obj, str) and name in ("startswith", "endswith"):
            attribute = _TupleCoercer(obj, attribute)
        i.push(attribute)

    add(_get_attribute)

    @_action("SetAttribute", "north_east:qewe", 3, "obj.name = value")
    def _set_attribute(i: "Interpreter") -> None:
        value = i.pop()
        name = str(i.pop())
        obj = i.pop()
        if isinstance(obj, dict):
            # Classes are dict-backed instances.
            obj[name] = value
            return
        try:
            setattr(obj, name, value)
        except AttributeError as exc:
            raise i.mishap(f"cannot set {_type_name(obj)}.{name}: {exc}") from exc

    add(_set_attribute)

    @_action("MakeFunction", "north_east:qwe", 1, "push functions[index]")
    def _make_function(i: "Interpreter") -> None:
        index = int(i.require_number(i.pop()))
        try:
            i.push(i.functions[index])
        except IndexError as exc:
            raise i.mishap(f"function index {index} out of range") from exc

    add(_make_function)

    @_action("Call", "north_east:ewq", 1, "call callee with n arguments")
    def _call(i: "Interpreter") -> None:
        arity = int(i.require_number(i.pop()))
        if arity < 0 or arity > len(i.stack):
            raise i.mishap(f"bad call arity {arity}")
        args = [i.pop() for _ in range(arity)][::-1]
        callee = i.pop()
        _drop_method_owner(i, callee)
        result = i.invoke(callee, args)
        i.push(result)

    add(_call)

    @_action(
        "Invoke Great",
        "north_east:qqeq",
        2,
        "run great pattern constants[index] with n arguments",
    )
    def _invoke_great(i: "Interpreter") -> None:
        arity = int(i.require_number(i.pop()))
        index = int(i.require_number(i.pop()))
        try:
            block = i.constants[index]
        except IndexError as exc:
            raise i.mishap(f"constant index {index} out of range") from exc
        if not isinstance(block, GreatBlock):
            raise i.mishap(f"constant {index} is not a great pattern")
        if arity != block.arity:
            raise i.mishap(
                f"{block.name} expects {block.arity} argument(s), got {arity}"
            )
        if arity > len(i.stack):
            raise i.mishap(f"bad call arity {arity}")
        args = [i.pop() for _ in range(arity)][::-1]
        i.push(i.run_great(block, args))

    add(_invoke_great)

    @_action("CallKeywords", "north_east:ewqe", 1, "call callee with positional and keyword arguments")
    def _call_keywords(i: "Interpreter") -> None:
        # Compiler pushes positional_count last, so it is on top.
        positional_count = int(i.require_number(i.pop()))
        keyword_count = int(i.require_number(i.pop()))
        # Компилятор кладёт пары «имя, значение» именно в этом порядке,
        # поэтому сверху стека лежит значение, а под ним имя. Раньше код
        # читал наоборот: имя становилось значением, и json.dumps получал
        # indent="2" вместо indent=2.
        keywords: dict[str, object] = {}
        for _ in range(keyword_count):
            value = i.pop()
            name = str(i.pop())
            keywords[name] = value
        args = [i.pop() for _ in range(positional_count)][::-1]
        callee = i.pop()
        _drop_method_owner(i, callee)
        result = i.invoke(callee, args, keywords)
        i.push(result)

    add(_call_keywords)

    @_action("CallSplat", "north_east:ewqq", 1, "call with a **kwargs mapping")
    def _call_splat(i: "Interpreter") -> None:
        # Порядок в стеке (сверху вниз): positional_count, keyword_count,
        # splat, пары keyword, позиционные, callee. Раньше splat читался
        # первым, и любой `f(x, **d)` падал с "** argument must be a dict".
        positional_count = int(i.require_number(i.pop()))
        keyword_count = int(i.require_number(i.pop()))
        splat = i.pop()
        if not isinstance(splat, dict):
            raise i.mishap("** argument must be a dict")
        keywords: dict[str, object] = {}
        for _ in range(keyword_count):
            value = i.pop()
            name = str(i.pop())
            keywords[name] = value
        args = [i.pop() for _ in range(positional_count)][::-1]
        callee = i.pop()
        _drop_method_owner(i, callee)
        keywords.update({str(k): v for k, v in splat.items()})
        i.push(i.invoke(callee, args, keywords))

    add(_call_splat)

    @_action("Return", "north_east:qew", 1, "return from a function")
    def _return(i: "Interpreter") -> None:
        i.return_value = i.pop()
        i.halted = True

    add(_return)

    @_action("TryBegin", "north_east:qww", 1, "push an error handler")
    def _try_begin(i: "Interpreter") -> None:
        target = int(i.require_number(i.pop()))
        i.handlers.append({"target": target, "stack_depth": len(i.stack)})

    add(_try_begin)

    @_action("TryEnd", "north_east:wqq", 0, "pop an error handler")
    def _try_end(i: "Interpreter") -> None:
        if i.handlers:
            i.handlers.pop()

    add(_try_end)

    @_action("Slice", "north_east:qweq", 4, "obj[start:stop:step]")
    def _slice(i: "Interpreter") -> None:
        step = i.pop()
        stop = i.pop()
        start = i.pop()
        obj = i.pop()
        if isinstance(start, float) and start.is_integer():
            start = int(start)
        if isinstance(stop, float) and stop.is_integer():
            stop = int(stop)
        if isinstance(step, float) and step.is_integer():
            step = int(step)
        try:
            i.push(obj[slice(start, stop, step)])
        except (TypeError, IndexError, KeyError) as exc:
            raise i.mishap(f"cannot slice {_type_name(obj)}: {exc}") from exc

    add(_slice)

    @_action("Raise", "north_east:ewewq", 1, "raise an error")
    def _raise(i: "Interpreter") -> None:
        value = i.pop()
        # Ported Python code often uses `raise SystemExit(code)` or raises a
        # real exception class. Let those propagate instead of flattening
        # everything into a Mishap.
        if isinstance(value, type) and issubclass(value, BaseException):
            raise value()
        if isinstance(value, BaseException):
            raise value
        raise i.mishap(str(value))

    add(_raise)

    @_action("Import", "north_east:qqe", 1, "import a Python module")
    def _import(i: "Interpreter") -> None:
        import importlib

        module_name = str(i.pop())
        # Сначала ищем библиотеку hexlang (hexlib/имя.hl). Только если её
        # нет — берём настоящий модуль Python. Так `import itertools`
        # внутри hexlang даёт нашу реализацию, а сам Python не страдает.
        try:
            import hexlib

            library = hexlib.load(module_name)
            if library is not None:
                i.push(library)
                return
        except Exception:  # noqa: BLE001
            # hexlib может отсутствовать — тогда обычный импорт ниже.
            pass

        try:
            i.push(importlib.import_module(module_name))
        except ImportError as exc:
            raise i.mishap(f"cannot import {module_name!r}: {exc}") from exc

    add(_import)

    # Output -----------------------------------------------------------
    @_action("Reveal", "north_east:de", 1, "print and pop")
    def _print(i: "Interpreter") -> None:
        value = i.pop()
        i.output(value if isinstance(value, str) else format_iota(value))

    add(_print)

    return actions


class _TupleCoercer:
    """Adapter for str.startswith/endswith with a list of prefixes.

    Hexlang tuples are Python lists, while these two methods insist on a real
    tuple. The adapter keeps ``__self__`` so the caller still drops the
    receiver it left on the stack.
    """

    __slots__ = ("__self__", "_func")

    def __init__(self, owner: object, func: object) -> None:
        self.__self__ = owner
        self._func = func

    def __call__(self, *args: object) -> object:
        converted = tuple(
            tuple(value) if isinstance(value, list) else value for value in args
        )
        return self._func(*converted)  # type: ignore[operator]


def _drop_method_owner(interp: "Interpreter", callee: object) -> None:
    """Drop the receiver the compiler left on the stack for `obj.method()`.

    The high-level compiler pushes the object, then reads the attribute, then
    calls. For a bound callable the object is already carried by ``__self__``,
    so the extra stack entry has to go, otherwise the operand stack drifts.
    """
    owner = getattr(callee, "__self__", None)
    if owner is not None and interp.stack and interp.stack[-1] is owner:
        interp.stack.pop()


def default_registry() -> dict[tuple[str, str], Action]:
    return {(action.start, action.angles): action for action in _default_actions()}


class Interpreter:
    """A tiny stack machine for Hexlang patterns."""

    def __init__(
        self,
        registry: dict[tuple[str, str], Action] | None = None,
        output: Callable[[str], None] | None = None,
        max_steps: int = 1_000_000,
    ) -> None:
        self.registry = registry if registry is not None else default_registry()
        self.stack: list[object] = []
        self.output = output or print
        self.max_steps = max_steps
        self.steps = 0
        self.trace: list[str] = []
        self._trace_enabled = False
        self.variables: dict[int, object] = {}
        self.pc = 0
        self.halted = False
        self.constants: list[object] = []
        self.functions: list[object] = []
        self.return_value: object = None
        self.depth = 0
        self.max_depth = 64
        self.handlers: list[dict[str, object]] = []
        # Источник ввода: по умолчанию input(), подменяется в тестах и
        # сервере, чтобы калькулятор можно было проверить без человека.
        self.input: Callable[[], str] | None = None

    # ------------------------------------------------------------------
    # helpers used by actions
    # ------------------------------------------------------------------
    def push(self, value: object) -> None:
        self.stack.append(value)

    def pop(self) -> object:
        if not self.stack:
            raise self.mishap("not enough iotas")
        return self.stack.pop()

    def peek(self) -> object:
        if not self.stack:
            raise self.mishap("not enough iotas")
        return self.stack[-1]

    def pop2(self) -> tuple[object, object]:
        b = self.pop()
        a = self.pop()
        return b, a

    def require_number(self, value: object) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise self.mishap(f"expected number, got {_type_name(value)}")
        return float(value)

    def mishap(self, message: str) -> Mishap:
        return Mishap(message, stack=self.stack)

    # ------------------------------------------------------------------
    # execution
    # ------------------------------------------------------------------
    def find_action(self, pattern: Pattern) -> Action | None:
        exact = self.registry.get((pattern.start, pattern.angles))
        if exact is not None:
            return exact
        # Rotation is irrelevant: the same angle signature may start from any
        # of the six directions.
        for start in DIRECTIONS:
            action = self.registry.get((start, pattern.angles))
            if action is not None:
                return action
        return None

    def step(self, pattern: Pattern) -> None:
        self.steps += 1
        if self.steps > self.max_steps:
            raise self.mishap(f"step limit {self.max_steps} exceeded")
        number = pattern.number_value()
        if number is not None:
            self.push(number)
            if self._trace_enabled:
                self._record(f"{pattern.to_text()} -> number {format_iota(number)}")
            return
        action = self.find_action(pattern)
        if action is None:
            raise Mishap(f"unknown pattern {pattern.to_text()!r}", pattern, self.stack)
        if self._trace_enabled:
            self._record(f"{pattern.to_text()} -> {action.name}")
        try:
            action.func(self)
        except Mishap as exc:
            if exc.pattern is None:
                exc.pattern = pattern
            raise
        if self._trace_enabled:
            self._record(f"  stack: {self.stack_text()}")

    def execute(
        self,
        patterns: Iterable[Pattern],
        constants: Iterable[object] | None = None,
        functions: Iterable[object] | None = None,
    ) -> list[object]:
        """Run a program with an instruction pointer and variable slots."""

        program = list(patterns)
        if constants is None:
            constants = getattr(patterns, "constants", None)
        self.constants = list(constants or ())
        self.functions = list(functions or [])
        self.variables = {}
        self.pc = 0
        self.halted = False
        self.steps = 0
        self.return_value = None
        self.handlers = []
        self._run_loop(program)
        return self.stack

    def _run_loop(self, program: list[Pattern]) -> None:
        """Instruction loop shared by the top level and function calls.

        Keeping the Mishap -> handler routing here is what makes ``try`` work
        inside a function body, not only at module level.

        The hot path is inlined instead of calling ``step()``: this loop runs
        once per stroke, and a method call plus per-step bookkeeping was
        measurably more expensive than the work of the actions themselves.
        """

        registry = self.registry
        stack_push = self.stack.append
        max_steps = self.max_steps
        trace = self._trace_enabled
        steps = self.steps
        while 0 <= self.pc < len(program) and not self.halted:
            current = self.pc
            self.pc = current + 1
            pattern = program[current]
            steps += 1
            if steps > max_steps:
                self.steps = steps
                raise self.mishap(f"step limit {max_steps} exceeded")
            try:
                number = pattern.number_value()
                if number is not None:
                    stack_push(number)
                    if trace:
                        self._record(f"{pattern.to_text()} -> number {format_iota(number)}")
                    continue
                action = registry.get((pattern.start, pattern.angles))
                if action is None:
                    action = self.find_action(pattern)
                    if action is None:
                        raise Mishap(
                            f"unknown pattern {pattern.to_text()!r}", pattern, self.stack
                        )
                if trace:
                    self._record(f"{pattern.to_text()} -> {action.name}")
                action.func(self)
                if trace:
                    self._record(f"  stack: {self.stack_text()}")
            except Mishap as exc:
                self.steps = steps
                if not self.handlers:
                    raise
                handler = self.handlers.pop()
                depth = int(handler["stack_depth"])
                del self.stack[depth:]
                self.stack.append(str(exc))
                self.pc = int(handler["target"])
        self.steps = steps

    # ------------------------------------------------------------------
    # предкомпилированные блоки (великие узоры и тела функций)
    # ------------------------------------------------------------------
    def _build_ops(self, patterns: Iterable[Pattern]) -> list:
        """Свести узоры к списку операций: число или готовое действие.

        Один узор — одна операция, поэтому индексы прыжков компилятора
        остаются теми же, что и в списке узоров.
        """

        ops: list = []
        for pattern in patterns:
            number = pattern.number_value()
            if number is not None:
                ops.append(number)
                continue
            action = self.find_action(pattern)
            if action is None:
                raise Mishap(
                    f"unknown pattern {pattern.to_text()!r}", pattern, self.stack
                )
            ops.append(action)
        return ops

    def _run_ops(self, ops: list) -> None:
        """Исполнить заранее собранные операции.

        Отличие от ``_run_loop`` только в том, что здесь нет разбора
        узор-строк и поиска по реестру: на каждый штрих приходится одна
        проверка типа и вызов. Прыжки, обработчики mishap и лимит шагов
        работают так же, как в обычном цикле.
        """

        stack_push = self.stack.append
        max_steps = self.max_steps
        trace = self._trace_enabled
        steps = self.steps
        index = 0
        size = len(ops)
        while index < size and not self.halted:
            current = index
            index = current + 1
            self.pc = index
            op = ops[current]
            steps += 1
            if steps > max_steps:
                self.steps = steps
                raise self.mishap(f"step limit {max_steps} exceeded")
            try:
                if isinstance(op, Action):
                    if trace:
                        self._record(f"{op.name}")
                    op.func(self)
                    if trace:
                        self._record(f"  stack: {self.stack_text()}")
                else:
                    stack_push(op)
                    if trace:
                        self._record(f"number {format_iota(op)}")
                if self.pc != index:
                    index = self.pc
            except Mishap as exc:
                self.steps = steps
                if not self.handlers:
                    raise
                handler = self.handlers.pop()
                depth = int(handler["stack_depth"])
                del self.stack[depth:]
                self.stack.append(str(exc))
                self.pc = int(handler["target"])
                index = self.pc
        self.steps = steps

    def run_great(self, block: GreatBlock, args: list[object]) -> object:
        """Выполнить великий узор: тело плюс ячейки-фазы."""

        if len(args) != block.arity:
            raise self.mishap(
                f"{block.name} expects {block.arity} argument(s), got {len(args)}"
            )
        if self.depth >= self.max_depth:
            raise self.mishap("call depth limit exceeded")
        sections = block.ops(self)
        saved_variables = self.variables
        saved_pc = self.pc
        saved_halted = self.halted
        saved_steps = self.steps
        saved_handlers = len(self.handlers)
        self.depth += 1
        try:
            frame = dict(self.variables)
            for slot, value in zip(block.param_slots, args):
                frame[slot] = value
            self.variables = frame
            self.pc = 0
            self.halted = False
            self.steps = 0
            try:
                pre = sections.get("pre")
                if pre is not None:
                    self._run_ops(pre)
                body = sections.get("body")
                repeat = sections.get("repeat")
                guard = sections.get("guard")
                if repeat is not None:
                    count = int(self.require_number(self.pop()))
                    while count > 0 and not self.halted:
                        if body is not None:
                            self._run_ops(body)
                        count -= 1
                elif guard is not None:
                    self._run_ops(guard)
                    taken = _truthy(self.pop()) if self.stack else False
                    if taken:
                        if body is not None:
                            self._run_ops(body)
                    else:
                        other = sections.get("else")
                        if other is not None:
                            self._run_ops(other)
                elif body is not None:
                    self._run_ops(body)
            except Mishap as exc:
                handler = sections.get("catch")
                if handler is None:
                    raise
                self.stack.append(str(exc))
                self._run_ops(handler)
            finally:
                always = sections.get("finally")
                if always is not None:
                    self._run_ops(always)
            return self.return_value
        finally:
            self.depth -= 1
            self.variables = saved_variables
            self.pc = saved_pc
            self.halted = saved_halted
            self.steps = saved_steps
            del self.handlers[saved_handlers:]

    def invoke(
        self,
        callee: object,
        args: list[object],
        kwargs: dict[str, object] | None = None,
    ) -> object:
        kwargs = kwargs or {}
        # Класс — это словарь с __name__. Вызов создаёт экземпляр.
        if isinstance(callee, dict) and "__name__" in callee:
            return self.instantiate(callee, args, kwargs)
        if isinstance(callee, BoundMethod):
            return self.invoke(callee.function, [callee.owner, *args], kwargs)
        if isinstance(callee, GreatBlock):
            return self.run_great(callee, args)
        if isinstance(callee, HexFunction):
            if kwargs:
                # Bind keyword arguments by parameter name (used by **kwargs).
                names = list(getattr(callee, "param_names", ()) or ())
                if not names:
                    raise self.mishap(f"{callee.name} does not accept keyword arguments")
                slots = list(callee.param_slots)
                bound: dict[int, object] = {}
                for name, value in kwargs.items():
                    if name not in names:
                        raise self.mishap(f"{callee.name} has no parameter {name!r}")
                    bound[slots[names.index(name)]] = value
                ordered: list[object] = []
                for position in range(len(names)):
                    if position < len(args):
                        ordered.append(args[position])
                    elif slots[position] in bound:
                        ordered.append(bound[slots[position]])
                    elif callee.min_arity is not None and position >= callee.min_arity:
                        # Optional parameter: let the prologue apply its default.
                        ordered.append(None)
                    else:
                        raise self.mishap(
                            f"{callee.name} is missing a value for {names[position]!r}"
                        )
                args = ordered
            star_slot = getattr(callee, "star_slot", None)
            star_value: list[object] | None = None
            if star_slot is not None:
                # *args: недостающие объявленные параметры получают null,
                # всё сверх arity приходит одним списком.
                if len(args) < (callee.min_arity or 0):
                    raise self.mishap(
                        f"{callee.name} expects at least {callee.min_arity} argument(s), "
                        f"got {len(args)}"
                    )
                star_value = list(args[callee.arity:])
                declared = list(args[: callee.arity])
                declared += [None] * (callee.arity - len(declared))
                args = declared
            elif len(args) != callee.arity:
                minimum = callee.arity if callee.min_arity is None else callee.min_arity
                if minimum <= len(args) < callee.arity:
                    # Trailing parameters with defaults arrive as null and the
                    # function prologue replaces them.
                    args = list(args) + [None] * (callee.arity - len(args))
                else:
                    raise self.mishap(
                        f"{callee.name} expects {callee.arity} argument(s), got {len(args)}"
                    )
            if self.depth >= self.max_depth:
                raise self.mishap("call depth limit exceeded")
            saved_variables = self.variables
            saved_pc = self.pc
            saved_halted = self.halted
            saved_steps = self.steps
            saved_handlers = len(self.handlers)
            self.depth += 1
            try:
                # Keep global slots visible, then bind parameters to their
                # dedicated slots. Arguments are not assumed to start at 0.
                frame = dict(self.variables)
                for slot, value in zip(callee.param_slots, args):
                    frame[slot] = value
                if star_slot is not None:
                    frame[star_slot] = star_value or []
                self.variables = frame
                self.pc = 0
                self.halted = False
                self.steps = 0
                code = getattr(callee, "ops", None)
                if code is None or code[0] is not self.registry:
                    code = (self.registry, self._build_ops(callee.patterns))
                    try:
                        callee.ops = code
                    except AttributeError:  # замороженный объект — не кешируем
                        pass
                self._run_ops(code[1])
                return self.return_value
            finally:
                self.depth -= 1
                self.variables = saved_variables
                self.pc = saved_pc
                self.halted = saved_halted
                self.steps = saved_steps
                del self.handlers[saved_handlers:]
        if callable(callee):
            # Numbers are doubles in the VM. Python APIs such as int(), range(),
            # os.kill() and list indexing need whole numbers, so normalise
            # integral floats before every call.
            converted = [
                int(value)
                if isinstance(value, float) and value.is_integer()
                else value
                for value in args
            ]
            # Аргументы-словари тоже нормализуем: {"num_ctx": 8192} должен
            # уйти в json.dumps как int, иначе внешний API отвергает запрос.
            converted = [_whole_deep(value) for value in converted]
            try:
                return callee(*converted, **kwargs)
            except Exception as exc:  # Python builtins raise many types
                raise self.mishap(f"call failed: {exc}") from exc
        raise self.mishap(f"{_type_name(callee)} is not callable")

    def instantiate(
        self,
        cls: dict,
        args: list[object],
        kwargs: dict[str, object],
    ) -> dict:
        """Создать экземпляр класса-словаря и вызвать __init__.

        Экземпляр — обычный словарь: методы копируются из класса, поэтому
        ``obj.method()`` работает через тот же механизм атрибутов.
        """
        instance: dict[str, object] = {}
        # Сначала методы всех баз (в порядке MRO), затем свои: так
        # переопределение в дочернем классе побеждает.
        for base in cls.get("__bases__", []):
            if isinstance(base, dict):
                for key, value in base.items():
                    if key.startswith("__"):
                        continue
                    instance.setdefault(key, value)
        for key, value in cls.items():
            if key.startswith("__"):
                continue
            instance[key] = value
        instance["__class__"] = cls
        initializer = cls.get("__init__")
        if initializer is not None:
            self.invoke(initializer, [instance, *args], kwargs)
        elif args or kwargs:
            raise self.mishap(
                f"{cls.get('__name__', 'class')}() takes no arguments "
                f"({len(args)} given)"
            )
        return instance

    def run(self, patterns: Iterable[Pattern]) -> list[object]:
        return self.execute(patterns)

    def run_source(self, source: str) -> list[object]:
        return self.run(parse_source(source))

    def jump(self, target: int) -> None:
        if target < 0:
            raise self.mishap(f"invalid jump target {target}")
        self.pc = target

    def halt(self) -> None:
        self.halted = True

    def _record(self, line: str) -> None:
        if self._trace_enabled:
            self.trace.append(line)

    def set_trace(self, enabled: bool) -> None:
        self._trace_enabled = enabled

    def stack_text(self) -> str:
        return "[" + ", ".join(format_iota(value) for value in self.stack) + "]"


class Program(list):
    """Список узоров программы плюс константы из ``@great``.

    Остаётся обычным списком, поэтому весь старый код продолжает работать:
    ``Interpreter.execute`` сам забирает ``constants`` из атрибута.
    """

    __slots__ = ("constants", "greats")

    def __init__(
        self,
        patterns=(),
        constants=(),
        greats: dict[str, tuple[int, int]] | None = None,
    ) -> None:
        super().__init__(patterns)
        self.constants = list(constants)
        self.greats = dict(greats or {})


def _strip_comment(raw: str) -> str:
    """Убрать ``#`` и ``//``, не трогая ``//`` перед цифрой (целое деление)."""

    line = raw.split("#", 1)[0]
    index = line.find("//")
    while index != -1:
        after = line[index + 2:index + 3]
        if not after.isdigit():
            return line[:index]
        index = line.find("//", index + 1)
    return line


def _number_pattern(value: int) -> Pattern:
    """Узор, который кладёт на стек заданное целое число."""

    plan = _integer_plan_cached(int(value))
    if plan is None:
        raise PatternError(f"cannot encode number {value} as a pattern")
    return Pattern("south_east", NUMBER_POSITIVE_BASE + plan)


def parse_source(source: str) -> Program:
    """Parse one pattern per line, plus ``@great`` blocks.

    Comments: ``#`` anywhere, ``//`` anywhere (unless followed by a digit,
    which is floor division in ``.hl``), ``--`` or ``;`` as a whole-line
    separator. Empty lines are skipped.

    Директивы:

    * ``@great <name> [arity]`` — начать великий узор;
    * имя ячейки (``center``, ``east``, ``north_east``, ``north_west``,
      ``west``, ``south_west``, ``south_east``) — выбрать, куда рисовать
      следующие узоры;
    * ``@end`` — закончить великий узор;
    * ``@call <name>`` — вызвать великий узор (аргументы уже на стеке).

    A UTF-8 BOM is stripped first: files created by Notepad or PowerShell
    start with ``\\ufeff``, and without this the first pattern was rejected
    with "unknown start direction".
    """

    if source.startswith("\ufeff"):
        source = source[1:]

    patterns: list[Pattern] = []
    constants: list[object] = []
    greats: dict[str, tuple[int, int]] = {}
    block: tuple[str, int] | None = None
    block_line = 0
    cells: dict[str, list[Pattern]] = {}
    slot: str | None = None

    def add_pattern(chunk: str, line_number: int, where: str | None = None) -> None:
        try:
            pattern = Pattern.from_text(chunk)
        except PatternError as exc:
            raise PatternError(f"line {line_number}: {exc}") from exc
        if where is None:
            patterns.append(pattern)
        else:
            cells[where].append(pattern)

    def close_block(line_number: int) -> None:
        nonlocal block, cells, slot
        if block is None:
            raise PatternError(f"line {line_number}: @end without @great")
        name, arity = block
        try:
            great = GreatBlock(name, arity, cells)
        except GreatBlockError as exc:
            raise PatternError(f"line {block_line}: {exc}") from exc
        constants.append(great)
        greats[name] = (len(constants) - 1, arity)
        block = None
        cells = {}
        slot = None

    for line_number, raw in enumerate(source.splitlines(), 1):
        line = _strip_comment(raw)
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue

        if stripped.startswith("@"):
            parts = stripped.split()
            directive = parts[0].lower()
            if directive == "@great":
                if block is not None:
                    raise PatternError(
                        f"line {line_number}: nested @great is not allowed"
                    )
                if len(parts) < 2:
                    raise PatternError(f"line {line_number}: @great needs a name")
                arity = 0
                if len(parts) >= 3:
                    try:
                        arity = int(parts[2])
                    except ValueError as exc:
                        raise PatternError(
                            f"line {line_number}: arity must be an integer"
                        ) from exc
                block = (parts[1], arity)
                block_line = line_number
                cells = {}
                slot = None
                continue
            if directive == "@end":
                close_block(line_number)
                continue
            if directive == "@call":
                if len(parts) < 2:
                    raise PatternError(f"line {line_number}: @call needs a name")
                name = parts[1]
                if name not in greats:
                    raise PatternError(
                        f"line {line_number}: unknown great pattern {name!r}"
                    )
                index, arity = greats[name]
                if len(parts) >= 3:
                    try:
                        wanted = int(parts[2])
                    except ValueError as exc:
                        raise PatternError(
                            f"line {line_number}: arity must be an integer"
                        ) from exc
                    if wanted != arity:
                        raise PatternError(
                            f"line {line_number}: {name} is drawn for {arity} "
                            f"argument(s), not {wanted}"
                        )
                patterns.append(_number_pattern(index))
                patterns.append(_number_pattern(arity))
                patterns.append(Pattern("north_east", "qqeq"))
                continue
            raise PatternError(
                f"line {line_number}: unknown directive {parts[0]!r}; "
                "expected @great, @end or @call"
            )

        if block is not None:
            lowered = stripped.lower()
            if lowered in SLOTS:
                if lowered in cells:
                    raise PatternError(
                        f"line {line_number}: cell {lowered!r} is drawn twice"
                    )
                cells[lowered] = []
                slot = lowered
                continue
            if slot is None:
                raise PatternError(
                    f"line {line_number}: pattern outside a cell; start with "
                    f"one of {', '.join(SLOTS)}"
                )
            for chunk in line.split(";"):
                chunk = chunk.strip()
                if chunk:
                    add_pattern(chunk, line_number, slot)
            continue

        for chunk in line.split(";"):
            chunk = chunk.strip()
            if chunk:
                add_pattern(chunk, line_number)

    if block is not None:
        raise PatternError(f"line {block_line}: @great without @end")
    return Program(patterns, constants, greats)
