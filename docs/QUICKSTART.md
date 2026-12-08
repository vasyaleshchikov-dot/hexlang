# Быстрый старт

Пять минут — от пустой папки до работающей программы.

## 1. Установка

Нужен **Python 3.10+**, сторонних зависимостей нет.

Из репозитория:

```bash
pip install "hexlang @ https://github.com/vasyaleshchikov-dot/hexlang/archive/refs/heads/main.zip"
```

Или скачайте `hexlang-0.4.0-py3-none-any.whl` из
[Releases](https://github.com/vasyaleshchikov-dot/hexlang/releases) и поставьте
его:

```bash
pip install hexlang-0.4.0-py3-none-any.whl
```

Или склонируйте репозиторий и запускайте прямо из него:

```bash
git clone https://github.com/vasyaleshchikov-dot/hexlang.git
cd hexlang
python -m hexlang --help
```

Дальше в примерах используется `hexlang`; из папки репозитория без установки
пишите `python -m hexlang`.

Проверить, что всё живо:

```bash
hexlang number 42
```

Печатает узор и значение:

```text
south_east aqaaweea
value: 42
```

## 2. Первая программа на узорах (`.hex`)

Создайте `hello.hex`:

```text
# 2 + 3 -> print
south_east aqaaww
south_east aqaawww
north_east waaw
north_east de
```

Запустите:

```bash
hexlang run hello.hex --stack
```

Что происходит: каждая строка — один узор. Числа тоже узоры (`aqaa` — ноль,
`w` — «+1», `q` — «+5», `a` — «×2», `d` — «÷2»). `waaw` складывает два числа
со стека, `de` печатает верхнее.

Полезные команды:

```bash
hexlang check hello.hex            # проверить узоры, не выполняя
hexlang render hello.hex --svg out.svg   # картинка узора
hexlang patterns                   # список всех действий
```

## 3. Первая программа на `.hl`

Высокий уровень выглядит как Python. Создайте `hello.hl`:

```text
let name = "hexlang";
print(f"привет, {name}!");

let total = 0;
for x in [1, 2, 3, 4] {
    total = total + x;
}
print(f"сумма: {total}");
```

Запустите:

```bash
hexlang hl hello.hl
```

Посмотреть, в какие узоры это компилируется:

```bash
hexlang compile hello.hl -o hello.hex
hexlang render hello.hex
```

## 4. Редактор в браузере

```bash
hexlang editor --open
```

Откроется `http://127.0.0.1:8765/`: гекс-сетка, рисование мышью, библиотека
действий, запуск и экспорт `.hex`.

## 5. Книга узоров

```bash
hexlang book --open
```

Справка в духе документации Hex Casting: оглавление, записи от первого лица,
узоры нарисованы рядом с текстом. Собирается из живого реестра действий,
поэтому не отстаёт от движка.

## Куда дальше

- `hexlang/LANGUAGE.md` — полный справочник по языку.
- `hexlang/PORT_STATUS.md` — что из Python переводится, а что остаётся в Python.
- `hexlang/examples/` — готовые программы: калькулятор, фигуры, великие узоры.
- `hexlang/bench.py` — сравнение скорости с CPython.
