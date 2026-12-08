# hexlang

Язык, исходник которого — узоры на гексагональной сетке. Hex Casting дал
только форму записи (направление старта, углы, числовые литералы);
совместимости с Minecraft нет.

Два уровня:

| Уровень | Файл | Что это |
|---|---|---|
| низкий | `.hex` | по одному узору на строку, работа со стеком |
| высокий | `.hl` | Python-подобный синтаксис, компилируется в узоры |

Полная справка по языку — [LANGUAGE.md](LANGUAGE.md). Как переносить
Python-код — [PORT_STATUS.md](PORT_STATUS.md). Документация в духе Hex
Casting — [book/index.html](book/index.html).

---

## Быстрый старт

```bash
# низкий уровень
python -m hexlang run hexlang/examples/hello.hex --stack
python -m hexlang number 42
python -m hexlang patterns

# высокий уровень
python -m hexlang hl hexlang/examples/program.hl
python -m hexlang compile hexlang/examples/program.hl -o out.hex

# визуальный редактор
python -m hexlang editor --open      # http://127.0.0.1:8765/
```

---

## Высокоуровневый слой за минуту

```text
class Point {
    def __init__(self, x, y) {
        self.x = x;
        self.y = y;
    }
    def total(self) { return self.x + self.y; }
}

let p = Point(2, 3);
print(f"сумма: {p.total()}");       # сумма: 5

def squares(n) {
    let i = 0;
    while i < n {
        yield i * i;
        i = i + 1;
    }
}
print(squares(4));                  # [0, 1, 4, 9]
```

---

## Что поддерживается

Язык покрывает подмножество Python, достаточное для реальных скриптов:

- переменные, распаковка, присваивание по индексу и атрибуту;
- int и float (тип сохраняется), строки, f-строки со спеками формата;
- списки, словари, множества, срезы, comprehensions;
- `if` / `while` / `for` / `break` / `continue`;
- функции, `*args`, `**kwargs` в вызове, замыкания, рекурсия;
- **классы**: конструктор, методы, атрибуты, наследование, переопределение;
- **декораторы**;
- **генераторы** (`yield` — с ограничением, см. LANGUAGE.md §3);
- `try` / `catch` / `finally` / `raise`;
- `import`, `from ... import`, `pyimport`, `pycall`.

Чего нет: `async`/потоков, `@property`, `super()`, метаклассов. Это остаётся
в Python и вызывается через `pyimport`.

### Великие узоры

Большой узор — блок кода на семи ячейках: центр (тело) и шесть ролей
(`pre`, `guard`, `else`, `catch`, `finally`, `repeat`). Позиция ячейки
задаёт роль, поэтому рисунок и есть структура программы.

```text
@great hi 0
  center
    south_east aqaawqeeea
    north_east www
    north_east de
@end
@call hi
```

Блок компилируется в плоский список операций (числа разобраны, действия
найдены), поэтому вызов идёт быстрее обычного цикла по узорам — около
**1.3×** на штрих. Подробности и все семь ячеек — `LANGUAGE.md`,
готовый пример — `examples/great.hex`.

---

## Документация: «Книга Узоров»

Справка оформлена как книга в духе документации Hex Casting: оглавление,
записи от первого лица, узоры нарисованы тут же, а великие узоры разложены по
семи ячейкам. Файл — `hexlang/book/index.html`, он самодостаточен (рядом только
`book.css` и `book.js`).

```bash
python -m hexlang book          # пересобрать из живого реестра действий
python -m hexlang book --open   # и открыть в браузере
```

Книга собирается из `book/build_book.py`: карточки справочника берутся из
`default_registry()`, поэтому справочник не отстаёт от движка. Если добавили
действие и не отнесли его к категории — сборка упадёт с понятной ошибкой
(это проверяет `tests/test_book.py`). Ту же книгу отдаёт локальный сервер по
адресу `/book/` — удобно открыть с телефона в своей сети.

---

## Скорость

Замер: `python -m hexlang bench`.

| Задача | hexlang | Python | Разница |
|---|---|---|---|
| цикл 100 000 | 639 мс | 6.4 мс | 100× |
| список 5 000 | 49 мс | 15.7 мс | 3× |
| fib(20) | 118 мс | 0.6 мс | 210× |
| строки 2 000 | 12 мс | 0.4 мс | 34× |
| класс 10 000 | 180 мс | 6.3 мс | 29× |
| словарь 20 000 | 940 мс | 13.3 мс | 71× |

Медиана — около 50× медленнее CPython. За последнее время удалось ускорить
горячий путь примерно в 7 раз (основное — кратчайшая запись числовых
литералов: `8192` занимал 825 шагов, теперь 16).

**hexlang не быстрее Python и не будет**: это интерпретатор поверх Python.
Обогнать CPython можно только компиляцией в байткод или JIT — это отдельный
проект. Подробный разбор — в [LANGUAGE.md](LANGUAGE.md) §6.

---

## Проверка

```bash
python -m unittest hexlang.test_hexlang hexlang.tests.test_compat hexlang.test_server -v
python -m unittest hexlang.tests.test_studio -v   # API Studio
python -m hexlang.bench
python -m hexlang.selfcheck
```

- `test_hexlang` — базовые тесты языка (33);
- `tests/test_compat` — совместимость с Python и защита от коллизий узоров (61);
- `test_server` — API простого редактора (11);
- `tests/test_studio` — запуск `.hl` из Studio (15);
- `tests/test_great` — великие узоры: фазы, аргументы, кеш операций (29);
- `tests/test_book` — сборка «Книги Узоров» и полнота справочника (22);
- `bench` — сравнение с Python на одинаковых задачах.

## Hexlang Studio (приложение на рабочем столе)

Ярлык **Hexlang Studio** запускает всё одним кликом: поднимает сервер,
открывает окно, гасит сервер при закрытии. Внутри два режима — рисование
узоров и **редактор кода `.hl`** с запуском по `Ctrl+Enter`.

Пересобрать: `powershell -NoProfile -ExecutionPolicy Bypass -File hexlang\studio\build_studio.ps1`,
подробности — [studio/README.md](studio/README.md).

---

## Структура

```text
hexlang/
  pattern.py        # узоры, геометрия, кратчайшие числовые литералы
  great.py          # великие узоры: семь ячеек, фазы блока
  runtime.py        # стек, действия, классы, f-строки, вызовы
  highlevel.py      # лексер, парсер, компилятор .hl
  iota.py           # значения и их печать
  render.py         # ASCII и SVG
  cli.py            # python -m hexlang
  bench.py          # сравнение с Python
  server.py         # локальный сервер редактора
  book/             # «Книга Узоров»: build_book.py + index.html
  port.py           # конвертер Python -> hexlang
  pilots/           # порты реальных проектов
  editor/           # визуальный редактор (HTML/CSS/JS)
  tests/            # тесты совместимости
  examples/
```

---

## Визуальный редактор

```bash
python -m hexlang editor --open
```

Гекс-сетка, рисование мышью, библиотека действий, числа, запуск программы и
экспорт `.hex`. Поведение рисования — из Hex Casting: точки вокруг курсора,
направление по углу drag’а, отмена назад. Подробности —
[editor/REFERENCE.md](editor/REFERENCE.md).

---

## Инструменты

- **VS Code**: расширение **Hexlang** — программы рисуются на гекс-сетке,
  запуск по `F5` без терминала. Установка: `code --install-extension
  vscode\hexlang-*.vsix` или `powershell -File vscode\install.ps1`.
  Подробности — [vscode/README.md](../vscode/README.md).
- **Desktop**: Electron-редактор (`cd desktop; npm install; npm start`).

---

## Ограничения

- Не эмулятор Hex Casting, экспорта в Minecraft нет.
- `async`, потоки, GUI — через `pyimport` в Python.
- Генераторы не ленивы: функция с `yield` выполняется целиком и отдаёт список.
- Классы плоские: нет `@property`, `super()`, MRO.
- `//` в начале строки считается комментарием, если за ним не цифра:
  `x // 2` — целое деление, `// текст` — комментарий.
