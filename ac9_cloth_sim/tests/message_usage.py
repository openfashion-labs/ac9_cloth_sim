# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative local message-flow checks, with inferred function return contracts.

Rendering/serialization internals are boundaries tested separately. Product code
may compose, retain presence, or forward a value to a declared message consumer.
It must render explicitly before any ordinary string/data operation.
"""
import ast
from dataclasses import dataclass
from pathlib import Path

BOUNDARIES = {'messages.py', 'notice.py', 'i18n.py'}
CONSUMERS = {'report', 'set_note', 'undo_to_before', '_finish'}
FACTORIES = {'message', 'raw', 'concat', 'join', 'exception_message', 'current_message', 'legacy', 'product_text'}
ASSEMBLY = FACTORIES | {'render', 'set_status', 'append_status', 'error', 'MessageError'}


@dataclass(frozen=True)
class Container:
    kind: str
    items: tuple


def contains(flow):
    return flow is True or isinstance(flow, Container) and any(contains(item) for item in flow.items)


def merge(left, right):
    if not contains(left) and not contains(right):
        return None
    if left is None:
        return right
    if right is None or left == right:
        return left
    if left is True or right is True:
        return True
    if isinstance(left, Container) and isinstance(right, Container) and left.kind == right.kind:
        if left.kind == 'tuple' and len(left.items) == len(right.items):
            return Container('tuple', tuple(merge(a,b) for a,b in zip(left.items,right.items)))
        return Container(left.kind, (merged((*left.items, *right.items)),))
    return Container('union', (left,right))


def merged(items):
    result = None
    for item in items:
        result = merge(result, item)
    return result


def expression_key(node):
    return ast.dump(node, include_attributes=False).replace('Store()', 'Load()')


def imports(tree):
    aliases = {'MSG': 'messages'}
    functions = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            module = (node.module or '').split('.')[-1]
            for item in node.names:
                if not module:
                    aliases[item.asname or item.name] = item.name
                else:
                    functions[item.asname or item.name] = module + '.' + item.name
    return aliases, functions


def called(node, module, aliases, functions):
    if isinstance(node, ast.Name):
        return functions.get(node.id, module + '.' + node.id)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return aliases.get(node.value.id, node.value.id) + '.' + node.attr
    return ''


def analyze(source, module='probe', producers=(), contracts=None):
    tree = ast.parse(source)
    # Comprehension targets have their own Python scope; do not contaminate a
    # same-named loop/local elsewhere in the enclosing function.
    for index,comp in enumerate(list(ast.walk(tree))):
        if not isinstance(comp,(ast.ListComp,ast.SetComp,ast.DictComp,ast.GeneratorExp)):
            continue
        names={n.id for gen in comp.generators for n in ast.walk(gen.target) if isinstance(n,ast.Name)}
        expressions=[comp.key,comp.value] if isinstance(comp,ast.DictComp) else [comp.elt]
        for gen in comp.generators:
            expressions.extend([gen.target,*gen.ifs])
        for expression in expressions:
            for n in ast.walk(expression):
                if isinstance(n,ast.Name) and n.id in names:
                    n.id += '__comprehension_'+str(index)
    aliases, functions = imports(tree)
    producers = dict(producers) if isinstance(producers, dict) else dict.fromkeys(producers, True)
    producers.update({'messages.' + name: True for name in FACTORIES})
    inferred, errors = {}, []
    contracts = contracts or {module+'.'+n.name: tuple(a.arg for a in n.args.args)
                              for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        tainted = {}
        for arg in fn.args.args:
            value = producers.get('@'+module+'.'+fn.name+':'+arg.arg)
            if contains(value):
                tainted[expression_key(ast.Name(id=arg.arg,ctx=ast.Load()))] = value
        rendered = set()
        if module == 'dress' and fn.name == '_finish':
            tainted[expression_key(ast.Name(id='err', ctx=ast.Load()))] = True
        def flow(node):
            if node is None:
                return None
            if isinstance(node, (ast.Name, ast.Attribute, ast.Subscript)) and expression_key(node) in tainted:
                return tainted[expression_key(node)]
            if isinstance(node, ast.Call):
                return producers.get(called(node.func, module, aliases, functions))
            if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
                values = tuple(flow(item) for item in node.elts)
                kind = type(node).__name__.lower()
                return Container(kind, values if kind == 'tuple' else (merged(values),))
            if isinstance(node, ast.Dict):
                return Container('dict', (merged(flow(item) for item in [*node.keys,*node.values]),))
            if isinstance(node,(ast.ListComp,ast.SetComp,ast.GeneratorExp)):
                return Container('list',(flow(node.elt),))
            if isinstance(node,ast.DictComp):
                return Container('dict',(merge(flow(node.key),flow(node.value)),))
            if isinstance(node, ast.IfExp):
                return merge(flow(node.body),flow(node.orelse))
            if isinstance(node, (ast.BoolOp, ast.BinOp)):
                return merged(flow(item) for item in ast.iter_child_nodes(node))
            if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute)
                    and node.value.attr == '_note' and isinstance(node.slice, ast.Constant) and node.slice.value == 0):
                return True  # Set by set_note; the other slot is an ordinary timestamp.
            if isinstance(node, ast.Subscript):
                value = flow(node.value)
                if isinstance(value, Container):
                    if value.kind == 'tuple' and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value,int):
                        try:return value.items[node.slice.value]
                        except IndexError:return None
                    return merged(value.items)
            return None
        def typed(node):
            return contains(flow(node))
        def assign(target, value):
            if isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, Container) and value.kind == 'tuple':
                for child, item in zip(target.elts, value.items):
                    assign(child,item)
            else:
                key = expression_key(target)
                tainted[key] = merge(tainted.get(key), value)
        body = [n for stmt in fn.body for n in ast.walk(stmt)]
        for _ in range(len(body) + 1):
            old = dict(tainted)
            for node in body:
                if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    for target in targets:
                        assign(target,flow(node.value))
                    if any(isinstance(child,ast.Call)
                           and called(child.func,module,aliases,functions)=='messages.render'
                           for child in ast.walk(node.value)):
                        rendered.update(expression_key(target) for target in targets)
                elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                      and node.func.attr in ('append', 'extend') and any(typed(arg) for arg in node.args)):
                    assign(node.func.value, Container('list',(merged(flow(arg) for arg in node.args),)))
                elif isinstance(node, ast.For) and isinstance(flow(node.iter), Container):
                    assign(node.target,merged(flow(node.iter).items))
                elif isinstance(node,ast.comprehension) and isinstance(flow(node.iter),Container):
                    assign(node.target,merged(flow(node.iter).items))
            if old == tainted:
                break
        def fail(node, reason):
            errors.append((node.lineno, fn.name, reason))
        for node in body:
            if isinstance(node, ast.Return) and typed(node.value):
                key=module + '.' + fn.name
                inferred[key]=merge(inferred.get(key),flow(node.value))
            elif isinstance(node, ast.Compare) and any(typed(n) for n in [node.left, *node.comparators]):
                fail(node, 'message comparison/membership needs data or explicit render')
            elif isinstance(node, (ast.If,ast.While,ast.IfExp)) and any(
                    (isinstance(child,(ast.Name,ast.Attribute,ast.Subscript)) and expression_key(child) in rendered
                     or isinstance(child,ast.Call) and called(child.func,module,aliases,functions)=='messages.render')
                    for child in ast.walk(node.test)):
                fail(node,'control flow must use source data, not rendered display text')
            elif isinstance(node, ast.FormattedValue) and typed(node.value):
                fail(node, 'implicit f-string display')
            elif isinstance(node, ast.BinOp) and not isinstance(node.op,ast.Add) and (typed(node.left) or typed(node.right)):
                fail(node, 'message arithmetic/implicit format')
            elif isinstance(node, ast.Subscript) and flow(node.value) is True:
                fail(node, 'message indexing')
            elif isinstance(node, ast.Dict) and any(typed(key) for key in node.keys):
                fail(node, 'message as a dictionary key')
            elif isinstance(node, ast.Set) and any(typed(item) for item in node.elts):
                fail(node, 'message in a set')
            elif isinstance(node, ast.Call):
                name = called(node.func, module, aliases, functions)
                last = name.rsplit('.', 1)[-1]
                if isinstance(node.func, ast.Attribute) and flow(node.func.value) is True:
                    fail(node, 'method on message: ' + node.func.attr)
                args = [*node.args, *(kw.value for kw in node.keywords)]
                if not any(typed(arg) for arg in args):
                    continue
                if name=='messages.raw':
                    fail(node,'raw(Message) discards the product source; pass the value unchanged')
                parameters = contracts.get(name)
                if parameters is not None:
                    for parameter,arg in zip(parameters,node.args):
                        if typed(arg):
                            key='@'+name+':'+parameter
                            inferred[key]=merge(inferred.get(key),flow(arg))
                    for kw in node.keywords:
                        if kw.arg in parameters and typed(kw.value):
                            key='@'+name+':'+kw.arg
                            inferred[key]=merge(inferred.get(key),flow(kw.value))
                allowed = (name.startswith('messages.') and last in ASSEMBLY or last in CONSUMERS
                           or last in ('bool', 'isinstance') or parameters is not None
                           or last in ('append', 'extend'))
                if not allowed:
                    fail(node, 'ordinary consumer needs explicit render: ' + (name or ast.unparse(node.func)))
    return inferred, sorted(set(errors))


def scan(root):
    sources = {p.stem: p.read_text('utf-8') for p in Path(root).glob('*.py') if p.name not in BOUNDARIES}
    producers = {}
    contracts = {module+'.'+n.name: tuple(a.arg for a in n.args.args)
                 for module,source in sources.items() for n in ast.walk(ast.parse(source))
                 if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
    for _ in range(len(sources)):
        found = {}
        for module, source in sources.items():
            for name,value in analyze(source,module,producers,contracts)[0].items():
                found[name]=merge(found.get(name),value)
        if found == producers:
            break
        producers=found
    errors = [(module + '.py', *error) for module, source in sources.items()
              for error in analyze(source, module, producers,contracts)[1]]
    return producers, errors
