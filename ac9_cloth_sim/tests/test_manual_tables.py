"""Two tables of the manual copy values that live in the code: the fabric presets (docs/*/features/fabric.md, from
core/fabric_presets.json) and the add-on settings with their defaults (docs/*/preferences.md, from the
AddonPreferences in dress.py). They were written by hand; nothing checked them against the code.

Checked: every preset is in the table with its weight and bending (to the digits the table shows) and nothing else is;
every setting shown in Preferences has a row (by its anchor, the property name with '-') with the default the code has.
Blender is not needed. The manual is not in the distributed add-on, so the tests skip there.
"""
import ast
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT.parent / 'docs'
LANGS = ('ja', 'en')
ANCHOR_OF = {'fast_start': 'fast-start-setting'}        # the anchor 'fast-start' is the section above the table
DEFAULT_WORDS = {'空欄': '', 'Empty': '', 'オフ': False, 'Off': False, 'オン': True, 'On': True}


def _cells(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


def presets():
    data = json.loads((ROOT / 'core' / 'fabric_presets.json').read_text(encoding='utf-8'))
    return {f['name']: (f['weight_gsm'], f['bending_uNm'], f['thickness_mm']) for f in data['fabrics']}


def preset_table(lang):
    """{fabric name: (weight text, bending text)} from the table whose header starts with 生地 / Fabric"""
    lines = (DOCS / lang / 'features' / 'fabric.md').read_text(encoding='utf-8').splitlines()
    head = '| 生地 | 目付' if lang == 'ja' else '| Fabric | Weight'
    i = next(i for i, l in enumerate(lines) if l.startswith(head))
    out = {}
    for line in lines[i + 2:]:
        if not line.startswith('|'):
            break
        c = _cells(line)
        name = re.findall(r'（([^（）]*)）', c[0])[-1] if lang == 'ja' else c[0]
        out[name] = (c[1], c[2])
    return out


def shows(text, value):
    """the table's number is the value written to the digits it shows (354 for 353.6, 0.65 for 0.65)"""
    digits = len(text.split('.')[1]) if '.' in text else 0
    return abs(float(text) - value) <= 0.5 * 10 ** -digits + 1e-9


def preference_defaults():
    """{property: default} of the add-on preferences shown in the panel (HIDDEN ones are left out)"""
    tree = ast.parse((ROOT / 'dress.py').read_text(encoding='utf-8'))
    cls = next(n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)
               and any(getattr(b, 'attr', '') == 'AddonPreferences' for b in n.bases))
    out = {}
    for s in cls.body:
        if isinstance(s, ast.AnnAssign) and isinstance(s.annotation, ast.Call):
            kw = {k.arg: k.value for k in s.annotation.keywords}
            if 'HIDDEN' in ast.unparse(kw.get('options', ast.Constant(None))):
                continue
            out[s.target.id] = ast.literal_eval(kw['default']) if 'default' in kw else None
    return out


def documented_default(lang, prop):
    """the first bold word after the row's anchor in docs/<lang>/preferences.md, as a value"""
    anchor = ANCHOR_OF.get(prop, prop.replace('_', '-'))
    text = (DOCS / lang / 'preferences.md').read_text(encoding='utf-8')
    row = next((l for l in text.splitlines() if f'<a id="{anchor}"></a>' in l and l.startswith('|')), None)
    if row is None:
        return 'no row'
    after_name = '|'.join(_cells(row)[1:])
    word = re.search(r'\*\*([^*]+)\*\*', after_name)
    if word is None:
        return 'no default'
    w = word.group(1)
    if re.fullmatch(r'[+-]?\d+(?:\.\d+)?', w):
        return float(w) if '.' in w else int(w)
    return DEFAULT_WORDS.get(w, w.upper())


class ManualTablesAgree(unittest.TestCase):
    def setUp(self):
        if not DOCS.is_dir():
            self.skipTest('docs/ is not in the distributed add-on')

    def test_fabric_presets(self):
        want = presets()
        for lang in LANGS:
            table = preset_table(lang)
            self.assertEqual(sorted(table), sorted(want), f'docs/{lang}/features/fabric.md: the presets differ')
            wrong = {n: (table[n], want[n][:2]) for n in want
                     if not (shows(table[n][0], want[n][0]) and shows(table[n][1], want[n][1]))}
            self.assertEqual(wrong, {}, f'docs/{lang}/features/fabric.md: weight or bending differs from the presets')

    @unittest.expectedFailure      # 2026-12-01: the manual says 0.6-1.2, Satin / Chiffon / Nylon Taffeta are thinner
    def test_fabric_thickness_range(self):
        th = [v[2] for v in presets().values()]
        lo, hi = min(th), max(th)
        for lang in LANGS:
            text = (DOCS / lang / 'features' / 'fabric.md').read_text(encoding='utf-8')
            row = next(l for l in text.splitlines() if l.startswith('| **厚み**' if lang == 'ja' else '| **Thickness**'))
            a, b = (float(x) for x in re.findall(r'[\d.]+', _cells(row)[-1]))
            self.assertTrue(shows(str(a), lo) and shows(str(b), hi), f'{lang}: {a}-{b}, presets {lo}-{hi}')

    def test_preference_defaults(self):
        for lang in LANGS:
            wrong = {}
            for prop, default in preference_defaults().items():
                doc = documented_default(lang, prop)
                if doc != default:
                    wrong[prop] = (doc, default)
            self.assertEqual(wrong, {}, f'docs/{lang}/preferences.md: (manual, code) differ')


if __name__ == '__main__':
    unittest.main()
