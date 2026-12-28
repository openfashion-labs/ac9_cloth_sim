# SPDX-License-Identifier: GPL-3.0-or-later
"""The frames a run leaves on the timeline: one switch (Keep Simulate Frames, off by default) and its buttons, named
from one table (dress.py KEEP_FRAMES_NAME and the names beside it). The switch, the buttons, the operators' labels and
the Japanese translation are compared with the table; the names they had before are found nowhere in the code, the
translation, docs/ or LLM/; a run's frames follow the switch (none kept off, every one on).

Run: blender -b --factory-startup --python tests/test_frames_names.py -- <parent of ac9_cloth_sim> [out.json]
"""
import sys
import unittest
from pathlib import Path

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
sys.path.insert(0, ARGS[0] if ARGS else str(Path(__file__).resolve().parents[2]))

import bpy                                                   # noqa: E402
import ac9_cloth_sim                                         # noqa: E402
from ac9_cloth_sim import dress as D, i18n_ja as JA          # noqa: E402

ROOT = Path(ac9_cloth_sim.__file__).resolve().parent
OLD = ("Keep Cache", "Delete Cache", "Keep All Simulate Frames", "Fix by Hand", "キャッシュを残す", "キャッシュを削除",
       "シミュレートの全コマを残す", "手で直す", "片付ける")
JA_NAMES = {D.KEEP_FRAMES_NAME: "シミュレートのフレームを残す", D.DELETE_FRAMES_NAME: "フレームを削除",
            D.FIX_FRAME_NAME: "このフレームを直す", D.DELETE_OLD_RUNS_NAME: "古い結果を削除"}
# where an old name may stay: the comments that say what it was renamed from, and the migration reading the old values
ALLOWED = {'dress.py', 'CHANGELOG.md'}


def old_names(text, prose=False):
    hits=[]
    for old in OLD:
        if old not in text:
            continue
        # This also describes moving cloth by hand in normal instructions.
        # Keep rejecting the retired UI label in quotes and all product code.
        if old=='手で直す' and prose and not any(left+old+right in text
                for left,right in (('「','」'),('『','』'),('`','`'),('"','"'),("'","'"))):
            continue
        hits.append(old)
    return hits


def setUpModule():
    # enabled as an add-on (not register() alone), so its preferences exist
    import addon_utils
    if addon_utils.enable('ac9_cloth_sim', default_set=True, persistent=False) is None:
        raise RuntimeError('the add-on was not enabled')


def tearDownModule():
    import addon_utils
    addon_utils.disable('ac9_cloth_sim', default_set=True)


def _ja(en):
    for table in (getattr(JA, n) for n in dir(JA) if isinstance(getattr(JA, n), dict)):
        if en in table and isinstance(table[en], str):
            return table[en]
    return None


class FramesNames(unittest.TestCase):
    def test_labels_from_the_table(self):
        self.assertEqual(D.AC9_OT_SimDeleteCache.bl_label, D.DELETE_FRAMES_NAME)
        self.assertEqual(D.AC9_OT_SimEditFrame.bl_label, D.FIX_FRAME_NAME)
        self.assertEqual(D.AC9_OT_SimCleanUp.bl_label, D.DELETE_OLD_RUNS_NAME)
        prefs = D.addon_prefs(bpy.context)
        rna = prefs.bl_rna.properties
        self.assertEqual(rna['keep_frames'].name, D.KEEP_FRAMES_NAME)
        self.assertFalse(rna['keep_frames'].default)
        for old in ('keep_cache', 'keep_all_frames'):       # kept only to read the saved values once, never drawn
            self.assertTrue(rna[old].is_hidden, old)

    def test_japanese(self):
        for en, ja in JA_NAMES.items():
            self.assertEqual(_ja(en), ja, en)

    def test_old_names_gone(self):
        hits = []
        for path in list(ROOT.glob('*.py')) + list(ROOT.glob('core/*.py')) + list(ROOT.parent.glob('docs/**/*.md')) \
                + list(ROOT.glob('LLM/*.md')) + list(ROOT.glob('LLM/*.toml')):
            if path.name in ALLOWED or 'tests' in path.parts or 'reviews' in path.parts:   # reviews: dated records
                continue
            text = path.read_text(encoding='utf-8')
            hits += [(path.name, o) for o in old_names(text, prose=path.suffix=='.md')]
        self.assertEqual(hits, [])

    def test_general_prose_does_not_hide_a_retired_ui_label(self):
        self.assertEqual(old_names('布を手で直すときは動き始めてからつまみます。',prose=True),[])
        self.assertEqual(old_names('「このフレームを直す」で途中の形を手で直す',prose=True),[])
        for text in ('「手で直す」を押します。','`手で直す`を押します。','"手で直す"を押します。'):
            self.assertIn('手で直す',old_names(text,prose=True))
        self.assertIn('手で直す',old_names('bl_label = "手で直す"'))
        self.assertIn('Fix by Hand',old_names('Fix by Hand',prose=True))

    def test_migration_keeps_one_who_chose_all(self):
        prefs = D.addon_prefs(bpy.context)
        try:
            for old_cache, old_all, want in ((True, True, True), (True, False, False), (False, True, False)):
                prefs.property_unset('keep_frames')
                prefs.keep_cache, prefs.keep_all_frames = old_cache, old_all
                D._migrate_keep_frames()
                self.assertEqual(prefs.keep_frames, want, (old_cache, old_all))
                self.assertFalse(prefs.keep_all_frames)       # read once
            # a person who turned it off afterwards is not turned on again
            prefs.keep_frames = False
            prefs.keep_all_frames = True
            D._migrate_keep_frames()
            self.assertFalse(prefs.keep_frames)
        finally:
            prefs.keep_cache, prefs.keep_all_frames, prefs.keep_frames = True, False, False

    def test_switch_read(self):
        prefs = D.addon_prefs(bpy.context)
        prefs.keep_frames = True
        self.assertTrue(D.keep_frames(bpy.context))
        prefs.keep_frames = False
        self.assertFalse(D.keep_frames(bpy.context))


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]])
