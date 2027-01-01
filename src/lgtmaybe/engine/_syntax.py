"""Isolated parser for untrusted replacement text. No project imports or execution."""

from __future__ import annotations

import sys
from collections.abc import Iterator

import tree_sitter_go
import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser, Query, QueryCursor


def _name(node: Node | None) -> bytes | None:
    name = node.child_by_field_name("name") if node else None
    return name.text if name else None


def _duplicate_binding(block: Node) -> bool:
    # Tree-sitter accepts early errors such as redeclaring a parameter with const.
    names: set[bytes] = set()
    parent = block.parent
    if parent and parent.child_by_field_name("body") == block:
        # A parenthesised list lives in `parameters`; an unparenthesised single
        # arrow parameter (`x => { ... }`) is the singular `parameter` field.
        params = parent.child_by_field_name("parameters")
        param_nodes = list(params.named_children) if params else []
        single = parent.child_by_field_name("parameter")
        if single is not None:
            param_nodes.append(single)
        for param in param_nodes:
            identifier = param.child_by_field_name("pattern") or param
            if identifier.type == "identifier" and identifier.text:
                names.add(identifier.text)
    for declaration in block.named_children:
        if declaration.type != "lexical_declaration":
            continue
        for binding in declaration.named_children:
            name = _name(binding)
            if name and name in names:
                return True
            if name:
                names.add(name)
    return False


def checked_tree(language: str, source: bytes) -> Node | None:
    grammar = {
        "javascript": tree_sitter_javascript.language,
        "typescript": tree_sitter_typescript.language_typescript,
        "tsx": tree_sitter_typescript.language_tsx,
    }[language]
    lang = Language(grammar())
    root = Parser(lang).parse(source).root_node
    # has_error includes missing tokens that a query for ERROR nodes misses.
    if root.has_error:
        return None
    query = "(statement_block) @block"
    if language != "typescript":
        query += " (jsx_element) @element"
    nodes = QueryCursor(Query(lang, query)).captures(root)
    for element in nodes.get("element", []):
        if _name(element.child_by_field_name("open_tag")) != _name(
            element.child_by_field_name("close_tag")
        ):
            return None
    if any(_duplicate_binding(block) for block in [root, *nodes.get("block", [])]):
        return None
    return root


def _field(node: Node | None, field: str) -> Node | None:
    return node.child_by_field_name(field) if node else None


def _text(node: Node | None) -> bytes:
    return (node.text or b"") if node else b""


def _sum(node: Node | None) -> bool:
    while node and node.type == "parenthesized_expression":
        node = node.named_child(0)
    return _text(_field(node, "operator")) == b"+"


def _unsafe_average(node: Node) -> bool:
    op = _text(_field(node, "operator"))
    a, b = _field(node, "left"), _field(node, "right")
    if op == b"/":
        return _sum(a) and _text(b) in {b"2", b"2.0"}
    halves = {b"0.5", b".5"}
    return op == b"*" and ((_sum(a) and _text(b) in halves) or (_sum(b) and _text(a) in halves))


def _early_read(node: Node) -> bool:
    """Require an initializer or preceding direct assignment for local reads."""
    parent = node.parent
    if (
        not parent
        or _field(parent, "name") == node
        or _field(parent, "left") == node
        and parent.type == "assignment_expression"
    ):
        return False
    name = node.text
    while parent:
        if parent.type in {"statement_block", "program"}:
            for stmt in reversed(parent.named_children):
                if stmt.type in {"lexical_declaration", "variable_declaration"}:
                    for decl in stmt.named_children:
                        if _name(decl) == name:
                            value = _field(decl, "value")
                            return not value or value.end_byte > node.start_byte
                if stmt.type == "expression_statement" and stmt.end_byte <= node.start_byte:
                    expr = stmt.named_child(0)
                    if (
                        expr
                        and expr.type == "assignment_expression"
                        and _text(_field(expr, "left")) == name
                    ):
                        return False
        if parent.type in {
            "function_declaration",
            "function_expression",
            "arrow_function",
            "method_definition",
        }:
            break
        parent = parent.parent
    return False


def _in_edit(node: Node, start: int, end: int) -> Iterator[Node]:
    if node.end_point.row < start or node.start_point.row > end:
        return
    yield node
    for child in node.named_children:
        yield from _in_edit(child, start, end)


def _returned(fn: Node) -> Node | None:
    body = _field(fn, "body")
    if body and body.type == "statement_block":
        stmt = body.named_child(0)
        if body.named_child_count != 1 or not stmt or stmt.type != "return_statement":
            return None
        return stmt.named_child(0)
    return body


def _helpers(root: Node) -> dict[bytes, Node]:
    result = {}
    for stmt in root.named_children:
        if stmt.type != "lexical_declaration" or _text(_field(stmt, "kind")) != b"const":
            continue
        for decl in stmt.named_children:
            fn = _field(decl, "value")
            if fn and fn.type == "arrow_function" and (name := _name(decl)):
                result[name] = fn
    return result


def _method(call: Node | None) -> bytes:
    return _text(_field(_field(call, "function"), "property"))


def _fresh(arg: Node | None, helpers: dict[bytes, Node]) -> bool:
    if not arg or arg.type != "call_expression":
        return False
    helper = helpers.get(_text(_field(arg, "function")))
    result = _returned(helper) if helper else arg
    return _method(result) in {b"map", b"filter"}


def _private_calls(root: Node, helpers: dict[bytes, Node]) -> dict[bytes, list[Node]]:
    """Exclude names with any ambiguous use, including shadowed selectors."""
    calls: dict[bytes, list[Node]] = {}
    pending = [root]
    while pending:
        node = pending.pop()
        pending.extend(node.named_children)
        if node.type not in {
            "identifier",
            "shorthand_property_identifier",
            "shorthand_property_identifier_pattern",
        }:
            continue
        name = _text(node)
        if name not in helpers:
            continue
        parent = node.parent
        if parent == helpers[name].parent and _field(parent, "name") == node:
            continue
        if parent and parent.type == "call_expression" and _field(parent, "function") == node:
            calls.setdefault(name, []).append(parent)
        else:
            del helpers[name]
    return calls


def _redundant_copy(root: Node, row: int) -> bool:
    helpers = _helpers(root)
    calls = _private_calls(root, helpers)
    for name, fn in helpers.items():
        call = _returned(fn)
        if not call or call.start_point.row != row or _method(call) != b"sort":
            continue
        copy = _field(_field(call, "function"), "object")
        params = _field(fn, "parameters")
        param = params.named_child(0) if params else _field(fn, "parameter")
        receiver = _field(_field(copy, "function"), "object")
        if (
            _method(copy) == b"slice"
            and _text(_field(copy, "arguments")) == b"()"
            and param
            and param.type == "identifier"
            and _text(receiver) == param.text
        ):
            uses = calls.get(name, [])
            for use in uses:
                args = _field(use, "arguments")
                if not args or not _fresh(args.named_child(0), helpers):
                    return False
            return bool(uses)
    return False


def _unbounded_extremum(call: Node) -> bool:
    """Spread into a call consumes an argument per item, unlike an array copy."""
    target = _field(call, "function")
    apply = _method(call) == b"apply"
    if apply:
        target = _field(target, "object")
    if _text(_field(target, "object")) != b"Math" or _text(_field(target, "property")) not in {
        b"min",
        b"max",
    }:
        return False
    args = _field(call, "arguments")
    arguments = args.named_children if args else []
    for i, arg in enumerate(a for a in arguments if a.type != "comment"):
        if arg.type == "spread_element":
            values = arg.named_child(0)
        elif apply and i == 1:
            values = arg
        else:
            continue
        if (
            not values
            or values.type != "array"
            or any(child.type == "spread_element" for child in values.named_children)
        ):
            return True
    return False


def _valid_go(source: bytes) -> bool:
    root = Parser(Language(tree_sitter_go.language())).parse(source).root_node
    # Tree-sitter accepts fragments, including statements outside functions.
    kinds = [node.type for node in root.named_children if node.type != "comment"]
    if root.has_error or not kinds or kinds[0] != "package_clause":
        return False
    start = 1
    while start < len(kinds) and kinds[start] == "import_declaration":
        start += 1
    return all(
        kind
        in {
            "const_declaration",
            "var_declaration",
            "type_declaration",
            "function_declaration",
            "method_declaration",
        }
        for kind in kinds[start:]
    )


def check(language: str, source: bytes, start: int, end: int, copy_only: bool) -> int:
    if language == "python":
        try:
            compile(source.decode("utf-8"), "<suggestion>", "exec", dont_inherit=True)
        except (SyntaxError, ValueError, OverflowError):
            return 1
        return 0
    if language == "go":
        return 0 if _valid_go(source) else 1
    root = checked_tree(language, source)
    if not root:
        return 1
    if copy_only and _redundant_copy(root, start):
        print("redundant-copy")
        return 0
    for node in _in_edit(root, start, end):
        if node.type == "call_expression" and _unbounded_extremum(node):
            return 1
        if node.type == "binary_expression" and _unsafe_average(node):
            return 1
        if node.type == "identifier" and _early_read(node):
            return 1
    return 0


def main(args: list[str]) -> int:
    """Read one isolated parser request from the interpreter or portable entry."""
    if len(args) != 4:
        return 2
    language, start, end, mode = args
    return check(language, sys.stdin.buffer.read(), int(start), int(end), mode == "copy")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
