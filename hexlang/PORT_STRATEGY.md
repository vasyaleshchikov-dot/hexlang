# Hexlang Port Strategy: Replacing Python

## Current Status (3/8 files ported)

| File | Lines | Status | Blocker |
|------|-------|--------|---------|
| `status.py` | 50 | ✅ PORTED | None |
| `control.py` | 154 | ✅ PORTED | None |
| `city.py` | 145 | ✅ PORTED | None |
| `config.py` | 127 | ❌ BLOCKED | Classes |
| `world.py` | 627 | ❌ BLOCKED | Classes |
| `daemon.py` | 325 | ❌ BLOCKED | Classes |
| `llm_gateway.py` | 199 | ❌ BLOCKED | Classes |
| `ai_assistant.py` | 433 | ❌ BLOCKED | Classes |

**Total: 3/8 files (38%) ported, 2060 lines total**

## Root Cause

Единственный критический блокер: **Classes**

- 5 из 8 файлов используют классы
- Без классов мы не можем портировать 84% кода (1730 из 2060 строк)

## Solution: Class Desugaring

Мы доказали, что классы можно эмулировать через dict + functions:

```python
# Python
class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    
    def move(self, dx, dy):
        self.x += dx
        self.y += dy

p = Point(3, 4)
p.move(1, 1)
```

```hexlang
# Hexlang (desugared)
def Point(x, y) {
    let self = {"__class__": "Point"};
    self["x"] = x;
    self["y"] = y;
    self["move"] = Point__move;
    return self;
}

def Point__move(self, dx, dy) {
    self["x"] = self["x"] + dx;
    self["y"] = self["y"] + dy;
}

let p = Point(3, 4);
p["move"](p, 1, 1);
```

## Implementation Plan

### Phase 1: Classes (1-2 дня)

**Goal**: Портировать `config.py` и `world.py`

Tasks:
1. [ ] Update `port.py` to handle `ast.ClassDef`
2. [ ] Generate constructor functions
3. [ ] Generate method functions with `self` parameter
4. [ ] Handle `self.attr` → `self["attr"]` transformation
5. [ ] Test on `config.py` (simplest case)
6. [ ] Test on `world.py` (complex case)

**Impact**: +2 files (5/8 total, 63%)

### Phase 2: Dataclasses (1 день)

**Goal**: Автоматическая генерация `__init__` для dataclasses

Tasks:
1. [ ] Detect `@dataclass` decorator
2. [ ] Auto-generate `__init__` from type hints
3. [ ] Generate `__repr__`, `__eq__`

**Impact**: Упрощает `config.py`, `world.py`

### Phase 3: FFI Modules (2-3 дня)

**Goal**: Доступ к Python stdlib из hexlang

Tasks:
1. [ ] `json` module
2. [ ] `pathlib` module
3. [ ] `os` module
4. [ ] `datetime` module
5. [ ] `sqlite3` module
6. [ ] `urllib` module

**Impact**: +3 files (8/8 total, 100%)

### Phase 4: Async/Threading (2-3 дня)

**Goal**: Портировать `daemon.py`

Tasks:
1. [ ] FFI wrapper for `threading`
2. [ ] FFI wrapper for `http.server`
3. [ ] Basic async/await syntax

**Impact**: +1 file (8/8 total, 100%)

## Priority Matrix

| Feature | Files | Lines | Priority | Effort |
|---------|-------|-------|----------|--------|
| Classes | 5 | 1730 | **Critical** | Medium |
| FFI (json, pathlib) | 6 | ~500 | **High** | Low |
| FFI (sqlite3, urllib) | 3 | ~300 | **High** | Low |
| Dataclasses | 2 | ~200 | **Medium** | Low |
| Threading | 2 | ~200 | **Medium** | Medium |
| Async/await | 1 | ~100 | **Low** | High |

## Quick Wins

### 1. Classes → Dicts (2 дня)
- Реализовать в `port.py`
- Тест на `config.py`
- **Результат**: 5/8 файлов портированы

### 2. FFI Modules (1 день)
- Добавить `pyimport` для stdlib
- **Результат**: Все файлы используют json, pathlib

### 3. Threading (1 день)
- FFI wrapper для `threading.Thread`
- **Результат**: `daemon.py` портирован

## Expected Timeline

| Week | Goal | Files | Progress |
|------|------|-------|----------|
| Week 1 | Classes + FFI | 5/8 | 63% |
| Week 2 | Threading + Async | 8/8 | 100% |

## Alternative Strategy

Если полная реализация классов слишком сложна:

1. **Ручной порт**: Писать desugared версии вручную
2. **Гибрид**: Оставить классы в Python, вызывать через FFI
3. **Упрощение**: Использовать только dicts + functions с самого начала

## Recommendation

**Начать с Phase 1 (Classes)**:
- Это разблокирует 84% кода
- Мы уже доказали, что подход работает
- Остальное — FFI обёртки, которые тривиальны

**Не трогать**:
- Tkinter (оставить в Python)
- PIL/Image (оставить в Python)
- CTypes (оставить в Python)

Эти библиотеки лучше вызывать через `pyimport` из hexlang, чем реимплементировать.

## Success Criteria

Мы достигли цели, когда:

1. ✅ `python -m hexlang.port file.py -o file.hl` работает без ошибок
2. ✅ `python -m hexlang hl file.hl` даёт тот же результат что `python file.py`
3. ✅ 8/8 файлов портированы
4. ✅ Все тесты проходят
5. ✅ Производительность в пределах 2x от Python

## Next Action

**Сегодня**: Реализовать classes в `port.py`

1. Открыть `hexlang/port.py`
2. Добавить обработку `ast.ClassDef`
3. Тест на `test_class.py`
4. Портировать `config.py`
5. Портировать `world.py`