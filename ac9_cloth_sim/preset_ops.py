# SPDX-License-Identifier: GPL-3.0-or-later
"""Save Item Preset and Add Item Preset (0.8.0, core/preset.py): the chosen pieces to a .blend of their own (a Text
with the preset and the materials of their looks), and such a file added as a way in (item_ops.take_in)."""
import os

import bpy

from . import store, selection as SEL
from . import messages as MSG
from .i18n import tx
from .core import preset as P, spec as S

TEXT = "AC9 Item Preset"


def default_folder():
    return os.path.join(os.path.expanduser("~"), "Documents", "AC9", "AC9 Cloth Sim", "Presets")


_last = [None]          # the folder used last this session


def _looks(spec):
    """The looks of spec's pieces and its default ({'material', 'uid'} dicts)."""
    out = [pc.get('look') for pc in spec.get('pieces') or []] + [spec.get('default_look')]
    return [lk for lk in out if isinstance(lk, dict) and lk.get('material')]


def _uid_here(uid):
    from . import look_reference as LR
    return uid and any(m.get(LR.UID_PROP) == uid for m in bpy.data.materials)


# what a preset leaves behind, by kind (core/refs.extract 'dropped'), as the report says it
_DROPPED = {'seams': "{0} seams", 'folds': "{0} folds", 'elastic': "{0} elastic", 'attach': "{0} held lines",
            'zippers': "{0} zippers", 'buttons': "{0} buttons", 'button_holes': "{0} button holes",
            'tacks': "{0} tacks", 'measure': "{0} measurements", 'pairs': "{0} pairs", 'closures': "{0} closures"}


def _dropped_text(dropped):
    return [MSG.message(_DROPPED.get(k, "{0} " + k), n) for k, n in sorted(dropped.items()) if n]


def _addon_version():
    import re
    try:
        with open(os.path.join(os.path.dirname(__file__), "blender_manifest.toml"), encoding="utf-8") as f:
            m = re.search(r'^version\s*=\s*"([^"]+)"', f.read(), re.M)
        return m.group(1) if m else ''
    except OSError:
        return ''


class AC9_OT_SimSaveItemPreset(bpy.types.Operator):
    """Save the selected pieces, with the seams, clones and other parts held between them, as an item preset file to add to another pattern later (Add Item Preset). The body, the dressed shape and pins are not saved"""
    bl_idname = "ac9_cloth_sim.save_item_preset"
    bl_label = "Save Item Preset"
    bl_options = {'REGISTER'}

    filepath: bpy.props.StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: bpy.props.StringProperty(default="*.blend", options={'HIDDEN'})
    check_existing: bpy.props.BoolProperty(default=True, options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        if store.get(context)[0] is None or not SEL.pattern_pieces(context):
            cls.poll_message_set(tx("Select the pieces to save"))
            return False
        return True

    def invoke(self, context, event):
        folder = _last[0] or default_folder()
        os.makedirs(folder, exist_ok=True)
        self.filepath = os.path.join(folder, "Item.blend")
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        spec, _ = store.get(context)
        try:
            pre, dropped = P.make(spec, SEL.pattern_pieces(context))
        except ValueError as exc:
            self.report({'WARNING'}, MSG.exception_message(exc))
            return {'CANCELLED'}
        if not os.path.basename(self.filepath):
            self.report({'WARNING'}, MSG.message("Choose a file to save to"))
            return {'CANCELLED'}
        path = bpy.path.ensure_ext(bpy.path.abspath(self.filepath), ".blend")
        if bpy.data.filepath and os.path.normcase(os.path.abspath(path)) == os.path.normcase(
                os.path.abspath(bpy.data.filepath)):
            self.report({'WARNING'}, MSG.message("Choose another file: this is the file open now"))
            return {'CANCELLED'}
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        from . import look_apply as LA
        text = bpy.data.texts.new(TEXT)
        try:
            mats = {m for m in (LA.material(lk) for lk in _looks(pre)) if m is not None}
            for lk in _looks(pre):            # the material found by its uid: the look names it as it is now
                m = LA.material(lk)
                if m is not None:
                    lk['material'] = m.name
            text.write(P.dumps(pre, _addon_version()))
            # the images of the looks by their full paths: a relative one is read from the preset's own folder there
            bpy.data.libraries.write(path, {text} | mats, path_remap='ABSOLUTE', fake_user=True)
        finally:
            bpy.data.texts.remove(text)
        _last[0] = os.path.dirname(path)
        left = _dropped_text(dropped)
        self.report({'WARNING'} if left else {'INFO'},
                    MSG.message("Saved {0} pieces to {1}", len(pre['pieces']), path)
                    + (MSG.message("; not in it (they reach pieces not saved): {0}", MSG.join(', ', left)) if left else ""))
        return {'FINISHED'}


class AC9_OT_SimAddItemPreset(bpy.types.Operator):
    """Add an item preset file (Save Item Preset) to the pattern as new AC9 Items, laid out beside it, or start the pattern with it. Its pieces come in placed where the body has the same guides, else not placed"""
    bl_idname = "ac9_cloth_sim.add_item_preset"
    bl_label = "Add Item Preset"
    bl_options = {'REGISTER', 'UNDO'}

    filepath: bpy.props.StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: bpy.props.StringProperty(default="*.blend", options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        from . import item_ops as IO
        return IO.busy(cls, context)

    def invoke(self, context, event):
        self.filepath = os.path.join(_last[0] or default_folder(), "")
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        path = bpy.path.abspath(self.filepath)
        if not os.path.isfile(path):
            self.report({'WARNING'}, MSG.message("This file holds no item preset"))
            return {'CANCELLED'}
        try:
            with bpy.data.libraries.load(path, link=False) as (src, _dst):
                has = TEXT in src.texts
                mats = list(src.materials)
        except (OSError, RuntimeError):
            has, mats = False, []
        if not has:
            self.report({'WARNING'}, MSG.message("This file holds no item preset"))
            return {'CANCELLED'}
        with bpy.data.libraries.load(path, link=False) as (_src, dst):
            dst.texts = [TEXT]
        text = dst.texts[0]
        try:
            try:
                pre = P.loads(text.as_string())
            except ValueError as exc:
                self.report({'WARNING'}, MSG.exception_message(exc))
                return {'CANCELLED'}
        finally:
            bpy.data.texts.remove(text)
        need = sorted({lk['material'] for lk in _looks(pre)
                       if lk['material'] in mats and not _uid_here(lk.get('uid'))
                       and lk['material'] not in bpy.data.materials})
        if need:                                 # a look already in the file is used (added twice: not again)
            with bpy.data.libraries.load(path, link=False) as (_src, dst):
                dst.materials = need
        from . import item_ops as IO, placement as PL
        # starting the pattern: the body's guides are found only once there is a pattern with nothing placed, so the
        # placement records wait for them
        ids, here = pre.pop(P.IDS, None), store.get(context)[0]
        if here is None:
            rows, left, missing = pre.pop('placement', None) or {}, 0, []
        else:
            rows = None
            left, missing = P.to_guides(pre.setdefault('placement', {}), pre.get('seams'), ids, here.get('guides'))
        added, note = IO.take_in(context, pre, adder=P.add)
        PL.garment_started(context)
        notes = [note]
        if rows:
            spec = S.loads(S.dumps(store.get(context)[0]))
            left, missing = P.to_guides(rows, spec.get('seams'), ids, spec.get('guides'))
            spec.setdefault('placement', {}).update(rows)
            store.put(context, spec)
        if left:
            notes.append(MSG.message("{0} pieces not placed: dress them again", left))
            if missing and store.get(context)[0].get('guides'):       # a body with guides, but not these
                from . import guide_edit as GE
                notes.append(MSG.message("no guide {0} on the body", MSG.join(', ', [GE.ident_text(i) for i in missing])))
        # the pieces placed are shown in 3D at once, as placing them by hand does
        spec = store.get(context)[0]
        new = set(added.values()) if added is not None else {p['name'] for p in spec['pieces']}
        placed = sorted(new & set(spec.get('placement') or {}))
        if placed and context.scene.ac9_cloth_sim.body is not None:
            notes += PL.remake_missing(context, spec, placed)
        note = MSG.join('; ', [n for n in notes if n])
        IO.redraw(context)
        _last[0] = os.path.dirname(path)
        self.report({'WARNING'} if left else {'INFO'}, (MSG.message("Added as an AC9 Item: ") if added is not None else "")
                    + MSG.message("{0} pieces", len(pre['pieces'])) + (MSG.message("; {0}", note) if note else ""))
        return {'FINISHED'}


CLASSES = (AC9_OT_SimSaveItemPreset, AC9_OT_SimAddItemPreset)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
