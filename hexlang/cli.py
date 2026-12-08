"""Command line interface for Hexlang."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .highlevel import CompileError, HexExit, compile_source
from .iota import format_iota
from .pattern import Pattern, PatternError
from .render import render_ascii, render_svg
from .runtime import Interpreter, Mishap, default_registry, parse_source

from . import __version__


def _read(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def _load_patterns(path: str) -> list[Pattern]:
    return parse_source(_read(path))


def _render_number(value: str) -> int:
    try:
        pattern = Pattern.number_literal(value)
    except (ValueError, PatternError) as exc:
        print(f"hexlang: {exc}", file=sys.stderr)
        return 2
    decoded = pattern.number_value()
    print(pattern.to_text())
    print(f"value: {format_iota(decoded)}")
    print(pattern.to_ascii())
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    try:
        patterns = _load_patterns(args.file)
    except (OSError, PatternError) as exc:
        print(f"hexlang: {exc}", file=sys.stderr)
        return 2

    interpreter = Interpreter(max_steps=args.max_steps)
    interpreter.set_trace(args.trace)
    try:
        interpreter.execute(patterns)
    except Mishap as exc:
        print(f"mishap: {exc}", file=sys.stderr)
        print(f"stack:  {interpreter.stack_text()}", file=sys.stderr)
        return 1
    if args.trace:
        print("\n".join(interpreter.trace), file=sys.stderr)
    if args.stack:
        print(f"stack: {interpreter.stack_text()}")
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    try:
        patterns = _load_patterns(args.file)
    except (OSError, PatternError) as exc:
        print(f"hexlang: {exc}", file=sys.stderr)
        return 2

    interpreter = Interpreter()
    errors = 0
    checked = 0
    for index, pattern in enumerate(patterns, 1):
        checked += 1
        if pattern.number_value() is not None:
            continue
        if interpreter.find_action(pattern) is None:
            print(
                f"{args.file}:{index}: unknown pattern {pattern.to_text()!r}",
                file=sys.stderr,
            )
            errors += 1
    for great in getattr(patterns, "constants", ()):
        for phase, cell in great.phases().items():
            for pattern in cell:
                checked += 1
                if pattern.number_value() is not None:
                    continue
                if interpreter.find_action(pattern) is None:
                    print(
                        f"{args.file}: {great.name}/{phase}: "
                        f"unknown pattern {pattern.to_text()!r}",
                        file=sys.stderr,
                    )
                    errors += 1
    if errors:
        return 1
    print(f"OK: {checked} pattern(s)")
    return 0


def _cmd_render(args: argparse.Namespace) -> int:
    try:
        patterns = _load_patterns(args.file)
    except (OSError, PatternError) as exc:
        print(f"hexlang: {exc}", file=sys.stderr)
        return 2
    if args.svg:
        svg = render_svg(patterns, title=Path(args.file).name)
        Path(args.svg).write_text(svg, encoding="utf-8")
        print(f"wrote {args.svg}")
    if args.ascii or not args.svg:
        print(render_ascii(patterns))
    return 0


def _cmd_number(args: argparse.Namespace) -> int:
    return _render_number(args.value)


def _cmd_compile(args: argparse.Namespace) -> int:
    try:
        compiled = compile_source(_read(args.file))
    except (OSError, CompileError) as exc:
        print(f"hexlang: {exc}", file=sys.stderr)
        return 2
    if args.output:
        Path(args.output).write_text(
            "\n".join(pattern.to_text() for pattern in compiled.patterns) + "\n",
            encoding="utf-8",
        )
        print(f"wrote {args.output}")
    if not args.quiet:
        print(compiled.render())
        print(f"\nvars: {compiled.slots}")
    return 0


def _cmd_hl_run(args: argparse.Namespace) -> int:
    # Match Python's sys.argv and import path for ported scripts: a script
    # run from its own directory must be able to import its siblings.
    import sys
    from pathlib import Path as _Path

    saved_argv = sys.argv
    saved_path = list(sys.path)
    script_dir = str(_Path(args.file).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    sys.argv = [args.file, *getattr(args, "script_args", [])]

    # Подключаем hexlib: примитивы turtle/tkinter/pyautogui и импорт
    # .hl-модулей. Без этого `import turtle` тянул питоновский модуль.
    from .bootstrap import boot as _boot_hexlib

    try:
        _boot_hexlib()
    except Exception:  # noqa: BLE001
        pass
    try:
        compiled = compile_source(_read(args.file))
    except (OSError, CompileError) as exc:
        print(f"hexlang: {exc}", file=sys.stderr)
        sys.argv = saved_argv
        sys.path[:] = saved_path
        return 2
    interpreter = Interpreter(max_steps=args.max_steps)
    try:
        interpreter.execute(
            compiled.patterns,
            constants=compiled.constants,
            functions=compiled.functions,
        )
    except HexExit as exc:
        sys.argv = saved_argv
        sys.path[:] = saved_path
        code = exc.args[0] if exc.args else 0
        if isinstance(code, int):
            return code
        print(str(code), file=sys.stderr)
        return 1
    except Mishap as exc:
        print(f"mishap: {exc}", file=sys.stderr)
        print(f"stack:  {interpreter.stack_text()}", file=sys.stderr)
        return 1
    if args.stack:
        print(f"stack: {interpreter.stack_text()}")
    if args.vars:
        for name, slot in sorted(compiled.slots.items(), key=lambda item: item[1]):
            print(f"{name:12} slot {slot:2} = {format_iota(interpreter.variables.get(slot))}")
    sys.argv = saved_argv
    sys.path[:] = saved_path
    return 0


def _cmd_patterns(args: argparse.Namespace) -> int:
    for action in sorted(default_registry().values(), key=lambda item: item.name):
        print(f"{action.name:32} {action.signature:28} arity={action.arity}  {action.doc}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hexlang",
        description=(
            "A tiny stack language drawn on a hex grid "
            "(Hex Casting-inspired, not compatible)."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"hexlang {__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run a .hex file")
    run.add_argument("file")
    run.add_argument("--trace", action="store_true", help="print every step to stderr")
    run.add_argument("--stack", action="store_true", help="print the final stack")
    run.add_argument("--max-steps", type=int, default=1_000_000)
    run.set_defaults(func=_cmd_run)

    check = sub.add_parser("check", help="validate patterns without running")
    check.add_argument("file")
    check.set_defaults(func=_cmd_check)

    render = sub.add_parser("render", help="render patterns as ASCII and/or SVG")
    render.add_argument("file")
    render.add_argument("--svg", metavar="PATH", help="write a combined SVG")
    render.add_argument("--ascii", action="store_true", help="force ASCII output")
    render.set_defaults(func=_cmd_render)

    number = sub.add_parser("number", help="build a numerical-reflection pattern")
    number.add_argument("value")
    number.set_defaults(func=_cmd_number)

    compile_cmd = sub.add_parser("compile", help="compile Python-like source to patterns")
    compile_cmd.add_argument("file")
    compile_cmd.add_argument("-o", "--output", help="write raw patterns to this file")
    compile_cmd.add_argument("-q", "--quiet", action="store_true")
    compile_cmd.set_defaults(func=_cmd_compile)

    hl_run = sub.add_parser("hl", help="compile and run Python-like source")
    hl_run.add_argument("file")
    hl_run.add_argument("script_args", nargs="*", help="arguments exposed as sys.argv[1:]")
    hl_run.add_argument("--stack", action="store_true")
    hl_run.add_argument("--vars", action="store_true")
    hl_run.add_argument("--max-steps", type=int, default=1_000_000)
    hl_run.set_defaults(func=_cmd_hl_run)

    patterns = sub.add_parser("patterns", help="list built-in actions")
    patterns.set_defaults(func=_cmd_patterns)

    editor = sub.add_parser("editor", help="start the local visual editor")
    editor.add_argument("--host", default="127.0.0.1")
    editor.add_argument("--port", type=int, default=8765)
    editor.add_argument("--open", action="store_true", help="open the editor in a browser")
    editor.add_argument(
        "--studio", action="store_true",
        help="открыть Hexlang Studio (рисование и редактор кода)",
    )
    editor.set_defaults(func=_cmd_editor)

    book = sub.add_parser("book", help="собрать и открыть «Книгу Узоров»")
    book.add_argument(
        "--out", default=None,
        help="куда положить index.html (по умолчанию — hexlang/book)",
    )
    book.add_argument("--open", action="store_true", help="открыть книгу в браузере")
    book.set_defaults(func=_cmd_book)
    return parser


def _cmd_book(args: argparse.Namespace) -> int:
    from .book import build

    path = build(args.out) if args.out else build()
    print(f"book: {path}")
    if args.open:
        import webbrowser

        webbrowser.open(path.resolve().as_uri())
    return 0


def _cmd_editor(args: argparse.Namespace) -> int:
    from .server import run_server

    page = "/studio/index.html" if getattr(args, "studio", False) else "/"
    return run_server(args.host, args.port, args.open, page)


def main(argv: list[str] | None = None) -> int:
    # Windows consoles default to cp1251, which cannot print arbitrary
    # project JSON. Use UTF-8 and replace unprintable characters instead of
    # crashing mid-program.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
