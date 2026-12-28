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
            if node.name == 'AC9_OT_SimContextDo':        # an operator and its action go together: the menus' own rows
                rows = {r[1:3] for table in (module._MENU_ITEMS, module._MENU_ITEMS_T) for rs in table.values() for r in rs if r}
                for op, action in sorted(rows):
                    yield cls, dict(op=op, action=action), SimpleNamespace(op=op, action=action)
                continue
            choices = []
            for field in fields:
                prop = rna.properties[field]
                if prop.type == 'BOOLEAN':
                    values = (False, True)
                elif prop.type == 'ENUM':
                    values = tuple(item.identifier for item in prop.enum_items)
                elif field == 'target' and node.name == 'AC9_OT_SimPatternEdit':     # what the Tool tab names (JSON)
                    values = ('', *(f'["{k}", "P"]' for k in ('corner', 'iline', 'inode', 'ihandle', 'iend', 'notch')))
                elif field == 'garment':                         # an AC9 Item, the row of the pieces alone
                    values = ('1', module.bom_to_spec.ALONE)
                elif field in ('piece', 'line', 'source', 'other'):      # the names of what the row points at
                    values = ('', '1')
                elif field == 'key' and hasattr(module, 'ME'):
                    values = (*module.ME.HELP, '_unknown_')
                elif field == 'note' and hasattr(module, 'NOTES'):      # the info mark's notes (tool_tab)
                    values = (*module.NOTES, '_unknown_')
                else:
                    raise AssertionError(f'Add an explicit description input domain: {cls.__name__}.{field}')
                if not values:
                    raise AssertionError(f'Empty description input domain: {cls.__name__}.{field}')
                choices.append(values)
            for values in itertools.product(*choices):
                props = dict(zip(fields, values))
                yield cls, props, SimpleNamespace(**props)
