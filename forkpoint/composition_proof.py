"""Check recorded call outcomes by replaying frames in dependency order."""

import ast


class Unconfirmed(ValueError):
    pass


def _scalar_key(value):
    return type(value), value


def _compare(name, left, right):
    if name == "Lt":
        return left < right
    if name == "LtE":
        return left <= right
    if name == "Gt":
        return left > right
    if name == "GtE":
        return left >= right
    if name == "Eq":
        return left == right
    if name == "NotEq":
        return left != right
    raise Unconfirmed("unsupported comparison")


def _integers(left, right):
    if type(left) is not int or type(right) is not int:
        raise Unconfirmed("noninteger operands")


def confirm_calls(modules, entry, calls, arguments, expected, guard, tick):
    """Verify each frame from source and previously confirmed callee results."""
    known = {}
    try:
        for call in calls:
            summary = call.summary
            module = modules[summary.source.path]
            definition = module.definitions[summary.function]
            if definition.summary != summary or len(call.arguments) != len(summary.parameters):
                return False
            actual = _replay_frame(module, definition, call.arguments, known, guard, tick)
            if _scalar_key(actual) != _scalar_key(call.result):
                return False
            known[(summary.source.path, summary.function, tuple(map(_scalar_key, call.arguments)))] = actual
        root = calls[-1]
        return (root.summary == entry.summary
                and tuple(map(_scalar_key, root.arguments)) == tuple(map(_scalar_key, arguments))
                and _scalar_key(root.result) == _scalar_key(expected))
    except (Unconfirmed, KeyError, IndexError, RecursionError):
        return False


def _replay_frame(module, definition, arguments, known, guard, tick):
    local = dict(zip(definition.summary.parameters, arguments))

    def expression(node):
        tick()
        if node is None:
            return None
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return local[node.id]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            name = node.func.id
            path, name = module.imports.get(name, (definition.summary.source.path, name))
            args = tuple(_scalar_key(expression(arg)) for arg in node.args)
            return known[path, name, args]
        if isinstance(node, ast.IfExp):
            return expression(node.body if expression(node.test) else node.orelse)
        if isinstance(node, ast.BoolOp):
            value = expression(node.values[0])
            for operand in node.values[1:]:
                if bool(value) is isinstance(node.op, ast.Or):
                    break
                value = expression(operand)
            return value
        if isinstance(node, ast.UnaryOp):
            value = expression(node.operand)
            if isinstance(node.op, ast.Not):
                return not value
            _integers(value, value)
            if isinstance(node.op, (ast.UAdd, ast.USub)):
                return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp):
            left, right = expression(node.left), expression(node.right)
            _integers(left, right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            left, right = expression(node.left), expression(node.comparators[0])
            _integers(left, right)
            operation = type(node.ops[0]).__name__
            if guard and definition is guard.definition and node is guard.node:
                operation = {"Lt": "LtE", "LtE": "Lt", "Gt": "GtE", "GtE": "Gt"}[operation]
            return _compare(operation, left, right)
        raise Unconfirmed("unsupported expression")

    statements = definition.node.body
    if ast.get_docstring(definition.node, clean=False) is not None:
        statements = statements[1:]
    pending = list(reversed(statements))
    while pending:
        tick()
        statement = pending.pop()
        if isinstance(statement, ast.Return):
            return expression(statement.value)
        if isinstance(statement, ast.If):
            branch = statement.body if expression(statement.test) else statement.orelse
            pending.extend(reversed(branch))
        elif isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            local[statement.targets[0].id] = expression(statement.value)
        else:
            raise Unconfirmed("unsupported statement")
    raise Unconfirmed("no explicit return")
