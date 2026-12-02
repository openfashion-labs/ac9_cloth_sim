# SPDX-License-Identifier: GPL-3.0-or-later
"""Known product literals must declare identity at their source, never by data lookup."""
import ast
from pathlib import Path

LEVELS={'INFO','WARNING','ERROR','DEBUG','OPERATOR','PROPERTY',
        'ERROR_INVALID_INPUT','ERROR_INVALID_CONTEXT','ERROR_OUT_OF_MEMORY'}


def report_calls(tree):
    parents={child:node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    def callback(node,name):
        parent=parents.get(node)
        while parent is not None:
            if isinstance(parent,(ast.FunctionDef,ast.AsyncFunctionDef)):
                if any(a.arg==name for a in [*parent.args.posonlyargs,*parent.args.args,*parent.args.kwonlyargs]):
                    return True
            parent=parents.get(parent)
        return False
    def levels(node):
        return isinstance(node,ast.Set) and bool(node.elts) and all(
            isinstance(v,ast.Constant) and isinstance(v.value,str) and v.value in LEVELS for v in node.elts)
    for n in ast.walk(tree):
        if not isinstance(n,ast.Call) or len(n.args)<2:continue
        attr=isinstance(n.func,ast.Attribute) and n.func.attr=='report'
        named=isinstance(n.func,ast.Name)
        native_receiver=(attr and isinstance(n.func.value,ast.Name) and n.func.value.id in {'self','op','operator'})
        if ((attr or named) and levels(n.args[0]) or native_receiver
                or named and n.func.id=='report' and callback(n,'report')):
            yield n


def literal_arms(node, keys):
    if isinstance(node,ast.Constant) and isinstance(node.value,str) and node.value in keys:
        yield node
    elif isinstance(node,ast.IfExp):
        yield from literal_arms(node.body,keys)
        yield from literal_arms(node.orelse,keys)
    elif isinstance(node,ast.BoolOp):
        for value in node.values:yield from literal_arms(value,keys)
    elif isinstance(node,ast.BinOp) and isinstance(node.op,ast.Add):
        yield from literal_arms(node.left,keys)
        yield from literal_arms(node.right,keys)
    # Call arguments are data/explicit factories, not implicit product keys.


def untyped_product_reports(source,keys):
    return [(node.lineno,part.value) for node in report_calls(ast.parse(source))
            for part in literal_arms(node.args[1],keys)]


def check_sources(root,keys):
    return [(p.relative_to(root).as_posix(),*row) for p in Path(root).rglob('*.py')
            if p.name!='notice.py' and not {'tests','_vendor'} & set(p.relative_to(root).parts)
            for row in untyped_product_reports(p.read_text('utf-8-sig'),keys)]


def simple_product_keys(root):
    keys=set()
    for p in Path(root).rglob('*.py'):
        if {'tests','_vendor'} & set(p.relative_to(root).parts):continue
        for n in report_calls(ast.parse(p.read_text('utf-8-sig'))):
                for call in ast.walk(n.args[1]):
                    if (isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute)
                            and isinstance(call.func.value,ast.Name) and call.func.value.id=='MSG'
                            and call.func.attr=='message' and len(call.args)==1
                            and isinstance(call.args[0],ast.Constant) and isinstance(call.args[0].value,str)):
                        keys.add(call.args[0].value)
    return sorted(keys)
