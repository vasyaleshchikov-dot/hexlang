"""Встроенные примитивы для библиотек hexlib.

Это единственное место, где hexlang касается Python: здесь живут
операции, которые нельзя выразить узорами (открыть окно, подвинуть
мышь). Они доступны любому `.hl`-файлу без импорта — как `print`.

Библиотеки в `hexlib/*.hl` вызывают их, поэтому сами библиотеки — это
чистый hexlang.
"""

from __future__ import annotations

import itertools as _itertools
import math
import sys
from typing import Any, Callable


def _real_import(name: str) -> Any:
    """Импортировать настоящий Python-модуль, минуя hexlib.

    Хук hexlib подменяет `import turtle`/`import itertools` на `.hl`-модули.
    Но внутри native.py нужны настоящие питоновские модули: иначе получается
    рекурсия (turtle.hl -> turtle_init -> turtle.hl), а pyautogui вообще
    ломается, потому что ждёт от itertools настоящий итератор, а не список.

    Здесь мы временно убираем хук из sys.meta_path и подменённые модули из
    sys.modules, импортируем настоящее, и всё возвращаем на место.
    """
    import importlib

    saved_finders = []
    for finder in list(sys.meta_path):
        if type(finder).__name__ == "HexFinder":
            saved_finders.append(finder)
            sys.meta_path.remove(finder)

    saved_modules: dict[str, Any] = {}
    for module_name, module in list(sys.modules.items()):
        if getattr(module, "__hexlang__", False):
            saved_modules[module_name] = module
            del sys.modules[module_name]

    try:
        importlib.invalidate_caches()
        return importlib.import_module(name)
    finally:
        for finder in saved_finders:
            sys.meta_path.insert(0, finder)
        sys.modules.update(saved_modules)


# ---------------------------------------------------------------- turtle

_turtle_state: dict[str, Any] = {
    "ready": False,
    "screen": None,
    "pen": None,
    "x": 0.0,
    "y": 0.0,
    "heading": 0.0,
    "pen_down": True,
    "color": "black",
}


def _turtle():
    """Настоящий питоновский turtle, не hexlib."""
    try:
        return _real_import("turtle")
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"turtle недоступен: {exc}") from exc


def turtle_init(width: int = 640, height: int = 480, title: str = "hexlang") -> str:
    """Открыть окно черепахи."""
    module = _turtle()
    screen = module.Screen()
    screen.setup(width=width, height=height)
    screen.title(str(title))
    pen = module.Turtle()
    pen.speed(0)
    _turtle_state.update(
        ready=True, screen=screen, pen=pen,
        x=0.0, y=0.0, heading=0.0, pen_down=True,
    )
    return "turtle: окно открыто"


def turtle_forward(distance: float) -> str:
    module = _turtle()
    pen = _turtle_state.get("pen")
    if pen is None:
        raise RuntimeError("сначала вызови turtle.init()")
    pen.forward(float(distance))
    _turtle_state["x"], _turtle_state["y"] = pen.pos()
    _turtle_state["heading"] = pen.heading()
    return f"forward {distance}"


def turtle_backward(distance: float) -> str:
    return turtle_forward(-float(distance))


def turtle_right(angle: float) -> str:
    pen = _turtle_state.get("pen")
    if pen is None:
        raise RuntimeError("сначала вызови turtle.init()")
    pen.right(float(angle))
    _turtle_state["heading"] = pen.heading()
    return f"right {angle}"


def turtle_left(angle: float) -> str:
    return turtle_right(-float(angle))


def turtle_goto(x: float, y: float) -> str:
    pen = _turtle_state.get("pen")
    if pen is None:
        raise RuntimeError("сначала вызови turtle.init()")
    pen.goto(float(x), float(y))
    _turtle_state["x"], _turtle_state["y"] = pen.pos()
    return f"goto {x},{y}"


def turtle_pen_up() -> str:
    pen = _turtle_state.get("pen")
    if pen is not None:
        pen.penup()
    _turtle_state["pen_down"] = False
    return "pen up"


def turtle_pen_down() -> str:
    pen = _turtle_state.get("pen")
    if pen is not None:
        pen.pendown()
    _turtle_state["pen_down"] = True
    return "pen down"


def turtle_color(name: str) -> str:
    pen = _turtle_state.get("pen")
    if pen is not None:
        pen.color(str(name))
    _turtle_state["color"] = str(name)
    return f"color {name}"


def turtle_circle(radius: float) -> str:
    pen = _turtle_state.get("pen")
    if pen is None:
        raise RuntimeError("сначала вызови turtle.init()")
    pen.circle(float(radius))
    return f"circle {radius}"


def turtle_clear() -> str:
    pen = _turtle_state.get("pen")
    if pen is not None:
        pen.clear()
    return "clear"


def turtle_pos() -> tuple[float, float]:
    return (
        float(_turtle_state.get("x", 0.0)),
        float(_turtle_state.get("y", 0.0)),
    )


def turtle_heading() -> float:
    return float(_turtle_state.get("heading", 0.0))


def turtle_done() -> str:
    """Держать окно открытым до закрытия."""
    screen = _turtle_state.get("screen")
    if screen is not None:
        screen.mainloop()
    return "turtle: закрыто"


# ------------------------------------------------------------- pyautogui

def _gui():
    """Настоящий питоновский pyautogui, не hexlib."""
    try:
        return _real_import("pyautogui")
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"pyautogui недоступен: {exc}") from exc


def mouse_move(x: int, y: int, duration: float = 0.0) -> str:
    _gui().moveTo(int(x), int(y), duration=float(duration))
    return f"мышь в {x},{y}"


def mouse_click(button: str = "left") -> str:
    _gui().click(button=str(button))
    return f"клик {button}"


def mouse_double_click() -> str:
    _gui().doubleClick()
    return "двойной клик"


def mouse_down(button: str = "left") -> str:
    _gui().mouseDown(button=str(button))
    return f"нажал {button}"


def mouse_up(button: str = "left") -> str:
    _gui().mouseUp(button=str(button))
    return f"отпустил {button}"


def mouse_position() -> tuple[int, int]:
    point = _gui().position()
    return (int(point.x), int(point.y))


def key_press(keys: str) -> str:
    _gui().press(str(keys))
    return f"нажал {keys}"


def key_write(text: str, interval: float = 0.0) -> str:
    _gui().write(str(text), interval=float(interval))
    return f"напечатал {len(str(text))} символов"


def key_hotkey(keys: str) -> str:
    """Комбинация через запятую: 'ctrl,c'."""
    parts = [part.strip() for part in str(keys).split(",") if part.strip()]
    if not parts:
        raise ValueError("пустая комбинация клавиш")
    _gui().hotkey(*parts)
    return "горячие клавиши " + "+".join(parts)


def screen_size() -> tuple[int, int]:
    size = _gui().size()
    return (int(size.width), int(size.height))


def screen_screenshot(path: str) -> str:
    image = _gui().screenshot()
    image.save(str(path))
    return f"снимок сохранён: {path}"


# ------------------------------------------------------------- itertools

def chain(*iterables: Any) -> list:
    """Склеить последовательности.

    Поддерживает оба способа: `chain([1,2], [3])` и `chain([[1,2],[3]])` —
    вторую форму удобнее писать из hexlang.
    """
    if len(iterables) == 1 and isinstance(iterables[0], list):
        first = iterables[0]
        # Список списков — раскрываем; список значений — оставляем как есть.
        if first and all(isinstance(item, list) for item in first):
            iterables = tuple(first)
    return list(_itertools.chain(*iterables))


def repeat(value: Any, times: int) -> list:
    return list(_itertools.repeat(value, int(times)))


def count(start: float = 0, step: float = 1, limit: int = 100) -> list:
    return list(_itertools.islice(_itertools.count(start, step), int(limit)))


def cycle(values: Any, times: int) -> list:
    return list(_itertools.islice(_itertools.cycle(values), int(times)))


def permutations(values: Any, size: int | None = None) -> list:
    return [list(item) for item in _itertools.permutations(values, size)]


def combinations(values: Any, size: int) -> list:
    return [list(item) for item in _itertools.combinations(values, int(size))]


def product(*iterables: Any, repeat: int = 1) -> list:
    return [list(item) for item in _itertools.product(*iterables, repeat=int(repeat))]


def accumulate(values: Any) -> list:
    return list(_itertools.accumulate(values))


def groupby(values: Any) -> list:
    return [
        [key, [item for item in group]]
        for key, group in _itertools.groupby(values)
    ]


# --------------------------------------------------------------- tkinter

_tk_state: dict[str, Any] = {"ready": False, "root": None, "widgets": {}, "texts": {}}


def _tk():
    """Настоящий питоновский tkinter, не hexlib."""
    try:
        return _real_import("tkinter")
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"tkinter недоступен: {exc}") from exc


def tk_init(title: str = "hexlang", width: int = 400, height: int = 300) -> str:
    module = _tk()
    root = module.Tk()
    root.title(str(title))
    root.geometry(f"{int(width)}x{int(height)}")
    _tk_state.update(ready=True, root=root, widgets={}, texts={})
    return "tkinter: окно открыто"


def tk_label(widget_id: str, text: str) -> str:
    module = _tk()
    root = _tk_state.get("root")
    if root is None:
        raise RuntimeError("сначала вызови tk.init()")
    label = module.Label(root, text=str(text))
    label.pack()
    _tk_state["widgets"][str(widget_id)] = label
    return f"label {widget_id}"


def tk_button(widget_id: str, text: str) -> str:
    module = _tk()
    root = _tk_state.get("root")
    if root is None:
        raise RuntimeError("сначала вызови tk.init()")
    button = module.Button(root, text=str(text))
    button.pack()
    _tk_state["widgets"][str(widget_id)] = button
    return f"button {widget_id}"


def tk_entry(widget_id: str) -> str:
    module = _tk()
    root = _tk_state.get("root")
    if root is None:
        raise RuntimeError("сначала вызови tk.init()")
    entry = module.Entry(root)
    entry.pack()
    _tk_state["widgets"][str(widget_id)] = entry
    return f"entry {widget_id}"


def tk_entry_get(widget_id: str) -> str:
    widget = _tk_state["widgets"].get(str(widget_id))
    if widget is None:
        raise KeyError(f"нет виджета {widget_id}")
    return widget.get()


def tk_label_set(widget_id: str, text: str) -> str:
    widget = _tk_state["widgets"].get(str(widget_id))
    if widget is None:
        raise KeyError(f"нет виджета {widget_id}")
    widget.config(text=str(text))
    return f"label {widget_id} = {text}"


def tk_update() -> str:
    root = _tk_state.get("root")
    if root is not None:
        root.update()
    return "update"


def tk_mainloop() -> str:
    root = _tk_state.get("root")
    if root is not None:
        root.mainloop()
    return "tkinter: закрыто"


def tk_destroy() -> str:
    root = _tk_state.get("root")
    if root is not None:
        root.destroy()
    _tk_state.update(ready=False, root=None, widgets={})
    return "tkinter: окно закрыто"


# ------------------------------------------------------------- реестр

NATIVE: dict[str, Callable[..., Any]] = {
    # turtle
    "turtle_init": turtle_init,
    "turtle_forward": turtle_forward,
    "turtle_backward": turtle_backward,
    "turtle_right": turtle_right,
    "turtle_left": turtle_left,
    "turtle_goto": turtle_goto,
    "turtle_pen_up": turtle_pen_up,
    "turtle_pen_down": turtle_pen_down,
    "turtle_color": turtle_color,
    "turtle_circle": turtle_circle,
    "turtle_clear": turtle_clear,
    "turtle_pos": turtle_pos,
    "turtle_heading": turtle_heading,
    "turtle_done": turtle_done,
    # pyautogui
    "mouse_move": mouse_move,
    "mouse_click": mouse_click,
    "mouse_double_click": mouse_double_click,
    "mouse_down": mouse_down,
    "mouse_up": mouse_up,
    "mouse_position": mouse_position,
    "key_press": key_press,
    "key_write": key_write,
    "key_hotkey": key_hotkey,
    "screen_size": screen_size,
    "screen_screenshot": screen_screenshot,
    # itertools
    "chain": chain,
    "repeat": repeat,
    "count": count,
    "cycle": cycle,
    "permutations": permutations,
    "combinations": combinations,
    "product": product,
    "accumulate": accumulate,
    "groupby": groupby,
    # tkinter
    "tk_init": tk_init,
    "tk_label": tk_label,
    "tk_button": tk_button,
    "tk_entry": tk_entry,
    "tk_entry_get": tk_entry_get,
    "tk_label_set": tk_label_set,
    "tk_update": tk_update,
    "tk_mainloop": tk_mainloop,
    "tk_destroy": tk_destroy,
}


def install(builtins: dict[str, Any]) -> int:
    """Добавить примитивы во встроенные функции hexlang."""
    before = len(builtins)
    builtins.update(NATIVE)
    return len(builtins) - before
