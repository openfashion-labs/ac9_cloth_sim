# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded local provenance: text contributing to report sinks in one operation."""
import ast


def key(node):
    if isinstance(node, ast.Name):
        return node.id
    return ast.dump(node, include_attributes=False).replace('Store()', 'Load()')


def dependencies(node):
    return {key(n) for n in ast.walk(node) if isinstance(n, (ast.Name, ast.Attribute))}


def report_expressions(tree):
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    expressions = set()
    for call in ast.walk(tree):
        if not (isinstance(call, ast.Call) and
                (isinstance(call.func, ast.Attribute) and call.func.attr == 'report'
                 or isinstance(call.func, ast.Name) and call.func.id == 'report') and len(call.args) > 1):
            continue
        scope = call
        while scope in parents and not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
            scope = parents[scope]
        value = call.args[1]
        expressions.add(value)
        needed = dependencies(value)
        pending = list(ast.walk(scope))
        while True:
            found = []
            for node in pending:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AugAssign) else []
                if any(key(t) in needed for t in targets):
                    expressions.add(node.value)
                    needed |= dependencies(node.value)
                    found.append(node)
                elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                      and node.func.attr in ('append', 'extend') and key(node.func.value) in needed):
                    expressions.update(node.args)
                    for arg in node.args:
                        needed |= dependencies(arg)
                    found.append(node)
            if not found:
                break
            pending = [n for n in pending if n not in found]
    return expressions


def early_translations(tree):
    return {n for expr in report_expressions(tree) for n in ast.walk(expr)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ('tx', 'rpt')}


def lost_report_identity(tree):
    return {n for expr in report_expressions(tree) for n in ast.walk(expr)
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'str'
                and len(n.args) == 1 and isinstance(n.args[0], ast.Name) and n.args[0].id in ('exc', 'err'))
            or (isinstance(n, ast.Attribute) and n.attr == 'dress_status')}
