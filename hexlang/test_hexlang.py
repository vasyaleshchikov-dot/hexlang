from __future__ import annotations

import unittest

from hexlang.highlevel import CompileError, compile_and_run, compile_source
from hexlang.iota import format_iota
from hexlang.pattern import Pattern, PatternError
from hexlang.render import render_svg
from hexlang.runtime import Interpreter, Mishap, parse_source


class PatternTests(unittest.TestCase):
    def test_number_examples_from_docs(self) -> None:
        cases = {
            "south_east aqaaq": 5,
            "south_east aqaae": 10,
            "south_west aqaaqww": 7,
            "north_east deddwqea": -32,
            "south_east aqaaqdww": 4.5,
            "south_east aqaa": 0,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                pattern = Pattern.from_text(text)
                self.assertAlmostEqual(pattern.number_value(), expected)

    def test_number_literal_roundtrip(self) -> None:
        for value in [0, 1, 5, 7, 10, 32, 42, -32, 4.5, 0.25, 3.75]:
            with self.subTest(value=value):
                pattern = Pattern.number_literal(value)
                self.assertAlmostEqual(pattern.number_value(), float(value))

    def test_number_literal_rejects_thirds(self) -> None:
        with self.assertRaises(ValueError):
            Pattern.number_literal("0.333")

    def test_points(self) -> None:
        self.assertEqual(len(Pattern("east", "").points()), 2)
        self.assertEqual(len(Pattern("east", "ww").points()), 4)
        self.assertEqual(Pattern("east", "ww").strokes, 3)

    def test_ascii_has_endpoints(self) -> None:
        art = Pattern("east", "ww").to_ascii()
        self.assertIn("@", art)
        self.assertIn("#", art)
        self.assertIn("*", art)

    def test_svg(self) -> None:
        svg = Pattern("east", "ww").to_svg()
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("polyline", svg)

    def test_combined_svg(self) -> None:
        svg = render_svg([Pattern("east", "w"), Pattern("north_east", "qaq")])
        self.assertIn("<svg", svg)
        self.assertEqual(svg.count("polyline"), 2)


class RuntimeTests(unittest.TestCase):
    def test_add_and_print(self) -> None:
        output: list[str] = []
        interpreter = Interpreter(output=output.append)
        interpreter.run_source(
            "\n".join(
                [
                    "south_east aqaaww",  # 2
                    "south_east aqaawww",  # 3
                    "north_east waaw",  # add
                    "north_east de",  # print
                ]
            )
        )
        self.assertEqual(output, ["5"])
        self.assertEqual(interpreter.stack, [])

    def test_stack_ops(self) -> None:
        output: list[str] = []
        interpreter = Interpreter(output=output.append)
        interpreter.run_source(
            "\n".join(
                [
                    "south_east aqaaq",  # 5
                    "east aadaa",  # dup
                    "north_east waaw",  # add
                    "north_east de",  # print
                ]
            )
        )
        self.assertEqual(output, ["10"])

    def test_rotation_is_irrelevant(self) -> None:
        output: list[str] = []
        interpreter = Interpreter(output=output.append)
        interpreter.run_source(
            "\n".join(
                [
                    "south_east aqaaww",
                    "south_east aqaawww",
                    "west waaw",  # same angles as add, rotated start
                    "north_east de",
                ]
            )
        )
        self.assertEqual(output, ["5"])

    def test_unknown_pattern(self) -> None:
        interpreter = Interpreter()
        with self.assertRaises(Mishap):
            interpreter.run([Pattern("east", "dddddddd")])

    def test_not_enough_iotas(self) -> None:
        interpreter = Interpreter()
        with self.assertRaises(Mishap):
            interpreter.run([Pattern("north_east", "waaw")])

    def test_parse_comments_and_semicolons(self) -> None:
        patterns = parse_source(
            "# comment\nsouth_east aqaaq ; north_east de\n// another\n"
        )
        self.assertEqual(len(patterns), 2)
        self.assertEqual(patterns[0].angles, "aqaaq")

    def test_format_iota(self) -> None:
        self.assertEqual(format_iota(5.0), "5")
        self.assertEqual(format_iota(4.5), "4.5")
        self.assertEqual(format_iota(None), "Null")
        self.assertEqual(format_iota([1.0, True, None]), "[1, True, Null]")

    def test_pattern_error(self) -> None:
        with self.assertRaises(PatternError):
            Pattern.from_text("east xyz")


class HighLevelTests(unittest.TestCase):
    def test_compile_arithmetic(self) -> None:
        output: list[str] = []
        stack, _ = compile_and_run("print(2 + 3);", output=output.append)
        self.assertEqual(output, ["5"])
        self.assertEqual(stack, [])

    def test_variables(self) -> None:
        output: list[str] = []
        compile_and_run(
            "let x = 10; let y = x * 2; print(y);",
            output=output.append,
        )
        self.assertEqual(output, ["20"])

    def test_if_else(self) -> None:
        output: list[str] = []
        compile_and_run(
            "let x = 4; if x > 3 { print(1); } else { print(0); }",
            output=output.append,
        )
        self.assertEqual(output, ["1"])

        output = []
        compile_and_run(
            "let x = 2; if x > 3 { print(1); } else { print(0); }",
            output=output.append,
        )
        self.assertEqual(output, ["0"])

    def test_while(self) -> None:
        output: list[str] = []
        compile_and_run(
            "let i = 0; while i < 3 { print(i); i = i + 1; }",
            output=output.append,
        )
        self.assertEqual(output, ["0", "1", "2"])

    def test_python_like_example(self) -> None:
        source = (
            "let x = 2 + 3;\n"
            "print(x);\n"
            "let y = x * 4;\n"
            "print(y);\n"
            "if y > 15 { print(1); } else { print(0); }\n"
            "let i = 0;\n"
            "while i < 3 { print(i); i = i + 1; }\n"
        )
        output: list[str] = []
        compile_and_run(source, output=output.append)
        self.assertEqual(output, ["5", "20", "1", "0", "1", "2"])

    def test_compile_error(self) -> None:
        with self.assertRaises(CompileError):
            compile_source("let = 3;")

    def test_strings_and_lists(self) -> None:
        output: list[str] = []
        compile_and_run(
            'let name = "hex"; let items = [1, 2, 3]; print(name); print(items);',
            output=output.append,
        )
        self.assertEqual(output, ["hex", "[1, 2, 3]"])

    def test_function(self) -> None:
        output: list[str] = []
        compile_and_run(
            "def double(n) { return n * 2; } print(double(21));",
            output=output.append,
        )
        self.assertEqual(output, ["42"])

    def test_for_loop(self) -> None:
        output: list[str] = []
        compile_and_run(
            "let items = [1, 2, 3]; for item in items { print(item); }",
            output=output.append,
        )
        self.assertEqual(output, ["1", "2", "3"])

    def test_index_and_attribute(self) -> None:
        output: list[str] = []
        compile_and_run(
            'let items = [10, 20]; print(items[1]); print("abc".upper());',
            output=output.append,
        )
        self.assertEqual(output, ["20", "ABC"])

    def test_import_json(self) -> None:
        output: list[str] = []
        compile_and_run(
            'import json; let data = json.loads("{\\"a\\": 5}"); print(data["a"]);',
            output=output.append,
        )
        self.assertEqual(output, ["5"])

    def test_recursive_function(self) -> None:
        output: list[str] = []
        source = (
            "def fact(n) { if n <= 1 { return 1; } return n * fact(n - 1); }"
            " print(fact(5));"
        )
        compile_and_run(source, output=output.append)
        self.assertEqual(output, ["120"])

    def test_short_circuit_and(self) -> None:
        output: list[str] = []
        compile_and_run(
            'let items = []; if items and items[0] == 1 { print("bad"); } else { print("ok"); }',
            output=output.append,
        )
        self.assertEqual(output, ["ok"])

    def test_try_catch(self) -> None:
        output: list[str] = []
        compile_and_run(
            'try { raise "boom"; } catch err { print("caught"); }',
            output=output.append,
        )
        self.assertEqual(output, ["caught"])

    def test_slice_and_dict_mutation(self) -> None:
        output: list[str] = []
        compile_and_run(
            'let s = "abcdef"; print(s[1:4]); let d = {"a": 1}; d["b"] = 2; print(d["b"]);',
            output=output.append,
        )
        self.assertEqual(output, ["bcd", "2"])

    def test_while_break(self) -> None:
        output: list[str] = []
        compile_and_run(
            "let i = 0; while i < 9 { i = i + 1; if i == 3 { break; } print(i); }",
            output=output.append,
        )
        self.assertEqual(output, ["1", "2"])

    def test_parse_ported_source(self) -> None:
        source = (
            "from __future__ import annotations as annotations;\n"
            "import json;\n"
            "def main() {\n"
            "  let data = [1, 2, 3];\n"
            "  print([x for x in data if x > 1]);\n"
            "}\n"
            "if __name__ == \"__main__\" { main(); }\n"
        )
        output: list[str] = []
        compile_and_run(source, output=output.append)
        self.assertEqual(output, ["[2, 3]"])


class PortTests(unittest.TestCase):
    def test_port_status_pilot(self) -> None:
        from hexlang.port import convert_source

        source = (
            "from __future__ import annotations\n"
            "import json\n"
            "from pathlib import Path\n"
            "def main():\n"
            "    data = [1, 2, 3]\n"
            "    for item in data:\n"
            "        if item > 1:\n"
            "            print(item)\n"
            "if __name__ == '__main__':\n"
            "    main()\n"
        )
        converted = convert_source(source, "sample.py")
        output: list[str] = []
        compile_and_run(converted, output=output.append)
        self.assertEqual(output, ["2", "3"])
        self.assertIn("def main()", converted)
        self.assertIn("for item in data", converted)


if __name__ == "__main__":
    unittest.main()
