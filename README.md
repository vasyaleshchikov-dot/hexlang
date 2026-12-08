# hexlang

A small stack language whose **source code is a drawn pattern on a hexagonal grid**.

Hex Casting gave the *look* — a start direction and a string of 60° turns — but
hexlang is an independent language: no Minecraft, no media cost, no NBT.
It ships with two levels, a visual editor, a desktop Studio, and a docs "book".

| Level | File | What it is |
|---|---|---|
| low | `.hex` | one pattern per line, straight stack machine |
| high | `.hl` | Python-like syntax, compiles down to patterns |

```text
south_east aqaaww     # push 2
south_east aqaawww    # push 3
north_east waaw       # add
north_east de         # print  -> 5
```

---

## Install

Requires **Python 3.10+**. No third-party dependencies.

Install straight from this repository:

```bash
pip install "hexlang @ https://github.com/vasyaleshchikov-dot/hexlang/archive/refs/heads/main.zip"
```

Or download `hexlang-0.4.0-py3-none-any.whl` from
[Releases](https://github.com/vasyaleshchikov-dot/hexlang/releases) and install it:

```bash
pip install hexlang-0.4.0-py3-none-any.whl
```

Or clone and run in place:

```bash
git clone https://github.com/vasyaleshchikov-dot/hexlang.git
cd hexlang
python -m hexlang --help
```

Or as an editable install, which is what you want if you plan to change the engine:

```bash
pip install -e .
```

`pip install hexlang` will work once the package is published to PyPI; until
then use one of the routes above.

---

## Quick start

```bash
# low level: patterns, stack
hexlang run hexlang/examples/hello.hex --stack
hexlang number 42
hexlang patterns

# high level: Python-like source
hexlang hl hexlang/examples/program.hl
hexlang compile hexlang/examples/program.hl -o out.hex

# visual editor in the browser (http://127.0.0.1:8765/)
hexlang editor --open

# docs in the spirit of the Hex Book
hexlang book --open
```

Without installing, from the repository root: `python -m hexlang <command>`.

### High-level layer in a minute

```text
let x = 2 + 3;
print(x);                          # 5

def squares(n) {
    let i = 0;
    while i < n {
        yield i * i;
        i = i + 1;
    }
}
print(squares(4));                 # [0, 1, 4, 9]

class Point {
    def __init__(self, x, y) {
        self.x = x;
        self.y = y;
    }
    def total(self) { return self.x + self.y; }
}
print(Point(2, 3).total());        # 5
```

---

## What is supported

The high level covers a usable subset of Python:

- variables, unpacking, item/attribute assignment;
- `int` and `float` (the type is preserved), strings, f-strings with format specs;
- lists, dicts, sets, slices, comprehensions;
- `if` / `while` / `for` / `break` / `continue`;
- functions, `*args`, `**kwargs` at the call site, closures, recursion;
- **classes**: constructor, methods, attributes, inheritance, overriding;
- **decorators**;
- **generators** (`yield` — collected eagerly, see `LANGUAGE.md` §3);
- `try` / `catch` / `finally` / `raise`;
- `import`, `from ... import`, plus `pyimport` / `pycall` to reach Python.

Not there: `async`, threads, `@property`, `super()`, metaclasses. Those stay in
Python and are called through `pyimport`.

### Great patterns

A great pattern is a code block on seven cells: a centre (the body) and six
roles (`pre`, `guard`, `else`, `catch`, `finally`, `repeat`). The cell position
*is* the role, so the drawing is the control flow.

```text
@great hi 0
  center
    south_east aqaawqeeea
    north_east www
    north_east de
@end
@call hi
```

A block is compiled once into a flat op list, so calling it is about **1.3×**
faster than a plain pattern loop. See `LANGUAGE.md` and `examples/great.hex`.

---

## Documentation

Everything lives in the repository — no external docs site to go stale:

- [`hexlang/LANGUAGE.md`](hexlang/LANGUAGE.md) — the language reference (Russian).
- [`hexlang/PORT_STATUS.md`](hexlang/PORT_STATUS.md) — what mapping from Python works (Russian).
- [`hexlang/ROADMAP.md`](hexlang/ROADMAP.md) — history of the port plan (Russian).
- [`hexlang/book/index.html`](hexlang/book/index.html) — the "Book of Patterns",
  self-contained HTML in the style of the Hex Book.
- [`docs/QUICKSTART.md`](docs/QUICKSTART.md) — write and run your first program (Russian).

The Book is regenerated from the live action registry, so it cannot drift away
from the engine:

```bash
python -m hexlang book          # rebuild from default_registry()
python -m hexlang book --open   # and open it
```

---

## Speed

Measure with `python -m hexlang.bench`.

| Task | hexlang | Python | Ratio |
|---|---|---|---|
| loop 100 000 | 639 ms | 6.4 ms | 100× |
| list 5 000 | 49 ms | 15.7 ms | 3× |
| fib(20) | 118 ms | 0.6 ms | 210× |
| strings 2 000 | 12 ms | 0.4 ms | 34× |
| class 10 000 | 180 ms | 6.3 ms | 29× |
| dict 20 000 | 940 ms | 13.3 ms | 71× |

Median is roughly **50× slower than CPython**. hexlang is an interpreter on top
of Python and will not beat it; that would need a bytecode compiler or a JIT,
which is a different project. See `LANGUAGE.md` §6 for the full analysis.

---

## Tools

- **VS Code extension** — draw programs on a hex grid, run with `F5`, no
  terminal. One command, no manual download:

  ```powershell
  code --install-extension "https://github.com/vasyaleshchikov-dot/hexlang/releases/download/v0.4.0/hexlang-0.4.0.vsix"
  ```

  Or grab the file from [Releases](https://github.com/vasyaleshchikov-dot/hexlang/releases)
  and run `code --install-extension hexlang-0.4.0.vsix`, or build it from
  `vscode/`: `npm install && npm run compile && npx vsce package`.

  Inside the editor: `Ctrl+Shift+P` → **Hexlang: Создать программу (пустую)**,
  draw, then `F5`.
- **Hexlang Studio** (desktop) — one click: starts the server, opens a window,
  stops the server on close. Two modes: pattern drawing and a `.hl` editor with
  `Ctrl+Enter` to run.
  `powershell -NoProfile -ExecutionPolicy Bypass -File hexlang/studio/build_studio.ps1`
- **Electron editor** — `cd desktop && npm install && npm start`.

---

## Tests

```bash
python -m unittest hexlang.test_hexlang hexlang.tests.test_compat hexlang.test_server \
                   hexlang.tests.test_studio hexlang.tests.test_great hexlang.tests.test_book
python -m hexlang.selfcheck
python -m hexlang.bench
```

174 tests, no dependencies. They include two whole classes of regression the
project has already hit:

- a **pattern-collision test** that scans `runtime.py` as an AST and fails if two
  actions claim the same pattern;
- a **compiler-vs-registry test** that fails on a typo in an action signature,
  which would otherwise only show up as a silent `Mishap` at run time.

---

## Repository layout

```text
hexlang/
  pyproject.toml
  LICENSE
  README.md
  CHANGELOG.md
  docs/QUICKSTART.md
  hexlang/              # the Python package
    pattern.py          # patterns, geometry, shortest numeric literals
    great.py            # great patterns: seven cells, block phases
    runtime.py          # stack, actions, classes, f-strings, calls
    highlevel.py        # lexer, parser, .hl compiler
    iota.py             # values and their printing
    render.py           # ASCII and SVG
    cli.py              # python -m hexlang
    bench.py            # comparison against Python
    server.py           # local editor server
    book/               # the Book of Patterns: build_book.py + index.html
    port.py             # Python -> hexlang converter
    editor/             # browser editor (HTML/CSS/JS)
    studio/             # desktop Studio launcher
    examples/           # .hex and .hl samples
    tests/              # test suite
  vscode/               # VS Code extension
  desktop/              # Electron editor
```

---

## Limitations

- Not an emulator of Hex Casting; there is no Minecraft export.
- Generators are not lazy: a function with `yield` runs to completion and
  returns a list.
- Classes are flat: no `@property`, no `super()`, no MRO.
- `//` at the start of a line is a comment unless a digit follows:
  `x // 2` is integer division, `// text` is a comment.

---

## Русский

Кратко: это язык, где исходник — узор на гексагональной сетке. Без
зависимостей, Python 3.10+, ставится из репозитория:

```bash
pip install "hexlang @ https://github.com/vasyaleshchikov-dot/hexlang/archive/refs/heads/main.zip"
```

Полное описание языка — [`hexlang/LANGUAGE.md`](hexlang/LANGUAGE.md), быстрый
старт — [`docs/QUICKSTART.md`](docs/QUICKSTART.md), документация в духе Hex
Book — `python -m hexlang book --open`.

---

## License

MIT — see [LICENSE](LICENSE). The editor reimplements part of the drawing
behaviour of [Hex Casting](https://github.com/FallingColors/HexMod) (MIT); see
[`hexlang/editor/NOTICE.md`](hexlang/editor/NOTICE.md). No Minecraft code or mod
assets are redistributed here.
