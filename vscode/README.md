# Hexlang для VS Code

Расширение **Hexlang: язык, нарисованный на гекс-сетке** — можно рисовать
программы прямо в редакторе. Стрелки рисуют линии — как в Hex Casting; цифры
1–6 задают стартовое направление.

![badge](https://img.shields.io/badge/VS%20Code-%5E1.74-blue)

Нужен установленный **Python 3.10+** и пакет `hexlang`:

```bash
pip install "hexlang @ https://github.com/vasyaleshchikov-dot/hexlang/archive/refs/heads/main.zip"
```

Если пакет лежит не рядом с проектом, укажите путь в настройке `hexlang.root`
(это родитель каталога `hexlang/` с `__init__.py`).

## Установка

### Способ 1: готовый `.vsix`

Прямая ссылка на файл:

```text
https://github.com/vasyaleshchikov-dot/hexlang/releases/download/v0.4.0/hexlang-0.4.0.vsix
```

1. Скачайте файл по ссылке выше (или возьмите из раздела Releases).
2. В VS Code: `Ctrl+Shift+P` → **Extensions: Install from VSIX…** → выберите файл.
3. Перезапустите VS Code.

Или из терминала — одной командой, без ручного скачивания:

```powershell
code --install-extension "https://github.com/vasyaleshchikov-dot/hexlang/releases/download/v0.4.0/hexlang-0.4.0.vsix"
```

Проверить, что встало:

```powershell
code --list-extensions --show-versions | Select-String hexlang
# katana.hexlang@0.4.0
```

### Способ 2: из исходников

```bash
cd vscode
npm install
npm run compile
npx vsce package
code --install-extension hexlang-0.4.0.vsix
```

## Первая программа

1. `Ctrl+Shift+P` → **Hexlang: Создать программу (пустую)**
2. Назовите файл, например `hello.hex`.
3. Рисуйте линии: потяните мышью от точки — появится отрезок нужного
   направления.
4. Пробел — переключить режим, `Enter` — подтвердить отрезок.
5. Нажмите **F5** — программа выполнится, результат появится в терминале.

Готовая программа (`hello.hex`) выводит `5`:

```text
south_east aqaaw
south_east aqaaww
north_east waaw
north_east de
```

## Управление

| Клавиша | Действие |
|---|---|
| перетащить мышь от точки | нарисовать отрезок |
| `Enter` | подтвердить отрезок |
| `Backspace` | убрать последний отрезок |
| `Esc` | отменить текущий отрезок |
| `Ctrl+Z` / `Ctrl+Y` | отменить / повторить |
| `F5` | запустить программу |
| `Ctrl+0` / `Ctrl+9` | масштаб 100% / по размеру окна |

## Как читать узор

Штрих — это `направление` + `углы`:

```text
south_east aqaaw
```

- `south_east` — с какого направления начинается первый отрезок;
- `aqaaw` — повороты пера: `w` вперёд, `q` влево, `e` вправо, `a`/`d` —
  резкий поворот влево/вправо.

Число — тоже узор. Например, `north_east de` печатает верхнее значение со
стека.

## Настройки

| Настройка | Значение |
|---|---|
| `hexlang.root` | каталог пакета hexlang (родитель `hexlang/__init__.py`) |
| `hexlang.python` | путь к Python (по умолчанию `python`) |

## Лицензия

MIT. Поведение рисования вдохновлено
[Hex Casting](https://github.com/FallingColors/HexMod) (MIT); подробности —
[`editor/NOTICE.md`](https://github.com/vasyaleshchikov-dot/hexlang/blob/main/hexlang/editor/NOTICE.md).
Репозиторий языка: https://github.com/vasyaleshchikov-dot/hexlang.
