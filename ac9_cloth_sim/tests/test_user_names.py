# SPDX-License-Identifier: GPL-3.0-or-later
"""A name a person gave is shown as it is, never translated (user 2026-12-24: an AC9 Item named "Skirt" came out as
"スカート" in the list of Move to AC9 Item; docs/design/DESIGN_ui_rules_2026-12-17.md §1).

The scene's pieces, items, fabrics, interlining, guide, tape and button style get names no text has, and then
1. every panel and menu is drawn: a text with such a name in it is drawn with translate=False,
2. no name is looked up by tx() (I.MISSES),
3. every enum that lists such a name has the translation context i18n.NAME_CTX, in which nothing is translated.

Run: blender -b --factory-startup --python tests/test_user_names.py -- <parent of ac9_cloth_sim> [out.json]
"""
import importlib
import ast
import io
import json
import re
import sys
import unittest
from pathlib import Path

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
sys.path.insert(0, ARGS[0] if ARGS else str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy                                                   # noqa: E402
import test_i18n_coverage as C                               # noqa: E402  the scenes and the recording layout
from ac9_cloth_sim import i18n as I, store                   # noqa: E402
from ac9_cloth_sim.core import spec as S                     # noqa: E402

MARK = re.compile(r'Piece[ABC]\b|Zq[A-Z]\w*')


def name_everything():
    """Names of a person's own on what the test scene holds."""
    spec = S.loads(S.dumps(store.get(bpy.context)[0]))
    spec['garments'] = [{'id': 'G1', 'name': 'ZqItem', 'source': 'user', 'check': ''},
                        {'id': 'G2', 'name': 'ZqOther', 'source': 'user', 'check': 'by the layout'}]
    for pc in spec['pieces']:
        pc['garment'] = 'G2' if pc['name'] == 'PieceC' else 'G1'
    for k in ('fabrics', 'interlinings'):
        for r in spec.get(k) or []:
            r['name'] = 'ZqFabric' if k == 'fabrics' else 'ZqBond'
    spec['guides'] = {'ZqGuide': {'type': 'cylinder', 'center': [0, 0, 1000], 'axis': [0, 0, 1], 'radius': 100, 'height': 200}}
    spec['button_styles'] = [{'id': 'own', 'name': 'ZqStyle'}]
    store.put(bpy.context, spec)
    ob = bpy.data.objects.get('ZqBody') or bpy.data.objects.new('ZqBody', bpy.data.meshes.new('ZqBody'))
    ob['ac9_measure_geo'] = json.dumps({'tapes': {'ZqTape': {'closed': True, 'pts': [[0, 0, 0], [1, 0, 0], [1, 1, 0]]}}})
    return spec, ob


class UserNames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        C.setUpModule()

    @classmethod
    def tearDownClass(cls):
        C.tearDownModule()

    def test_drawn_as_given(self):
        seen, bad = [], set()
        add = C.Rec._add

        def watch(rec, kind, text, ctx, src, translate=True):
            if text and MARK.search(str(text)):
                seen.append(text)
                if translate and ctx != I.NAME_CTX:
                    bad.add((kind, src, str(text)))
            elif text and translate and ctx == I.NAME_CTX:   # the property's own name: nothing translates it here
                bad.add((kind, src, 'draw it with text=..., text_ctxt=CTX'))
            return add(rec, kind, text, ctx, src, translate)
        I.MISSES.clear()
        C.Rec._add = watch
        errors = []
        try:
            for state in C._scenes():
                if state == 'garment, nothing selected':
                    name_everything()
                errors += C._draw_all(state)[1]
        finally:
            C.Rec._add = add
        self.assertEqual(errors, [])
        for name in ('PieceA', 'ZqItem', 'ZqOther', 'ZqFabric', 'ZqBond'):
            self.assertTrue([t for t in seen if name in t], name + ' was never drawn: the check has nothing to check')
        self.assertEqual(sorted(bad), [])
        self.assertEqual(sorted(m for m in I.MISSES if MARK.search(m)), [], 'a name handed to tx()')
        # what lists them in a menu, on the same scene
        from ac9_cloth_sim import button_ui, guide_add, operators, properties
        _spec, ob = name_everything()
        scene = bpy.context.scene
        body = scene.ac9_cloth_sim.body
        scene.ac9_cloth_sim.body = ob
        try:
            lists = [(cls, f) for m in (operators, properties, button_ui, guide_add) for cls in vars(m).values()
                     if isinstance(cls, type) for f, d in getattr(cls, '__annotations__', {}).items()
                     if callable(getattr(d, 'keywords', {}).get('items'))]
            named = []
            self.assertEqual(bpy.types.Scene.bl_rna.properties['ac9_button_style'].translation_context, I.NAME_CTX)
            for cls, field in lists:
                kw = cls.__annotations__[field].keywords
                holder = scene.ac9_cloth_sim if issubclass(cls, bpy.types.PropertyGroup) else None
                try:
                    items = kw['items'](holder, bpy.context)
                except Exception:                            # noqa: BLE001  a list of something this scene has not
                    continue
                if any(MARK.search(i[1]) for i in items or () if i):
                    named.append(field)
                    self.assertEqual(kw.get('translation_context'), I.NAME_CTX, (cls.__name__, field))
            for field in ('garment', 'tape', 'fabric', 'bond', 'guide', 'piece_fabric', 'garment_fabric'):
                self.assertIn(field, named)
        finally:
            scene.ac9_cloth_sim.body = body

    def test_wrapped_lines(self):
        """A line of a wrapped text is translated already, and may hold only a name: drawn with translate=False."""
        bad = []
        for path in sorted(Path(I.__file__).parent.glob('*.py')):
            for loop in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if not isinstance(loop, ast.For) or not any(
                        isinstance(c, ast.Call) and getattr(c.func, 'attr', getattr(c.func, 'id', '')) == 'wrap'
                        for c in ast.walk(loop.iter)):
                    continue
                target = loop.target                 # for i, line in enumerate(...): the line
                if getattr(getattr(loop.iter, 'func', None), 'id', '') == 'enumerate':
                    target = target.elts[1]
                lines = {n.id for n in ast.walk(target) if isinstance(n, ast.Name)}
                for c in ast.walk(loop):
                    if isinstance(c, ast.Call) and getattr(c.func, 'attr', '') == 'label':
                        kw = {k.arg: k.value for k in c.keywords}
                        if (lines & {n.id for n in ast.walk(kw.get('text', c.func.value)) if isinstance(n, ast.Name)}
                                and getattr(kw.get('translate'), 'value', True) is not False):
                            bad.append(f'{path.name}:{c.lineno}')
        self.assertEqual(bad, [])

    def test_words_the_dictionary_has(self):
        """The case that was seen: names that are also words of the interface."""
        T = bpy.app.translations
        self.assertEqual([w for w in ('Skirt', 'Sleeve', 'Leather', 'None', 'Off', 'Default')
                          if T.pgettext_iface(w, I.NAME_CTX) != w], [])
        self.assertEqual(I.fabric_name({'name': 'Denim'}), 'Denim')
        from ac9_cloth_sim.core import fabric as FA
        p = next(p for p in FA.presets()['fabrics'] if I.tx(p['name']) != p['name'])
        self.assertEqual(I.fabric_name(p), I.tx(p['name']))
        self.assertEqual(I.fabric_name({'name': p['name']}), p['name'])
        self.assertEqual(I.fabric_name(dict(p, name=p['name'] + ' (mine)')), p['name'] + ' (mine)')


if __name__ == '__main__':
    stream = io.StringIO()
    r = unittest.TextTestRunner(stream=stream, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(UserNames))
    if len(ARGS) > 1:
        Path(ARGS[1]).write_text(json.dumps({'ok': r.wasSuccessful(), 'tests': r.testsRun, 'log': stream.getvalue()},
                                            indent=2, ensure_ascii=False), encoding='utf-8')
    sys.exit(0 if r.wasSuccessful() else 1)
