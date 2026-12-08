"""A Python-like front-end that compiles to Hexlang patterns.

Supported surface language (a practical subset, not full Python):

    let x = 2 + 3;
    let items = [1, 2, 3];
    def double(n) { return n * 2; }
    for item in items { print(double(item)); }
    import json;
    let data = json.loads(read_text("data.json"));

Values are Python objects at runtime: numbers, strings, lists, dicts, modules,
and callables. Control flow is compiled to the same jump/load/store patterns
the low-level language uses; function calls use a small frame in the VM.
"""

from __future__ import annotations

import importlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Sequence

from .pattern import Pattern


class CompileError(ValueError):
    """Raised when the high-level source cannot be compiled."""


def _fraction(value: object):
    """Fraction импортируется лениво (5–7 мс при старте)."""
    from fractions import Fraction

    return Fraction(str(value))


def _pathlib():
    """pathlib импортируется лениво: он стоит ~5 мс при старте CLI."""
    import pathlib

    return pathlib


def _format_iota(value: Any) -> str:
    """Ленивая обёртка над iota.format_iota (не тянуть модуль на старте)."""
    from .iota import format_iota

    return format_iota(value)


# ---------------------------------------------------------------------------
# Builtins available without an import
# ---------------------------------------------------------------------------
def _read_text(path: Any, encoding: str = "utf-8") -> str:
    if hasattr(path, "read_text"):
        return path.read_text(encoding=encoding)
    return _pathlib().Path(path).read_text(encoding=encoding)


def _write_text(path: Any, text: str, encoding: str = "utf-8") -> str:
    if hasattr(path, "write_text"):
        path.write_text(str(text), encoding=encoding)
        return str(path)
    target = _pathlib().Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(str(text), encoding=encoding)
    return str(target)


def _read_json(path: Any) -> Any:
    return json.loads(_read_text(path))


def _write_json(path: str, value: Any) -> str:
    return _write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def _exists(path: str) -> bool:
    return _pathlib().Path(path).exists()


def _listdir(path: str = ".") -> list[str]:
    return sorted(p.name for p in _pathlib().Path(path).iterdir())


def _mkdir(path: str) -> str:
    Path(path).mkdir(parents=True, exist_ok=True)
    return path


def _pyimport(name: str) -> Any:
    return importlib.import_module(name)


def _sys_path_add(path: str) -> str:
    import sys

    value = str(path)
    if value not in sys.path:
        sys.path.insert(0, value)
    return value


def _format_value(value: Any, spec: str = "") -> str:
    """Python's format() for f-string specs such as ``:05d`` or ``:.2f``."""
    try:
        return format(value, spec)
    except (TypeError, ValueError):
        return str(value)


def _hex_str(value: Any) -> str:
    """Python-like ``str`` without distracting ``.0`` on whole numbers."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool) or value is None:
        return _format_iota(value)
    if isinstance(value, (int, float)):
        return _format_iota(value)
    if isinstance(value, (list, tuple, dict)):
        return _format_iota(value)
    return str(value)


def fstring_part(value: Any, spec: str = "") -> str:
    """Одна часть f-строки: значение плюс спецификация формата.

    Ведёт себя как Python: без спеки печатает значение по-питоновски,
    со спекой — через format(). Пустая спека не означает «формат по
    умолчанию» для строк, поэтому ветки разделены явно.
    """
    if spec:
        try:
            # Числовые узоры несут float, поэтому format(3.0, "05d") падает.
            # Приводим целое значение к int, как сделал бы Python с литералом.
            if isinstance(value, float) and value.is_integer():
                value = int(value)
            return format(value, spec)
        except (TypeError, ValueError):
            return _hex_str(value)
    return _hex_str(value)


def _pycall(name: str, *args: Any) -> Any:
    module_name, _, attr = name.rpartition(".")
    if not module_name:
        raise ValueError("pycall expects 'module.function'")
    return getattr(importlib.import_module(module_name), attr)(*args)


BUILTINS: dict[str, Any] = {
    "print": print,
    "len": len,
    "str": _hex_str,
    "format": _format_value,
    "Path": __import__("pathlib").Path,
    "int": int,
    "float": float,
    "bool": bool,
    "list": list,
    "dict": dict,
    "tuple": tuple,
    "range": range,
    "sum": sum,
    "min": min,
    "max": max,
    "abs": abs,
    "round": round,
    "sorted": sorted,
    "enumerate": enumerate,
    "zip": zip,
    "type": type,
    "read_text": _read_text,
    "write_text": _write_text,
    "read_json": _read_json,
    "write_json": _write_json,
    "exists": _exists,
    "listdir": _listdir,
    "mkdir": _mkdir,
    "pyimport": _pyimport,
    "pycall": _pycall,
    "sys_path_add": _sys_path_add,
    "__import__": importlib.import_module,
    "getattr": getattr,
    "setattr": setattr,
    "hasattr": hasattr,
    "open": open,
    "isinstance": isinstance,
    "repr": repr,
    "any": any,
    "all": all,
    "set": set,
    "Counter": __import__("collections").Counter,
}

BUILTINS["__name__"] = "__main__"
BUILTINS["sys"] = __import__("sys")
BUILTINS["os"] = __import__("os")
BUILTINS["json"] = json
# pathlib импортируется лениво, поэтому Path подставляется при первом обращении
# через прокси-функцию, а не на старте модуля.


def _path_builtin(path: Any = ".") -> Any:
    return _pathlib().Path(path)


BUILTINS["Path"] = _path_builtin


class HexExit(Exception):
    """Raised by ``exit()`` / ``sys.exit()`` to stop the program."""


def _exit(code: int | str | None = 0) -> None:
    raise HexExit(code)


BUILTINS["exit"] = _exit
BUILTINS["SystemExit"] = HexExit
BUILTINS["Exception"] = Exception
BUILTINS["ValueError"] = ValueError
BUILTINS["KeyError"] = KeyError
BUILTINS["TypeError"] = TypeError
BUILTINS["FileNotFoundError"] = FileNotFoundError
BUILTINS["OSError"] = OSError
sys_module = BUILTINS["sys"]
if not hasattr(sys_module, "exit"):
    # sys.exit is a real Python function; keeping it is fine.
    pass


# ---------------------------------------------------------------------------
# Lexer
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


_TOKEN_RE = re.compile(
    r"""
    (?P<space>[ \t\r]+)
  | (?P<comment>\#[^\n]*|//(?!\s*\d)[^\n]*)
  | (?P<newline>\n)
  | (?P<string>[fF]?"(?:\\.|[^"\\])*"|[fF]?'(?:\\.|[^'\\])*')
  | (?P<number>\d+(?:\.\d+)?)
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>\*\*|//|<<|>>|==|!=|>=|<=|\+=|-=|\*=|/=|%=|[-+*/%<>=()\[\]{},;:.|&^@])
""",
    re.VERBOSE,
)

_KEYWORDS = {
    "let", "if", "else", "while", "for", "in", "def", "return",
    "print", "true", "false", "null", "and", "or", "not",
    "import", "from", "as", "break", "continue", "try", "catch", "except",
    "raise", "finally", "with", "lambda", "class",
}


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    line = 1
    column = 1
    position = 0
    while position < len(source):
        match = _TOKEN_RE.match(source, position)
        if match is None:
            raise CompileError(
                f"line {line}, column {column}: unexpected character {source[position]!r}"
            )
        kind = match.lastgroup or ""
        value = match.group()
        position = match.end()
        if kind in {"space", "comment"}:
            column += len(value)
            continue
        if kind == "newline":
            line += 1
            column = 1
            continue
        tokens.append(Token(kind, value, line, column))
        column += len(value)
    tokens.append(Token("eof", "", line, column))
    return tokens


# ---------------------------------------------------------------------------
# AST
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Number:
    # int для целых литералов, float для дробных: тип сохраняется до Python.
    value: int | float


@dataclass(frozen=True)
class String:
    value: str


@dataclass(frozen=True)
class FString:
    """f-строка: чередование литералов и выражений со спекой формата.

    ``parts`` содержит либо ``str`` (литерал), либо ``(index, spec)``,
    где ``index`` указывает в ``nodes``.
    """

    parts: tuple[object, ...]
    nodes: tuple[object, ...] = ()


@dataclass(frozen=True)
class Bool:
    value: bool


@dataclass(frozen=True)
class Null:
    pass


@dataclass(frozen=True)
class Variable:
    name: str


@dataclass(frozen=True)
class ListLiteral:
    items: tuple["Node", ...]


@dataclass(frozen=True)
class DictLiteral:
    items: tuple[tuple["Node | None", "Node"], ...]


@dataclass(frozen=True)
class SetLiteral:
    items: tuple["Node", ...]


@dataclass(frozen=True)
class ListComp:
    elt: "Node"
    name: str | tuple[str, ...]
    iterable: "Node"
    conditions: tuple["Node", ...]


@dataclass(frozen=True)
class DictComp:
    key: "Node"
    value: "Node"
    name: str | tuple[str, ...]
    iterable: "Node"
    conditions: tuple["Node", ...]


@dataclass(frozen=True)
class Unary:
    op: str
    value: "Node"


@dataclass(frozen=True)
class Binary:
    op: str
    left: "Node"
    right: "Node"


@dataclass(frozen=True)
class Attribute:
    obj: "Node"
    name: str


@dataclass(frozen=True)
class Index:
    obj: "Node"
    key: "Node"


@dataclass(frozen=True)
class Slice:
    obj: "Node"
    start: "Node | None"
    stop: "Node | None"
    step: "Node | None"


@dataclass(frozen=True)
class Call:
    callee: "Node"
    args: tuple["Node", ...]
    kwargs: tuple[tuple[str, "Node"], ...] = ()


@dataclass(frozen=True)
class IfExp:
    condition: "Node"
    body: "Node"
    orelse: "Node"


@dataclass(frozen=True)
class Lambda:
    params: tuple[str, ...]
    body: "Node"


@dataclass(frozen=True)
class Let:
    name: str
    value: "Node"


@dataclass(frozen=True)
class Assign:
    name: str
    value: "Node"


@dataclass(frozen=True)
class IndexAssign:
    obj: "Node"
    key: "Node"
    value: "Node"


@dataclass(frozen=True)
class TupleAssign:
    names: tuple[str, ...]
    value: "Node"


@dataclass(frozen=True)
class AttributeAssign:
    obj: "Node"
    name: str
    value: "Node"


@dataclass(frozen=True)
class Print:
    value: "Node"


@dataclass(frozen=True)
class ExprStmt:
    value: "Node"


@dataclass(frozen=True)
class If:
    condition: "Node"
    then_body: tuple["Node", ...]
    else_body: tuple["Node", ...]


@dataclass(frozen=True)
class While:
    condition: "Node"
    body: tuple["Node", ...]


@dataclass(frozen=True)
class For:
    name: str | tuple[str, ...]
    iterable: "Node"
    body: tuple["Node", ...]


@dataclass(frozen=True)
class Def:
    name: str
    params: tuple[str, ...]
    body: tuple["Node", ...]
    defaults: tuple["Node | None", ...] = ()
    # Имя параметра-кортежа для *args (None, если звёздных аргументов нет).
    star: str | None = None
    # Декораторы сверху вниз: @a @b def f -> f = a(b(f)).
    decorators: tuple["Node", ...] = ()


@dataclass(frozen=True)
class ClassDef:
    """Класс в стиле Python: имя, база (необязательно), тело как у модуля."""

    name: str
    bases: tuple["Node", ...]
    body: tuple["Node", ...]
    decorators: tuple["Node", ...] = ()


@dataclass(frozen=True)
class Yield:
    value: "Node"


@dataclass(frozen=True)
class Return:
    value: "Node"


@dataclass(frozen=True)
class Break:
    pass


@dataclass(frozen=True)
class Continue:
    pass


@dataclass(frozen=True)
class Try:
    body: tuple["Node", ...]
    error_name: str
    handler: tuple["Node", ...]
    finalbody: tuple["Node", ...]


@dataclass(frozen=True)
class Raise:
    value: "Node"


@dataclass(frozen=True)
class With:
    context: "Node"
    name: str | None
    body: tuple["Node", ...]


@dataclass(frozen=True)
class Import:
    module: str
    alias: str


@dataclass(frozen=True)
class FromImport:
    module: str
    name: str
    alias: str


Node = (
    Number | String | Bool | Null | Variable | ListLiteral | DictLiteral | SetLiteral | ListComp
    | DictComp | Unary | Binary | Attribute | Index | Slice | Call | IfExp | Lambda
    | Let | Assign | IndexAssign
    | AttributeAssign | TupleAssign | Print | ExprStmt | If | While | For | Def
    | Return | Break | Continue
    | Try | Raise | With | Import | FromImport | ClassDef | Yield
)


def parse_expression_source(source: str) -> "Node":
    """Разобрать одно выражение (нужно f-строкам)."""

    parser = Parser(tokenize(source))
    node = parser.parse_expression()
    if parser.current().kind != "eof":
        raise CompileError(
            f"line {parser.current().line}, column {parser.current().column}: "
            f"лишнее после выражения: {parser.current().value!r}"
        )
    return node


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------
class Parser:
    def __init__(self, tokens: Sequence[Token]) -> None:
        self.tokens = list(tokens)
        self.position = 0

    def current(self) -> Token:
        return self.tokens[self.position]

    def peek(self, offset: int = 1) -> Token:
        index = min(self.position + offset, len(self.tokens) - 1)
        return self.tokens[index]

    def advance(self) -> Token:
        token = self.current()
        self.position += 1
        return token

    def accept(self, value: str) -> bool:
        if self.current().value == value:
            self.advance()
            return True
        return False

    def expect(self, value: str) -> Token:
        token = self.current()
        if token.value != value:
            raise CompileError(
                f"line {token.line}, column {token.column}: expected {value!r}, got {token.value!r}"
            )
        return self.advance()

    def expect_name(self) -> Token:
        token = self.current()
        if token.kind != "name" or token.value in _KEYWORDS:
            raise CompileError(
                f"line {token.line}, column {token.column}: expected name, got {token.value!r}"
            )
        return self.advance()

    def parse_program(self) -> tuple[Node, ...]:
        statements: list[Node] = []
        while self.current().kind != "eof":
            if self.accept(";"):
                continue
            statements.append(self.parse_statement())
            self.accept(";")
        return tuple(statements)

    def parse_block(self) -> tuple[Node, ...]:
        self.expect("{")
        statements: list[Node] = []
        while not self.accept("}"):
            if self.current().kind == "eof":
                token = self.current()
                raise CompileError(
                    f"line {token.line}, column {token.column}: unclosed block"
                )
            if self.accept(";"):
                continue
            statements.append(self.parse_statement())
            self.accept(";")
        return tuple(statements)

    def parse_statement(self) -> Node:
        token = self.current()
        if token.value == "@":
            decorators: list[Node] = []
            while self.accept("@"):
                decorators.append(self.parse_postfix())
            if self.current().value != "def":
                raise CompileError(
                    f"line {self.current().line}: декоратор допустим только перед def"
                )
            node = self.parse_statement()
            while self.current().value == "@":
                self.advance()
                decorators.append(self.parse_postfix())
            if not isinstance(node, Def):
                raise CompileError(
                    f"line {token.line}: декоратор допустим только перед def"
                )
            return Def(
                node.name, node.params, node.body, node.defaults, node.star,
                tuple(decorators),
            )
        if token.value == "class":
            self.advance()
            name = self.expect_name().value
            bases: list[Node] = []
            if self.accept("("):
                if not self.accept(")"):
                    while True:
                        bases.append(self.parse_expression())
                        if not self.accept(","):
                            break
                    self.expect(")")
            body = self.parse_block()
            return ClassDef(name, tuple(bases), body)
        if token.value == "let":
            self.advance()
            if self.current().value == "(":
                names = self.parse_simple_target_names()
                self.expect("=")
                return TupleAssign(tuple(names), self.parse_expression())
            name = self.expect_name().value
            self.expect("=")
            return Let(name, self.parse_expression())
        if token.value == "if":
            self.advance()
            condition = self.parse_expression()
            then_body = self.parse_block()
            else_body: tuple[Node, ...] = ()
            if self.accept("else"):
                else_body = self.parse_block()
            return If(condition, then_body, else_body)
        if token.value == "while":
            self.advance()
            condition = self.parse_expression()
            body = self.parse_block()
            return While(condition, body)
        if token.value == "for":
            self.advance()
            if self.accept("["):
                names: list[str] = [self.expect_name().value]
                while self.accept(","):
                    names.append(self.expect_name().value)
                self.expect("]")
                name: str | tuple[str, ...] = tuple(names)
            else:
                name = self.expect_name().value
            self.expect("in")
            iterable = self.parse_expression()
            body = self.parse_block()
            return For(name, iterable, body)
        if token.value == "def":
            self.advance()
            name = self.expect_name().value
            self.expect("(")
            params: list[str] = []
            defaults: list[Node | None] = []
            star: str | None = None
            if not self.accept(")"):
                while True:
                    if self.accept("*"):
                        # *args: всё остальное приходит одним списком.
                        if self.current().value == "*":
                            raise CompileError(
                                f"line {token.line}: **kwargs пока не поддержан"
                            )
                        star = self.expect_name().value
                        if self.accept(","):
                            continue
                        break
                    params.append(self.expect_name().value)
                    if self.accept("="):
                        defaults.append(self.parse_expression())
                    else:
                        defaults.append(None)
                    if not self.accept(","):
                        break
                self.expect(")")
            body = self.parse_block()
            while len(defaults) < len(params):
                defaults.insert(0, None)
            return Def(name, tuple(params), body, tuple(defaults), star)
        if token.value == "yield":
            self.advance()
            if self.current().value in {";", "}"}:
                return Yield(Null())
            return Yield(self.parse_expression())
        if token.value == "return":
            self.advance()
            if self.current().value in {";", "}"}:
                return Return(Null())
            return Return(self.parse_expression())
        if token.value == "break":
            self.advance()
            return Break()
        if token.value == "continue":
            self.advance()
            return Continue()
        if token.value == "raise":
            self.advance()
            if self.current().value in {";", "}"}:
                return Raise(String("error"))
            return Raise(self.parse_expression())
        if token.value == "with":
            self.advance()
            context = self.parse_expression()
            name: str | None = None
            if self.accept("as"):
                name = self.expect_name().value
            body = self.parse_block()
            return With(context, name, body)
        if token.value == "try":
            self.advance()
            body = self.parse_block()
            if self.current().value not in {"catch", "except"}:
                raise CompileError(
                    f"line {token.line}, column {token.column}: expected 'catch' after 'try'"
                )
            self.advance()
            error_name = "error"
            if self.current().kind == "name" and self.current().value not in _KEYWORDS:
                error_name = self.advance().value
            handler = self.parse_block()
            finalbody: tuple[Node, ...] = ()
            if self.accept("finally"):
                finalbody = self.parse_block()
            return Try(body, error_name, handler, finalbody)
        if token.value == "import":
            self.advance()
            module = self.expect_name().value
            alias = module
            if self.accept("as"):
                alias = self.expect_name().value
            return Import(module, alias)
        if token.value == "from":
            self.advance()
            module = self.expect_name().value
            self.expect("import")
            name = self.expect_name().value
            alias = name
            if self.accept("as"):
                alias = self.expect_name().value
            return FromImport(module, name, alias)
        if token.value == "print":
            self.advance()
            self.expect("(")
            value = self.parse_expression()
            self.expect(")")
            return Print(value)
        if token.kind == "name" and self.peek().value == "=":
            name = self.advance().value
            self.advance()
            return Assign(name, self.parse_expression())
        if token.kind == "name" and self.peek().value in {
            "+=", "-=", "*=", "/=", "//=", "%=",
        }:
            name = self.advance().value
            op = self.advance().value[:-1]
            return Assign(name, Binary(op, Variable(name), self.parse_expression()))
        if token.value == "(" and self._looks_like_tuple_assignment():
            names = self.parse_simple_target_names()
            self.expect("=")
            return TupleAssign(tuple(names), self.parse_expression())
        # Index/attribute assignment or a bare expression statement.
        expression = self.parse_expression()
        if self.accept("="):
            if not isinstance(expression, (Index, Attribute)):
                raise CompileError(
                    f"line {token.line}, column {token.column}: assignment target must be a name, an index or an attribute"
                )
            if isinstance(expression, Index):
                return IndexAssign(expression.obj, expression.key, self.parse_expression())
            return AttributeAssign(expression.obj, expression.name, self.parse_expression())
        return ExprStmt(expression)

    # precedence: or < and < comparison < additive < multiplicative < unary < power
    def parse_expression(self) -> Node:
        return self.parse_conditional()

    def parse_conditional(self) -> Node:
        node = self.parse_or()
        if self.accept("if"):
            condition = self.parse_or()
            self.expect("else")
            return IfExp(condition, node, self.parse_conditional())
        return node

    def parse_or(self) -> Node:
        node = self.parse_and()
        while self.current().value == "or":
            self.advance()
            node = Binary("or", node, self.parse_and())
        return node

    def parse_and(self) -> Node:
        node = self.parse_not()
        while self.current().value == "and":
            self.advance()
            node = Binary("and", node, self.parse_not())
        return node

    def parse_not(self) -> Node:
        # Python gives `not` lower precedence than comparisons:
        # `not a == b` means `not (a == b)`.
        # `not in` is consumed by parse_comparison, so only a standalone
        # `not` starts a negation here.
        if self.current().value == "not" and self.peek().value != "in":
            self.advance()
            return Unary("not", self.parse_not())
        return self.parse_comparison()

    def parse_comparison(self) -> Node:
        node = self.parse_bit_or()
        while True:
            value = self.current().value
            if value in {"==", "!=", ">", "<", ">=", "<="}:
                self.advance()
                node = Binary(value, node, self.parse_bit_or())
            elif value == "in":
                self.advance()
                node = Binary("in", node, self.parse_bit_or())
            elif value == "not" and self.peek().value == "in":
                self.advance()
                self.advance()
                node = Binary("not in", node, self.parse_bit_or())
            else:
                return node

    def parse_bit_or(self) -> Node:
        node = self.parse_bit_xor()
        while self.current().value == "|":
            self.advance()
            node = Binary("|", node, self.parse_bit_xor())
        return node

    def parse_bit_xor(self) -> Node:
        node = self.parse_bit_and()
        while self.current().value == "^":
            self.advance()
            node = Binary("^", node, self.parse_bit_and())
        return node

    def parse_bit_and(self) -> Node:
        node = self.parse_shift()
        while self.current().value == "&":
            self.advance()
            node = Binary("&", node, self.parse_shift())
        return node

    def parse_shift(self) -> Node:
        node = self.parse_additive()
        while self.current().value in {"<<", ">>"}:
            op = self.advance().value
            node = Binary(op, node, self.parse_additive())
        return node

    def parse_additive(self) -> Node:
        node = self.parse_multiplicative()
        while self.current().value in {"+", "-"}:
            op = self.advance().value
            node = Binary(op, node, self.parse_multiplicative())
        return node

    def parse_multiplicative(self) -> Node:
        node = self.parse_unary()
        while self.current().value in {"*", "/", "%", "//", "@"}:
            op = self.advance().value
            node = Binary(op, node, self.parse_unary())
        return node

    def parse_unary(self) -> Node:
        if self.current().value == "lambda":
            self.advance()
            params: list[str] = []
            if self.current().value != ":":
                params.append(self.expect_name().value)
                while self.accept(","):
                    params.append(self.expect_name().value)
            self.expect(":")
            return Lambda(tuple(params), self.parse_expression())
        if self.current().value == "-":
            self.advance()
            return Unary("-", self.parse_unary())
        if self.current().value == "+":
            self.advance()
            return self.parse_unary()
        return self.parse_power()

    def parse_power(self) -> Node:
        node = self.parse_postfix()
        if self.current().value == "**":
            self.advance()
            node = Binary("**", node, self.parse_unary())
        return node

    def parse_postfix(self) -> Node:
        node = self.parse_primary()
        while True:
            if self.accept("."):
                node = Attribute(node, self.expect_name().value)
            elif self.accept("["):
                if self.accept(":"):
                    start = None
                    stop: Node | None = None
                    step: Node | None = None
                    if self.current().value not in {":", "]"}:
                        stop = self.parse_expression()
                    if self.accept(":"):
                        if self.current().value != "]":
                            step = self.parse_expression()
                    self.expect("]")
                    node = Slice(node, start, stop, step)
                else:
                    key = self.parse_expression()
                    if self.accept(":"):
                        stop: Node | None = None
                        step: Node | None = None
                        if self.current().value not in {":", "]"}:
                            stop = self.parse_expression()
                        if self.accept(":"):
                            if self.current().value != "]":
                                step = self.parse_expression()
                        self.expect("]")
                        node = Slice(node, key, stop, step)
                    else:
                        self.expect("]")
                        node = Index(node, key)
            elif self.accept("("):
                args: list[Node] = []
                kwargs: list[tuple[str, Node]] = []
                if not self.accept(")"):
                    while True:
                        if self.current().value == "**":
                            self.advance()
                            kwargs.append(("**", self.parse_expression()))
                        elif self.current().kind == "name" and self.peek().value == "=":
                            name = self.advance().value
                            self.advance()
                            kwargs.append((name, self.parse_expression()))
                        else:
                            args.append(self.parse_expression())
                        if not self.accept(","):
                            break
                    self.expect(")")
                node = Call(node, tuple(args), tuple(kwargs))
            else:
                return node

    def parse_target_names(self) -> list[str]:
        if self.current().value == "(":
            raise CompileError(
                f"line {self.current().line}, column {self.current().column}: "
                "nested tuple unpacking is not supported"
            )
        names: list[str] = []
        names.append(self.expect_name().value)
        while self.accept(","):
            if self.current().value in {")", "="}:
                break
            names.append(self.expect_name().value)
        return names

    def parse_simple_target_names(self) -> list[str]:
        names: list[str] = []
        if self.accept("("):
            names = self.parse_target_names()
            self.expect(")")
        else:
            names = self.parse_target_names()
        return names

    def _looks_like_tuple_assignment(self) -> bool:
        index = self.position + 1
        depth = 1
        while index < len(self.tokens):
            token = self.tokens[index]
            if token.value == "(":
                depth += 1
            elif token.value == ")":
                depth -= 1
                if depth == 0:
                    return index + 1 < len(self.tokens) and self.tokens[index + 1].value == "="
            elif token.value in {";", "}"} or token.kind == "eof":
                return False
            index += 1
        return False

    def parse_argument(self) -> Node:
        # Keyword arguments are accepted for compatibility with Python calls
        # such as read_text(encoding="utf-8"): the keyword is ignored because
        # the Hexlang builtins take positional arguments.
        if self.current().kind == "name" and self.peek().value == "=":
            self.advance()
            self.advance()
        return self.parse_expression()

    def parse_primary(self) -> Node:
        token = self.current()
        if token.kind == "number":
            self.advance()
            if token.value.isdigit():
                # Целые литералы остаются int: JSON, range() и индексы не
                # должны получать 8192.0 вместо 8192.
                return Number(int(token.value))
            return Number(float(token.value))
        if token.kind == "string":
            self.advance()
            raw = token.value
            if len(raw) > 1 and raw[0] in "fF":
                parts, nodes = parse_fstring_body(raw[1:])
                return FString(parts, tuple(nodes))
            return String(_decode_string(raw))
        if token.value in {"true", "false"}:
            self.advance()
            return Bool(token.value == "true")
        if token.value == "null":
            self.advance()
            return Null()
        if token.kind == "name":
            return Variable(self.advance().value)
        if token.value == "(":
            self.advance()
            node = self.parse_expression()
            if self.accept(","):
                items = [node]
                if self.current().value != ")":
                    items.append(self.parse_expression())
                    while self.accept(","):
                        if self.current().value == ")":
                            break
                        items.append(self.parse_expression())
                self.expect(")")
                return ListLiteral(tuple(items))
            self.expect(")")
            return node
        if token.value == "[":
            self.advance()
            if self.accept("]"):
                return ListLiteral(())
            if self.current().value == "*":
                # [*iterable] is not supported; report clearly.
                raise CompileError(
                    f"line {token.line}, column {token.column}: starred literals are not supported"
                )
            first = self.parse_expression()
            if self.accept("for"):
                if self.accept("["):
                    names: list[str] = [self.expect_name().value]
                    while self.accept(","):
                        names.append(self.expect_name().value)
                    self.expect("]")
                    name: str | tuple[str, ...] = tuple(names)
                else:
                    name = self.expect_name().value
                self.expect("in")
                # No conditional expression here: a following 'if' is a
                # comprehension filter, not a ternary.
                iterable = self.parse_or()
                conditions: list[Node] = []
                while self.accept("if"):
                    # Python comprehension conditions use or_test, so a
                    # following 'if' starts another filter, not a ternary.
                    conditions.append(self.parse_or())
                self.expect("]")
                return ListComp(first, name, iterable, tuple(conditions))
            if self.current().value == "if":
                raise CompileError(
                    f"line {token.line}, column {token.column}: a conditional "
                    "expression inside a list literal needs parentheses"
                )
            items = [first]
            while self.accept(","):
                items.append(self.parse_expression())
            self.expect("]")
            return ListLiteral(tuple(items))
        if token.value == "{":
            self.advance()
            if self.accept("}"):
                return DictLiteral(())
            if self.current().value == "**":
                # Dict with unpacking: {**base, "k": v}
                entries: list[tuple[Node | None, Node]] = []
                while True:
                    if self.current().value == "**":
                        self.advance()
                        entries.append((None, self.parse_expression()))
                    else:
                        key = self.parse_expression()
                        self.expect(":")
                        entries.append((key, self.parse_expression()))
                    if not self.accept(","):
                        break
                    if self.current().value == "}":
                        break
                self.expect("}")
                return DictLiteral(tuple(entries))
            first = self.parse_expression()
            if self.accept(":"):
                value = self.parse_expression()
                if self.current().value == "for":
                    # Dict comprehension: {key: value for x in items if cond}
                    self.advance()
                    if self.accept("["):
                        names: list[str] = [self.expect_name().value]
                        while self.accept(","):
                            names.append(self.expect_name().value)
                        self.expect("]")
                        name: str | tuple[str, ...] = tuple(names)
                    else:
                        name = self.expect_name().value
                    self.expect("in")
                    iterable = self.parse_or()
                    conditions: list[Node] = []
                    while self.accept("if"):
                        conditions.append(self.parse_or())
                    self.expect("}")
                    return DictComp(first, value, name, iterable, tuple(conditions))
                pairs: list[tuple[Node, Node]] = [(first, value)]
                while self.accept(","):
                    key = self.parse_expression()
                    self.expect(":")
                    pairs.append((key, self.parse_expression()))
                self.expect("}")
                return DictLiteral(tuple(pairs))
            if self.current().value == ",":
                items = [first]
                while self.accept(","):
                    if self.current().value == "}":
                        break
                    items.append(self.parse_expression())
                self.expect("}")
                return SetLiteral(tuple(items))
            self.expect("}")
            return SetLiteral((first,))
        raise CompileError(
            f"line {token.line}, column {token.column}: expected expression, got {token.value!r}"
        )


_ESCAPE_RE = re.compile(r"\\(u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|x[0-9a-fA-F]{2}|.)")
_SIMPLE_ESCAPES = {
    "n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\",
    '"': '"', "'": "'", "a": "\a", "b": "\b", "f": "\f", "v": "\v",
}


def _decode_string(raw: str) -> str:
    """Decode a source string literal without breaking non-ASCII text.

    The old implementation ran ``bytes(text, "utf-8").decode("unicode_escape")``.
    On any non-ASCII source that re-decodes UTF-8 bytes as Latin-1, so
    ``"динозавр"`` became ``"Ð´Ð¸Ð½Ð¾Ð·Ð°Ð²Ñ"`` and ``len()`` returned 16 instead
    of 8. Escapes are now handled explicitly and everything else is left alone.
    """
    body = raw[1:-1]
    if "\\" not in body:
        return body

    def replace(match: re.Match[str]) -> str:
        code = match.group(1)
        if len(code) == 5 and code[0] == "u":
            return chr(int(code[1:], 16))
        if len(code) == 9 and code[0] == "U":
            return chr(int(code[1:], 16))
        if len(code) == 3 and code[0] == "x":
            return chr(int(code[1:], 16))
        return _SIMPLE_ESCAPES.get(code, "\\" + code)

    return _ESCAPE_RE.sub(replace, body)


_FSTRING_MARK = re.compile(r"[fF](?=[\"'])")


def parse_fstring_body(raw: str) -> tuple[tuple[object, ...], list["Node"]]:
    """Разбирает тело f-строки на литералы и выражения.

    Возвращает части и список узлов: кодогенератору они нужны отдельно,
    чтобы компилировать выражения как обычные выражения языка.
    """

    body = _decode_string(raw)
    parts: list[object] = []
    nodes: list["Node"] = []
    literal: list[str] = []
    index = 0
    length = len(body)
    while index < length:
        char = body[index]
        if char == "{" and body[index + 1:index + 2] == "{":
            literal.append("{")
            index += 2
            continue
        if char == "}" and body[index + 1:index + 2] == "}":
            literal.append("}")
            index += 2
            continue
        if char != "{":
            literal.append(char)
            index += 1
            continue
        depth = 0
        cursor = index
        quote: str | None = None
        while cursor < length:
            current = body[cursor]
            if quote:
                if current == "\\":
                    cursor += 2
                    continue
                if current == quote:
                    quote = None
            elif current in "\"'":
                quote = current
            elif current == "{":
                depth += 1
            elif current == "}":
                depth -= 1
                if depth == 0:
                    break
            cursor += 1
        if cursor >= length:
            raise CompileError("незакрытая { в f-строке")
        inner = body[index + 1:cursor]
        index = cursor + 1
        spec = ""
        depth = 0
        quote = None
        cut = -1
        for position, current in enumerate(inner):
            if quote:
                if current == quote:
                    quote = None
            elif current in "\"'":
                quote = current
            elif current in "([{":
                depth += 1
            elif current in ")]}":
                depth -= 1
            elif current == ":" and depth == 0:
                cut = position
                break
        if cut >= 0:
            expression_src = inner[:cut]
            spec = inner[cut + 1:]
        else:
            expression_src = inner
        if literal:
            parts.append("".join(literal))
            literal = []
        parts.append((len(nodes), spec))
        nodes.append(parse_expression_source(expression_src))
    if literal:
        parts.append("".join(literal))
    return tuple(parts), nodes


def _contains_yield(statements: tuple["Node", ...]) -> bool:
    """Есть ли yield в теле функции (рекурсивно по узлам)."""
    stack: list[object] = list(statements)
    while stack:
        node = stack.pop()
        if isinstance(node, Yield):
            return True
        if isinstance(node, Def) or isinstance(node, ClassDef):
            # Вложенные функции — отдельные генераторы.
            continue
        if isinstance(node, tuple):
            stack.extend(node)
        elif hasattr(node, "__dataclass_fields__"):
            for name in node.__dataclass_fields__:
                value = getattr(node, name, None)
                if isinstance(value, (tuple, list)):
                    stack.extend(value)
                elif hasattr(value, "__dataclass_fields__"):
                    stack.append(value)
    return False


# ---------------------------------------------------------------------------
# Compiler
# ---------------------------------------------------------------------------
_ACTIONS = {
    "+": ("north_east", "waaw"),
    "-": ("north_west", "wddw"),
    "*": ("south_east", "waqaw"),
    "/": ("north_east", "wdedw"),
    "//": ("north_east", "eeq"),
    "%": ("north_east", "addwaad"),
    "**": ("north_west", "wedew"),
    "==": ("east", "ad"),
    "!=": ("east", "da"),
    ">": ("south_east", "e"),
    "<": ("south_west", "q"),
    ">=": ("south_east", "ee"),
    "<=": ("south_west", "qq"),
    "and": ("north_east", "wdw"),
    "or": ("south_east", "waw"),
    "not": ("north_west", "dw"),
    "in": ("north_east", "wqw"),
    "not in": ("north_east", "qwq"),
    "|": ("north_east", "wqwe"),
    "&": ("north_east", "ewqw"),
    "^": ("north_east", "qewq"),
    "<<": ("north_east", "wwq"),
    ">>": ("north_east", "qqwq"),
    "@": ("north_east", "qqww"),
}
_LOAD = ("north_east", "we")
_STORE = ("north_east", "ew")
_JUMP = ("north_east", "ww")
_JUMP_IF_ZERO = ("north_east", "ewe")
_JUMP_IF_NOT_ZERO = ("north_east", "eww")
_DUP = ("east", "aadaa")
_TRUE = ("north_east", "wd")
_FALSE = ("north_east", "dq")
_NULL = ("north_east", "qd")
_PRINT = ("north_east", "de")
_PUSH_CONST = ("north_east", "qe")
_BUILD_LIST = ("north_east", "eq")
_BUILD_DICT = ("north_east", "qeq")
_BUILD_SET = ("north_east", "qee")
_GET_ITEM = ("north_east", "wq")
_SET_ITEM = ("north_east", "qw")
_CALL_SPLAT = ("north_east", "ewqq")
_MERGE_DICT = ("north_east", "qwwq")
_GET_ATTR = ("north_east", "weq")
_CALL = ("north_east", "ewq")
_CALL_KW = ("north_east", "ewqe")
_MAKE_FUNCTION = ("north_east", "qwe")
# Склейка f-строки: новый узор, 1 из стека (список частей), кладёт строку.
_BUILD_FSTRING = ("north_east", "ewwq")
# Маркер литерала в стеке f-строки (уникальный объект-синглтон).
_FSTRING_LITERAL = "__hexlang_fstring_literal__"
# Применить декоратор: стек [функция, декоратор] -> decorator(function).
# НЕ ewwg: этот узор занят f-строкой (одна и та же сигнатура в реестре).
_DECORATE = ("north_east", "ewqwq")
# Новые узоры для классов: создание пустого словаря и наследование методов.
_NEW_DICT = ("north_east", "wew")
_CLASS_INHERIT = ("north_east", "wwe")
# yield: append в список-накопитель функции.
_YIELD_APPEND = ("north_east", "wqe")
_RETURN = ("north_east", "qew")
_IMPORT = ("north_east", "qqe")
_TRY_BEGIN = ("north_east", "qww")
_TRY_END = ("north_east", "wqq")
_RAISE = ("north_east", "ewewq")
_SLICE = ("north_east", "qweq")
_DROP = ("east", "aaeaaa")
_SET_ATTR = ("north_east", "qewe")


@dataclass
class HexFunction:
    name: str
    arity: int
    patterns: list[Pattern]
    constants: list[Any]
    functions: list["HexFunction"] = field(default_factory=list)
    param_slots: tuple[int, ...] = ()
    param_names: tuple[str, ...] = ()
    min_arity: int | None = None
    # Слот параметра *args: всё сверх arity собирается в список.
    star_slot: int | None = None
    # Кеш плоских операций (число или действие на штрих) вместе с реестром,
    # для которого он собран. Заполняется интерпретатором при первом вызове.
    ops: tuple | None = None


class Compiler:
    def __init__(
        self,
        slots: dict[str, int] | None = None,
        constants: list[Any] | None = None,
        functions: list[HexFunction] | None = None,
        parent: "Compiler | None" = None,
    ) -> None:
        self.code: list[Pattern] = []
        self.slots: dict[str, int] = {} if slots is None else slots
        self.constants: list[Any] = [] if constants is None else constants
        self.functions: list[HexFunction] = [] if functions is None else functions
        self.parent = parent
        self.line = 1
        self._temp = 0
        self.loops: list[dict[str, object]] = []
        # Слот-накопитель для yield (см. compile_expr/Yield).
        self.yield_slot: int | None = None


    def slot(self, name: str) -> int:
        if name not in self.slots:
            self.slots[name] = self.free_slot()
        return self.slots[name]

    def free_slot(self) -> int:
        """Next unused slot index.

        Indices can be sparse (a function copies the parent's slots and adds
        parameters after them), so `len(slots)` would collide.
        """
        return max(self.slots.values()) + 1 if self.slots else 0

    def resolve_slot(self, name: str) -> int | None:
        if name in self.slots:
            return self.slots[name]
        if self.parent is not None:
            return self.parent.resolve_slot(name)
        return None

    def yields_slot(self) -> int:
        """Слот-накопитель для yield в текущей функции."""
        if self.yield_slot is None:
            self.yield_slot = self.free_slot()
            self.slots[f"__yields{self.yield_slot}"] = self.yield_slot
        return self.yield_slot

    def temp(self, prefix: str) -> str:
        self._temp += 1
        return f"__{prefix}{self._temp}"

    def emit(self, pattern: Pattern) -> int:
        index = len(self.code)
        self.code.append(pattern)
        return index

    def emit_push(self, value: float) -> int:
        try:
            return self.emit(Pattern.number_literal(value))
        except ValueError:
            # Some values (0.05, 1/20) cannot be written as a numerical
            # reflection because the denominator is not a power of two.
            # Inline the constant instead; the old path divided two pattern
            # literals, which produced a float-backed exact value and cost
            # two extra strokes per occurrence.
            self.emit_const(value)
            return len(self.code) - 1

    def emit_action(self, action: tuple[str, str]) -> int:
        return self.emit(Pattern(action[0], action[1]))

    def constant(self, value: Any) -> int:
        self.constants.append(value)
        return len(self.constants) - 1

    def emit_const(self, value: Any) -> None:
        self.emit_push(self.constant(value))
        self.emit_action(_PUSH_CONST)

    def compile_fstring(self, node: "FString") -> None:
        """f-строка: собрать список частей и склеить в рантайме.

        Стек разворачивает части обратно, поэтому компилятор кладёт их в
        обратном порядке. Литерал помечается маркером, чтобы рантайм не
        путал его со спекой формата.
        """
        for part in reversed(node.parts):
            if isinstance(part, str):
                self.emit_const(part)
                self.emit_const(_FSTRING_LITERAL)
            else:
                index, spec = part
                self.compile_expr(node.nodes[index])
                self.emit_const(spec)
        self.emit_push(len(node.parts) * 2)
        self.emit_action(_BUILD_FSTRING)

    def compile_class(self, node: "ClassDef") -> None:
        """Класс через дешугаринг, без новых сущностей в VM.

        Класс — это словарь методов плюс служебные ключи:

            {"__name__": "P", "__bases__": [...], "__init__": f, "method": g}

        ``P(args)`` вызывает ``__init__`` (если он есть) и возвращает
        экземпляр-словарь с копией методов. Наследование — копирование
        методов баз в свой словарь перед своими. Так классы работают на
        тех же словарях, что и остальной язык, и не требуют новых узоров.
        """
        target_slot = self.slot(node.name)
        self.emit_action(_NEW_DICT)
        self.emit_push(target_slot)
        self.emit_action(_STORE)

        self.emit_push(target_slot)
        self.emit_action(_LOAD)
        self.emit_const("__name__")
        self.emit_const(node.name)
        self.emit_action(_SET_ITEM)

        for base in node.bases:
            self.emit_push(target_slot)
            self.emit_action(_LOAD)
            self.compile_expr(base)
            self.emit_action(_CLASS_INHERIT)

        # Свои члены: def и простые присваивания складываются в словарь.
        for statement in node.body:
            self.compile_class_member(statement, target_slot)

        for decorator in reversed(node.decorators):
            self.emit_push(target_slot)
            self.emit_action(_LOAD)
            self.compile_expr(decorator)
            self.emit_action(_DECORATE)
            self.emit_push(target_slot)
            self.emit_action(_STORE)

    def compile_class_member(self, statement: "Node", class_slot: int) -> None:
        if isinstance(statement, SetLiteral):
            return
        if isinstance(statement, Def):
            self.emit_push(class_slot)
            self.emit_action(_LOAD)
            self.emit_const(statement.name)
            function = self.compile_method(statement)
            self.emit_push(len(self.functions))
            self.functions.append(function)
            self.emit_action(_MAKE_FUNCTION)
            self.emit_action(_SET_ITEM)
            return
        if isinstance(statement, Let):
            self.emit_push(class_slot)
            self.emit_action(_LOAD)
            self.emit_const(statement.name)
            self.compile_expr(statement.value)
            self.emit_action(_SET_ITEM)
            return
        if isinstance(statement, Assign):
            self.emit_push(class_slot)
            self.emit_action(_LOAD)
            self.emit_const(statement.name)
            self.compile_expr(statement.value)
            self.emit_action(_SET_ITEM)
            return
        if isinstance(statement, ExprStmt):
            return
        raise CompileError(
            f"в теле класса допустимы только def и присваивания, "
            f"получено {type(statement).__name__}"
        )

    def compile_method(self, node: "Def") -> HexFunction:
        """Метод = обычная функция; self приходит первым аргументом."""

        return self.compile_function(node)

    def patch(self, index: int, target: int) -> None:
        self.code[index] = Pattern.number_literal(target)

    # ------------------------------------------------------------------
    # expressions
    # ------------------------------------------------------------------
    def compile_expr(self, node: Node) -> None:
        if isinstance(node, Number):
            self.emit_push(node.value)
        elif isinstance(node, String):
            self.emit_const(node.value)
        elif isinstance(node, FString):
            self.compile_fstring(node)
        elif isinstance(node, Bool):
            self.emit_action(_TRUE if node.value else _FALSE)
        elif isinstance(node, Null):
            self.emit_action(_NULL)
        elif isinstance(node, Variable):
            slot = self.resolve_slot(node.name)
            if slot is not None:
                self.emit_push(slot)
                self.emit_action(_LOAD)
            elif node.name in BUILTINS:
                self.emit_const(BUILTINS[node.name])
            else:
                raise CompileError(f"unknown variable {node.name!r}")
        elif isinstance(node, ListLiteral):
            for item in node.items:
                self.compile_expr(item)
            self.emit_push(len(node.items))
            self.emit_action(_BUILD_LIST)
        elif isinstance(node, DictLiteral):
            if any(key is None for key, _ in node.items):
                holder = self.temp("dict")
                self.emit_push(0)
                self.emit_action(_BUILD_DICT)
                self.emit_push(self.slot(holder))
                self.emit_action(_STORE)
                for key, value in node.items:
                    self.emit_push(self.slot(holder))
                    self.emit_action(_LOAD)
                    if key is None:
                        self.compile_expr(value)
                        self.emit_action(_MERGE_DICT)
                    else:
                        self.compile_expr(key)
                        self.compile_expr(value)
                        self.emit_action(_SET_ITEM)
                    self.emit_push(self.slot(holder))
                    self.emit_action(_STORE)
                self.emit_push(self.slot(holder))
                self.emit_action(_LOAD)
            else:
                for key, value in node.items:
                    self.compile_expr(key)
                    self.compile_expr(value)
                self.emit_push(len(node.items))
                self.emit_action(_BUILD_DICT)
        elif isinstance(node, SetLiteral):
            for item in node.items:
                self.compile_expr(item)
            self.emit_push(len(node.items))
            self.emit_action(_BUILD_SET)
        elif isinstance(node, ListComp):
            self.compile_comprehension(node)
        elif isinstance(node, DictComp):
            self.compile_dict_comprehension(node)
        elif isinstance(node, Unary):
            if node.op == "-":
                self.emit_push(0)
                self.compile_expr(node.value)
                self.emit_action(_ACTIONS["-"])
            elif node.op == "not":
                self.compile_expr(node.value)
                self.emit_action(_ACTIONS["not"])
            else:
                raise CompileError(f"unknown unary operator {node.op!r}")
        elif isinstance(node, Binary) and node.op == "and":
            # Python's `and` is short-circuiting and returns an operand, not a
            # boolean. That matters for `not args or args[0] == ...`.
            self.compile_expr(node.left)
            self.emit_action(_DUP)
            end = self.emit_push(0)
            self.emit_action(_JUMP_IF_ZERO)
            self.emit_action(_DROP)
            self.compile_expr(node.right)
            self.patch(end, len(self.code))
        elif isinstance(node, Binary) and node.op == "or":
            self.compile_expr(node.left)
            self.emit_action(_DUP)
            end = self.emit_push(0)
            self.emit_action(_JUMP_IF_NOT_ZERO)
            self.emit_action(_DROP)
            self.compile_expr(node.right)
            self.patch(end, len(self.code))
        elif isinstance(node, Binary):
            self.compile_expr(node.left)
            self.compile_expr(node.right)
            self.emit_action(_ACTIONS[node.op])
        elif isinstance(node, Attribute):
            self.compile_expr(node.obj)
            self.emit_const(node.name)
            self.emit_action(_GET_ATTR)
        elif isinstance(node, Index):
            self.compile_expr(node.obj)
            self.compile_expr(node.key)
            self.emit_action(_GET_ITEM)
        elif isinstance(node, Slice):
            self.compile_expr(node.obj)
            if node.start is None:
                self.emit_action(_NULL)
            else:
                self.compile_expr(node.start)
            if node.stop is None:
                self.emit_action(_NULL)
            else:
                self.compile_expr(node.stop)
            if node.step is None:
                self.emit_action(_NULL)
            else:
                self.compile_expr(node.step)
            self.emit_action(_SLICE)
        elif isinstance(node, Call):
            self.compile_expr(node.callee)
            for argument in node.args:
                self.compile_expr(argument)
            splat = [value for name, value in node.kwargs if name == "**"]
            plain = [(name, value) for name, value in node.kwargs if name != "**"]
            for name, value in plain:
                self.emit_const(name)
                self.compile_expr(value)
            if splat:
                self.compile_expr(splat[0])
                self.emit_push(len(plain))
                self.emit_push(len(node.args))
                self.emit_action(_CALL_SPLAT)
            elif plain:
                self.emit_push(len(plain))
                self.emit_push(len(node.args))
                self.emit_action(_CALL_KW)
            else:
                self.emit_push(len(node.args))
                self.emit_action(_CALL)
        elif isinstance(node, Lambda):
            function = self.compile_lambda(node)
            self.emit_push(len(self.functions))
            self.functions.append(function)
            self.emit_action(_MAKE_FUNCTION)
        elif isinstance(node, IfExp):
            self.compile_expr(node.condition)
            jump_else = self.emit_push(0)
            self.emit_action(_JUMP_IF_ZERO)
            self.compile_expr(node.body)
            jump_end = self.emit_push(0)
            self.emit_action(_JUMP)
            self.patch(jump_else, len(self.code))
            self.compile_expr(node.orelse)
            self.patch(jump_end, len(self.code))
        else:
            raise CompileError(f"not an expression: {node!r}")

    def compile_comprehension(self, node: ListComp) -> None:
        result = self.temp("comp")
        iterator = self.temp("iter")
        index = self.temp("idx")
        target_slots = (
            [self.slot(name) for name in node.name]
            if isinstance(node.name, tuple)
            else [self.slot(node.name)]
        )
        target_slot = target_slots[0]

        # result = []
        self.emit_push(0)
        self.emit_action(_BUILD_LIST)
        self.emit_push(self.slot(result))
        self.emit_action(_STORE)

        # iterator = list(iterable); index = 0
        self.emit_const(BUILTINS["list"])
        self.compile_expr(node.iterable)
        self.emit_push(1)
        self.emit_action(_CALL)
        self.emit_push(self.slot(iterator))
        self.emit_action(_STORE)
        self.emit_push(0)
        self.emit_push(self.slot(index))
        self.emit_action(_STORE)

        start = len(self.code)
        # index < len(iterator)
        self.emit_push(self.slot(index))
        self.emit_action(_LOAD)
        self.emit_const(BUILTINS["len"])
        self.emit_push(self.slot(iterator))
        self.emit_action(_LOAD)
        self.emit_push(1)
        self.emit_action(_CALL)
        self.emit_action(_ACTIONS["<"])
        jump_end = self.emit_push(0)
        self.emit_action(_JUMP_IF_ZERO)

        # target = iterator[index]
        if len(target_slots) == 1:
            self.emit_push(self.slot(iterator))
            self.emit_action(_LOAD)
            self.emit_push(self.slot(index))
            self.emit_action(_LOAD)
            self.emit_action(_GET_ITEM)
            self.emit_push(target_slot)
            self.emit_action(_STORE)
        else:
            holder = self.temp("tuple")
            self.emit_push(self.slot(iterator))
            self.emit_action(_LOAD)
            self.emit_push(self.slot(index))
            self.emit_action(_LOAD)
            self.emit_action(_GET_ITEM)
            self.emit_push(self.slot(holder))
            self.emit_action(_STORE)
            for position, slot in enumerate(target_slots):
                self.emit_push(self.slot(holder))
                self.emit_action(_LOAD)
                self.emit_push(float(position))
                self.emit_action(_GET_ITEM)
                self.emit_push(slot)
                self.emit_action(_STORE)

        skips: list[int] = []
        for condition in node.conditions:
            self.compile_expr(condition)
            skips.append(self.emit_push(0))
            self.emit_action(_JUMP_IF_ZERO)

        # result = result + [elt]
        self.emit_push(self.slot(result))
        self.emit_action(_LOAD)
        self.compile_expr(node.elt)
        self.emit_push(1)
        self.emit_action(_BUILD_LIST)
        self.emit_action(_ACTIONS["+"])
        self.emit_push(self.slot(result))
        self.emit_action(_STORE)

        increment = len(self.code)
        for position in skips:
            self.patch(position, increment)
        self.emit_push(self.slot(index))
        self.emit_action(_LOAD)
        self.emit_push(1)
        self.emit_action(_ACTIONS["+"])
        self.emit_push(self.slot(index))
        self.emit_action(_STORE)
        self.emit_push(start)
        self.emit_action(_JUMP)
        self.patch(jump_end, len(self.code))

        self.emit_push(self.slot(result))
        self.emit_action(_LOAD)

    def compile_dict_comprehension(self, node: DictComp) -> None:
        result = self.temp("dcomp")
        iterator = self.temp("iter")
        index = self.temp("idx")
        target_slots = (
            [self.slot(name) for name in node.name]
            if isinstance(node.name, tuple)
            else [self.slot(node.name)]
        )

        # result = {}
        self.emit_push(0)
        self.emit_action(_BUILD_DICT)
        self.emit_push(self.slot(result))
        self.emit_action(_STORE)

        # iterator = list(iterable); index = 0
        self.emit_const(BUILTINS["list"])
        self.compile_expr(node.iterable)
        self.emit_push(1)
        self.emit_action(_CALL)
        self.emit_push(self.slot(iterator))
        self.emit_action(_STORE)
        self.emit_push(0)
        self.emit_push(self.slot(index))
        self.emit_action(_STORE)

        start = len(self.code)
        self.emit_push(self.slot(index))
        self.emit_action(_LOAD)
        self.emit_const(BUILTINS["len"])
        self.emit_push(self.slot(iterator))
        self.emit_action(_LOAD)
        self.emit_push(1)
        self.emit_action(_CALL)
        self.emit_action(_ACTIONS["<"])
        jump_end = self.emit_push(0)
        self.emit_action(_JUMP_IF_ZERO)

        # target = iterator[index]
        if len(target_slots) == 1:
            self.emit_push(self.slot(iterator))
            self.emit_action(_LOAD)
            self.emit_push(self.slot(index))
            self.emit_action(_LOAD)
            self.emit_action(_GET_ITEM)
            self.emit_push(target_slots[0])
            self.emit_action(_STORE)
        else:
            holder = self.temp("tuple")
            self.emit_push(self.slot(iterator))
            self.emit_action(_LOAD)
            self.emit_push(self.slot(index))
            self.emit_action(_LOAD)
            self.emit_action(_GET_ITEM)
            self.emit_push(self.slot(holder))
            self.emit_action(_STORE)
            for position, slot in enumerate(target_slots):
                self.emit_push(self.slot(holder))
                self.emit_action(_LOAD)
                self.emit_push(float(position))
                self.emit_action(_GET_ITEM)
                self.emit_push(slot)
                self.emit_action(_STORE)

        skips: list[int] = []
        for condition in node.conditions:
            self.compile_expr(condition)
            skips.append(self.emit_push(0))
            self.emit_action(_JUMP_IF_ZERO)

        # result[key] = value
        self.emit_push(self.slot(result))
        self.emit_action(_LOAD)
        self.compile_expr(node.key)
        self.compile_expr(node.value)
        self.emit_action(_SET_ITEM)

        increment = len(self.code)
        for position in skips:
            self.patch(position, increment)
        self.emit_push(self.slot(index))
        self.emit_action(_LOAD)
        self.emit_push(1)
        self.emit_action(_ACTIONS["+"])
        self.emit_push(self.slot(index))
        self.emit_action(_STORE)
        self.emit_push(start)
        self.emit_action(_JUMP)
        self.patch(jump_end, len(self.code))

        self.emit_push(self.slot(result))
        self.emit_action(_LOAD)

    # ------------------------------------------------------------------
    # statements
    # ------------------------------------------------------------------
    def compile_stmt(self, node: Node) -> None:
        if isinstance(node, Let):
            self.compile_expr(node.value)
            self.emit_push(self.slot(node.name))
            self.emit_action(_STORE)
        elif isinstance(node, Assign):
            if node.name not in self.slots:
                raise CompileError(f"assignment to unknown variable {node.name!r}")
            self.compile_expr(node.value)
            self.emit_push(self.slot(node.name))
            self.emit_action(_STORE)
        elif isinstance(node, IndexAssign):
            self.compile_expr(node.obj)
            self.compile_expr(node.key)
            self.compile_expr(node.value)
            self.emit_action(_SET_ITEM)
        elif isinstance(node, AttributeAssign):
            self.compile_expr(node.obj)
            self.emit_const(node.name)
            self.compile_expr(node.value)
            self.emit_action(_SET_ATTR)
        elif isinstance(node, TupleAssign):
            holder = self.temp("tuple")
            self.compile_expr(node.value)
            self.emit_push(self.slot(holder))
            self.emit_action(_STORE)
            for index, name in enumerate(node.names):
                self.emit_push(self.slot(holder))
                self.emit_action(_LOAD)
                self.emit_push(float(index))
                self.emit_action(_GET_ITEM)
                self.emit_push(self.slot(name))
                self.emit_action(_STORE)
        elif isinstance(node, Print):
            self.compile_expr(node.value)
            self.emit_action(_PRINT)
        elif isinstance(node, ExprStmt):
            self.compile_expr(node.value)
            self.emit_action(_DROP)
        elif isinstance(node, If):
            self.compile_expr(node.condition)
            jump_else = self.emit_push(0)
            self.emit_action(_JUMP_IF_ZERO)
            for statement in node.then_body:
                self.compile_stmt(statement)
            if node.else_body:
                jump_end = self.emit_push(0)
                self.emit_action(_JUMP)
                self.patch(jump_else, len(self.code))
                for statement in node.else_body:
                    self.compile_stmt(statement)
                self.patch(jump_end, len(self.code))
            else:
                self.patch(jump_else, len(self.code))
        elif isinstance(node, While):
            start = len(self.code)
            self.compile_expr(node.condition)
            jump_end = self.emit_push(0)
            self.emit_action(_JUMP_IF_ZERO)
            loop: dict[str, object] = {
                "breaks": [],
                "continues": [],
                "continue_target": start,
            }
            self.loops.append(loop)
            for statement in node.body:
                self.compile_stmt(statement)
            self.loops.pop()
            for index in loop["continues"]:  # type: ignore[union-attr]
                self.patch(index, start)
            self.emit_push(start)
            self.emit_action(_JUMP)
            self.patch(jump_end, len(self.code))
            for index in loop["breaks"]:  # type: ignore[union-attr]
                self.patch(index, len(self.code))
        elif isinstance(node, For):
            iterator = self.temp("iter")
            index = self.temp("idx")
            target_names = node.name if isinstance(node.name, tuple) else (node.name,)
            item = target_names[0]
            self.emit_const(BUILTINS["list"])
            self.compile_expr(node.iterable)
            self.emit_push(1)
            self.emit_action(_CALL)
            self.emit_push(self.slot(iterator))
            self.emit_action(_STORE)
            self.emit_push(0)
            self.emit_push(self.slot(index))
            self.emit_action(_STORE)

            start = len(self.code)
            self.emit_push(self.slot(index))
            self.emit_action(_LOAD)
            self.emit_const(BUILTINS["len"])
            self.emit_push(self.slot(iterator))
            self.emit_action(_LOAD)
            self.emit_push(1)
            self.emit_action(_CALL)
            self.emit_action(_ACTIONS["<"])
            jump_end = self.emit_push(0)
            self.emit_action(_JUMP_IF_ZERO)

            self.emit_push(self.slot(iterator))
            self.emit_action(_LOAD)
            self.emit_push(self.slot(index))
            self.emit_action(_LOAD)
            self.emit_action(_GET_ITEM)
            if len(target_names) == 1:
                self.emit_push(self.slot(item))
                self.emit_action(_STORE)
            else:
                holder = self.temp("tuple")
                self.emit_push(self.slot(holder))
                self.emit_action(_STORE)
                for position, name in enumerate(target_names):
                    self.emit_push(self.slot(holder))
                    self.emit_action(_LOAD)
                    self.emit_push(float(position))
                    self.emit_action(_GET_ITEM)
                    self.emit_push(self.slot(name))
                    self.emit_action(_STORE)

            loop: dict[str, object] = {"breaks": [], "continues": []}
            self.loops.append(loop)
            for statement in node.body:
                self.compile_stmt(statement)
            self.loops.pop()

            increment = len(self.code)
            self.emit_push(self.slot(index))
            self.emit_action(_LOAD)
            self.emit_push(1)
            self.emit_action(_ACTIONS["+"])
            self.emit_push(self.slot(index))
            self.emit_action(_STORE)
            self.emit_push(start)
            self.emit_action(_JUMP)
            self.patch(jump_end, len(self.code))
            for position in loop["continues"]:  # type: ignore[union-attr]
                self.patch(position, increment)
            for position in loop["breaks"]:  # type: ignore[union-attr]
                self.patch(position, len(self.code))
        elif isinstance(node, ClassDef):
            self.compile_class(node)
        elif isinstance(node, Def):
            # Register the name before compiling the body so recursive calls
            # can resolve it.
            target_slot = self.slot(node.name)
            function = self.compile_function(node)
            self.emit_push(len(self.functions))
            self.functions.append(function)
            self.emit_action(_MAKE_FUNCTION)
            for decorator in reversed(node.decorators):
                # f = decorator(f), как в Python: декоратор вызывается с
                # функцией и его результат заменяет имя.
                self.compile_expr(decorator)
                self.emit_action(_DECORATE)
            self.emit_push(target_slot)
            self.emit_action(_STORE)
        elif isinstance(node, Yield):
            # Генератор реализован как накопитель: функция с yield собирает
            # значения в список и возвращает его. Это покрывает for x in
            # gen() и list(gen()), но не бесконечные генераторы и не send().
            # Выражение yield даёт null (собрано в список, не на стеке).
            self.compile_expr(node.value)
            self.emit_push(self.yields_slot())
            self.emit_action(_YIELD_APPEND)
            self.emit_action(_DROP)
        elif isinstance(node, Return):
            self.compile_expr(node.value)
            self.emit_action(_RETURN)
        elif isinstance(node, Break):
            if not self.loops:
                raise CompileError("break outside a loop")
            placeholder = self.emit_push(0)
            self.emit_action(_JUMP)
            self.loops[-1]["breaks"].append(placeholder)  # type: ignore[union-attr]
        elif isinstance(node, Continue):
            if not self.loops:
                raise CompileError("continue outside a loop")
            placeholder = self.emit_push(0)
            self.emit_action(_JUMP)
            self.loops[-1]["continues"].append(placeholder)  # type: ignore[union-attr]
        elif isinstance(node, Raise):
            self.compile_expr(node.value)
            self.emit_action(_RAISE)
        elif isinstance(node, With):
            holder = self.temp("ctx")
            self.compile_expr(node.context)
            self.emit_push(self.slot(holder))
            self.emit_action(_STORE)
            self.emit_push(self.slot(holder))
            self.emit_action(_LOAD)
            self.emit_const("__enter__")
            self.emit_action(_GET_ATTR)
            self.emit_push(0)
            self.emit_action(_CALL)
            if node.name:
                self.emit_push(self.slot(node.name))
                self.emit_action(_STORE)
            else:
                self.emit_action(_DROP)
            for statement in node.body:
                self.compile_stmt(statement)
            self.emit_push(self.slot(holder))
            self.emit_action(_LOAD)
            self.emit_const("__exit__")
            self.emit_action(_GET_ATTR)
            self.emit_action(_NULL)
            self.emit_action(_NULL)
            self.emit_action(_NULL)
            self.emit_push(3)
            self.emit_action(_CALL)
            self.emit_action(_DROP)
        elif isinstance(node, With):
            holder = self.temp("ctx")
            self.compile_expr(node.context)
            self.emit_push(self.slot(holder))
            self.emit_action(_STORE)
            self.emit_push(self.slot(holder))
            self.emit_action(_LOAD)
            self.emit_const("__enter__")
            self.emit_action(_GET_ATTR)
            self.emit_push(0)
            self.emit_action(_CALL)
            if node.name:
                self.emit_push(self.slot(node.name))
                self.emit_action(_STORE)
            else:
                self.emit_action(_DROP)
            for statement in node.body:
                self.compile_stmt(statement)
            self.emit_push(self.slot(holder))
            self.emit_action(_LOAD)
            self.emit_const("__exit__")
            self.emit_action(_GET_ATTR)
            self.emit_action(_NULL)
            self.emit_action(_NULL)
            self.emit_action(_NULL)
            self.emit_push(3)
            self.emit_action(_CALL)
            self.emit_action(_DROP)
        elif isinstance(node, Try):
            target = self.emit_push(0)
            self.emit_action(_TRY_BEGIN)
            for statement in node.body:
                self.compile_stmt(statement)
            self.emit_action(_TRY_END)
            jump_end = self.emit_push(0)
            self.emit_action(_JUMP)
            self.patch(target, len(self.code))
            # The handler receives the error message on the stack.
            self.emit_push(self.slot(node.error_name))
            self.emit_action(_STORE)
            for statement in node.handler:
                self.compile_stmt(statement)
            self.patch(jump_end, len(self.code))
            for statement in node.finalbody:
                self.compile_stmt(statement)
        elif isinstance(node, Import):
            self.emit_const(node.module)
            self.emit_action(_IMPORT)
            self.emit_push(self.slot(node.alias))
            self.emit_action(_STORE)
        elif isinstance(node, FromImport):
            self.emit_const(node.module)
            self.emit_action(_IMPORT)
            self.emit_const(node.name)
            self.emit_action(_GET_ATTR)
            self.emit_push(self.slot(node.alias))
            self.emit_action(_STORE)
        else:
            raise CompileError(f"not a statement: {node!r}")

    def compile_lambda(self, node: Lambda) -> HexFunction:
        child_slots = dict(self.slots)
        child = Compiler(
            slots=child_slots,
            constants=self.constants,
            functions=self.functions,
            parent=self,
        )
        param_slots: list[int] = []
        next_slot = max(child_slots.values()) + 1 if child_slots else 0
        for name in node.params:
            child_slots[name] = next_slot
            param_slots.append(next_slot)
            next_slot += 1
        child.compile_expr(node.body)
        child.emit_action(_RETURN)
        return HexFunction(
            "<lambda>",
            len(node.params),
            child.code,
            self.constants,
            self.functions,
            tuple(param_slots),
            tuple(node.params),
        )

    def compile_function(self, node: Def) -> HexFunction:
        # The child shares the caller's slot numbering for globals, then adds
        # fresh slots for parameters. This lets recursive calls resolve the
        # function name without clobbering the caller's locals.
        child_slots = dict(self.slots)
        child = Compiler(
            slots=child_slots,
            constants=self.constants,
            functions=self.functions,
            parent=self,
        )
        param_slots: list[int] = []
        next_slot = max(child_slots.values()) + 1 if child_slots else 0
        for name in node.params:
            child_slots[name] = next_slot
            param_slots.append(next_slot)
            next_slot += 1

        star_slot: int | None = None
        if node.star is not None:
            star_slot = next_slot
            child_slots[node.star] = star_slot
            next_slot += 1

        # Функция с yield возвращает накопленный список.
        has_yield = _contains_yield(node.body)
        if has_yield:
            child.yield_slot = next_slot
            child_slots[f"__yields{next_slot}"] = next_slot
            next_slot += 1

        # Defaults: `if param == null { param = default }` at the top.
        defaults = tuple(getattr(node, "defaults", ()) or ())
        for position, default in enumerate(defaults):
            if default is None:
                continue
            slot = param_slots[position]
            child.emit_push(slot)
            child.emit_action(_LOAD)
            child.emit_action(_NULL)
            child.emit_action(_ACTIONS["=="])
            skip = child.emit_push(0)
            child.emit_action(_JUMP_IF_ZERO)
            child.compile_expr(default)
            child.emit_push(slot)
            child.emit_action(_STORE)
            child.patch(skip, len(child.code))

        for statement in node.body:
            child.compile_stmt(statement)
        if has_yield:
            # Возвращаем накопленный список, а не null.
            child.emit_push(child.yield_slot or 0)
            child.emit_action(_LOAD)
            child.emit_action(_RETURN)
        child.emit_action(_NULL)
        child.emit_action(_RETURN)

        min_arity = len(node.params)
        while min_arity > 0 and min_arity - 1 < len(defaults) and defaults[min_arity - 1] is not None:
            min_arity -= 1

        return HexFunction(
            node.name,
            len(node.params),
            child.code,
            self.constants,
            self.functions,
            tuple(param_slots),
            tuple(node.params),
            min_arity,
            star_slot,
        )


@dataclass(frozen=True)
class Compiled:
    patterns: list[Pattern]
    slots: dict[str, int]
    constants: list[Any] = field(default_factory=list)
    functions: list[HexFunction] = field(default_factory=list)

    def render(self) -> str:
        return "\n".join(
            f"{index:4}  {pattern.to_text()}"
            for index, pattern in enumerate(self.patterns)
        )


def _predeclare(statements: Sequence[Node], compiler: Compiler) -> None:
    """Give functions and module-level names slots before codegen.

    Python resolves names at call time, so a function may be called before its
    textual definition. Allocating the slot in advance keeps that behaviour.
    """
    for statement in statements:
        if isinstance(statement, Def):
            compiler.slot(statement.name)
        elif isinstance(statement, (Let, Assign)):
            compiler.slot(statement.name)
        elif isinstance(statement, (Import, FromImport)):
            compiler.slot(statement.alias)
        elif isinstance(statement, If):
            _predeclare(statement.then_body, compiler)
            _predeclare(statement.else_body, compiler)
        elif isinstance(statement, (While, For)):
            if isinstance(statement, For):
                for name in (
                    statement.name if isinstance(statement.name, tuple) else (statement.name,)
                ):
                    compiler.slot(name)
            _predeclare(statement.body, compiler)
        elif isinstance(statement, Try):
            _predeclare(statement.body, compiler)
            _predeclare(statement.handler, compiler)
            _predeclare(statement.finalbody, compiler)
        elif isinstance(statement, With):
            if statement.name:
                compiler.slot(statement.name)
            _predeclare(statement.body, compiler)


def compile_source(source: str) -> Compiled:
    ast = Parser(tokenize(source)).parse_program()
    compiler = Compiler()
    _predeclare(ast, compiler)
    # Hoist function definitions before executable statements, matching
    # Python's module-level name binding for functions used earlier in the file.
    definitions = [item for item in ast if isinstance(item, Def)]
    rest = [item for item in ast if not isinstance(item, Def)]
    for statement in definitions + rest:
        compiler.compile_stmt(statement)
    return Compiled(compiler.code, compiler.slots, compiler.constants, compiler.functions)


def compile_and_run(source: str, output=None) -> tuple[list[object], Compiled]:
    from .runtime import Interpreter

    compiled = compile_source(source)
    interpreter = Interpreter(output=output)
    stack = interpreter.execute(
        compiled.patterns,
        constants=compiled.constants,
        functions=compiled.functions,
    )
    return stack, compiled
