# Hexlang Desktop Editor

A standalone desktop application for creating, editing, and running hexagonal
pattern programs.

## Features

- **Visual hex-grid editor**: draw patterns with mouse or touch, in the style of
  Hex Casting (start direction plus 60° turns).
- **Pattern library**: every built-in action and number literal, straight from
  the engine.
- **Program management**: add, remove and reorder patterns.
- **Run & debug**: execute a program and see the trace.
- **Export**: save as SVG or PNG.
- **Files**: open and save `.hex`.

## Requirements

- Node.js 18+
- Python 3.10+ with `hexlang` installed (`pip install hexlang`), or a clone of
  the repository next to this folder.

## Run from source

```bash
cd desktop
npm install
npm start
```

## Build a bundle

```bash
npm run build        # current platform
npm run build:win    # NSIS installer
npm run build:mac    # dmg
npm run build:linux  # AppImage
```

Output goes to `dist/`.

## Usage

Drawing: click and drag on the hex grid to draw a pattern, release to finish the
stroke. Patterns are appended to the program.

| Shortcut | Action |
|---|---|
| `Ctrl+N` | New file |
| `Ctrl+O` | Open file |
| `Ctrl+S` | Save file |
| `F5` | Run program |
| `F6` | Run with trace |
| `Enter` | Add current pattern |
| `Backspace` | Undo last segment |
| `Ctrl+Z` | Undo |
| `Ctrl+Shift+Z` | Redo |

File format:

```hex
# Hexlang program
south_east aqaa
north_east wqead
```

## Architecture

- `src/main.js` — Electron main process
- `src/index.html` — application UI
- `src/styles.css` — styling
- `src/editor.js` — hex-grid editor logic
- `src/app.js` — app integration and file I/O

## License

MIT
