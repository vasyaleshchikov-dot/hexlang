"""Local web server for the Hexlang visual editor.

The server binds to localhost only. It serves the editor assets and exposes a
small JSON API backed by the same interpreter as the CLI.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .highlevel import CompileError, HexExit, compile_source
from .iota import format_iota
from .pattern import Pattern, PatternError
from .runtime import Interpreter, Mishap, default_registry, parse_source

EDITOR_DIR = Path(__file__).resolve().parent / "editor"
MAX_BODY = 2 * 1024 * 1024

_STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/editor.js": ("editor.js", "text/javascript; charset=utf-8"),
    "/editor.css": ("editor.css", "text/css; charset=utf-8"),
}

# Studio — отдельная самодостаточная страница рядом с пакетом. Она не
# зависит от сервера для рисования, но кнопка «Запустить код» шлёт запрос
# сюда, поэтому страницу нужно отдавать с того же origin.
STUDIO_DIR = Path(__file__).resolve().parent / "studio"

# «Книга Узоров» — статическая документация, её же отдаёт локальный сервер.
BOOK_DIR = Path(__file__).resolve().parent / "book"


def _as_pattern(item: object) -> Pattern:
    if not isinstance(item, dict):
        raise PatternError("each pattern must be an object")
    start = item.get("start")
    angles = item.get("angles", "")
    if not isinstance(start, str) or not isinstance(angles, str):
        raise PatternError("pattern needs string 'start' and 'angles'")
    return Pattern(start, angles, bool(item.get("per_world", False)))


def _as_patterns(payload: object) -> list[Pattern]:
    if not isinstance(payload, dict):
        raise PatternError("request body must be a JSON object")
    items = payload.get("patterns")
    if not isinstance(items, list):
        raise PatternError("'patterns' must be a list")
    if len(items) > 10_000:
        raise PatternError("too many patterns")
    return [_as_pattern(item) for item in items]


def _json_safe(value: object) -> object:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return format_iota(value)


class EditorHandler(BaseHTTPRequestHandler):
    server_version = "hexlang-editor/0.1"

    # ------------------------------------------------------------------
    # plumbing
    # ------------------------------------------------------------------
    def _send_bytes(self, data: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, payload: object, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(data, "application/json; charset=utf-8", status)

    def _error(self, message: str, status: int = 400) -> None:
        self._send_json({"ok": False, "error": message}, status)

    def _read_json(self) -> object:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise ValueError("request body is too large")
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid JSON: {exc}") from exc

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[editor] {self.address_string()} {fmt % args}", file=sys.stderr)

    # ------------------------------------------------------------------
    # GET
    # ------------------------------------------------------------------
    def _serve_studio(self, path: str) -> None:
        """Отдать файл из hexlang/studio с защитой от выхода за каталог."""
        name = path[len("/studio/"):] or "index.html"
        target = (STUDIO_DIR / name).resolve()
        try:
            target.relative_to(STUDIO_DIR.resolve())
        except ValueError:
            self._error("not found", 404)
            return
        if target.suffix == ".html":
            content_type = "text/html; charset=utf-8"
        elif target.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif target.suffix == ".js":
            content_type = "text/javascript; charset=utf-8"
        elif target.suffix == ".ico":
            content_type = "image/x-icon"
        else:
            content_type = "application/octet-stream"
        try:
            data = target.read_bytes()
        except OSError:
            self._error(f"missing studio asset: {name}", 404)
            return
        self._send_bytes(data, content_type)

    def _serve_book(self, path: str) -> None:
        """Отдать «Книгу Узоров» из hexlang/book."""
        name = path[len("/book"):].lstrip("/") or "index.html"
        target = (BOOK_DIR / name).resolve()
        try:
            target.relative_to(BOOK_DIR.resolve())
        except ValueError:
            self._error("not found", 404)
            return
        types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
        }
        content_type = types.get(target.suffix, "application/octet-stream")
        try:
            data = target.read_bytes()
        except OSError:
            self._error(f"missing book asset: {name}", 404)
            return
        self._send_bytes(data, content_type)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/api/patterns":
            actions = [
                {
                    "name": action.name,
                    "signature": action.signature,
                    "start": action.start,
                    "angles": action.angles,
                    "arity": action.arity,
                    "doc": action.doc,
                }
                for action in sorted(default_registry().values(), key=lambda item: item.name)
            ]
            self._send_json({"ok": True, "actions": actions})
            return
        if path == "/api/health":
            self._send_json({"ok": True, "service": "hexlang-editor"})
            return
        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return
        if path.startswith("/studio/"):
            self._serve_studio(path)
            return
        if path == "/book" or path.startswith("/book/"):
            self._serve_book(path)
            return
        entry = _STATIC.get(path)
        if entry is None:
            self._error("not found", 404)
            return
        filename, content_type = entry
        file_path = EDITOR_DIR / filename
        try:
            data = file_path.read_bytes()
        except OSError:
            self._error(f"missing editor asset: {filename}", 500)
            return
        self._send_bytes(data, content_type)

    # ------------------------------------------------------------------
    # POST
    # ------------------------------------------------------------------
    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        try:
            payload = self._read_json()
        except ValueError as exc:
            self._error(str(exc), 400)
            return

        if path == "/api/run":
            self._handle_run(payload)
        elif path == "/api/parse":
            self._handle_parse(payload)
        elif path == "/api/describe":
            self._handle_describe(payload)
        elif path == "/api/compile":
            self._handle_compile(payload)
        elif path == "/api/run-hl":
            self._handle_run_hl(payload)
        elif path == "/api/run-hex":
            self._handle_run_hex(payload)
        elif path == "/api/number":
            self._handle_number(payload)
        else:
            self._error("not found", 404)

    def _handle_run(self, payload: object) -> None:
        try:
            patterns = _as_patterns(payload)
            assert isinstance(payload, dict)
            max_steps = int(payload.get("max_steps", 1_000_000))
            max_steps = max(1, min(max_steps, 10_000_000))
            want_trace = bool(payload.get("trace", False))
        except (PatternError, TypeError, ValueError) as exc:
            self._error(str(exc), 400)
            return

        output: list[str] = []
        interpreter = Interpreter(output=output.append, max_steps=max_steps)
        interpreter.set_trace(want_trace)
        try:
            interpreter.execute(patterns)
        except Mishap as exc:
            self._send_json(
                {
                    "ok": False,
                    "error": str(exc),
                    "output": output,
                    "stack": [format_iota(value) for value in interpreter.stack],
                    "trace": interpreter.trace,
                }
            )
            return
        self._send_json(
            {
                "ok": True,
                "output": output,
                "stack": [format_iota(value) for value in interpreter.stack],
                "trace": interpreter.trace,
                "steps": interpreter.steps,
            }
        )

    def _handle_parse(self, payload: object) -> None:
        if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
            self._error("expected {'text': string}", 400)
            return
        try:
            patterns = parse_source(payload["text"])
        except PatternError as exc:
            self._error(str(exc), 400)
            return
        self._send_json({"ok": True, "patterns": [pattern.to_dict() for pattern in patterns]})

    def _handle_describe(self, payload: object) -> None:
        try:
            patterns = _as_patterns(payload)
        except PatternError as exc:
            self._error(str(exc), 400)
            return
        interpreter = Interpreter()
        described: list[dict[str, object]] = []
        for pattern in patterns:
            number = pattern.number_value()
            action = interpreter.find_action(pattern)
            described.append(
                {
                    "pattern": pattern.to_dict(),
                    "number": number,
                    "action": None
                    if action is None
                    else {
                        "name": action.name,
                        "signature": action.signature,
                        "arity": action.arity,
                        "doc": action.doc,
                    },
                }
            )
        self._send_json({"ok": True, "patterns": described})

    def _handle_compile(self, payload: object) -> None:
        if not isinstance(payload, dict) or not isinstance(payload.get("source"), str):
            self._error("expected {'source': string}", 400)
            return
        try:
            compiled = compile_source(payload["source"])
        except CompileError as exc:
            self._error(str(exc), 400)
            return
        self._send_json(
            {
                "ok": True,
                "patterns": [pattern.to_dict() for pattern in compiled.patterns],
                "slots": compiled.slots,
            }
        )

    def _handle_run_hl(self, payload: object) -> None:
        """Выполнить исходник `.hl` и вернуть вывод.

        Раньше Studio умела только рисовать узоры, а `.hl` можно было
        запустить лишь из терминала. Теперь редактор в приложении
        компилирует и исполняет код тем же движком, что и CLI.
        """
        if not isinstance(payload, dict) or not isinstance(payload.get("source"), str):
            self._error("expected {'source': string}", 400)
            return
        source = payload["source"]
        assert isinstance(payload, dict)
        max_steps = int(payload.get("max_steps", 2_000_000))
        max_steps = max(1, min(max_steps, 50_000_000))
        compiled = None
        try:
            compiled = compile_source(source)
        except CompileError as exc:
            self._send_json({"ok": False, "error": str(exc), "phase": "compile", "output": []})
            return

        output: list[str] = []
        try:
            interpreter = Interpreter(output=output.append, max_steps=max_steps)
            interpreter.execute(
                compiled.patterns,
                constants=compiled.constants,
                functions=compiled.functions,
            )
        except HexExit:
            self._send_json({"ok": True, "output": output, "steps": 0, "phase": "run"})
            return
        except Mishap as exc:
            self._send_json(
                {
                    "ok": False,
                    "error": str(exc),
                    "phase": "run",
                    "output": output,
                    "patterns": [p.to_text() for p in compiled.patterns[:40]],
                }
            )
            return
        self._send_json(
            {
                "ok": True,
                "output": output,
                "steps": interpreter.steps,
                "phase": "run",
                "patterns": [p.to_text() for p in compiled.patterns[:40]],
            }
        )

    def _handle_run_hex(self, payload: object) -> None:
        """Выполнить исходник ``.hex`` (включая ``@great``) и вернуть вывод."""

        if not isinstance(payload, dict) or not isinstance(payload.get("source"), str):
            self._error("expected {'source': string}", 400)
            return
        source = payload["source"]
        assert isinstance(payload, dict)
        max_steps = int(payload.get("max_steps", 1_000_000))
        max_steps = max(1, min(max_steps, 10_000_000))
        try:
            program = parse_source(source)
        except PatternError as exc:
            self._send_json(
                {"ok": False, "error": str(exc), "phase": "parse", "output": []}
            )
            return
        output: list[str] = []
        interpreter = Interpreter(output=output.append, max_steps=max_steps)
        try:
            interpreter.execute(program)
        except Mishap as exc:
            self._send_json(
                {
                    "ok": False,
                    "error": str(exc),
                    "phase": "run",
                    "output": output,
                    "stack": [format_iota(value) for value in interpreter.stack],
                }
            )
            return
        self._send_json(
            {
                "ok": True,
                "output": output,
                "steps": interpreter.steps,
                "phase": "run",
                "greats": [
                    program.constants[index].description()
                    for index, _arity in program.greats.values()
                ],
            }
        )

    def _handle_number(self, payload: object) -> None:
        if not isinstance(payload, dict) or "value" not in payload:
            self._error("expected {'value': number}", 400)
            return
        try:
            value = float(payload["value"])
            pattern = Pattern.number_literal(value)
        except (TypeError, ValueError, PatternError) as exc:
            self._error(str(exc), 400)
            return
        self._send_json(
            {
                "ok": True,
                "pattern": pattern.to_dict(),
                "value": pattern.number_value(),
            }
        )


def create_server(host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), EditorHandler)
    server.daemon_threads = True
    return server


def run_server(host: str = "127.0.0.1", port: int = 8765, open_browser: bool = False,
               page: str = "/") -> int:
    server = create_server(host, port)
    actual_host, actual_port = server.server_address[:2]
    url = f"http://{actual_host}:{actual_port}{page}"
    print(f"hexlang editor: {url}")
    print("Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping")
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the local Hexlang visual editor.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="open the editor in a browser")
    parser.add_argument(
        "--studio",
        action="store_true",
        help="serve Hexlang Studio (drawing + code editor) instead of the simple editor",
    )
    args = parser.parse_args(argv)
    page = "/studio/index.html" if args.studio else "/"
    return run_server(args.host, args.port, args.open, page)


if __name__ == "__main__":
    raise SystemExit(main())
