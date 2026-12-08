"""Сборка «Книги Узоров» — документации в духе Hex Book.

Книга — один самодостаточный HTML-файл рядом с ``book.css`` и ``book.js``.
Все узоры рисуются из живого реестра действий, поэтому справочник не может
разойтись с движком: если действие переименовали, оно переименуется и в книге.

Запуск::

    python -m hexlang.book.build_book
    python -m hexlang book            # то же плюс открыть в браузере
"""

from __future__ import annotations

import html
import math
import re
from pathlib import Path
from typing import Iterable

from .. import __version__
from ..pattern import Pattern
from ..runtime import _number_pattern, default_registry

HERE = Path(__file__).resolve().parent
NUMERALS = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")

_escape = html.escape


# ----------------------------------------------------------------------
# Геометрия и рисунок узора
# ----------------------------------------------------------------------
def _pixel(q: int, r: int) -> tuple[float, float]:
    """Осевые координаты -> экранные (pointy-top)."""

    return q + r / 2.0, r * math.sqrt(3) / 2.0


_uid = 0


def pattern_svg(pattern: Pattern, size: int = 104, margin: int = 11) -> str:
    """Инлайновый SVG одного узора в палитре Hex Casting."""

    global _uid
    _uid += 1
    gradient = f"pg{_uid}"

    points = [_pixel(q, r) for q, r in pattern.points()]
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    width = max(xs) - min(xs) or 1.0
    height = max(ys) - min(ys) or 1.0
    scale = (size - 2 * margin) / max(width, height)
    ox = margin + (size - 2 * margin - width * scale) / 2 - min(xs) * scale
    oy = margin + (size - 2 * margin - height * scale) / 2 - min(ys) * scale
    xy = [(x * scale + ox, y * scale + oy) for x, y in points]
    polyline = " ".join(f"{x:.2f},{y:.2f}" for x, y in xy)
    sx, sy = xy[0]
    ex, ey = xy[-1]
    label = _escape(pattern.to_text())

    return (
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {size} {size}' "
        f"width='{size}' height='{size}' role='img' aria-label='{label}'>"
        f"<defs><linearGradient id='{gradient}' x1='0' y1='0' x2='1' y2='1'>"
        f"<stop offset='0' stop-color='#8e818d'/>"
        f"<stop offset='1' stop-color='#f1e7e1'/>"
        f"</linearGradient></defs>"
        f"<polyline class='halo' points='{polyline}' fill='none' stroke='#cfa0f3' "
        f"stroke-opacity='0.22' stroke-width='9' stroke-linecap='round' "
        f"stroke-linejoin='round'/>"
        f"<polyline class='core' points='{polyline}' fill='none' "
        f"stroke='url(#{gradient})' stroke-width='4' stroke-linecap='round' "
        f"stroke-linejoin='round'/>"
        f"<circle class='start' cx='{sx:.2f}' cy='{sy:.2f}' r='4.4' "
        f"fill='#5b7bd7'/>"
        f"<circle cx='{ex:.2f}' cy='{ey:.2f}' r='2.6' fill='#d2c8c8' "
        f"fill-opacity='0.6' class='end'/>"
        f"</svg>"
    )


def figure(pattern: Pattern, caption: str | None = None, wide: bool = False) -> str:
    code = _escape(pattern.to_text())
    cap = f"<span class='cap'>{_escape(caption)}</span>" if caption else ""
    classes = "pat wide" if wide else "pat"
    return (
        f"<figure class='{classes}'>{pattern_svg(pattern)}"
        f"<figcaption><code data-copy=\"{code}\">{code}</code>{cap}"
        f"</figcaption></figure>"
    )


def figrow(items: Iterable[tuple[str, str | None]]) -> str:
    """Ряд узоров: [(код или число, подпись), ...]."""

    chunks = []
    for spec, caption in items:
        pattern = spec if isinstance(spec, Pattern) else _parse(spec)
        wide = bool(caption) and len(str(caption)) > 14
        chunks.append(figure(pattern, caption, wide=wide))
    return "<div class='figrow'>" + "".join(chunks) + "</div>"


def _parse(spec: str | int) -> Pattern:
    """Код узора, а если это просто цифры — числовой литерал."""

    if isinstance(spec, int) or (
        isinstance(spec, str) and re.fullmatch(r"-?\d+", spec.strip())
    ):
        return _number_pattern(int(spec))
    return Pattern.from_text(str(spec))


# ----------------------------------------------------------------------
# Таблицы справочника
# ----------------------------------------------------------------------
def _table(headers: list[str], rows: list[list[str]], classes: str = "") -> str:
    head = "".join(f"<th>{_escape(h)}</th>" for h in headers)
    body = []
    for row in rows:
        cells = []
        for cell in row:
            cells.append(f"<td>{cell}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    cls = f" class='{classes}'" if classes else ""
    return (
        f"<div class='table-wrap'><table{cls}><thead><tr>{head}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


def table_angles() -> str:
    rows = [
        ["<kbd>w</kbd>", "вперёд", "перо не поворачивается"],
        ["<kbd>q</kbd>", "влево 60°", "плавный поворот влево"],
        ["<kbd>e</kbd>", "вправо 60°", "плавный поворот вправо"],
        ["<kbd>a</kbd>", "влево 120°", "двойной поворот влево"],
        ["<kbd>d</kbd>", "вправо 120°", "двойной поворот вправо"],
        ["<kbd>s</kbd>", "разворот 180°", "перо смотрит назад"],
    ]
    return _table(["Буква", "Поворот", "Что это значит"], rows)


def table_naming() -> str:
    rows = [
        ["Reflection", "0", "1", "True Reflection, Null Reflection"],
        ["Purification", "1", "1", "Negation Purification"],
        ["Distillation", "2", "1", "Additive, Division, Equality"],
        ["Exaltation", "3+", "1", "<span class='doc'>в моём словаре таких пока нет</span>"],
        ["Decomposition", "1", "2", "Gemini Decomposition"],
        ["Disintegration", "1", "3+", "<span class='doc'>этого у меня тоже нет</span>"],
        ["Gambit", "по-разному", "по-разному", "Jester's, Bookkeeper's, Rotation"],
    ]
    return _table(["Имя", "Снимает", "Кладёт", "Примеры"], rows)


def table_mishaps() -> str:
    rows = [
        ["<code>not enough iotas</code>", "действию не хватило аргументов"],
        ["<code>expected number, got null</code>", "на стеке не тот тип, которого ждали"],
        ["<code>division by zero</code>", "деление на ноль"],
        ["<code>list index 5 out of range</code>", "индекс за краем списка"],
        ["<code>number is not callable</code>", "вызов того, что нельзя вызвать"],
        ["<code>step limit exceeded</code>", "шаги кончились — почти всегда бесконечный цикл"],
        ["<code>unknown great pattern 'f'</code>", "@call до того, как блок нарисован"],
    ]
    return _table(["Текст", "Что случилось"], rows)


def table_cells() -> str:
    rows = [
        [
            "<code>east</code>",
            "<b>pre</b>",
            "Подготовка. Выполняется до всего остального — здесь удобно положить значения, которые понадобятся телу.",
        ],
        [
            "<code>north_east</code>",
            "<b>guard</b>",
            "Условие. Снимает верхушку стека: истина — идём в тело, ложь — в <code>south_west</code>.",
        ],
        [
            "<code>center</code>",
            "<b>body</b>",
            "Тело блока. Единственная обязательная ячейка.",
        ],
        [
            "<code>south_west</code>",
            "<b>else</b>",
            "Ветка «нет». Выполняется, только если условие в <code>north_east</code> ложно.",
        ],
        [
            "<code>west</code>",
            "<b>repeat</b>",
            "Повтор. Берёт N со стека и выполняет тело N раз. Штрихи не нужны — важно, что ячейка нарисована.",
        ],
        [
            "<code>south_east</code>",
            "<b>catch</b>",
            "Перехват промаха. Текст ошибки ложится на стек, тело уже не продолжается.",
        ],
        [
            "<code>north_west</code>",
            "<b>finally</b>",
            "Уборка. Выполняется всегда: и после успеха, и после промаха.",
        ],
    ]
    return _table(["Ячейка", "Фаза", "Смысл"], rows)


def table_cli() -> str:
    rows = [
        ["<code>run file.hex</code>", "исполнить узоры"],
        ["<code>check file.hex</code>", "проверить узоры, не исполняя их"],
        ["<code>hl file.hl</code>", "скомпилировать и исполнить высокий уровень"],
        ["<code>compile file.hl -o out.hex</code>", "перевести текст в узоры"],
        ["<code>render file.hex</code>", "нарисовать ASCII и/или SVG"],
        ["<code>number 42</code>", "построить числовой узор"],
        ["<code>patterns</code>", "перечислить действия с сигнатурами"],
        ["<code>editor</code>", "поднять локальный гримуар"],
        ["<code>book</code>", "пересобрать эту книгу"],
    ]
    return _table(["Команда", "Что делает"], rows)


def table_hl() -> str:
    rows = [
        ["<code>let x = 2;</code>", "объявление; без <code>let</code> переменной не существует"],
        ["<code>x = x + 1;</code>", "присваивание"],
        ["<code>let (a, b) = [1, 2];</code>", "распаковка"],
        ["<code>if x &gt; 4 { ... } else { ... }</code>", "ветвление, тело в фигурных скобках"],
        ["<code>while i &lt; 10 { ... }</code>", "цикл"],
        ["<code>for x in list { ... }</code>", "обход; в заголовке можно распаковывать"],
        ["<code>def add(a, b) { return a + b; }</code>", "функция; есть <code>*args</code> и значения по умолчанию"],
        ["<code>class Point { ... }</code>", "класс: конструктор, методы, наследование"],
        ["<code>@logged</code>", "декоратор — обычная функция"],
        ["<code>try { ... } catch e { ... } finally { ... }</code>", "исключения"],
        ["<code>f\"значение {n}\"</code>", "f-строка"],
        ["<code>import math</code>, <code>pyimport numpy as np</code>", "импорт"],
    ]
    return _table(["Запись", "Смысл"], rows)


def table_endpoints() -> str:
    rows = [
        ["<code>POST /api/run</code>", "исполнить список узоров"],
        ["<code>POST /api/run-hl</code>", "скомпилировать и исполнить <code>.hl</code>"],
        ["<code>POST /api/run-hex</code>", "исполнить <code>.hex</code> вместе с <code>@great</code>"],
        ["<code>POST /api/parse</code>", "разобрать <code>.hex</code> без запуска"],
        ["<code>POST /api/compile</code>", "скомпилировать <code>.hl</code> в узоры"],
        ["<code>POST /api/describe</code>", "объяснить узор"],
        ["<code>POST /api/number</code>", "построить числовой узор"],
        ["<code>GET /api/patterns</code>", "словарь действий"],
        ["<code>GET /api/health</code>", "жив ли гримуар"],
    ]
    return _table(["Адрес", "Что делает"], rows)


def table_bench() -> str:
    rows = [
        ["цикл 100k", "650–690 мс", "≈7 мс", "95–100×"],
        ["список 5k", "50 мс", "≈16 мс", "3×"],
        ["fib(20) рекурсия", "100 мс", "≈0.6 мс", "156–170×"],
        ["строки 2k", "13 мс", "≈0.5 мс", "28–30×"],
        ["класс 10k", "175 мс", "≈7 мс", "23–37×"],
        ["словарь 20k", "580–1340 мс", "≈12 мс", "42–113×"],
    ]
    return _table(["Задача", "hexlang", "Python", "Во сколько раз медленнее"], rows)


TABLES = {
    "angles": table_angles,
    "naming": table_naming,
    "mishaps": table_mishaps,
    "cells": table_cells,
    "cli": table_cli,
    "hl": table_hl,
    "endpoints": table_endpoints,
    "bench": table_bench,
}


# ----------------------------------------------------------------------
# Карточки действий из живого реестра
# ----------------------------------------------------------------------
CATEGORIES: dict[str, list[str]] = {
    "math": [
        "Additive Distillation",
        "Subtractive Distillation",
        "Multiplicative Distillation",
        "Division Distillation",
        "Power Distillation",
        "Modulus Distillation",
        "Floor Divide",
        "Maximus Distillation",
        "Minimus Distillation",
        "Maximus Distillation II",
        "Minimus Distillation II",
        "BitOr",
        "BitAnd",
        "BitXor",
        "ShiftLeft",
        "ShiftRight",
        "MatMul",
    ],
    "logic": [
        "Conjunction Distillation",
        "Disjunction Distillation",
        "Negation Purification",
        "Equality Distillation",
        "Inequality Distillation",
        "Containment Distillation",
        "Absence Distillation",
        "Truth To Number",
    ],
    "stack": [
        "Gemini Decomposition",
        "Jester's Gambit",
        "Bookkeeper's Gambit",
        "Rotation Gambit II",
        "Rotation Gambit",
        "True Reflection",
        "False Reflection",
        "Null Reflection",
    ],
    "lists": [
        "BuildList",
        "Empty Dictionary",
        "BuildSet",
        "BuildDict",
        "Speaker's Distillation",
        "Integration Distillation",
        "Selection Distillation",
        "Locator's Distillation",
        "Excisor's Distillation",
        "MergeDict",
        "Slice",
        "GetItem",
        "SetItem",
    ],
    "io": [
        "Load",
        "Store",
        "Reveal",
        "Reveal If Nonzero",
        "Concat Strings",
        "Character Glyph",
        "Query Number",
        "GetAttribute",
        "SetAttribute",
    ],
    "control": [
        "Call",
        "CallKeywords",
        "CallSplat",
        "Return",
        "MakeFunction",
        "PushConstant",
        "Invoke Great",
        "Jump",
        "JumpIfZero",
        "JumpIfNotZero",
        "Halt",
        "TryBegin",
        "TryEnd",
        "Raise",
        "Import",
        "Yield Append",
        "Bind F-String",
        "Decorated Distillation",
        "Inherit Methods",
    ],
}


def patcard(action, size: int = 66) -> str:
    pattern = Pattern(action.start, action.angles)
    code = _escape(pattern.to_text())
    doc = _escape(action.doc or "")
    return (
        f"<div class='patcard'>{pattern_svg(pattern, size=size)}<div>"
        f"<h4>{_escape(action.name)}</h4>"
        f"<span class='sig' data-copy=\"{code}\">{code}</span>"
        f"<span class='doc'>{doc}</span>"
        f"<span class='arity'>\u21e1{action.arity}</span>"
        f"</div></div>"
    )


def patgrid(category: str) -> str:
    registry = default_registry()
    by_name = {action.name: action for action in registry.values()}
    cards = []
    for name in CATEGORIES[category]:
        action = by_name.get(name)
        if action is None:
            raise KeyError(f"в реестре нет действия {name!r}")
        cards.append(patcard(action))
    return "<div class='patgrid'>" + "".join(cards) + "</div>"


# ----------------------------------------------------------------------
# Схема семи ячеек
# ----------------------------------------------------------------------
_CELLS = [
    ("center", "body", 0, 0),
    ("east", "pre", 1, 0),
    ("north_east", "guard", 1, -1),
    ("north_west", "finally", 0, -1),
    ("west", "repeat", -1, 0),
    ("south_west", "else", -1, 1),
    ("south_east", "catch", 0, 1),
]


def cells_svg() -> str:
    width, height = 560, 360
    scale = 104
    cx, cy = width / 2, height / 2 + 8

    def at(q: int, r: int) -> tuple[float, float]:
        x, y = _pixel(q, r)
        return cx + x * scale, cy + y * scale

    ring = ["east", "north_east", "north_west", "west", "south_west", "south_east"]
    ring_xy = {name: at(q, r) for name, _role, q, r in _CELLS if name in ring}
    polygon = " ".join(
        f"{ring_xy[name][0]:.1f},{ring_xy[name][1]:.1f}" for name in ring
    )

    parts = [
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {width} {height}' "
        f"role='img' aria-label='Семь ячеек великого узора'>",
        f"<polygon points='{polygon}' fill='rgba(207,160,243,0.03)' "
        f"stroke='#322b36' stroke-width='1.2' stroke-dasharray='4 5'/>",
    ]

    for name, role, q, r in _CELLS:
        x, y = at(q, r)
        center = name == "center"
        stroke = "#cfa0f3" if center else "#463a4d"
        radius = 50 if center else 46
        parts.append(
            f"<circle cx='{x:.1f}' cy='{y:.1f}' r='{radius}' "
            f"fill='#1d1821' stroke='{stroke}' stroke-width='{1.8 if center else 1.2}'/>"
        )
        parts.append(
            f"<text x='{x:.1f}' y='{y - 4:.1f}' text-anchor='middle' "
            f"font-family='Consolas, monospace' font-size='13' "
            f"fill='{'#e8d7fb' if center else '#cfa0f3'}'>{role}</text>"
        )
        parts.append(
            f"<text x='{x:.1f}' y='{y + 15:.1f}' text-anchor='middle' "
            f"font-family='Consolas, monospace' font-size='9.5' "
            f"fill='#8f8494'>{name}</text>"
        )

    parts.append("</svg>")
    return "<figure class='cells'>" + "".join(parts) + (
        "<figcaption>Семь ячеек: центр — тело, шесть соседей — фазы. "
        "Порядок: <code>east</code> → <code>north_east</code> → "
        "<code>center</code>/<code>south_west</code> → <code>west</code> → "
        "<code>south_east</code> → <code>north_west</code>.</figcaption>"
        "</figure>"
    )


# ----------------------------------------------------------------------
# Разметка внутри записей
# ----------------------------------------------------------------------
_TABLE_NAMESPACES = {
    "angles": table_angles,
    "naming": table_naming,
    "mishaps": table_mishaps,
    "cells": table_cells,
    "cli": table_cli,
    "hl": table_hl,
    "endpoints": table_endpoints,
    "bench": table_bench,
}

_TOKEN = re.compile(r"\[\[([a-z]+)(?::(.*?))?\]\]", re.S)


def pre(text: str) -> str:
    """Блок кода с подсветкой комментариев ``#``."""

    lines = []
    for line in text.strip("\n").splitlines():
        escaped = _escape(line)
        index = escaped.find("#")
        if index != -1:
            escaped = (
                escaped[:index] + f"<span class='c'>{escaped[index:]}</span>"
            )
        lines.append(escaped)
    return "<pre><code>" + "\n".join(lines) + "</code></pre>"


def _fig_payload(payload: str) -> str:
    spec, _, caption = payload.partition("|")
    spec = spec.strip()
    if spec.isdigit() or (spec.startswith("-") and spec[1:].isdigit()):
        pattern = _number_pattern(int(spec))
        chunk = figure(pattern, caption.strip() or str(int(spec)))
    else:
        chunk = figure(Pattern.from_text(spec), caption.strip() or None)
    return f"<div class='figrow'>{chunk}</div>"


def expand(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        kind, payload = match.group(1), (match.group(2) or "").strip()
        if kind == "fig":
            return _fig_payload(payload)
        if kind == "row":
            items = []
            for chunk in payload.split(";;"):
                if not chunk.strip():
                    continue
                spec, _, caption = chunk.partition("|")
                items.append((spec.strip(), caption.strip() or None))
            return figrow(items)
        if kind == "patgrid":
            return patgrid(payload)
        if kind == "table":
            try:
                return _TABLE_NAMESPACES[payload]()
            except KeyError as exc:  # pragma: no cover - ошибка сборки
                raise KeyError(f"нет таблицы {payload!r}") from exc
        if kind == "cells":
            return cells_svg()
        if kind == "pre":
            return pre(payload)
        raise ValueError(f"неизвестный токен {kind!r}")

    return _TOKEN.sub(repl, text)


# ----------------------------------------------------------------------
# Содержание книги
# ----------------------------------------------------------------------
CHAPTERS: list[dict] = [
    {
        "id": "start",
        "title": "Начало",
        "lead": "Всякий, кто касался этого искусства, рисовал свои узоры в воздухе — "
        "палочкой, пальцем, чем придётся. Я делаю то же самое; только кончик "
        "моего пера — это интерпретатор.",
        "entries": [
            {
                "id": "media",
                "title": "Медиа",
                "body": """
<p>Медиа — это мысленная энергия, внешняя по отношению к разуму. Всё живое
производит её крохи, пока думает; мысль заканчивается — медиа утекает в мир.
Искусство плетения состоит в том, чтобы заставить её работать на себя.</p>

<p>Старые мастера копили медиа в кристаллах и рисовали ею в воздухе. У меня
кристаллов нет. Зато есть кое-что поудобнее: счётчик.</p>

<p>В моей записной книжке медиа измеряется <b>шагами</b>. Каждый штрих узора
стоит ровно один шаг — не больше и не меньше. Пока шаги есть, узор живёт;
когда они кончаются, плетение обрывается на полуслове, и это называется
потерей мысли.</p>

[[fig:north_east de|Reveal — один шаг]]

<p>По умолчанию я отвожу себе миллион шагов. Этого хватает почти на всё; если
не хватило — значит, я написал бесконечный цикл и сам виноват.</p>
""",
                "epigraph": "«Мысль стоит один шаг. Дальше — только арифметика.»",
            },
            {
                "id": "grid",
                "title": "Решётка",
                "body": """
<p>Узор — это штрих по гекс-сетке. У пера шесть направлений:
<code>north_east</code>, <code>east</code>, <code>south_east</code>,
<code>south_west</code>, <code>west</code>, <code>north_west</code>. Я выбираю,
куда сделать первый штрих, а потом только поворачиваю перо.</p>

<p>Записываю я это строкой из двух частей: направление старта и
последовательность поворотов.</p>

[[table:angles]]

<p>Например, <code>south_east aqaaw</code> — это число 1,
а <code>north_east de</code> — печать. Обе записи — обычные узоры, между ними
нет никакой разницы.</p>

<p>Самое странное я проверял десятки раз: <b>с какого направления начинать —
не важно</b>. Вот один и тот же Reveal, повёрнутый на 180°:</p>

[[row:north_east de|поворот 0° ;; south_west de|поворот 180°]]

<p>Значение имеет только форма. Сетка не помнит, откуда я начал; она помнит,
куда я повернул.</p>
""",
                "epigraph": "«Узор не спрашивает, с какой стороны ты подошёл.»",
            },
            {
                "id": "frustration",
                "title": "Разочарование",
                "body": """
<p>Долго я рисовал вручную. Десять штрихов — куда ни шло, сто — уже мучение,
а программа на тысячу штрихов превращается в каллиграфию, которой я не
намерен заниматься.</p>

<p>Сначала я злился. Потом заметил, что рисую одно и то же: число, число,
сложение, печать. Узор за узором повторялся, как почерк.</p>

<p>Тогда я перестал рисовать и начал писать.</p>

<p><b>Высокий уровень</b> — это обычный Python, каким он был бы, если бы его
придумали для гекс-сетки: переменные, ветвления, циклы, функции, классы,
исключения, f-строки. Сорок три возможности из сорока трёх — я проверял по
списку.</p>

[[pre:let x = 10;
while x > 0 { print(x); x = x - 1; }]]

<p>Пишу <code>.hl</code>, а компилятор переводит это в те же самые узоры.
Рисовать по-прежнему можно — просто теперь не обязательно.</p>
""",
                "epigraph": "«Я не перестал быть рисовальщиком. Я стал ещё и писателем.»",
            },
            {
                "id": "saw",
                "title": "То, что я увидел",
                "spoiler": True,
                "body": """
<p>Однажды, когда я в очередной раз упёрся в стену — узор был верен, стек был
пуст, а дело не шло, — я увидел.</p>

<p>Не знак. Не слово. <b>Страницу.</b></p>

<p>Семь ячеек: одна в середине и шесть вокруг. В каждой — свой узор, и каждая
отвечает за свою часть фразы. Одна готовит, другая спрашивает, третья делает,
четвёртая — на случай «нет», пятая ловит ошибку, шестая убирает за мной,
седьмая повторяет.</p>

<p>Я хотел через. Я не должен был. Я всё равно попробовал.</p>

<p>И это сработало. Об этом — четвёртая глава.</p>
""",
                "epigraph": "«Один рисунок может быть целой главой. Я это видел.»",
            },
        ],
    },
    {
        "id": "casting",
        "title": "Плетение",
        "lead": "Плетение — разговор со стеком. Говорить нужно коротко.",
        "entries": [
            {
                "id": "basics",
                "title": "Плетение 101",
                "body": """
<p>Нарисованный узор выполняет <b>действие</b>. Действие берёт со стека
сколько-то иот и кладёт обратно сколько-то. <b>Иота</b> — просто единица
информации: число, строка, список, истина, пустота, сам узор.</p>

<p>Вот вся программа, которая печатает единицу:</p>

[[pre:south_east aqaaw    # кладём число 1
north_east de       # Reveal: снять и показать]]

<p>Первая строка кладёт на стек число 1. Вторая снимает верхушку и печатает.
Стек пуст — дело сделано.</p>

[[row:south_east aqaaw|число 1 ;; north_east de|Reveal]]

<p>Действие может и ничего не печатать: оно просто меняет стек. Печать — это
отдельный узор, <code>Reveal</code>, и он почти всегда последний.</p>

<p>Когда узоры кончаются, я смотрю на стек. Если там пусто и в выводе есть
то, что я ждал, — плетение удалось.</p>
""",
                "epigraph": "«Программа — это след, который остаётся на стеке.»",
            },
            {
                "id": "stack",
                "title": "Стек",
                "body": """
<p>Стек устроен по-варварски просто: я вижу только верхушку. Хочешь добраться
до середины — снимай верхние.</p>

<p>Именно поэтому со стеком легко: все движения короткие. Мне нужны всего
четыре — продублировать, поменять, выбросить, переставить.</p>

[[patgrid:stack]]

<p><code>dup</code> удваивает верхушку — теперь их две, одинаковых.
<code>swap</code> меняет две верхние местами. <code>drop</code> снимает верхнюю
и не возвращает. <code>over</code> копирует вторую сверху наверх — удобно,
когда старый аргумент нужен ещё раз. <code>rot</code> прокручивает три
верхние: третий становится первым.</p>

<p>Всё остальное в моём ремесле — это либо арифметика, либо частные случаи
этих четырёх движений.</p>
""",
                "epigraph": "«Стек — это стопка тарелок. Ешь сверху.»",
            },
            {
                "id": "naming",
                "title": "Имена действий",
                "body": """
<p>Имена старые и странные, но в них есть логика: их давали по числу иот,
которые действие снимает и кладёт.</p>

[[table:naming]]

<p>Я пользуюсь этим как словарём: если вижу имя на <i>-tion</i>, я уже знаю,
сколько уйдёт со стека, ещё до того, как прочитаю описание.</p>

<p>Заклинания — исключение: их называют по делу, а не по арифметике.
<code>Reveal</code> — это Reveal, и никакая это не Purification.</p>
""",
                "epigraph": "«Имя — это обещание, сколько иот ты снимешь.»",
            },
            {
                "id": "mishaps",
                "title": "Промахи",
                "body": """
<p>Я не идеален. Я путаю аргументы, делю на ноль и забываю, что стек не
бесконечен. Природа этого не терпит: получается <b>промах</b>.</p>

<p>Промах — не катастрофа. Это отказ: действие не случилось, а мне сообщили,
почему. В моих записях промахи приходят с текстом, и я советую читать его,
а не гадать.</p>

[[table:mishaps]]

<p>Перехватить промах можно. В великом узоре для этого есть ячейка
<code>south_east</code>: всё, что сломается в теле, попадёт туда, а текст
ошибки ляжет на стек. Вручную — узоры <code>TryBegin</code> и
<code>TryEnd</code>.</p>

<p>Природа не жестока. Она просто точна.</p>
""",
                "epigraph": "«Ошибка — это не приговор. Это адрес, куда идти.»",
            },
            {
                "id": "program",
                "title": "Что такое программа",
                "body": """
<p>Узор — слово. Последовательность узоров — фраза. А программа — это фраза,
у которой есть словарь.</p>

<p>В <code>.hex</code> я храню три вещи: сами узоры, пул констант (числа, блоки,
функции) и таблицу великих узоров по именам. В <code>.hl</code> всё это
собирается компилятором: он раскладывает переменные по слотам и решает, что
положить в константы.</p>

<p>Отсюда простое правило: <code>run</code> исполняет рисунок, <code>hl</code> —
текст, а <code>compile</code> переводит второе в первое. Один движок, два
способа думать.</p>
""",
                "epigraph": "«Программа — это узор, который помнит свои константы.»",
            },
        ],
    },
    {
        "id": "patterns",
        "title": "Узоры",
        "lead": "Здесь я записываю то, что сумел разобрать по одному узору, — "
        "без спешки и без обещаний.",
        "entries": [
            {
                "id": "reading",
                "title": "Как читать этот раздел",
                "body": """
<p>Каждая карточка ниже — один узор. Слева рисунок, справа имя, подпись и
число иот, которые действие снимает со стека: <code>⇡2</code> значит
«снимает две».</p>

<p>Синяя точка — начало штриха, светлая — конец. Поворот, как я уже говорил,
ничего не значит:</p>

[[row:north_east de|поворот 0° ;; south_west de|поворот 180°]]

<p>Оба рисунка — одно и то же действие <code>Reveal</code>: движок сравнивает
не направление первого штриха, а последовательность поворотов. Я проверял все
шесть стартов — результат один.</p>

<p>Подпись под рисунком — то, что я на самом деле набираю в <code>.hex</code>.
Её можно скопировать: нажмите на неё.</p>

<p>Если узор не найден в словаре, он не выполняет ничего особенного: это
мусор. В старых книгах его называют <code>Garbage</code> и советуют не
трогать.</p>
""",
                "epigraph": "«Сначала смотри на форму. Имя приложится.»",
            },
            {
                "id": "numbers",
                "title": "Числовые литералы",
                "body": """
<p>Числа записываются узором, и запись у них арифметическая: база, потом
прибавления и удвоения. Поэтому короткие числа коротки, а длинные растут
логарифмически.</p>

[[row:0 ;; 1 ;; 3 ;; 7 ;; 42 ;; 1000]]

<p>Запись <code>south_east aqaa</code> — это ноль. Каждое <kbd>w</kbd> добавляет
единицу, <kbd>q</kbd> — пять, <kbd>e</kbd> — десять, <kbd>a</kbd> — удваивает.
Минус — отдельная база <code>dedd</code>. Дробное число представимо, только
если его знаменатель — степень двойки, потому что деление у меня тоже только
на два.</p>

<p>Всё остальное, что не влезает в узор, компилятор кладёт в пул констант:
<code>PushConstant</code> достаёт оттуда по номеру.</p>
""",
                "epigraph": "«Число — это тоже рисунок. Просто очень скупой.»",
            },
            {
                "id": "math",
                "title": "Математика",
                "body": """
<p>Арифметика у меня вся на Distillation: два числа входят, одно выходит.
Сравнения — тоже Distillation, только с именами Maximus и Minimus. Побитовые
операции — отдельная семья с короткими именами.</p>

[[patgrid:math]]

<p>Деление на ноль — промах, а не бесконечность. Я проверял.</p>
""",
                "epigraph": "«Арифметика — единственная честная магия.»",
            },
            {
                "id": "logic",
                "title": "Логика",
                "body": """
<p>Логика коротка: and, or, not, равно, не равно, больше, меньше. Всё это
возвращает <code>True</code> или <code>False</code>, а не 1 и 0; если нужно
число, есть Truth To Number.</p>

[[patgrid:logic]]

<p>Ветвление получается из <code>JumpIfZero</code>: он снимает условие и прыгает,
только если оно ложно. Компилятор прячет это от меня, но вручную я делаю так
же.</p>
""",
                "epigraph": "«Истина — это тоже иота. Обращайся с ней бережно.»",
            },
            {
                "id": "lists",
                "title": "Списки и словари",
                "body": """
<p>Список — иота, как и всё остальное. Собрать его можно из верхних n значений,
добавить элемент — <code>Speaker's Distillation</code>, взять по индексу —
<code>Selection Distillation</code>. Словарь собирается парами, множество —
из значений.</p>

[[patgrid:lists]]

<p>Индексы считаются с нуля, срезы — как в Python. За краем — промах, а не
молчаливый Null.</p>
""",
                "epigraph": "«Список — это стек, который согласился запомнить порядок.»",
            },
            {
                "id": "io",
                "title": "Чтение и запись",
                "body": """
<p>Чтение и запись — про переменные. Переменная у меня не имя, а номер слота:
компилятор сам решает, какой слот кому достанется. <code>Load</code> кладёт
значение слота, <code>Store</code> снимает значение и записывает.</p>

[[patgrid:io]]

<p>Печать — это <code>Reveal</code>: снять и показать. Строки склеиваются
<code>Concat Strings</code>, символ из числа делает
<code>Character Glyph</code>.</p>

<p>Слоты — единственное место, где я позволяю себе «переменные». Всё остальное
живёт на стеке и умирает вместе с ним.</p>
""",
                "epigraph": "«Имя переменной — это роскошь. У меня есть номер.»",
            },
            {
                "id": "control",
                "title": "Вызов и поток",
                "body": """
<p>Вызов функции — это <code>Call</code>: сначала имя функции (или её номер в
константах), потом аргументы, потом число аргументов. <code>Return</code>
кладёт возвращённое значение. Прыжки нужны компилятору, а не мне.</p>

[[patgrid:control]]

<p><code>Halt</code> останавливает всё. <code>TryBegin</code> и
<code>TryEnd</code> ставят и снимают обработчик промаха. <code>Raise</code>
бросает ошибку вручную.</p>

<p>Отдельно стоит <code>Invoke Great</code>: он вызывает великий узор по номеру
в пуле констант. О нём — следующая глава.</p>
""",
                "epigraph": "«Вызов — это прыжок, после которого тебя ждут обратно.»",
            },
        ],
    },
    {
        "id": "great",
        "title": "Великие узоры",
        "lead": "Долго я думал, что узор — это слово. Оказалось, узор может быть "
        "целой страницей.",
        "entries": [
            {
                "id": "great-idea",
                "title": "Блок, а не слово",
                "body": """
<p><b>Великий узор</b> — это блок кода, разложенный по семи ячейкам
гекс-сетки: центр и шесть соседей. Ячейка, в которой лежит узор, задаёт роль:
не имя, не подпись — именно место.</p>

<p>Поэтому рисунок и есть структура программы. Хочу «если — иначе» — рисую
ячейку условия на северо-востоке и ветку «нет» на юго-западе. Хочу повтор —
рисую запад. Читать такой узор можно, не зная ни одного имени: достаточно
посмотреть, что где нарисовано.</p>

[[cells]]

<p>В <code>.hex</code> великий узор записывается директивами:
<code>@great имя [арность]</code>, затем ячейки, затем <code>@end</code>.
Вызов — <code>@call имя</code>; аргументы уже лежат на стеке.</p>
""",
                "epigraph": "«Место — это и есть смысл.»",
            },
            {
                "id": "great-cells",
                "title": "Семь ячеек",
                "body": """
<p>Семь ячеек — семь фаз. Вот они по порядку исполнения.</p>

[[table:cells]]

<p>Ячейка <code>west</code> — особенная: ей не нужны штрихи. Достаточно, чтобы
она была нарисована; число повторов я беру со стека. Пустая нарисованная
ячейка — это тоже команда. Если нарисованы и <code>west</code>, и
<code>north_east</code>, побеждает повтор: тело крутится N раз, условие не
спрашивается.</p>

<p>Если какой-то ячейки нет, соответствующая фаза просто не выполняется.
Обязателен только центр.</p>
""",
                "epigraph": "«Пустая ячейка — не молчание, а кивок.»",
            },
            {
                "id": "great-first",
                "title": "Первый великий узор",
                "body": """
<p>Первый блок я назвал <code>hi</code>. Он ничего не берёт и печатает
приветствие, собранное по буквам.</p>

[[pre:@great hi 0
  center
    south_east aqaawqeeea   # 72 -> "H"
    north_east www          # Character Glyph
    south_east aqaaqeeaaq   # 105 -> "i"
    north_east www
    north_east wee          # Concat Strings
    south_east aqaawqeaw    # 33 -> "!"
    north_east www
    north_east wee
    north_east de           # Reveal
@end

@call hi]]

<p>Вывод: <code>Hi!</code>. Стек в конце пуст: я ничего не забыл.</p>

[[row:north_east www|Character Glyph ;; north_east wee|Concat Strings ;; north_east de|Reveal]]

<p>Вызов — три узора: номер блока, арность и <code>Invoke Great</code>. Всё
остальное уже скомпилировано.</p>
""",
                "epigraph": "«Приветствие — самая древняя программа.»",
            },
            {
                "id": "great-phases",
                "title": "Порядок фаз",
                "body": """
<p>Фазы идут строго: подготовка (<code>east</code>), условие
(<code>north_east</code>), одна из веток — тело (<code>center</code>) или «нет»
(<code>south_west</code>), повтор (<code>west</code>), перехват
(<code>south_east</code>), уборка (<code>north_west</code>).</p>

<p>Условие читает верхушку стека и снимает её. Истина — тело, ложь — «нет».</p>

[[pre:@great pick 0
  north_east
    south_east aqaaw      # 1: истина
  center
    south_east aqaaw      # ветка «да»
    north_east de
  south_west
    south_east aqaaww     # ветка «нет»
    north_east de
@end
@call pick]]

<p>Ошибка не проходит мимо: если тело упало, управление уходит в
<code>south_east</code>, а текст промаха ложится на стек. Уборка в
<code>north_west</code> выполняется всегда — и после успеха, и после промаха.</p>

[[pre:@great bad 0
  center
    south_east aqaaw      # 1
    south_east aqaa       # 0
    north_east wdedw      # Division Distillation
  south_east
    north_east de         # печатаем текст ошибки
@end
@call bad]]

<p>Вывод: <code>division by zero</code>. Если перехвата нет, промах уходит
наружу, как обычное исключение. Это правильно: не всякую ошибку стоит глотать.</p>
""",
                "epigraph": "«Убирай за собой. Даже если всё сгорело.»",
            },
            {
                "id": "great-args",
                "title": "Параметры и возврат",
                "body": """
<p>Аргументы приходят в слоты 0, 1, 2… — ровно столько, сколько указано в
арности. Читаются они обычным <code>Load</code>: положить номер слота, снять
значение.</p>

[[pre:@great addp 2
  center
    south_east aqaa       # 0
    north_east we         # Load
    south_east aqaaw      # 1
    north_east we         # Load
    north_east waaw       # Additive Distillation
    north_east de         # Reveal
@end

south_east aqaawww        # 3
south_east aqaaeq         # 15
@call addp]]

<p>Вывод: <code>18</code>. Порядок аргументов — слева направо, как в вызове
функции.</p>

<p>Вернуть значение можно <code>Return</code>: он снимает верхушку и делает её
результатом блока. Если <code>Return</code> не встретился, результатом
становится <b>Null</b> — и это честно, а не ошибка.</p>
""",
                "epigraph": "«Аргумент — это гость. Слот — его комната.»",
            },
            {
                "id": "great-speed",
                "title": "Почему это быстрее",
                "spoiler": True,
                "body": """
<p>Потому что блок компилируется один раз.</p>

<p>В обычном цикле я на каждом шаге смотрю на штрих, вспоминаю, что он значит,
и только потом выполняю. В великом узоре я делаю это заранее: тело
превращается в плоский список, где на каждый штрих уже стоит либо число, либо
само действие. В цикле остаётся только выполнить.</p>

<p>То же кеширование прикручено и к телам функций высокого уровня: первая
компиляция — плата, все следующие вызовы — чистый выигрыш.</p>

<p>Замер на теле с <code>while</code> (34 штриха): <b>353 мс → 274 мс</b> на
5000 вызовов, то есть <b>1.29×</b>.</p>

<p>Честно: это не ускорение в разы. Разница примерно в тридцать процентов на
штрих, и её видно только на телах, которые вызываются много раз. Зато она
бесплатна и не меняет семантику.</p>
""",
                "epigraph": "«Быстрее — значит, я успею нарисовать больше.»",
            },
            {
                "id": "great-rules",
                "title": "Правила разбора",
                "spoiler": True,
                "body": """
<p>Правила просты, но у них есть зубы:</p>

<ul>
<li><code>@great имя [арность]</code> открывает блок; вложенные блоки
запрещены;</li>
<li>ячейки пишутся строчными именами, одну ячейку нельзя нарисовать
дважды;</li>
<li>узоры внутри ячейки — по одному в строке или через <code>;</code>;</li>
<li><code>@end</code> закрывает блок; без него — ошибка с номером строки;</li>
<li><code>@call имя [арность]</code> требует, чтобы блок был определён
раньше;</li>
<li>арность в <code>@call</code>, если указана, должна совпадать.</li>
</ul>

<p>Проверка <code>python -m hexlang check</code> смотрит и на узоры внутри
ячеек: если я нарисовал ерунду, мне скажут, в каком блоке и в какой фазе.</p>

[[pre:(base) > python -m hexlang check broken.hex
hexlang: line 5: invalid angle character(s) 'z'; expected w, q, e, a, d or s]]

<p>Заодно я узнал, что <code>@great</code> — это не заклинание, а директива:
движок разбирает её до исполнения, вместе с остальным файлом.</p>
""",
                "epigraph": "«Правила — это перила. Не клетка.»",
            },
        ],
    },
    {
        "id": "tools",
        "title": "Инструменты",
        "lead": "Моё хозяйство: посох, гримуар, свитки и фокус. Названия старые, "
        "вещи новые.",
        "entries": [
            {
                "id": "staff",
                "title": "Посох",
                "body": """
<p>Посох — это командная строка. Он умеет ровно то, что мне нужно от посоха:
выполнить, проверить, показать.</p>

[[table:cli]]

[[pre:python -m hexlang run  examples/great.hex
python -m hexlang hl   examples/program.hl
python -m hexlang check examples/great.hex]]

<p>У <code>run</code> и <code>hl</code> есть <code>--trace</code>: он печатает
каждый шаг. Иногда это единственный способ понять, где я свернул не туда.</p>
""",
                "epigraph": "«Хороший посох не устаёт и не спорит.»",
            },
            {
                "id": "grimoire",
                "title": "Гримуар",
                "body": """
<p>Гримуар — приложение на рабочем столе. Внутри тот же движок, но с сеткой,
палитрой и кнопкой «Запустить».</p>

<p>Запускается он командой <code>python -m hexlang editor</code> и поднимает
локальный сервер. Наружу ничего не смотрит; если сетка нужна в браузере, тот
же сервер отдаёт редактор по адресу, который печатает в консоли.</p>

[[table:endpoints]]

<p>Книга тоже отдаётся тем же сервером — по адресу <code>/book/</code>. Так
её можно читать не только двойным щелчком по файлу, но и с телефона в той же
сети.</p>

<p>Последний эндпоинт в таблице я добавил специально для великих узоров: он
принимает исходник <code>.hex</code>, исполняет его и возвращает вывод, число
шагов и описания блоков.</p>
""",
                "epigraph": "«Интерфейс — это вежливость по отношению к себе.»",
            },
            {
                "id": "scroll",
                "title": "Свиток",
                "body": """
<p>Свиток — текстовый файл с расширением <code>.hex</code>. Одна строка — один
узор; <code>#</code>, <code>//</code> и <code>--</code> — комментарии;
<code>;</code> разделяет узоры в строке. Директивы <code>@great</code>,
<code>@end</code> и <code>@call</code> живут в тех же файлах — великий узор
это не отдельный формат, а часть свитка.</p>

[[pre:# great.hex: блок плюс вызов
@great hi 0
  center
    south_east aqaawqeeea
    north_east www
    north_east de
@end
@call hi]]

<p>В папке <code>examples</code> лежит десяток свитков: от <code>hello.hex</code>
до <code>great.hex</code>. Последний печатает <code>Hi!</code> и трижды
число — это повтор в ячейке <code>west</code>.</p>

<p>BOM я снимаю сам: блокнот любит его добавлять, а парсер — не любит.
В <code>.hl</code> BOM, наоборот, ошибка компилятора — там файл читает
лексер.</p>
""",
                "epigraph": "«Свиток хранит не смысл, а форму. Смысл найдётся.»",
            },
            {
                "id": "focus",
                "title": "Фокус",
                "body": """
<p>Фокус — это <code>.hl</code>. Тот же рисунок, только записанный словами.</p>

[[table:hl]]

<p>Сорок три возможности Python из сорока трёх: переменные, распаковка, срезы,
comprehensions, замыкания, рекурсия, классы с наследованием, декораторы,
генераторы, исключения, импорты. Чего нет — <code>async</code>, потоков,
<code>super()</code>, <code>@property</code>, метаклассов. Это остаётся в
Python и вызывается через <code>pyimport</code>.</p>

[[pre:def fib(n) {
    if n < 2 { return n; }
    return fib(n - 1) + fib(n - 2);
}
print(fib(10));]]

<p>Обращение к необъявленной переменной — ошибка компиляции, а не создание
глобальной. Мне это нравится: меньше сюрпризов.</p>
""",
                "epigraph": "«Слова — это те же узоры, только быстрее набираются.»",
            },
            {
                "id": "works",
                "title": "Труды и числа",
                "body": """
<p>Я мерил скорость и не буду врать: hexlang медленнее Python.</p>

[[table:bench]]

<p>Медиана — между сорока и шестьюдесятью разами. Лучший случай — список,
всего в три раза; худший — рекурсивный <code>fib</code> и большой словарь, за
сотню. Числа гуляют от запуска к запуску: это интерпретатор поверх
интерпретатора, и планировщик Windows тоже участвует. Это не недостаток, а
свойство: у меня нет ничего, кроме стека и словаря действий.</p>

<p>Зато компиляция быстрая — меньше двух миллисекунд на программу — и
предсказуемая. Сто семьдесят четыре теста зелёные. Я перечисляю это не из
хвастовства, а чтобы читатель знал, на что опираются мои слова.</p>
""",
                "epigraph": "«Скорость — не добродетель. Предсказуемость — добродетель.»",
            },
        ],
    },
    {
        "id": "chronicle",
        "title": "Хроника",
        "lead": "То, что не вошло в главы.",
        "entries": [
            {
                "id": "notes",
                "title": "Заметки на полях",
                "body": """
<p>Ограничения, которые я принял сознательно:</p>

<ul>
<li>один поток, никакой асинхронности и <code>async</code>;</li>
<li>тело запроса — не больше двух мегабайт;</li>
<li>лимит шагов по умолчанию — миллион, в гримуаре — до десяти миллионов;</li>
<li>файлы — UTF-8 без BOM; русский текст я пишу только так;</li>
<li>в великих узорах нет вложенности: блок внутри блока — ошибка.</li>
</ul>

<p>Чего ещё нет: отдельной вкладки <code>.hex</code> в гримуаре. Великие узоры
пока запускаются из посоха и по API — это следующая страница, которую я
собираюсь дописать.</p>
""",
                "epigraph": "«Книга не кончается. Кончается только терпение переписчика.»",
            },
        ],
    },
]


# ----------------------------------------------------------------------
# Сборка страницы
# ----------------------------------------------------------------------
def _render_entry(entry: dict) -> str:
    spoiler = entry.get("spoiler", False)
    body = expand(entry["body"]).strip()
    if spoiler:
        body = f"<div class='spoiler-body'>{body}</div>"
    classes = "entry spoiler" if spoiler else "entry"
    epigraph = entry.get("epigraph")
    tail = f"<p class='epigraph'>{_escape(epigraph)}</p>" if epigraph else ""
    return (
        f"<article class='{classes}' id='{entry['id']}'>"
        f"<h3>{_escape(entry['title'])}</h3>{body}{tail}</article>"
    )


def _render_chapter(chapter: dict, index: int) -> str:
    entries = "".join(_render_entry(entry) for entry in chapter["entries"])
    return (
        f"<section class='chapter' id='{chapter['id']}'>"
        f"<h2 data-numeral='{NUMERALS[index]}'>{_escape(chapter['title'])}</h2>"
        f"<p class='chapter-lead'>{_escape(chapter['lead'])}</p>"
        f"{entries}</section>"
    )


def _render_nav(chapters: list[dict]) -> str:
    groups = []
    for chapter in chapters:
        links = "".join(
            f"<li><a href='#{entry['id']}'>{_escape(entry['title'])}</a></li>"
            for entry in chapter["entries"]
        )
        groups.append(
            f"<li><a href='#{chapter['id']}'>"
            f"<span class='numeral' aria-hidden='true'>{NUMERALS[chapters.index(chapter)]}"
            f"</span>{_escape(chapter['title'])}</a><ol>{links}</ol></li>"
        )
    return (
        "<nav class='toc' id='toc' aria-label='Оглавление'>"
        "<h2>Оглавление</h2>"
        "<input id='toc-filter' type='search' placeholder='найти запись…' "
        "aria-label='Фильтр оглавления' autocomplete='off'>"
        "<ol>" + "".join(groups) + "</ol>"
        "<p class='empty'>Ничего не нашлось.</p>"
        "</nav>"
    )


def build(out_dir: Path | str = HERE) -> Path:
    """Собрать книгу в ``out_dir`` и вернуть путь к ``index.html``.

    Рядом с HTML кладутся ``book.css`` и ``book.js``: иначе книга,
    собранная во временную папку (или распакованная из пакета), открывается
    без стилей.
    """

    import shutil

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for asset in ("book.css", "book.js"):
        source = HERE / asset
        target = out_dir / asset
        if source.resolve() != target.resolve():
            shutil.copyfile(source, target)

    chapters = CHAPTERS
    body = "".join(_render_chapter(ch, i) for i, ch in enumerate(chapters))
    nav = _render_nav(chapters)

    page = f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Книга Узоров — hexlang {__version__}</title>
<meta name="description" content="Документация hexlang в духе Hex Book: узоры, стек, великие узоры и инструменты.">
<meta name="robots" content="noindex">
<link rel="stylesheet" href="book.css">
</head>
<body>
<a class="skip" href="#content">К содержимому</a>

<header class="topbar">
<button class="nav-toggle" type="button" aria-expanded="false"
        aria-controls="toc">Оглавление</button>
<a class="brand" href="#top">Книга <span>Узоров</span></a>
<span class="spacer"></span>
<span class="chip">hexlang {__version__}</span>
<button class="chip" id="reveal-spoilers" type="button"
        aria-pressed="false">Показать спойлеры</button>
</header>

<div class="layout">
{nav}

<main id="content">
<section class="front" id="top">
<h1>Книга Узоров</h1>
<p class="subtitle">hexlang {__version__} · сетевые записи</p>

<p class="lead">Это сетевая версия моих записей об узорах — языке, в котором
программа и есть рисунок. Я начал их в тот день, когда понял, что узор — не
знак, а фраза: его можно читать, повторять, складывать в предложения и в конце
концов — в целые страницы.</p>

<p>Всё, что здесь есть, проверено на моей машине; всё, чего нет, я честно
называю невозможным. Записи, окутанные пеленой, — спойлеры: в них я говорю о
том, что понял не сразу. Нажмите на такую запись, чтобы прочитать одну, или
включите все кнопкой сверху.</p>

<blockquote>«Сперва я думал, что рисую знаки. Потом — что рисую мысли.
Теперь я знаю: я рисую стек.»</blockquote>
</section>

{body}

<footer class="foot">
<span>Книга Узоров · hexlang {__version__}</span>
<span>Собрано из живого словаря действий: <code>python -m hexlang book</code></span>
</footer>
</main>
</div>

<script src="book.js"></script>
</body>
</html>
"""

    target = out_dir / "index.html"
    target.write_text(page, encoding="utf-8", newline="\n")
    return target


def main() -> int:
    path = build()
    print(f"book: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
