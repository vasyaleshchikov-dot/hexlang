"""ASCII and SVG renderers for one or more patterns."""

from __future__ import annotations

import html
import math
from typing import Iterable

from .pattern import Pattern


def render_ascii(patterns: Iterable[Pattern], labels: bool = True) -> str:
    chunks: list[str] = []
    for index, pattern in enumerate(patterns):
        title = f"[{index}] {pattern.to_text()}" if labels else pattern.to_text()
        chunks.append(title)
        chunks.append(pattern.to_ascii())
    return "\n".join(chunks)


def render_svg(
    patterns: Iterable[Pattern],
    title: str = "hexlang",
    size: int = 320,
    columns: int = 3,
) -> str:
    patterns = list(patterns)
    if not patterns:
        patterns = [Pattern("east", "")]
    rows = math.ceil(len(patterns) / columns)
    width = size * columns
    height = size * rows + 46
    parts = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' "
        f"viewBox='0 0 {width} {height}'>",
        "  <rect width='100%' height='100%' fill='#0d1117'/>",
        f"  <text x='{width/2:.1f}' y='24' text-anchor='middle' "
        f"font-family='monospace' font-size='16' fill='#c9d1d9'>{html.escape(title)}</text>",
    ]
    for index, pattern in enumerate(patterns):
        col = index % columns
        row = index // columns
        x = col * size
        y = row * size + 40
        inner = pattern.to_svg(size=size, margin=24, title=False)
        inner = inner.replace("<svg ", f"<svg x='{x}' y='{y}' ", 1)
        parts.append(f"  <g>{inner}</g>")
        parts.append(
            f"  <text x='{x + size/2:.1f}' y='{y + size - 8}' text-anchor='middle' "
            f"font-family='monospace' font-size='11' fill='#8b949e'>"
            f"{html.escape(pattern.to_text())}</text>"
        )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"
