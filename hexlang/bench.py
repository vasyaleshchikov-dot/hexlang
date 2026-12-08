"""Сравнение hexlang и Python на одинаковых задачах.

Запуск:
    python -m hexlang.bench
    python hexlang/bench.py

Каждая задача описана один раз и переводится в оба языка из шаблона,
поэтому сравнение честное: одинаковый алгоритм, одинаковая работа.
"""

from __future__ import annotations

import statistics
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from hexlang.highlevel import compile_source  # noqa: E402
from hexlang.runtime import Interpreter  # noqa: E402


@dataclass
class Task:
    name: str
    hl: str
    py: str
    note: str = ""


TASKS: list[Task] = [
    Task(
        "цикл 100k",
        """let i = 0;
let acc = 0;
while i < 100000 {
    acc = acc + i % 97;
    i = i + 1;
}
print(acc);""",
        """i = 0
acc = 0
while i < 100000:
    acc = acc + i % 97
    i = i + 1
print(acc)""",
        "арифметика в цикле",
    ),
    Task(
        "список 5k",
        """let i = 0;
let xs = [];
while i < 5000 {
    xs = xs + [i];
    i = i + 1;
}
print(len(xs));""",
        """i = 0
xs = []
while i < 5000:
    xs = xs + [i]
    i = i + 1
print(len(xs))""",
        "рост списка",
    ),
    Task(
        "fib(20) рекурсия",
        """def fib(n) {
    if n < 2 {
        return n;
    }
    return fib(n - 1) + fib(n - 2);
}
print(fib(20));""",
        """def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)
print(fib(20))""",
        "вызовы функций",
    ),
    Task(
        "строки 2k",
        """let i = 0;
let s = "";
while i < 2000 {
    s = s + "аб";
    i = i + 1;
}
print(len(s));""",
        """i = 0
s = ""
while i < 2000:
    s = s + "аб"
    i = i + 1
print(len(s))""",
        "конкатенация",
    ),
    Task(
        "класс 10k",
        """class P {
    def __init__(self, v) {
        self.v = v;
    }
    def twice(self) {
        return self.v * 2;
    }
}
let i = 0;
let total = 0;
while i < 10000 {
    let p = P(i);
    total = total + p.twice();
    i = i + 1;
}
print(total);""",
        """class P:
    def __init__(self, v):
        self.v = v
    def twice(self):
        return self.v * 2
i = 0
total = 0
while i < 10000:
    p = P(i)
    total = total + p.twice()
    i = i + 1
print(total)""",
        "объекты и методы",
    ),
    Task(
        "словарь 20k",
        """let i = 0;
let d = {};
while i < 20000 {
    d[str(i % 100)] = i;
    i = i + 1;
}
print(len(d));""",
        """i = 0
d = {}
while i < 20000:
    d[str(i % 100)] = i
    i = i + 1
print(len(d))""",
        "хеш-таблица",
    ),
]


def run_hexlang(source: str, output: list) -> None:
    compiled = compile_source(source)
    Interpreter(output=output.append, max_steps=200_000_000).execute(
        compiled.patterns, constants=compiled.constants, functions=compiled.functions
    )


def bench_hexlang(task: Task, repeat: int = 3) -> tuple[float, str]:
    best = float("inf")
    result = ""
    for _ in range(repeat):
        out: list[str] = []
        start = time.perf_counter()
        run_hexlang(task.hl, out)
        elapsed = time.perf_counter() - start
        best = min(best, elapsed)
        result = " ".join(str(x) for x in out)
    return best, result


def bench_python(task: Task, repeat: int = 3) -> tuple[float, str]:
    best = float("inf")
    result = ""
    for _ in range(repeat):
        out: list[str] = []
        start = time.perf_counter()
        exec(compile(task.py, "<bench>", "exec"), {"print": lambda v: out.append(v)})
        elapsed = time.perf_counter() - start
        best = min(best, elapsed)
        result = " ".join(str(x) for x in out)
    return best, result


def bench_compile(task: Task, repeat: int = 3) -> float:
    best = float("inf")
    for _ in range(repeat):
        start = time.perf_counter()
        compile_source(task.hl)
        best = min(best, time.perf_counter() - start)
    return best


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    print(f"{'задача':22} {'hexlang':>10} {'python':>10} {'разница':>10}  результат")
    print("-" * 78)
    ratios = []
    for task in TASKS:
        hl_time, hl_out = bench_hexlang(task)
        py_time, py_out = bench_python(task)
        ratio = hl_time / py_time if py_time else float("inf")
        ratios.append(ratio)
        same = "✓" if hl_out == py_out else f"≠ {hl_out} / {py_out}"
        print(
            f"{task.name:22} {hl_time*1000:8.1f} мс {py_time*1000:8.1f} мс "
            f"{ratio:9.1f}x  {same}"
        )

    print("-" * 78)
    print(f"{'медиана':22} {'':>10} {'':>10} {statistics.median(ratios):9.1f}x")
    print()
    print("Компиляция hexlang-исходника в узоры (не входит в замер выше):")
    for task in TASKS:
        print(f"  {task.name:22} {bench_compile(task)*1000:6.2f} мс")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
