# SPDX-License-Identifier: GPL-3.0-or-later
"""Inventory actual dynamic descriptions and every enumerated/boolean input."""
import ast
import importlib
import itertools
from pathlib import Path
from types import SimpleNamespace


def cases(bpy, root):
    for path in sorted(Path(root).glob('*.py')):
        tree = ast.parse(path.read_text('utf-8'))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            description = next((n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == 'description'), None)
            if description is None:
                continue
            module = importlib.import_module('ac9_cloth_sim.' + path.stem)
            cls = getattr(module, node.name)
            group, operator = cls.bl_idname.split('.')
            rna = getattr(getattr(bpy.ops, group), operator).get_rna_type()
            fields = sorted({n.attr for n in ast.walk(description) if isinstance(n, ast.Attribute)
                             and isinstance(n.value, ast.Name) and n.value.id == 'props'})
            choices = []
            for field in fields:
                prop = rna.properties[field]
                if prop.type == 'BOOLEAN':
                    values = (False, True)
                elif prop.type == 'ENUM':
                    values = tuple(item.identifier for item in prop.enum_items)
                elif field == 'key' and hasattr(module, 'ME'):
                    values = (*module.ME.HELP, '_unknown_')
                else:
                    raise AssertionError(f'Add an explicit description input domain: {cls.__name__}.{field}')
                if not values:
                    raise AssertionError(f'Empty description input domain: {cls.__name__}.{field}')
                choices.append(values)
            for values in itertools.product(*choices):
                props = dict(zip(fields, values))
                yield cls, props, SimpleNamespace(**props)
