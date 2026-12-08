"""«Книга Узоров» — документация hexlang в духе Hex Book.

``python -m hexlang book`` собирает ``index.html`` рядом с ``book.css`` и
``book.js`` и (по желанию) открывает его в браузере.
"""

from __future__ import annotations

from .build_book import build

__all__ = ["build"]
