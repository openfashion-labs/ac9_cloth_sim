# SPDX-License-Identifier: GPL-3.0-or-later
"""A separate writer/reader process for real .blend message persistence (no simulation)."""
import json
from pathlib import Path
import sys
import bpy

args = sys.argv[sys.argv.index('--') + 1:]
mode, package_parent, blend, output = args
sys.path.insert(0, package_parent)
import ac9_cloth_sim
from ac9_cloth_sim import messages as M
ac9_cloth_sim.register()
pv = bpy.context.preferences.view
pv.use_translate_interface = pv.use_translate_tooltips = pv.use_translate_reports = True
if mode == 'write':
    for lang in ('en_US', 'ja_JP'):
        pv.language = lang
        scene = bpy.data.scenes.new('I18N_' + lang)
        full = M.concat(M.message('Pair: {0}', 'Pattern & 3D'), '; ',
                        M.message('frames deleted ({0} files), the shape shown kept', 3))
        M.set_status(scene.ac9_cloth_sim, full, brief=M.message('Done: {0:.0f} s, {1} frames', 2.5, 3))
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    Path(output).write_text(json.dumps({'ok': True}), 'utf-8')
else:
    checked = []
    for source in ('en_US', 'ja_JP'):
        p = bpy.data.scenes['I18N_' + source].ac9_cloth_sim
        before = M.capture_status(p)
        for lang in ('en_US', 'ja_JP'):
            pv.language = lang
            full = ('ペア: Pattern & 3D; フレームを削除しました（3 ファイル）。表示中の形は残っています'
                    if lang == 'ja_JP' else 'Pair: Pattern & 3D; frames deleted (3 files), the shape shown kept')
            brief = '完了: 2 秒、3 フレーム' if lang == 'ja_JP' else 'Done: 2 s, 3 frames'
            assert M.status(p) == full, (M.status(p), full)
            assert M.status(p, brief=True) == brief
            assert M.capture_status(p) == before
            checked.append([source, lang])
    Path(output).write_text(json.dumps({'ok': True, 'checked': checked}), 'utf-8')
