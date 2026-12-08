"""Тесты «Книги Узоров».

Сборка книги проверяется как артефакт: страница собирается во временную
папку, и тесты смотрят, что в ней нет неразвёрнутых токенов, что все
действия из живого реестра попали в справочник и что якоря уникальны.

Запуск:  python -m unittest hexlang.tests.test_book -v
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from hexlang.book import build
from hexlang.book.build_book import (
    CATEGORIES,
    CHAPTERS,
    expand,
    figure,
    pattern_svg,
    pre,
)
from hexlang.pattern import Pattern
from hexlang.runtime import default_registry


class BookBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.path = build(cls._tmp.name)
        cls.html = cls.path.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_index_written(self):
        self.assertTrue(self.path.exists())
        self.assertGreater(self.path.stat().st_size, 40_000)

    def test_no_unexpanded_tokens(self):
        self.assertNotIn("[[", self.html)
        self.assertNotIn("]]", self.html)

    def test_title_and_front(self):
        self.assertIn("Книга Узоров", self.html)
        self.assertIn("hexlang", self.html)

    def test_every_chapter_and_entry_rendered(self):
        for chapter in CHAPTERS:
            self.assertIn(f"id='{chapter['id']}'", self.html)
            self.assertIn(chapter["title"], self.html)
            for entry in chapter["entries"]:
                self.assertIn(f"id='{entry['id']}'", self.html)
                self.assertIn(entry["title"], self.html)

    def test_ids_are_unique(self):
        ids = re.findall(r"id='([a-z0-9-]+)'", self.html)
        ids = [i for i in ids if i not in {"top", "toc", "content", "toc-filter"}]
        self.assertEqual(len(ids), len(set(ids)))

    def test_patterns_drawn(self):
        # 74 карточки + фигуры в записях; заведомо больше полусотни.
        self.assertGreater(self.html.count("<svg"), 70)
        self.assertNotIn("None", self.html)

    def test_great_chapter_present(self):
        self.assertIn("Семь ячеек", self.html)
        self.assertIn("@great", self.html)
        self.assertIn("@call", self.html)

    def test_spoilers_present(self):
        self.assertGreaterEqual(self.html.count("spoiler-body"), 2)
        self.assertIn("Показать спойлеры", self.html)

    def test_table_of_contents_links_exist(self):
        for href in re.findall(r"href='#([a-z0-9-]+)'", self.html):
            self.assertIn(f"id='{href}'", self.html)


class RegistryCoverage(unittest.TestCase):
    def test_every_action_is_in_some_category(self):
        listed = {name for names in CATEGORIES.values() for name in names}
        registry = {action.name for action in default_registry().values()}
        self.assertEqual(listed, registry)

    def test_no_duplicate_cards(self):
        listed = [name for names in CATEGORIES.values() for name in names]
        self.assertEqual(len(listed), len(set(listed)))

    def test_categories_render(self):
        for category in CATEGORIES:
            html = expand(f"[[patgrid:{category}]]")
            self.assertEqual(html.count("patcard"), len(CATEGORIES[category]))
            self.assertIn("<svg", html)


class Figures(unittest.TestCase):
    def test_pattern_svg_is_inline(self):
        svg = pattern_svg(Pattern("north_east", "de"))
        self.assertTrue(svg.startswith("<svg"))
        self.assertTrue(svg.endswith("</svg>"))
        self.assertIn("<polyline", svg)
        self.assertIn("5b7bd7", svg)  # синяя точка начала

    def test_rotation_does_not_matter(self):
        from hexlang.runtime import Interpreter

        interpreter = Interpreter(output=lambda line: None)
        starts = ("north_east", "east", "south_east", "south_west", "west", "north_west")
        names = {
            interpreter.find_action(Pattern(start, "de")).name for start in starts
        }
        self.assertEqual(names, {"Reveal"})

        a = pattern_svg(Pattern("north_east", "de"))
        b = pattern_svg(Pattern("south_west", "de"))
        self.assertTrue(a.startswith("<svg") and b.startswith("<svg"))
        self.assertNotEqual(a, b)  # это разные рисунки одного действия

    def test_figure_has_caption_and_copy(self):
        html = figure(Pattern("north_east", "de"), "Reveal")
        self.assertIn("data-copy=", html)
        self.assertIn("Reveal", html)

    def test_number_token(self):
        html = expand("[[fig:42|ответ]]")
        self.assertIn("ответ", html)
        self.assertIn("south_east aqaa", html)

    def test_row_token(self):
        html = expand("[[row:north_east de|печать ;; 1|единица]]")
        self.assertEqual(html.count("<figure"), 2)

    def test_table_token(self):
        html = expand("[[table:angles]]")
        self.assertIn("<table>", html)
        self.assertIn("разворот", html)

    def test_unknown_token_raises(self):
        with self.assertRaises(ValueError):
            expand("[[wat:1]]")

    def test_pre_colours_comment(self):
        html = pre("north_east de  # печать")
        self.assertIn("<span class='c'># печать</span>", html)
        self.assertNotIn("#&lt;", html)


class CellsDiagram(unittest.TestCase):
    def test_diagram_has_all_seven_roles(self):
        html = expand("[[cells]]")
        for role in ("pre", "guard", "body", "else", "catch", "finally", "repeat"):
            self.assertIn(f">{role}</text>", html)

    def test_diagram_mentions_cell_names(self):
        html = expand("[[cells]]")
        for cell in (
            "center",
            "east",
            "north_east",
            "north_west",
            "west",
            "south_west",
            "south_east",
        ):
            self.assertIn(f">{cell}</text>", html)


if __name__ == "__main__":
    unittest.main()
