# Changelog

## 0.4.0

- Great patterns: a code block drawn on seven cells (`pre`, `guard`, `else`,
  `catch`, `finally`, `repeat`), compiled once into a flat op list — about
  1.3× faster per stroke than a plain pattern loop.
- Panel actions in the editor: `POST /api/run-hex`, so `.hex` sources can be
  run from Studio, not only from the CLI.
- The "Book of Patterns": a self-contained docs book generated from the live
  action registry (`python -m hexlang book`), served by the local server at
  `/book/`.
- Tests grew from 33 to 174, including pattern-collision and
  compiler-vs-registry guard rails.

## 0.2.0

- High-level layer `.hl`: Python-like syntax compiled to patterns.
- Python port map at 43/43 features from the reference set: classes,
  inheritance, decorators, `yield`, f-strings with format specs, `*args`,
  `**kwargs` at the call site, `//`, `str * n`, `%`-formatting.
- `pyimport` / `pycall` for reaching Python modules.
- Speed work: median ~50× slower than CPython instead of ~350×.
- Fixes: Cyrillic strings were mangled by `unicode_escape`, `Halt` was
  overwritten by a duplicate pattern, `**` at a call site always failed,
  integers leaked into floats, `yield` shifted the stack, float formatting
  broke on `format(3.0, "05d")`.

## 0.1.0

- First public shape: `.hex` patterns, stack machine, numeric literals,
  ASCII and SVG rendering, browser editor.
