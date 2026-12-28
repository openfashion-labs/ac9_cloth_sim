# SPDX-License-Identifier: GPL-3.0-or-later
"""The edit-then-press speed-ups, on by default in a Blender with a window (user 2026-12-22; tried in the Draft trial
of 12/21 with these same values: an edit's press 0.35-0.45 s at 3 s after the edit on the real garment).

Each is an environment variable the code reads where it acts (and the solver's and the helpers' child processes
inherit): set here unless the environment already sets it, so a variable set to '0' (or another value) still wins.
A background Blender (scripts, the tests) keeps them unset, the plain path, unless its environment sets them
(as resume_ahead.enabled already did, Fable REVIEW_fable_resume_ahead).

Preferences > Fast Simulation Start off turns them off too (resume_ahead, plan_ahead and show_ahead ask dress.fast_start;
the others act only through those). Resume ahead itself (after a stop, the next run's folder made before the press) is
on by default there without a variable (resume_ahead.DEFAULT_ON).

- AC9_EDIT_AHEAD_TRY / AC9_EDIT_AHEAD_SPLIT: resume ahead after a pattern edit too, in turns (resume_ahead)
- AC9_PLAN_AHEAD: the solver's batch plan of an edited pattern made before the press (plan_ahead)
- AC9_PCORE: those helpers kept on the performance cores (core/pcore)
- AC9_NATIVE_MESH_DLL: the mesher's inner loops through the add-on's own DLL, native/ac9_mesh.dll (core/native_mesh;
  user 2026-12-22, DECISIONS cloth-sim-native-mesh-dll-ship-2026-12-22), set to 'shipped'. The same bits as the Python;
  a copy without it, or a PC that cannot load it, meshes in Python as before. The helper processes this Blender starts
  (warm, solver; background ones too) inherit it and use it as well, which is meant

Not on by default: AC9_EDIT_AHEAD=show (3D Follows Edits carries the edit off the screen's wait, draft_tool). Its timer
writes the garment and its result reference without an undo step, and an undo then left the garment's result on the
edited one (the real Move Dart modal test, 2026-12-22; Fable REVIEW_fable_show_undo). On again once that is fixed."""
import os

WINDOWS = os.name == 'nt'                     # the shipped mesher DLL is a Windows x64 library

ON = {
    'AC9_EDIT_AHEAD_TRY': '1',
    'AC9_EDIT_AHEAD_SPLIT': '1',
    'AC9_PLAN_AHEAD': '1',
    'AC9_PCORE': '1',
}


def apply(background):
    """Set the switches not already set (not in a background Blender). Returns the names set here."""
    if background:
        return []
    made = [k for k in ON if k not in os.environ]
    for k in made:
        os.environ[k] = ON[k]
    if 'AC9_NATIVE_MESH_DLL' not in os.environ and WINDOWS:
        # read as a file here (this module stands alone): core/native_mesh.shipped_dll and SHIPPED name the same
        if os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'native', 'ac9_mesh.dll')):
            # a mark, not a path: each process (the helpers inherit it, a background one too) finds its own copy
            os.environ['AC9_NATIVE_MESH_DLL'] = 'shipped'
            made.append('AC9_NATIVE_MESH_DLL')
    return made
