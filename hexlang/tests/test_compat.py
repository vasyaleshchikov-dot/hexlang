"""Тесты возможностей, которых раньше не было (Python-совместимость).

Каждый тест — маленькая программа на hexlang. Вывод print приходит
строками (как в консоли), поэтому сравниваем со строками.

Запуск:  python -m unittest hexlang.test_compat -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hexlang.highlevel import compile_source
from hexlang.runtime import Interpreter


def run(source: str) -> list:
    out: list = []
    compiled = compile_source(source)
    Interpreter(output=out.append, max_steps=50_000_000).execute(
        compiled.patterns, constants=compiled.constants, functions=compiled.functions
    )
    return out


class UnicodeStrings(unittest.TestCase):
    def test_len_counts_characters(self):
        self.assertEqual(run('print(len("динозавр"));'), ["8"])

    def test_slice_does_not_split_bytes(self):
        self.assertEqual(run('let s = "динозавр"; print(s[0:4]);'), ["дино"])

    def test_upper_keeps_cyrillic(self):
        self.assertEqual(run('print("динозавр".upper());'), ["ДИНОЗАВР"])

    def test_escapes_still_work(self):
        self.assertEqual(run('print(len("a\\nb"));'), ["3"])

    def test_mixed_text_and_ascii(self):
        self.assertEqual(run('print(len("abc динозавр"));'), ["12"])


class FStrings(unittest.TestCase):
    def test_bare_expression(self):
        self.assertEqual(run('let x = 2; print(f"{x}");'), ["2"])

    def test_literal_and_value(self):
        self.assertEqual(run('let x = 2; print(f"значение {x}");'), ["значение 2"])

    def test_format_spec_width(self):
        self.assertEqual(run('let n = 3; print(f"[{n:05d}]");'), ["[00003]"])

    def test_format_spec_float(self):
        self.assertEqual(run('let n = 3; print(f"{n:.2f}");'), ["3.00"])

    def test_double_braces_are_literal(self):
        self.assertEqual(run('print(f"{{x}}");'), ["{x}"])

    def test_expression_inside(self):
        self.assertEqual(run('let a = 2; print(f"{a + 1}");'), ["3"])

    def test_whole_number_has_no_dot_zero(self):
        self.assertEqual(run('let n = 8192; print(f"{n}");'), ["8192"])


class Operators(unittest.TestCase):
    def test_floor_division(self):
        self.assertEqual(run("print(7 // 2);"), ["3"])

    def test_floor_division_negative(self):
        self.assertEqual(run("print(-7 // 2);"), ["-4"])

    def test_string_repeat(self):
        self.assertEqual(run('print(len("ab" * 3));'), ["6"])

    def test_list_repeat(self):
        self.assertEqual(run("print(len([1] * 4));"), ["4"])

    def test_percent_formatting(self):
        self.assertEqual(run('print("%s-%s" % ("a", "b"));'), ["a-b"])

    def test_modulo_still_numeric(self):
        self.assertEqual(run("print(10 % 3);"), ["1"])

    def test_power(self):
        self.assertEqual(run("print(2 ** 10);"), ["1024"])


class Numbers(unittest.TestCase):
    def test_integer_literals_stay_int(self):
        self.assertEqual(run("let x = 8192; print(type(x));"), ["<class 'int'>"])

    def test_float_literals_stay_float(self):
        self.assertEqual(run("print(0.85);"), ["0.85"])

    def test_json_dumps_keeps_int(self):
        self.assertEqual(
            run('let json = pyimport("json"); print(json.dumps({"n": 8192}));'),
            ['{"n": 8192}'],
        )

    def test_large_integer(self):
        self.assertEqual(run("print(2 ** 64);"), ["18446744073709551616"])


class NumberPatterns(unittest.TestCase):
    def test_pattern_roundtrip(self):
        from hexlang.pattern import Pattern

        for value in (0, 1, 7, 99, 1000, 8192, 131072, -5):
            pattern = Pattern.number_literal(value)
            self.assertEqual(pattern.number_value(), value, value)

    def test_pattern_is_compact(self):
        from hexlang.pattern import Pattern

        # Раньше 8192 занимал 825 символов; теперь обязан быть короче 40.
        self.assertLess(len(Pattern.number_literal(8192).angles), 40)
        self.assertLess(len(Pattern.number_literal(131072).angles), 40)

    def test_pattern_is_cached(self):
        from hexlang.pattern import Pattern

        first = Pattern.number_literal(8192)
        second = Pattern.number_literal(8192)
        self.assertEqual(first.angles, second.angles)

    def test_pattern_is_immutable(self):
        from hexlang.pattern import Pattern, PatternError

        pattern = Pattern("south_east", "aqaaw")
        with self.assertRaises(PatternError):
            pattern.angles = "aqaa"  # type: ignore[misc]


class StarArgs(unittest.TestCase):
    def test_varargs_collected(self):
        self.assertEqual(
            run("def f(*args) { return len(args); } print(f(1, 2, 3));"), ["3"]
        )

    def test_varargs_empty(self):
        self.assertEqual(run("def f(*args) { return len(args); } print(f());"), ["0"])

    def test_varargs_with_leading_param(self):
        self.assertEqual(
            run("def f(a, *rest) { return a + len(rest); } print(f(1, 2, 3));"), ["3"]
        )


class SplatCalls(unittest.TestCase):
    def test_double_star_in_call(self):
        self.assertEqual(
            run(
                'let json = pyimport("json"); '
                'let d = {"n": 1}; '
                "print(json.dumps(d, **{}));"
            ),
            ['{"n": 1}'],
        )


class Classes(unittest.TestCase):
    def test_init_and_methods(self):
        source = """
class Point {
    def __init__(self, x, y) {
        self.x = x;
        self.y = y;
    }
    def total(self) {
        return self.x + self.y;
    }
}
let p = Point(2, 3);
print(p.total());
"""
        self.assertEqual(run(source), ["5"])

    def test_state_is_per_instance(self):
        source = """
class Box {
    def __init__(self, v) { self.v = v; }
}
let a = Box(1);
let b = Box(2);
print(a.v + b.v);
"""
        self.assertEqual(run(source), ["3"])

    def test_inheritance_and_override(self):
        source = """
class Base {
    def hello(self) { return "base"; }
    def shared(self) { return 1; }
}
class Child(Base) {
    def hello(self) { return "child"; }
}
let c = Child();
print(c.hello());
print(c.shared());
"""
        self.assertEqual(run(source), ["child", "1"])

    def test_class_attribute(self):
        source = """
class Config {
    host = "localhost";
    port = 8080;
}
let c = Config();
print(c.host);
print(c.port);
"""
        self.assertEqual(run(source), ["localhost", "8080"])

    def test_mutating_state(self):
        source = """
class Counter {
    def __init__(self) { self.n = 0; }
    def bump(self) {
        self.n = self.n + 1;
        return self.n;
    }
}
let c = Counter();
c.bump();
c.bump();
print(c.bump());
"""
        self.assertEqual(run(source), ["3"])

    def test_no_init_takes_no_args(self):
        source = "class Empty { } let e = Empty(); print(1);"
        self.assertEqual(run(source), ["1"])


class Decorators(unittest.TestCase):
    def test_identity_decorator(self):
        source = """
def identity(f) { return f; }
@identity def g() { return 3; }
print(g());
"""
        self.assertEqual(run(source), ["3"])

    def test_decorator_can_wrap(self):
        source = """
def twice(f) {
    return f;
}
@twice
def value() { return 7; }
print(value());
"""
        self.assertEqual(run(source), ["7"])


class Generators(unittest.TestCase):
    def test_yield_collects_values(self):
        source = """
def g() {
    yield 1;
    yield 2;
    yield 3;
}
let xs = g();
print(len(xs));
"""
        self.assertEqual(run(source), ["3"])

    def test_iterating_generator(self):
        source = """
def g() {
    yield 1;
    yield 2;
}
let acc = 0;
for x in g() {
    acc = acc + x;
}
print(acc);
"""
        self.assertEqual(run(source), ["3"])

    def test_generator_with_loop(self):
        source = """
def squares(n) {
    let i = 0;
    while i < n {
        yield i * i;
        i = i + 1;
    }
}
print(squares(4));
"""
        self.assertEqual(run(source), ["[0, 1, 4, 9]"])


class ErrorHandling(unittest.TestCase):
    def test_floor_division_by_zero_is_mishap(self):
        with self.assertRaises(Exception):
            run("print(1 // 0);")

    def test_unknown_pattern_still_reported(self):
        # Синтаксически корректный узор, которого нет в реестре действий.
        from hexlang.runtime import Mishap, parse_source

        patterns = parse_source("north_east wwwwwwwwq")
        with self.assertRaises(Mishap):
            Interpreter().execute(patterns)

    def test_invalid_angle_characters_are_rejected_at_parse(self):
        from hexlang.pattern import PatternError
        from hexlang.runtime import parse_source

        with self.assertRaises(PatternError):
            parse_source("north_east zzzzz")

    def test_bom_is_stripped(self):
        """Файл из Блокнота/PowerShell начинается с BOM — он не должен ломать парсер."""
        from hexlang.runtime import parse_source

        patterns = parse_source("\ufeffsouth_east aqaa\nnorth_east de\n")
        self.assertEqual(len(patterns), 2)
        self.assertEqual(patterns[0].start, "south_east")

    def test_character_glyph(self):
        """В .hex нет строк, поэтому число -> символ делает отдельный узор."""
        from hexlang.runtime import parse_source

        source = "south_east aqaawqeeea\nnorth_east www\nnorth_east de\n"
        out: list[str] = []
        Interpreter(output=out.append).execute(parse_source(source))
        self.assertEqual(out, ["H"])

    def test_concat_strings(self):
        from hexlang.runtime import parse_source

        source = (
            "south_east aqaawqeeea\nnorth_east www\n"
            "south_east aqaaqeeaaw\nnorth_east www\n"
            "north_east wee\nnorth_east de\n"
        )
        out: list[str] = []
        Interpreter(output=out.append).execute(parse_source(source))
        self.assertEqual(out, ["He"])

    def test_hello_world_program(self):
        """Полная программа из файла-примера должна печатать Hello, World!"""
        from pathlib import Path

        from hexlang.runtime import parse_source

        candidate = Path(__file__).resolve().parents[1] / "examples" / "hello_world.hex"
        if not candidate.exists():
            self.skipTest("пример hello_world.hex отсутствует")
        out: list[str] = []
        Interpreter(output=out.append).execute(
            parse_source(candidate.read_text(encoding="utf-8"))
        )
        self.assertEqual(out, ["Hello, World!"])

    def test_calculator_example(self):
        """Калькулятор на узорах: спрашивает числа и считает."""
        from pathlib import Path

        from hexlang.runtime import parse_source

        candidate = Path(__file__).resolve().parents[1] / "examples" / "calculator.hex"
        if not candidate.exists():
            self.skipTest("пример calculator.hex отсутствует")
        program = parse_source(candidate.read_text(encoding="utf-8"))

        def calculate(first: str, second: str, op: str) -> list[str]:
            queue = [first, second, op]
            out: list[str] = []
            interpreter = Interpreter(output=out.append)
            interpreter.input = lambda: queue.pop(0)
            interpreter.execute(program)
            return out

        self.assertEqual(calculate("12", "30", "1"), ["42"])
        self.assertEqual(calculate("12", "30", "2"), ["-18"])
        self.assertEqual(calculate("12", "30", "3"), ["360"])
        self.assertEqual(calculate("84", "2", "4"), ["42"])
        self.assertEqual(calculate("100", "7", "5"), ["2"])
        # Неизвестное действие — ничего не печатает, но и не падает.
        self.assertEqual(calculate("7", "3", "9"), [])

    def test_query_number_reads_value(self):
        from hexlang.runtime import parse_source

        queue = ["12", "30"]
        out: list[str] = []
        interpreter = Interpreter(output=out.append)
        interpreter.input = lambda: queue.pop(0)
        interpreter.execute(
            parse_source("north_east qqq\nnorth_east qqq\nnorth_east waaw\nnorth_east de")
        )
        self.assertEqual(out, ["42"])

    def test_query_number_accepts_comma_and_float(self):
        from hexlang.runtime import parse_source

        queue = ["3,5", "2"]
        out: list[str] = []
        interpreter = Interpreter(output=out.append)
        interpreter.input = lambda: queue.pop(0)
        interpreter.execute(
            parse_source("north_east qqq\nnorth_east qqq\nnorth_east waaw\nnorth_east de")
        )
        self.assertEqual(out, ["5.5"])

    def test_query_number_rejects_text(self):
        from hexlang.runtime import Mishap, parse_source

        interpreter = Interpreter(output=lambda _: None)
        interpreter.input = lambda: "abc"
        with self.assertRaises(Mishap):
            interpreter.execute(parse_source("north_east qqq"))

    def test_query_number_without_input_returns_zero(self):
        """Без человека (EOF) программа не падает, а получает 0."""
        from hexlang.runtime import parse_source

        def eof():
            raise EOFError

        out: list[str] = []
        interpreter = Interpreter(output=out.append)
        interpreter.input = eof
        interpreter.execute(parse_source("north_east qqq\nnorth_east de"))
        self.assertEqual(out, ["0"])

    def test_equality_mixes_int_and_float(self):
        """1 (ввод пользователя) должен равняться 1.0 (число из узора)."""
        from hexlang.runtime import parse_source

        out: list[str] = []
        interpreter = Interpreter(output=out.append)
        interpreter.input = lambda: "1"
        # спросить 1, сравнить с узором-единицей
        interpreter.execute(
            parse_source(
                "north_east qqq\nsouth_east aqaaw\nnorth_east ad\nnorth_east de"
            )
        )
        self.assertEqual(out, ["True"])

    def test_reveal_if_nonzero(self):
        from hexlang.runtime import parse_source

        out: list[str] = []
        Interpreter(output=out.append).execute(
            parse_source(
                "south_east aqaa\nnorth_east eew\n"
                "south_east aqaaweea\nnorth_east eew"
            )
        )
        self.assertEqual(out, ["42"])

    def test_keyword_arguments_keep_names(self):
        """Имя и значение kwargs не должны путаться местами.

        Раньше json.dumps(...) получал indent="2" вместо indent=2, потому
        что стек читался в обратном порядке.
        """

        captured: dict = {}

        def probe(*args, **kwargs):
            captured["args"] = args
            captured["kwargs"] = kwargs
            return 0

        import hexlang.highlevel as H
        from hexlang.highlevel import compile_source

        original = H.BUILTINS.get("probe")
        H.BUILTINS["probe"] = probe
        try:
            compiled = compile_source("probe(1, indent = 2, flag = false);")
            Interpreter(output=lambda _: None).execute(
                compiled.patterns,
                constants=compiled.constants,
                functions=compiled.functions,
            )
        finally:
            if original is None:
                H.BUILTINS.pop("probe", None)
            else:
                H.BUILTINS["probe"] = original

        self.assertEqual(captured["args"], (1,))
        self.assertEqual(captured["kwargs"]["indent"], 2)
        self.assertEqual(captured["kwargs"]["flag"], False)

    def test_crlf_line_endings(self):
        from hexlang.runtime import parse_source

        patterns = parse_source("south_east aqaa\r\nnorth_east de\r\n")
        self.assertEqual(len(patterns), 2)


class NoPatternCollisions(unittest.TestCase):
    """Один узор не должен обслуживать два разных действия.

    Реестр — обычный dict, поэтому повторная регистрация молча затирает
    предыдущее действие. Проверяем исходник ``runtime.py``: каждый вызов
    ``_action(...)`` сканируется как текст, до сборки словаря.
    """

    def _runtime_signatures(self) -> list[tuple[tuple[str, str], str]]:
        import ast
        from pathlib import Path as _Path

        source_path = _Path(__file__).resolve().parents[1] / "runtime.py"
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        found: list[tuple[tuple[str, str], str]] = []
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call):
                    continue
                func = decorator.func
                if not (isinstance(func, ast.Name) and func.id == "_action"):
                    continue
                if len(decorator.args) < 2:
                    continue
                signature = decorator.args[1]
                if not isinstance(signature, ast.Constant) or not isinstance(
                    signature.value, str
                ):
                    continue
                text = signature.value
                start, _, angles = text.partition(":")
                found.append(((start, angles), node.name))
        return found

    def test_runtime_source_has_no_duplicate_patterns(self):
        seen: dict[tuple[str, str], str] = {}
        for key, name in self._runtime_signatures():
            self.assertNotIn(key, seen, f"узор {key} у {name} и у {seen.get(key)}")
            seen[key] = name

    def test_compiler_actions_are_unique(self):
        from hexlang import highlevel as H

        seen: dict[tuple[str, str], str] = {}
        for name in dir(H):
            value = getattr(H, name)
            if (
                name.startswith("_")
                and isinstance(value, tuple)
                and len(value) == 2
                and isinstance(value[1], str)
            ):
                self.assertNotIn(
                    value, seen, f"узор {value} у {name} и у {seen.get(value)}"
                )
                seen[value] = name

    def test_compiler_actions_exist_in_registry(self):
        """Каждый узор, который эмитит компилятор, должен быть в реестре."""

        from hexlang import highlevel as H
        from hexlang.runtime import default_registry

        registry = default_registry()
        missing = []
        for name in dir(H):
            value = getattr(H, name)
            if (
                name.startswith("_")
                and isinstance(value, tuple)
                and len(value) == 2
                and isinstance(value[1], str)
            ):
                if value not in registry:
                    missing.append((name, value))
        self.assertEqual(missing, [], f"нет в реестре: {missing}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
