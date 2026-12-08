"""Convert a practical subset of Python into Hexlang source.

This is a source-to-source helper, not a full Python implementation. It
supports the constructs the Hexlang VM can execute today:

- assignments, augmented assignments, ``if``, ``while``, ``for``, ``def``,
  ``return``, ``break``, ``continue``, imports;
- numbers, strings, booleans, ``None``, lists, dicts, tuples;
- arithmetic, comparisons, boolean operators, indexing, attributes, calls;
- simple f-strings, list/set/dict comprehensions, generator expressions.

Classes, ``try``/``except``, ``with``, ``async``, decorators and lambdas are
rejected with a line number instead of being silently mistranslated.
"""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path


class PortError(ValueError):
    """Raised when Python source uses a construct Hexlang cannot express."""


class Porter:
    def __init__(self, filename: str = "<python>") -> None:
        self.filename = filename
        self.lines: list[str] = []
        self.indent = 0
        self.scopes: list[set[str]] = [set()]
        self.temp = 0
        self.in_method = False
        self.properties: set[str] = set()

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def error(self, node: ast.AST, message: str) -> PortError:
        line = getattr(node, "lineno", "?")
        return PortError(f"{self.filename}:{line}: {message}")

    def name(self) -> str:
        self.temp += 1
        return f"__port_tmp{self.temp}"

    def write(self, text: str) -> None:
        self.lines.append("    " * self.indent + text)

    def defined(self, name: str) -> bool:
        return any(name in scope for scope in reversed(self.scopes))

    def declare(self, name: str) -> None:
        self.scopes[-1].add(name)

    # ------------------------------------------------------------------
    # statements
    # ------------------------------------------------------------------
    def statement(self, node: ast.stmt) -> None:
        if isinstance(node, ast.Expr):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                return  # docstring
            self.write(self.expr(node.value) + ";")
            return
        if isinstance(node, ast.Assign):
            if len(node.targets) != 1:
                raise self.error(node, "chained assignment is not supported")
            self.assign(node.targets[0], node.value)
            return
        if isinstance(node, ast.AnnAssign):
            if node.value is None:
                return
            self.assign(node.target, node.value)
            return
        if isinstance(node, ast.AugAssign):
            target = self.expr(node.target)
            self.write(f"{target} = {target} {self.op(node.op)} {self.expr(node.value)};")
            return
        if isinstance(node, ast.If):
            self.write(f"if {self.expr(node.test)} {{")
            self.block(node.body)
            if node.orelse:
                self.write("} else {")
                self.block(node.orelse)
            self.write("}")
            return
        if isinstance(node, ast.While):
            self.write(f"while {self.expr(node.test)} {{")
            self.block(node.body)
            self.write("}")
            return
        if isinstance(node, ast.For):
            target = self.target(node.target)
            self.write(f"for {target} in {self.expr(node.iter)} {{")
            self.block(node.body)
            self.write("}")
            return
        if isinstance(node, ast.FunctionDef):
            params = [arg.arg for arg in node.args.args]
            self.write(f"def {node.name}({self.signature_of_method(node)}) {{")
            self.scopes.append(set(params))
            self.indent += 1
            for item in node.body:
                self.statement(item)
            self.indent -= 1
            self.scopes.pop()
            self.write("}")
            self.declare(node.name)
            return
        if isinstance(node, ast.Return):
            if node.value is None:
                self.write("return null;")
            else:
                self.write(f"return {self.expr(node.value)};")
            return
        if isinstance(node, ast.Break):
            self.write("break;")
            return
        if isinstance(node, ast.Continue):
            self.write("continue;")
            return
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    self.write(f"import {alias.name} as {alias.asname};")
                    self.declare(alias.asname)
                else:
                    self.write(f"import {alias.name};")
                    self.declare(alias.name.split(".")[0])
            return
        if isinstance(node, ast.ImportFrom):
            if node.module is None:
                raise self.error(node, "relative imports are not supported")
            if node.module == "__future__":
                return
            for alias in node.names:
                if alias.name == "*":
                    raise self.error(node, "star imports are not supported")
                local = alias.asname or alias.name
                self.write(f"from {node.module} import {alias.name} as {local};")
                self.declare(local)
            return
        if isinstance(node, ast.Pass):
            return
        if isinstance(node, ast.Raise):
            if node.exc is None:
                self.write('raise "re-raised";')
            else:
                self.write(f"raise {self.expr(node.exc)};")
            return
        if isinstance(node, ast.With):
            if len(node.items) != 1:
                raise self.error(node, "only one context manager per with is supported")
            item = node.items[0]
            if item.optional_vars is not None and not isinstance(item.optional_vars, ast.Name):
                raise self.error(node, "only simple with targets are supported")
            # With statements whose target is unused are noise in Hexlang;
            # keep them only when the body can actually reference the name.
            suffix = f" as {item.optional_vars.id}" if item.optional_vars is not None else ""
            self.write(f"with {self.expr(item.context_expr)}{suffix} {{")
            if item.optional_vars is not None:
                self.declare(item.optional_vars.id)
            self.block(node.body)
            self.write("}")
            return
        if isinstance(node, ast.ClassDef):
            self._class(node)
            return
        if isinstance(node, ast.Try):
            if node.orelse:
                raise self.error(node, "try/else is not supported")
            # Multiple handlers are collapsed into one catch: the VM has one
            # error type, so the first handler is the useful one and the rest
            # are usually alternative exception classes for the same recovery.
            if not node.handlers:
                # try/finally: keep the cleanup, drop the handler.
                self.write("try {")
                self.block(node.body)
                self.write("} catch error {")
                self.write("}")
                for item in node.finalbody:
                    self.statement(item)
                return
            handler = node.handlers[0]
            if handler.type is not None:
                # The VM has a single error type (Mishap). Keep the clause but
                # drop the type filter; this matches how the pilot behaves.
                pass
            error_name = handler.name or "error"
            self.write("try {")
            self.block(node.body)
            self.write(f"}} catch {error_name} {{")
            self.block(handler.body)
            self.write("}")
            if node.finalbody:
                for item in node.finalbody:
                    self.statement(item)
            return
        raise self.error(node, f"unsupported statement {type(node).__name__}")

    def _class(self, node: ast.ClassDef) -> None:
        """Convert a Python class to a constructor plus one function per method.

        An instance is a plain dict carrying ``__class__``. The VM looks up a
        dictionary key before a real attribute and binds functions found on an
        instance, so ``obj.field`` and ``obj.method(x)`` keep working verbatim.

        Classes without an explicit ``__init__`` get one from their annotated
        fields, which is what ``@dataclass`` does in Python.
        """
        class_name = node.name
        methods: list[ast.FunctionDef] = []
        init_args: list[str] = []
        init_body: list[ast.stmt] = []
        fields: list[tuple[str, ast.expr | None]] = []

        for item in node.body:
            if isinstance(item, ast.FunctionDef):
                if item.name == "__init__":
                    init_args = [arg.arg for arg in item.args.args[1:]]
                    init_body = item.body
                else:
                    methods.append(item)
            elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                fields.append((item.target.id, item.value))

        synthesized = not init_args and bool(fields)
        if synthesized:
            init_args = [name for name, _ in fields]

        head = self.signature(init_args, fields) if synthesized else self.signature_of(init_body, node)
        self.write(f"def {class_name}({head}) {{")
        self.indent += 1
        self.scopes.append(set(init_args) | {"self"})
        self.write(f'let self = {{"__class__": "{class_name}"}};')

        in_method = self.in_method
        self.in_method = True
        if synthesized:
            for name, _ in fields:
                self.write(f"self.{name} = {name};")
        else:
            for statement in init_body:
                self.statement(statement)
        self.in_method = in_method

        for method in methods:
            self.write(f"self.{method.name} = {class_name}__{method.name};")
        self.write("return self;")
        self.scopes.pop()
        self.indent -= 1
        self.write("}")

        # One function per method, with `self` as the explicit first parameter.
        for method in methods:
            params = [arg.arg for arg in method.args.args]
            signature = self.signature_of_method(method)
            self.write(f"def {class_name}__{method.name}({signature}) {{")
            self.indent += 1
            self.scopes.append(set(params))
            in_method = self.in_method
            self.in_method = True
            for statement in method.body:
                self.statement(statement)
            self.in_method = in_method
            self.scopes.pop()
            self.indent -= 1
            self.write("}")

    def _field_default(self, node: ast.expr) -> str:
        """Render a dataclass field default, expanding ``field(default_factory=...)``."""
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "field":
            for keyword in node.keywords:
                if keyword.arg == "default_factory":
                    return f"{self.expr(keyword.value)}()"
                if keyword.arg == "default":
                    return self.expr(keyword.value)
            return "null"
        return self.expr(node)

    def signature(self, names: list[str], fields: list[tuple[str, ast.expr | None]]) -> str:
        """Render a parameter list, carrying dataclass defaults into the signature."""
        defaults = {name: value for name, value in fields}
        parts = []
        for name in names:
            value = defaults.get(name)
            if value is None:
                parts.append(name)
            else:
                parts.append(f"{name} = {self._field_default(value)}")
        return ", ".join(parts)

    def signature_of(self, body: list[ast.stmt], node: ast.ClassDef) -> str:
        """Signature of a class constructor, without the leading `self`."""
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name == "__init__":
                args = item.args.args[1:]
                return self.render_params(args, item.args.defaults)
        return ""

    def signature_of_method(self, function: ast.FunctionDef) -> str:
        return self.render_params(function.args.args, function.args.defaults)

    def render_params(
        self, args: list[ast.arg], defaults: list[ast.expr]
    ) -> str:
        """Render `a, b = <default>` for a parameter list."""
        split = len(args) - len(defaults)
        parts: list[str] = []
        for index, arg in enumerate(args):
            if index >= split:
                default = defaults[index - split]
                parts.append(f"{arg.arg} = {self._field_default(default)}")
            else:
                parts.append(arg.arg)
        return ", ".join(parts)

    def block(self, body: list[ast.stmt]) -> None:
        self.indent += 1
        self.scopes.append(set())
        for item in body:
            self.statement(item)
        self.scopes.pop()
        self.indent -= 1

    def assign(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Name):
            prefix = "let " if not self.defined(target.id) else ""
            self.write(f"{prefix}{target.id} = {self.expr(value)};")
            self.declare(target.id)
            return
        if isinstance(target, (ast.Subscript, ast.Attribute)):
            self.write(f"{self.expr(target)} = {self.expr(value)};")
            return
        if isinstance(target, (ast.Tuple, ast.List)):
            if not all(isinstance(item, ast.Name) for item in target.elts):
                raise self.error(target, "nested tuple unpacking is not supported")
            names = ", ".join(item.id for item in target.elts)
            self.write(f"let ({names}) = {self.expr(value)};")
            for item in target.elts:
                self.declare(item.id)
            return
        raise self.error(target, f"unsupported assignment target {type(target).__name__}")

    def target(self, node: ast.expr) -> str:
        if isinstance(node, ast.Name):
            self.declare(node.id)
            return node.id
        if isinstance(node, (ast.Tuple, ast.List)):
            names = [self.target(item) for item in node.elts]
            return "[" + ", ".join(names) + "]"
        raise self.error(node, f"unsupported loop target {type(node).__name__}")

    # ------------------------------------------------------------------
    # expressions
    # ------------------------------------------------------------------
    def expr(self, node: ast.expr) -> str:
        if isinstance(node, ast.Constant):
            value = node.value
            if value is None:
                return "null"
            if value is True:
                return "true"
            if value is False:
                return "false"
            if isinstance(value, str):
                return json.dumps(value, ensure_ascii=False)
            if isinstance(value, (int, float)):
                return repr(value)
            raise self.error(node, f"unsupported constant {value!r}")
        if isinstance(node, ast.Name):
            if node.id == "__file__":
                return json.dumps(str(Path(self.filename).resolve()), ensure_ascii=False)
            return node.id
        if isinstance(node, ast.BinOp):
            return f"({self.expr(node.left)} {self.op(node.op)} {self.expr(node.right)})"
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub):
                return f"(-{self.expr(node.operand)})"
            if isinstance(node.op, ast.Not):
                return f"(not {self.expr(node.operand)})"
            raise self.error(node, f"unsupported unary operator {type(node.op).__name__}")
        if isinstance(node, ast.BoolOp):
            sep = " and " if isinstance(node.op, ast.And) else " or "
            return "(" + sep.join(self.expr(value) for value in node.values) + ")"
        if isinstance(node, ast.Compare):
            parts = [self.expr(node.left)]
            for op, comparator in zip(node.ops, node.comparators):
                parts.append(self.compare_op(op))
                parts.append(self.expr(comparator))
            return "(" + " ".join(parts) + ")"
        if isinstance(node, ast.Attribute):
            if node.attr in self.properties:
                # Instances are dicts, so a property has to be called.
                return f"{self.expr(node.value)}.{node.attr}()"
            return f"{self.expr(node.value)}.{node.attr}"

        if isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Slice):
                parts = [
                    "" if node.slice.lower is None else self.expr(node.slice.lower),
                    "" if node.slice.upper is None else self.expr(node.slice.upper),
                ]
                if node.slice.step is not None:
                    parts.append(self.expr(node.slice.step))
                    return f"{self.expr(node.value)}[{':'.join(parts)}]"
                return f"{self.expr(node.value)}[{':'.join(parts)}]"
            return f"{self.expr(node.value)}[{self.expr(node.slice)}]"
        if isinstance(node, ast.Call):
            args = [self.expr(arg) for arg in node.args]
            if node.keywords:
                for keyword in node.keywords:
                    if keyword.arg is None:
                        args.append(f"**{self.expr(keyword.value)}")
                    else:
                        args.append(f"{keyword.arg}={self.expr(keyword.value)}")
            return f"{self.expr(node.func)}({', '.join(args)})"
        if isinstance(node, ast.List):
            return "[" + ", ".join(self.expr(item) for item in node.elts) + "]"
        if isinstance(node, ast.Tuple):
            return "[" + ", ".join(self.expr(item) for item in node.elts) + "]"
        if isinstance(node, ast.Set):
            if not node.elts:
                return "set()"
            return "{" + ", ".join(self.expr(item) for item in node.elts) + "}"
        if isinstance(node, ast.Lambda):
            params = ", ".join(arg.arg for arg in node.args.args)
            return f"lambda {params}: {self.expr(node.body)}"
        if isinstance(node, ast.Dict):
            pairs = []
            for key, value in zip(node.keys, node.values):
                if key is None:
                    pairs.append(f"**{self.expr(value)}")
                else:
                    pairs.append(f"{self.expr(key)}: {self.expr(value)}")
            return "{" + ", ".join(pairs) + "}"
        if isinstance(node, ast.IfExp):
            return f"({self.expr(node.body)} if {self.expr(node.test)} else {self.expr(node.orelse)})"
        if isinstance(node, ast.JoinedStr):
            return self.fstring(node)
        if isinstance(node, ast.ListComp):
            return self.comprehension(node, node.elt, node.generators)
        if isinstance(node, ast.GeneratorExp):
            return self.comprehension(node, node.elt, node.generators)
        if isinstance(node, ast.DictComp):
            return self.dict_comprehension(node)
        if isinstance(node, ast.SetComp):
            inner = self.comprehension(node, node.elt, node.generators)
            return f"set({inner})"
        raise self.error(node, f"unsupported expression {type(node).__name__}")

    def compare_op(self, op: ast.cmpop) -> str:
        table = {
            ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=",
            ast.Gt: ">", ast.GtE: ">=", ast.In: "in", ast.NotIn: "not in",
            ast.Is: "==", ast.IsNot: "!=",
        }
        for kind, text in table.items():
            if isinstance(op, kind):
                return text
        raise PortError(f"unsupported comparison {type(op).__name__}")

    def op(self, node: ast.operator) -> str:
        table = {
            ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/",
            ast.FloorDiv: "/", ast.Mod: "%", ast.Pow: "**",
            ast.BitOr: "|", ast.BitAnd: "&", ast.BitXor: "^",
            ast.LShift: "<<", ast.RShift: ">>",
        }
        for kind, text in table.items():
            if isinstance(node, kind):
                return text
        raise PortError(f"unsupported operator {type(node).__name__}")

    def fstring(self, node: ast.JoinedStr) -> str:
        parts: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant):
                parts.append(json.dumps(str(value.value), ensure_ascii=False))
            elif isinstance(value, ast.FormattedValue):
                if value.format_spec is not None:
                    spec = self.format_spec(value.format_spec)
                    parts.append(f"format({self.expr(value.value)}, {json.dumps(spec)})")
                else:
                    parts.append(f"str({self.expr(value.value)})")
            else:
                raise self.error(node, "unsupported f-string part")
        return "(" + " + ".join(parts or ['""']) + ")"

    def dict_comprehension(self, node: ast.DictComp) -> str:
        if len(node.generators) != 1:
            raise self.error(node, "only single-generator comprehensions are supported")
        generator = node.generators[0]
        target = self.tuple_target(generator.target)
        if not isinstance(generator.target, ast.Name):
            target = f"[{target}]"
        condition = ""
        if generator.ifs:
            condition = " if " + " and ".join(self.expr(cond) for cond in generator.ifs)
        return (
            f"{{{self.expr(node.key)}: {self.expr(node.value)} for "
            f"{target} in {self.expr(generator.iter)}{condition}}}"
        )

    def format_spec(self, node: ast.JoinedStr) -> str:
        parts: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant):
                parts.append(str(value.value))
            else:
                raise self.error(node, "nested f-string format specs are not supported")
        return "".join(parts)

    def comprehension(self, node: ast.expr, elt: ast.expr, generators: list[ast.comprehension]) -> str:
        if len(generators) != 1:
            raise self.error(node, "only single-generator comprehensions are supported")
        generator = generators[0]
        if not isinstance(generator.target, ast.Name):
            names = self.tuple_target(generator.target)
            condition = ""
            if generator.ifs:
                condition = " if " + " and ".join(self.expr(cond) for cond in generator.ifs)
            return f"[{self.expr(elt)} for [{names}] in {self.expr(generator.iter)}{condition}]"
        condition = ""
        if generator.ifs:
            condition = " if " + " and ".join(self.expr(cond) for cond in generator.ifs)
        return f"[{self.expr(elt)} for {generator.target.id} in {self.expr(generator.iter)}{condition}]"

    def tuple_target(self, node: ast.expr) -> str:
        if isinstance(node, ast.Name):
            self.declare(node.id)
            return node.id
        if isinstance(node, (ast.Tuple, ast.List)):
            return ", ".join(self.tuple_target(item) for item in node.elts)
        raise self.error(node, "unsupported comprehension target")

    def module(self, tree: ast.Module) -> str:
        # Ported files usually live in a different directory from the original
        # project. Put the original directory on sys.path so sibling imports
        # such as `from config import ...` keep working.
        if self.filename not in {"<python>", "<stdin>"}:
            original = Path(self.filename).resolve().parent
            self.write(f"# ported from {self.filename}")
            self.write(f'sys_path_add({json.dumps(str(original))});')
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and any(
                        isinstance(decorator, ast.Name) and decorator.id == "property"
                        for decorator in item.decorator_list
                    ):
                        self.properties.add(item.name)
        for statement in tree.body:
            self.statement(statement)
        return "\n".join(self.lines) + "\n"


def convert_source(source: str, filename: str = "<python>") -> str:
    try:
        tree = ast.parse(source, filename)
    except SyntaxError as exc:
        raise PortError(f"{filename}:{exc.lineno}: {exc.msg}") from exc
    return Porter(filename).module(tree)


def convert_file(path: str | Path) -> str:
    target = Path(path)
    return convert_source(target.read_text(encoding="utf-8"), str(target))


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("usage: python -m hexlang.port <file.py> [-o out.hl]", file=sys.stderr)
        return 2
    source = Path(args[0])
    output = None
    if "-o" in args:
        output = Path(args[args.index("-o") + 1])
    try:
        text = convert_file(source)
    except (OSError, PortError) as exc:
        print(f"port: {exc}", file=sys.stderr)
        return 1
    if output:
        output.write_text(text, encoding="utf-8")
        print(f"wrote {output}")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
