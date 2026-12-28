# SPDX-License-Identifier: GPL-3.0-or-later
"""The painted pins as a list: Lists > Pins, as the seams and pieces are, and the chosen pin's name,
pieces and actions in Properties > Tool (AC9 Pin).

A row's press makes it the chosen pin (pin_paint.set_active: the Scene's string, and while painting the canvas's
active group, so the brush paints that pin and no other). New, Remove Pin and Clear Paint are operations with an undo
step of their own: while painting they fold the canvas into the record first and change the canvas in the same step
(its group, the map of ids to groups, the opening weights). The pins' record is the one truth (pin_paint.py)."""
import bpy
import numpy as np

from .i18n import CTX, tx
from . import pin_paint as PP

# 8 colors from a pin's id (not saved; the list's swatch, and later its outline)
COLORS = ((0.35, 0.85, 1.0), (1.0, 0.62, 0.25), (0.55, 0.95, 0.45), (0.95, 0.45, 0.75),
          (1.0, 0.9, 0.35), (0.6, 0.55, 1.0), (0.3, 0.95, 0.8), (0.95, 0.4, 0.4))


def color(pid):
    k = PP._id_number({'id': pid})
    return COLORS[(k - 1) % len(COLORS)] if k > 0 else COLORS[0]


def _running():
    from . import ui as U
    return U.live_running()


def busy():
    """Any run going (Simulate, Local Sim, or a staged run such as Re-dress): the pins' record and the painting stay
    as they are until it ends (Fable 12/15: a staged run let a canvas be made from the garment being replaced)."""
    from . import dress as D
    return D.AC9_OT_SimDress.running() is not None


def _redraw(context):
    for win in context.window_manager.windows:
        for a in win.screen.areas:
            if a.type in ('VIEW_3D', 'PROPERTIES'):
                a.tag_redraw()


def _publish(context):
    from . import tool_tab as TT
    TT.publish(context, 'PIN', origin='list')


def _on_canvas(context, pins, fn):
    """fn(canvas, flat, piece, names) when a canvas is there (folded into pins first)."""
    c = PP.canvas_object(context)
    if c is None:
        return
    arr = PP.mesh_arrays(c)
    if arr is not None:
        fn(c, arr[0], arr[1], arr[3])


def _open_zero(c, p):
    me = c.data
    a = me.attributes.get(PP._open_attr(p)) or me.attributes.new(PP._open_attr(p), 'FLOAT', 'POINT')
    a.data.foreach_set('value', np.zeros(len(me.vertices), np.float32))


def _folded(context):
    """The record brought up to date from a canvas (an operation only), and its owner Text."""
    c = PP.canvas_object(context)
    t = PP.owner_text(c, context) if c is not None else None
    pins = PP.fold(context, c) if c is not None else PP.load(context)
    return pins, t


# -- the operations ---------------------------------------------------------------------------------------------------

class AC9_OT_pin_select(bpy.types.Operator):
    """Choose this pin: its details in Properties > Tool; while painting, the brush paints it"""
    bl_idname = "ac9_cloth_sim.pin_select"
    bl_label = "Choose Pin"
    bl_options = {'INTERNAL'}              # no undo step: the Scene's string and the canvas's active group only

    pin: bpy.props.StringProperty(options={'HIDDEN'})

    def execute(self, context):
        if PP.pin_by_id(PP.shown_pins(context), self.pin) is None:
            return {'CANCELLED'}
        PP.set_active(context, self.pin)
        _publish(context)
        _redraw(context)
        return {'FINISHED'}


class AC9_OT_pin_new(bpy.types.Operator):
    """Add an empty pin and choose it (while painting, the brush paints it at once)"""
    bl_idname = "ac9_cloth_sim.pin_new"
    bl_label = "New Pin"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if PP._spec(context) is None:
            return False
        if busy():
            cls.poll_message_set(tx("Stop the simulation to use this"))
            return False
        return True

    def execute(self, context):
        pins, t = _folded(context)
        p = PP.new_pin(pins)
        PP.save(context, pins, t)

        def add(c, flat, piece, names):
            PP._paint_group(c, p)
            _open_zero(c, p)
        _on_canvas(context, pins, add)
        PP.set_active(context, p['id'])
        _publish(context)
        _redraw(context)
        return {'FINISHED'}


class AC9_OT_pin_remove(bpy.types.Operator):
    """Remove this pin and its paint (Ctrl+Z brings it back)"""
    bl_idname = "ac9_cloth_sim.pin_remove"
    bl_label = "Remove Pin"
    bl_options = {'REGISTER', 'UNDO'}

    pin: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if busy():
            cls.poll_message_set(tx("Stop the simulation to use this"))
            return False
        return bool(PP.shown_pins(context))

    def execute(self, context):
        pins, t = _folded(context)
        pid = self.pin or PP.active_id(context)
        p = PP.pin_by_id(pins, pid)
        if p is None:
            return {'CANCELLED'}
        i = pins.index(p)
        pins.remove(p)
        PP.save(context, pins, t)
        c = PP.canvas_object(context)
        if c is not None:
            m = PP._canvas_groups(c)
            g = c.vertex_groups.get(m.pop(pid, '\0'))
            if g is not None:
                c.vertex_groups.remove(g)
            a = c.data.attributes.get(PP._open_attr(p))
            if a is not None:
                c.data.attributes.remove(a)
            PP._set_canvas_groups(c, m)
            if not pins:
                # the last pin gone while painting: an empty one made the brush's (Weight Paint would make a
                # group of its own that no pin reads, and the strokes would be lost)
                q = PP.new_pin(pins)
                PP.save(context, pins, t)
                PP._paint_group(c, q)
                _open_zero(c, q)
        nxt = pins[min(i, len(pins) - 1)]['id'] if pins else ''
        PP.set_active(context, nxt)
        _publish(context)
        _redraw(context)
        return {'FINISHED'}


class AC9_OT_pin_clear_paint(bpy.types.Operator):
    """Clear this pin's paint; the pin stays, empty, to paint again"""
    bl_idname = "ac9_cloth_sim.pin_clear_paint"
    bl_label = "Clear Paint"
    bl_options = {'REGISTER', 'UNDO'}

    pin: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if busy():
            cls.poll_message_set(tx("Stop the simulation to use this"))
            return False
        return bool(PP.shown_pins(context))

    def execute(self, context):
        pins, t = _folded(context)
        p = PP.pin_by_id(pins, self.pin or PP.active_id(context))
        if p is None:
            return {'CANCELLED'}
        p['fields'] = {}
        PP.save(context, pins, t)

        def clear(c, flat, piece, names):
            g = c.vertex_groups.get(PP._canvas_groups(c).get(p['id'], '\0'))
            if g is not None:                  # emptied in place: the groups keep their order and the brush its pin
                g.remove(list(range(len(c.data.vertices))))
            _open_zero(c, p)
        _on_canvas(context, pins, clear)
        _redraw(context)
        return {'FINISHED'}


class AC9_OT_pin_toggle(bpy.types.Operator):
    """Use this pin in Simulate, or rest it: a resting pin keeps its paint and holds nothing"""
    bl_idname = "ac9_cloth_sim.pin_toggle"
    bl_label = "Use Pin"
    bl_options = {'REGISTER', 'UNDO'}

    pin: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(PP.shown_pins(context))        # also in Live: the running pins follow (pin_live.sync_rest)

    def execute(self, context):
        pins, t = _folded(context)
        p = PP.pin_by_id(pins, self.pin)
        if p is None:
            return {'CANCELLED'}
        if p.get('on', True):
            p['on'] = False
        else:
            p.pop('on', None)                  # on: the key left out (as every pin before 12/15)
        PP.save(context, pins, t)
        _redraw(context)
        return {'FINISHED'}


# -- the name field (on the Scene, about the chosen pin) ------------------------------------------------------------

def _get_name(self):
    p = PP.pin_by_id(PP.shown_pins(bpy.context), PP.active_id(bpy.context))
    return p['name'] if p else ''


def _set_name(self, value):
    """The chosen pin's name (unique among the pins), and while painting its group's on the canvas: they are matched
    by the pin's id, so the paint stays with it."""
    context = bpy.context
    c = PP.canvas_object(context)
    t = PP.owner_text(c, context) if c is not None else None
    pins = PP.load(context, t)
    p = PP.pin_by_id(pins, PP.active_id(context))
    if p is None:
        return
    name = PP.unique_name(pins, value, skip=p)
    if name == p['name']:
        return
    p['name'] = name
    PP.save(context, pins, t)
    if c is not None:
        m = PP._canvas_groups(c)
        g = c.vertex_groups.get(m.get(p['id'], '\0'))
        if g is not None:
            g.name = name
            m[p['id']] = g.name
            PP._set_canvas_groups(c, m)
    _redraw(context)


NAME_PROP = 'ac9_pin_name'


# -- drawing ----------------------------------------------------------------------------------------------------------

def _pieces(p, spec):
    have = {pc['name'] for pc in spec.get('pieces', [])} if spec is not None else set()
    on = sorted(set(p.get('fields') or {}))
    return [n for n in on if n in have], [n for n in on if n not in have]


def draw_brush(layout, context):
    """While painting: the brush's Paint / Erase, its radius and strength (in AC9 Pin)."""
    owner, _ = PP._brush_owner(context, 'weight')
    if owner is None:
        return
    erase = owner.weight < 0.5
    row = layout.row(align=True)
    row.operator("ac9_cloth_sim.pin_brush", text="Paint", text_ctxt=CTX, depress=not erase).erase = False
    row.operator("ac9_cloth_sim.pin_brush", text="Erase", text_ctxt=CTX, depress=erase).erase = True
    for attr, label in (('size', "Radius"), ('strength', "Strength")):
        o, a = PP._brush_owner(context, attr)
        if o is not None:
            layout.prop(o, a, text=label, text_ctxt=CTX)


def draw_list(layout, context, spec):
    """Lists > Pins: a row per pin (its color, its name: a press chooses it, its pieces' count or "empty" or a
    warning), New and Remove All Pins. What acts on the chosen pin (painting, the brush, Done) is in AC9 Pin of the
    Tool tab only (user 2026-12-24)."""
    from . import ui as U
    pins = PP.shown_pins(context)
    cur = PP.active_id(context) if pins else ''
    painting = PP.painted_object(context) is not None
    L = _running()
    if painting:
        p = PP.pin_by_id(pins, cur)
        layout.label(text=tx("Painting: {0}", p['name'] if p else '-'), icon='BRUSH_DATA')
    else:
        layout.label(text_ctxt=CTX, text=tx("{0} pin(s)", len(pins)) if pins else "No pin yet")
    col = layout.column(align=True)
    for p in pins:
        ok, gone = _pieces(p, spec)
        on = p.get('on', True)
        right = '!' if gone else (str(len(ok)) if ok else tx("empty"))

        def toggle(row, p=p, on=on):            # use / rest (b3, user 12/15)
            sub = row.row(align=True)
            sub.operator("ac9_cloth_sim.pin_toggle", text="", icon='CHECKBOX_HLT' if on else 'CHECKBOX_DEHLT',
                         emboss=False).pin = p['id']
        sub = col.column(align=True)
        sub.active = on                         # a resting pin's row dimmed
        op = U.draw_pick_row(sub, "ac9_cloth_sim.pin_select", p['name'][:22], depress=p['id'] == cur,
                             swatch=(*color(p['id']), 1.0), right=right, right_units=2.4, extra=toggle)
        op.pin = p['id']
    row = layout.row(align=True)
    row.enabled = not L
    row.operator("ac9_cloth_sim.pin_new", text="New", icon='ADD')
    layout.separator(factor=0.5)
    row = layout.row(align=True)
    row.enabled = not L
    row.operator("ac9_cloth_sim.pin_clear", text="Remove All Pins", text_ctxt=CTX)


def _shown():
    """The Live Tool tab panel shows the pin in a running Simulate (pin_gizmo.AC9_PT_ToolPinLive)."""
    from . import pin_gizmo as PG
    st = PG._st()[1]
    return st is not None and st.get('base') is not None     # the same test as that panel's poll


from .tool_tab import _ToolTab, _base_poll          # noqa: E402


class _PinPanel(_ToolTab):
    """The pin chosen in Lists > Pins: its name, the pieces it is on, its actions."""
    bl_label = "AC9 Pin"
    while_painting = False

    @classmethod
    def poll(cls, context):
        if not _base_poll(context) or _shown():
            return False
        from . import tool_tab as TT
        from . import store
        return (PP.painted_object(context) is not None) is cls.while_painting \
            and TT.resolve(context, store.get(context)[0]) == 'PIN'

    def draw(self, context):
        from . import store
        from . import ui as U
        layout = self.layout
        spec = store.get(context)[0]
        p = PP.pin_by_id(PP.shown_pins(context), PP.active_id(context))
        if p is None:
            return
        if self.while_painting:
            layout.label(text="AC9 Pin", text_ctxt=CTX)
        row = layout.row(align=True)
        sw = row.row()
        sw.ui_units_x = 0.9
        sw.template_node_socket(color=(*color(p['id']), 1.0))
        row.prop(context.scene, NAME_PROP, text="")
        info = layout.column(align=True)
        info.active = False
        ok, gone = _pieces(p, spec)
        if ok:
            U.draw_text(info, context, tx("Pieces ({0}): {1}", len(ok), ', '.join(ok)), limit=4)
        else:
            info.label(text=tx("Not painted yet"))
        if not p.get('on', True):
            info.label(text=tx("Resting: Simulate leaves it out"), icon='CHECKBOX_DEHLT')
        for n in gone:
            # a piece renamed or removed: its paint has no piece to hold (paint it again)
            r = layout.row()
            r.alert = True
            r.label(text=tx("{0} is not in the pattern", n), icon='ERROR', translate=False)
            layout.label(text="Paint it again", text_ctxt=CTX, icon='BLANK1')
        layout.separator(type='LINE')
        col = layout.column()
        col.enabled = not busy()
        col.label(text="Actions", text_ctxt=CTX, icon='TOOL_SETTINGS')
        painting = PP.painted_object(context) is not None
        g = col.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        if painting:
            from . import focus
            focus.draw_finish(col, context, 'pins')
            draw_brush(col, context)
        else:
            op = g.operator("ac9_cloth_sim.pin_paint", text="Paint in 3D", text_ctxt=CTX)
            op.where, op.pin = '3D', p['id']
            op = g.operator("ac9_cloth_sim.pin_paint", text="Paint on Pattern", text_ctxt=CTX)
            op.where, op.pin = 'PATTERN', p['id']
        g = col.grid_flow(row_major=True, columns=2, even_columns=True, align=True)
        g.operator("ac9_cloth_sim.pin_clear_paint", text="Clear Paint", text_ctxt=CTX).pin = p['id']
        g.operator("ac9_cloth_sim.pin_remove", text="Remove Pin", text_ctxt=CTX, icon='X').pin = p['id']


class AC9_PT_ToolPin(_PinPanel, bpy.types.Panel):
    pass


class AC9_PT_ToolPinPaint(_PinPanel, bpy.types.Panel):
    """The same panel while painting: Blender then puts its brush panels in this tab, so it goes above them
    (Finish Painting and the brush would be off the screen). Only a panel without a header goes there: bl_order did
    not move it (Blender 5.2, seen on the screen 2026-12-24); its name is the first line instead."""
    bl_options = {'HIDE_HEADER'}
    while_painting = True


# Blender's own panels hidden while a pin is painted (user 2026-12-25): the size and the strength are in our panel, and
# the canvas's Symmetry is not the pattern's. Any other Weight Paint keeps them. Options and Workspace have no poll to
# answer (Blender reads whether a panel has one when it is registered), so they stay
BRUSH_PANELS = ('VIEW3D_PT_tools_brush_select', 'VIEW3D_PT_tools_brush_settings', 'VIEW3D_PT_tools_weightpaint_symmetry')
_ORIG_POLL = '_ac9_pin_orig_poll'          # on each of them: (its poll, whether it was its own), kept once over F3


def _brush_panel_poll(cls, context):
    try:
        if PP.painted_object(context) is not None:
            return False
    except Exception:                                    # any failure: Blender's own answer
        pass
    return getattr(cls, _ORIG_POLL)[0].__func__(cls, context)


def _brush_panels():
    from bl_ui import space_view3d_toolbar as TB
    return [c for c in (getattr(TB, n, None) for n in BRUSH_PANELS) if c is not None and hasattr(c, 'poll')]


def _wrap_brush_panels():
    for c in _brush_panels():
        if _ORIG_POLL not in c.__dict__:                 # an F3 without unregister must not wrap the wrapper
            setattr(c, _ORIG_POLL, (c.poll, 'poll' in c.__dict__))
        c.poll = classmethod(_brush_panel_poll)


def _unwrap_brush_panels():
    for c in _brush_panels():
        if _ORIG_POLL in c.__dict__:
            orig, own = c.__dict__[_ORIG_POLL]
            if own:
                c.poll = classmethod(orig.__func__)
            else:
                del c.poll
            delattr(c, _ORIG_POLL)


CLASSES = (AC9_OT_pin_select, AC9_OT_pin_new, AC9_OT_pin_remove, AC9_OT_pin_clear_paint, AC9_OT_pin_toggle,
           AC9_PT_ToolPin, AC9_PT_ToolPinPaint)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    setattr(bpy.types.Scene, NAME_PROP, bpy.props.StringProperty(
        name="Name", get=_get_name, set=_set_name,
        description="The pin's name, shown in the list and the run's log"))
    _wrap_brush_panels()


def unregister():
    _unwrap_brush_panels()
    if hasattr(bpy.types.Scene, NAME_PROP):
        delattr(bpy.types.Scene, NAME_PROP)
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
