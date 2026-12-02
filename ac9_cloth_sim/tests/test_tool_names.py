"""A tool's name is written in three places that must say the same: the WorkSpaceTool's bl_label (the toolbar's
tooltip), toolbar.NAMES (the Keys list, the header hint) and core/tool_policy.TOOLS (the Japanese name, from which
docs/tool_behavior.md is made); i18n_ja.py turns the first two into the third. Nothing checked that they agreed
(2026-12-01: 18 of 18 did, by hand). Blender is not needed: the files are read as source."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL_FILES = ('toolbar.py', 'draft_tool.py', 'seam_edit_tool.py', 'button_tool.py', 'shape_tool.py')


def _tree(name):
    return ast.parse((ROOT / name).read_text(encoding='utf-8'))


def _str(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def policy_rows():
    """{tool key: (bl_idname, Japanese name)} from the _row(...) calls in core/tool_policy.py."""
    out = {}
    for n in ast.walk(_tree('core/tool_policy.py')):
        if isinstance(n, ast.Call) and getattr(n.func, 'id', '') == '_row':
            key, suffix, name = (_str(a) for a in n.args[:3])
            out[key] = ('ac9_cloth_sim.' + suffix, name)
    return out


def toolbar_names():
    for n in _tree('toolbar.py').body:
        if isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'NAMES' for t in n.targets):
            return ast.literal_eval(n.value)
    raise AssertionError('toolbar.py has no NAMES')


def tool_labels():
    """{bl_idname: bl_label} of every WorkSpaceTool: the classes, and the ones shape_tool makes with _tool(id, label)."""
    out = {}
    for f in TOOL_FILES:
        tree = _tree(f)
        consts = {t.id: _str(s.value) for s in tree.body if isinstance(s, ast.Assign)
                  for t in s.targets if isinstance(t, ast.Name) and _str(s.value)}   # bl_idname = TOOL_ID
        for n in ast.walk(tree):
            if isinstance(n, ast.ClassDef) and any(getattr(b, 'attr', '') == 'WorkSpaceTool' for b in n.bases):
                vals = {t.id: _str(s.value) or consts.get(getattr(s.value, 'id', None)) for s in n.body
                        if isinstance(s, ast.Assign) for t in s.targets if isinstance(t, ast.Name)}
                out[vals.get('bl_idname')] = vals.get('bl_label')
            elif isinstance(n, ast.Call) and getattr(n.func, 'id', '') == '_tool' and len(n.args) >= 2:
                out[_str(n.args[0])] = _str(n.args[1])
    return out


def ja_dictionary():
    out = {}
    for n in ast.walk(_tree('i18n_ja.py')):
        if isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                if k is None:
                    continue
                try:
                    key, val = ast.literal_eval(k), ast.literal_eval(v)
                except ValueError:
                    continue
                if isinstance(val, str):
                    out[key[-1] if isinstance(key, tuple) else key] = val
    return out


class ToolNamesAgree(unittest.TestCase):
    def test_same_tools(self):
        self.assertEqual(sorted(policy_rows()), sorted(toolbar_names()),
                         'every tool in core/tool_policy.TOOLS has a toolbar.NAMES entry and the other way round')

    def test_label_is_the_toolbar_name(self):
        labels, names = tool_labels(), toolbar_names()
        wrong = {key: (labels.get(ident), names[key]) for key, (ident, _) in policy_rows().items()
                 if labels.get(ident) != names[key]}
        self.assertEqual(wrong, {}, "bl_label differs from toolbar.NAMES (or the tool class was not found)")

    def test_japanese_name_is_the_policy_name(self):
        ja, names = ja_dictionary(), toolbar_names()
        wrong = {key: (ja.get(names[key]), name) for key, (_, name) in policy_rows().items()
                 if ja.get(names[key]) != name}
        self.assertEqual(wrong, {}, 'i18n_ja.py translates the toolbar name to something else than tool_policy says')


if __name__ == '__main__':
    unittest.main()
