# Hexlang Roadmap: Replacing Python

> **Статус на 0.2.0.** Всё из «Phase 1» и «Phase 2» ниже уже работает:
> классы, декораторы, `yield`, `*args`, f-строки, целое деление, а FFI к
> `json`, `pathlib`, `sqlite3`, `urllib`, `threading` идёт через `pyimport`.
> Контрольный набор возможностей Python: **43/43**.
> Актуальное состояние — [PORT_STATUS.md](PORT_STATUS.md), справка по языку —
> [LANGUAGE.md](LANGUAGE.md). Этот файл оставлен как история плана.

## Current State

Hexlang уже поддерживает:
- ✅ Функции, условия, циклы
- ✅ Списки, словари, множества, кортежи
- ✅ Импорты, comprehensions, f-strings (со спеками формата)
- ✅ Исключения `try`/`catch`/`finally`/`raise`
- ✅ Лямбды, tuple unpacking
- ✅ Классы, наследование, переопределение
- ✅ Декораторы
- ✅ `yield` (накопитель)
- ✅ `*args`, `**kwargs` в вызове
- ✅ `//`, `str * n`, `"%s" % (...)`

## Что нужно для наших проектов

На основе анализа 16 файлов в `assistant/` и `emergence-world/`:

### Phase 1: Критически важно (без этого не портировать)

| Feature | Файлы | Сложность | План |
|---------|-------|-----------|------|
| **Классы** | 11 файлов | Высокая | Реализовать через dict + метаданные |
| **Dataclasses** | 2 файла | Средняя | Автогенерация `__init__` |
| **Threading** | 4 файла | Высокая | Интеграция с Python threading |
| **Subprocess** | 6 файлов | Низкая | FFI вызов `subprocess` |
| **JSON** | 16 файлов | Низкая | FFI вызов `json` |
| **Pathlib** | 16 файлов | Низкая | FFI вызов `pathlib` |

### Phase 2: Важно (для полноценной работы)

| Feature | Файлы | Сложность | План |
|---------|-------|-----------|------|
| **SQLite** | 2 файла | Средняя | FFI вызов `sqlite3` |
| **HTTP/urllib** | 2 файла | Средняя | FFI вызов `urllib` |
| **Random** | 3 файла | Низкая | FFI вызов `random` |
| **Datetime** | 7 файлов | Низкая | FFI вызов `datetime` |
| **OS/Signal** | 4 файла | Низкая | FFI вызов `os`, `signal` |
| **Time** | 7 файлов | Низкая | FFI вызов `time` |

### Phase 3: GUI и специфичные библиотеки

| Feature | Файлы | Сложность | План |
|---------|-------|-----------|------|
| **Tkinter** | 3 файла | Очень высокая | Оставить в Python, вызывать через FFI |
| **PIL/Image** | 1 файл | Средняя | FFI вызов `PIL` |
| **Requests** | 1 файл | Средняя | FFI вызов `requests` |
| **MSS** | 1 файл | Средняя | FFI вызов `mss` |
| **CTypes** | 1 файл | Высокая | FFI вызов `ctypes` |

## Стратегия: Python FFI

Вместо реимплементации всего стандартной библиотеки Python, используем **FFI (Foreign Function Interface)**:

```hexlang
# Вместо написания json parser в hexlang:
let json = pyimport("json");
let data = json.loads(text);

# Вместо реимплементации sqlite3:
let sqlite3 = pyimport("sqlite3");
let conn = sqlite3.connect("data.db");

# Вместо реимплементации threading:
let threading = pyimport("threading");
let t = threading.Thread(target=my_function);
t.start();
```

## Что нужно реализовать в VM

### 1. Классы (Phase 1)

```python
# Python
class Person:
    def __init__(self, name):
        self.name = name
    
    def greet(self):
        return f"Hello, {self.name}!"

p = Person("Alice")
print(p.greet())
```

```hexlang
# Hexlang (транслируется в)
def Person__init__(self, name) {
    self.name = name;
}

def Person__greet(self) {
    return "Hello, " + self.name + "!";
}

let Person = {
    "__init__": Person__init__,
    "greet": Person__greet,
    "__class__": "Person"
};

def Person_new(name) {
    let self = {"__class__": "Person"};
    Person__init__(self, name);
    return self;
}

let p = Person_new("Alice");
print(p.greet());
```

### 2. Dataclasses (Phase 1)

```python
# Python
from dataclasses import dataclass

@dataclass
class Point:
    x: float = 0.0
    y: float = 0.0
```

```hexlang
# Hexlang (автогенерация)
def Point__init__(self, x, y) {
    self.x = x;
    self.y = y;
}

# Сравнение, repr и т.д. генерируются автоматически
```

### 3. Threading (Phase 1)

```python
# Python
import threading

def worker():
    print("Working...")

t = threading.Thread(target=worker)
t.start()
t.join()
```

```hexlang
# Hexlang (через FFI)
let threading = pyimport("threading");
let t = threading.Thread(target=worker);
t.start();
t.join();
```

## Приоритеты реализации

### Неделя 1: FFI + Классы
- [ ] Улучшить FFI для работы с Python объектами
- [ ] Реализовать трансляцию классов
- [ ] Реализовать dataclasses
- [ ] Тест на `emergence-world/config.py`

### Неделя 2: Стандартная библиотека
- [ ] FFI обёртки для json, pathlib, os
- [ ] FFI обёртки для datetime, time, random
- [ ] FFI обёртки для sqlite3, urllib
- [ ] Тест на `assistant/agent-autonomy/status.py`

### Неделя 3: Concurrency
- [ ] FFI обёртки для threading, subprocess
- [ ] Базовая поддержка async/await
- [ ] Тест на `emergence-world/daemon.py`

### Неделя 4: GUI и специфичные библиотеки
- [ ] FFI обёртки для tkinter (или оставить в Python)
- [ ] FFI обёртки для PIL, requests
- [ ] Полный порт `assistant/agent-command-center/control.py`

## Критерий успеха

Мы сможем сказать "hexlang готов", когда:

1. ✅ `python -m hexlang.port file.py -o file.hl` работает без ошибок
2. ✅ `python -m hexlang hl file.hl` даёт тот же результат что `python file.py`
3. ✅ Для 80% файлов в `assistant/` и `emergence-world/` порт проходит автоматически
4. ✅ Остальные 20% требуют только тривиальных изменений (< 5 строк)

## Текущий прогресс

| Файл | Строки | Статус |
|------|--------|--------|
| `status.py` | 49 | ✅ Портирован |
| `control.py` | 153 | ✅ Портирован |
| `city.py` | 144 | ✅ Портирован |
| `config.py` | 126 | ❌ Нужны dataclasses |
| `world.py` | 626 | ❌ Нужны классы |
| `daemon.py` | 324 | ❌ Нужны threading, HTTP |
| `llm_gateway.py` | 198 | ❌ Нужны HTTP, dataclasses |
| `activity_daemon.py` | 964 | ❌ Нужны SQLite, threading |

## Следующий шаг

Реализовать **классы** в hexlang — это разблокирует портирование 11 из 16 файлов.