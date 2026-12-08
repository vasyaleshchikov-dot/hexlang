"""Create icon.ico for the Hexlang Studio shortcut.

A hexagon outline on a dark background, written as a PNG payload inside an
ICO container (supported by Windows Vista and newer).
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

SIZE = 128
BG = (11, 15, 20)
EDGE = (88, 166, 255)
CORE = (91, 123, 215)


def hexagon_field(x: float, y: float) -> float:
    """Return the largest |p·n| over the six edge normals."""
    best = 0.0
    for k in range(6):
        angle = math.radians(60 * k)
        best = max(best, abs(x * math.cos(angle) + y * math.sin(angle)))
    return best


def render() -> list[list[tuple[int, int, int]]]:
    center = SIZE / 2 - 0.5
    circumradius = SIZE * 0.42
    inradius = circumradius * math.sqrt(3) / 2
    stroke = SIZE * 0.045

    pixels: list[list[tuple[int, int, int]]] = []
    for py in range(SIZE):
        row = []
        for px in range(SIZE):
            x = px - center
            y = py - center
            field = hexagon_field(x, y)

            # Anti-aliased hexagon outline.
            edge = 1.0 - min(1.0, abs(field - inradius) / stroke)
            edge = max(0.0, edge) ** 0.7

            # Soft inner glow plus a small center dot.
            inner = max(0.0, 1.0 - field / inradius) * 0.18
            dist = math.hypot(x, y)
            dot = max(0.0, 1.0 - dist / (SIZE * 0.075))

            r = BG[0] + (EDGE[0] - BG[0]) * edge + (CORE[0] - BG[0]) * (inner + dot)
            g = BG[1] + (EDGE[1] - BG[1]) * edge + (CORE[1] - BG[1]) * (inner + dot)
            b = BG[2] + (EDGE[2] - BG[2]) * edge + (CORE[2] - BG[2]) * (inner + dot)
            row.append((
                max(0, min(255, int(r))),
                max(0, min(255, int(g))),
                max(0, min(255, int(b))),
            ))
        pixels.append(row)
    return pixels


def png_bytes(pixels: list[list[tuple[int, int, int]]]) -> bytes:
    raw = bytearray()
    for row in pixels:
        raw.append(0)  # filter type: none
        for pixel in row:
            raw.extend(pixel)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def main() -> int:
    png = png_bytes(render())
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack(
        "<BBBBHHII",
        SIZE % 256, SIZE % 256, 0, 0, 1, 32, len(png), 22,
    )
    target = Path(__file__).resolve().parent / "icon.ico"
    target.write_bytes(header + entry + png)
    print(f"wrote {target} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
