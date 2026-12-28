# SPDX-License-Identifier: GPL-3.0-or-later
"""Enable the test extension and its exact checked Python in memory, without saving preferences."""
import importlib
import json
import os
from pathlib import Path
import sys
import traceback

import addon_utils
import bpy

config = Path(sys.argv[sys.argv.index('--') + 1])
launch = json.loads(config.read_text(encoding='utf-8'))
root = Path(launch['work_dir'])
result = dict(ok=False, preferences_saved=False)
try:
    if hasattr(bpy.context.preferences, 'use_preferences_save'):
        bpy.context.preferences.use_preferences_save = False
    profile = root / 'profile'
    for key, name in (('BLENDER_USER_CONFIG', 'config'), ('BLENDER_USER_SCRIPTS', 'scripts'),
                      ('BLENDER_USER_EXTENSIONS', 'extensions')):
        expected = (profile / name).resolve()
        if Path(os.environ[key]).resolve() != expected:
            raise RuntimeError('Private profile environment mismatch.')
        resource = key.removeprefix('BLENDER_USER_')
        if Path(bpy.utils.user_resource(resource)).resolve() != expected:
            raise RuntimeError('Blender resolved a different profile directory.')
    repos = bpy.context.preferences.extensions.repos
    repo = next(r for r in repos if r.module == 'user_default')
    if Path(repo.directory).resolve() != (profile / 'extensions/user_default').resolve():
        raise RuntimeError('Unexpected extension repository.')
    module_name = 'bl_ext.user_default.ac9_cloth_sim'
    enabled = addon_utils.enable(module_name, default_set=True, persistent=True)
    if enabled is None:
        raise RuntimeError('Blender could not enable the test extension.')
    addon = importlib.import_module(module_name)
    if Path(addon.__file__).resolve().parent != Path(launch['addon']).resolve():
        raise RuntimeError('A different extension was enabled.')
    prefs = bpy.context.preferences.addons[module_name].preferences
    prefs.newton_python = launch['runtime_python']
    from importlib import import_module
    dress = import_module(module_name + '.dress')
    selected = dress.newton_python(bpy.context)
    if os.path.abspath(selected) != os.path.abspath(launch['runtime_python']):
        raise RuntimeError('The solver selected a different Python.')
    result.update(ok=True, module=module_name, selected_python=selected,
                  package_version=launch['package_version'], package_sha256=launch['package_sha256'])
    if launch.get('sdk'):
        if Path(os.environ.get('HIP_PATH', '')).resolve() != Path(launch['sdk']).resolve():
            raise RuntimeError('The Blender child environment selected a different HIP SDK.')
        distribution = import_module(module_name + '.distribution')
        if not distribution.hip_runtime_active():
            raise RuntimeError('The HIP-only distribution policy was not enabled.')
        result['sdk'] = launch['sdk']
except BaseException:
    result['ok'] = False
    result['error'] = traceback.format_exc()
finally:
    (root / 'blender-start.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
if not result['ok']:
    raise RuntimeError('GPU test startup failed; see blender-start.json.')
