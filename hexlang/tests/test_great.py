"""Тесты великих узоров (great patterns).

Запуск:  python -m unittest hexlang.tests.test_great -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from hexlang.great import GreatBlock, GreatBlockError, PHASES
from hexlang.pattern import NUMBER_POSITIVE_BASE, Pattern, PatternError
from hexlang.runtime import Interpreter, Mishap, parse_source


def number(value: int) -> str:
    """Узорное представление целого числа (в стиле .hex)."""

    from hexlang.pattern import _integer_plan_cached

    plan = _integer_plan_cached(value)
    return f"south_east {NUMBER_POSITIVE_BASE}{plan or ''}"


LITERAL_0 = number(0)
LITERAL_1 = number(1)
LITERAL_2 = number(2)
LITERAL_3 = number(3)


def run(source: str) -> list:
    out: list = []
    interpreter = Interpreter(output=out.append, max_steps=5_000_000)
    interpreter.execute(parse_source(source))
    return out


class GreatBasics(unittest.TestCase):
    def test_center_only(self):
        """Блок без соседних ячеек — обычная функция."""
        source = f"""
        @great hello 0
          center
            {number(72)}
            north_east www
            north_east de
        @end
        @call hello
        """
        self.assertEqual(run(source), ["H"])

    def test_arguments(self):
        """Параметры приходят в слоты 0..arity-1."""
        source = f"""
        @great addp 2
          center
            {LITERAL_0}
            north_east we
            {LITERAL_1}
            north_east we
            north_east waaw
            north_east de
        @end
        {LITERAL_1}
        {LITERAL_3}
        @call addp
        """
        self.assertEqual(run(source), ["4"])

    def test_block_is_constant(self):
        program = parse_source(
            f"@great f 0\n  center\n    {LITERAL_1}\n@end\n@call f\n"
        )
        self.assertIsInstance(program.constants[0], GreatBlock)
        self.assertEqual(program.greats["f"], (0, 0))

    def test_number_is_pushed_as_result(self):
        """Invoke Great кладёт результат блока на стек (null без Return)."""
        program = parse_source(f"@great f 0\n  center\n    {LITERAL_1}\n@end\n@call f\n")
        interpreter = Interpreter(output=lambda line: None)
        stack = interpreter.execute(program)
        self.assertEqual(stack[0], 1)
        self.assertIsNone(stack[-1])

    def test_return_value(self):
        program = parse_source(
            f"@great f 0\n  center\n    {number(7)}\n    north_east qew\n@end\n@call f\n"
        )
        interpreter = Interpreter(output=lambda line: None)
        stack = interpreter.execute(program)
        self.assertEqual(stack[-1], 7)


class GreatPhases(unittest.TestCase):
    def test_guard_true_runs_body(self):
        source = f"""
        @great pick 0
          north_east
            {LITERAL_1}
          center
            {LITERAL_1}
            north_east de
          south_west
            {LITERAL_2}
            north_east de
        @end
        @call pick
        """
        self.assertEqual(run(source), ["1"])

    def test_guard_false_runs_else(self):
        source = f"""
        @great pick 0
          north_east
            {LITERAL_0}
          center
            {LITERAL_1}
            north_east de
          south_west
            {LITERAL_2}
            north_east de
        @end
        @call pick
        """
        self.assertEqual(run(source), ["2"])

    def test_pre_runs_before_body(self):
        """east — подготовка: кладёт значение, тело его использует."""
        source = f"""
        @great pre 0
          east
            {LITERAL_2}
          center
            north_east de
        @end
        @call pre
        """
        self.assertEqual(run(source), ["2"])

    def test_repeat_flag(self):
        """Пустая ячейка west — флаг «повторить тело N раз»."""
        source = f"""
        @great rep 0
          center
            {number(15)}
            north_east de
          west
        @end
        {LITERAL_3}
        @call rep
        """
        self.assertEqual(run(source), ["15", "15", "15"])

    def test_catch_receives_message(self):
        source = f"""
        @great bad 0
          center
            {LITERAL_1}
            {LITERAL_0}
            north_east wdedw
          south_east
            north_east de
        @end
        @call bad
        """
        self.assertEqual(run(source), ["division by zero"])

    def test_catch_runs_once_and_finally_always(self):
        source = f"""
        @great bad 0
          center
            {LITERAL_1}
            {LITERAL_0}
            north_east wdedw
          south_east
            north_east de
          north_west
            {number(9)}
            north_east de
        @end
        @call bad
        """
        self.assertEqual(run(source), ["division by zero", "9"])

    def test_finally_on_success(self):
        source = f"""
        @great ok 0
          center
            {LITERAL_1}
            north_east de
          north_west
            {number(9)}
            north_east de
        @end
        @call ok
        """
        self.assertEqual(run(source), ["1", "9"])

    def test_mishap_without_catch_propagates(self):
        source = f"""
        @great bad 0
          center
            {LITERAL_1}
            {LITERAL_0}
            north_east wdedw
        @end
        @call bad
        """
        with self.assertRaises(Mishap):
            run(source)


class GreatOps(unittest.TestCase):
    def test_ops_are_cached_after_call(self):
        program = parse_source(f"@great f 0\n  center\n    {LITERAL_1}\n@end\n@call f\n")
        block = program.constants[0]
        interpreter = Interpreter(output=lambda line: None)
        interpreter.execute(program)
        cache = block._ops
        self.assertIsInstance(cache, tuple)
        self.assertIs(cache[0], interpreter.registry)
        sections = block.ops(interpreter)
        self.assertIs(sections, cache[1])
        self.assertEqual(len(sections["body"]), 1)
        self.assertIsInstance(sections["body"][0], float)

    def test_ops_have_actions_not_patterns(self):
        source = f"""
        @great f 0
          center
            {LITERAL_1}
            north_east de
        @end
        @call f
        """
        program = parse_source(source)
        block = program.constants[0]
        interpreter = Interpreter(output=lambda line: None)
        interpreter.execute(program)
        body = block.ops(interpreter)["body"]
        self.assertEqual(len(body), 2)
        self.assertFalse(any(isinstance(item, Pattern) for item in body))

    def test_function_body_uses_ops(self):
        from hexlang.highlevel import compile_source

        compiled = compile_source("def f(x) {\n    return x + 1\n}\nprint(f(1))\n")
        out: list = []
        interpreter = Interpreter(output=out.append)
        interpreter.execute(
            compiled.patterns,
            constants=compiled.constants,
            functions=compiled.functions,
        )
        functions = list(compiled.functions)
        self.assertTrue(any(fn.ops is not None for fn in functions))
        self.assertEqual(out, ["2"])


class GreatErrors(unittest.TestCase):
    def test_end_without_great(self):
        with self.assertRaises(PatternError):
            parse_source("@end\n")

    def test_missing_end(self):
        with self.assertRaises(PatternError):
            parse_source(f"@great f 0\n  center\n    {LITERAL_1}\n")

    def test_missing_center(self):
        with self.assertRaises(PatternError):
            parse_source(f"@great f 0\n  east\n    {LITERAL_1}\n@end\n")

    def test_duplicate_cell(self):
        with self.assertRaises(PatternError):
            parse_source(
                f"@great f 0\n  center\n    {LITERAL_1}\n  center\n    {LITERAL_2}\n@end\n"
            )

    def test_pattern_before_cell(self):
        with self.assertRaises(PatternError):
            parse_source(f"@great f 0\n  {LITERAL_1}\n@end\n")

    def test_unknown_directive(self):
        with self.assertRaises(PatternError):
            parse_source("@wat\n")

    def test_unknown_call(self):
        with self.assertRaises(PatternError):
            parse_source("@call nope\n")

    def test_call_arity_mismatch(self):
        source = f"@great f 1\n  center\n    {LITERAL_1}\n@end\n@call f 2\n"
        with self.assertRaises(PatternError):
            parse_source(source)

    def test_nested_great(self):
        with self.assertRaises(PatternError):
            parse_source(f"@great f 0\n  center\n    {LITERAL_1}\n  @great g 0\n")

    def test_bad_arity_value(self):
        with self.assertRaises(PatternError):
            parse_source("@great f two\n  center\n")

    def test_block_without_body_raises(self):
        with self.assertRaises(GreatBlockError):
            GreatBlock("f", 0, {"east": [Pattern("north_east", "de")]})


class GreatLayout(unittest.TestCase):
    def test_all_slots_present(self):
        self.assertEqual(
            set(PHASES),
            {
                "east",
                "north_east",
                "center",
                "south_west",
                "south_east",
                "north_west",
                "west",
            },
        )

    def test_description(self):
        program = parse_source(
            f"@great f 0\n  center\n    {LITERAL_1}\n  west\n@end\n@call f\n"
        )
        text = program.constants[0].description()
        self.assertIn("тело=1", text)
        self.assertIn("повтор тела", text)


if __name__ == "__main__":
    unittest.main()
