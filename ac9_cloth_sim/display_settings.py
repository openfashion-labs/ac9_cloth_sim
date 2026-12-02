# SPDX-License-Identifier: GPL-3.0-or-later
"""One presentation of scene-shared settings for every display-settings entrance."""
from .core import overlay_policy as OP
from .i18n import CTX, tx


def where(layout, key, mode='NONE'):
    """Where the setting draws, as two icon slots left of its name: the pattern slot, then the 3D slot. An empty slot
    is a blank icon of the same width, so every name starts at the same place (user 2026-11-29: a row with two icons
    must not push its name right; the destinations on the right edge were far from the names)."""
    row = layout.row(align=True)
    row.ui_units_x = 2.0               # two icons wide whatever the row's width, so the names line up
    for icon in OP.icons(key, mode):
        row.label(text='', icon=icon)


def draw_setting(layout, context, key, *, destination=True, toggle=False):
    entry = OP.BY_KEY[key]
    props = context.scene.ac9_cloth_sim
    owner = getattr(context.scene, 'ac9_cloth_sim_measure', None) if entry['owner']=='measure' else props
    if owner is None:
        return
    row = layout.row(align=True)
    if entry['parent']:
        row.active = bool(getattr(props, entry['parent']))
    if destination:
        where(row, key)
    row.prop(owner, key, text=OP.label(key), text_ctxt=CTX, toggle=toggle)


def draw_legend(layout):
    row = layout.row(align=True)
    row.scale_y = 0.8
    row.alignment = 'LEFT'
    row.label(text=tx(OP.DOMAINS['PATTERN']), icon=OP.DOMAIN_ICONS['PATTERN'][0])
    row.label(text=tx(OP.DOMAINS['WORLD']), icon=OP.DOMAIN_ICONS['WORLD'][1])


def _row_on(props, key, view, mode='NONE'):
    """A row's eye is on: in a Work Screen view that view's; elsewhere its destination's (a row for both: either)."""
    from . import overlay
    if view is not None:
        return overlay.master(props, view)
    domain = OP.BY_KEY[key]['domain']
    if domain == 'MODE':
        domain = OP.DIAGNOSIS_DOMAINS.get(mode, 'BOTH')
    if domain in ('PATTERN', 'WORLD'):
        return overlay.master(props, domain)
    return overlay.master(props, 'PATTERN') or overlay.master(props, 'WORLD')


def draw_measure_visibility(layout, context):
    props = context.scene.ac9_cloth_sim
    col = layout.column(align=True)
    off = False
    for key in ('show_body', 'show'):
        row = col.row(align=True)
        row.enabled = _row_on(props, key, None)
        off = off or not row.enabled
        draw_setting(row, context, key)
    if off:
        layout.label(text=tx(OP.OFF), icon='INFO')


def draw_eyes(layout, props, view):
    """The master switch: this view's eye in a Work Screen view, the two eyes elsewhere."""
    row = layout.row(align=True)
    row.scale_y = 1.2
    for d in ((view,) if view is not None else ('PATTERN', 'WORLD')):
        key = OP.master_key(d)
        on = getattr(props, key)
        text = OP.MASTER if view is not None else OP.DOMAINS[d]
        row.prop(props, key, text=text, text_ctxt=CTX, toggle=True, icon='HIDE_OFF' if on else 'HIDE_ON')


def draw(layout, context):
    """The Overlays popover (and its sidebar copies). A Work Screen view lists its own rows and those for both, the
    rows for both marked at their right end (user 2026-11-29); elsewhere every row with its destination icons."""
    from . import toolbar as TB
    from . import silhouette
    props = context.scene.ac9_cloth_sim
    view = TB._work_view(context)
    rows = OP.visible_in(view)
    keys = {e['key'] for e in rows}
    draw_eyes(layout, props, view)
    hint = layout.row()
    hint.scale_y = 0.8
    if view is None:
        hint.label(text=tx(OP.SHARED))
        draw_legend(layout)
    else:
        hint.label(text=tx(OP.BOTH_NOTE), icon='LINKED')
    for group, _title in OP.GROUPS:
        entries = [e for e in rows if e['group'] == group]
        if not entries:
            continue
        layout.separator(factor=0.6)
        col = layout.column(align=True)
        heading = col.row(align=True)
        heading.label(text=tx(OP.group_label(group)))
        if group == 'seams' and 'show_pattern_seams_always' in keys:
            info = col.row()
            info.scale_y = 0.8
            info.label(text=tx(OP.WORKING))
        for entry in entries:
            key = entry['key']
            mode = props.diagnosis_display if key == 'diagnosis_display' else 'NONE'
            line = col.row(align=True)
            line.enabled = _row_on(props, key, view, mode)
            if entry['kind'] == 'OPERATOR':
                row = line.row(align=True)
                if view is None:
                    where(row, key)
                row.operator('ac9_cloth_sim.silhouette_position', text=OP.label(key), text_ctxt=CTX)
                if not silhouette.pattern_view(context):
                    row.enabled = False
                    info = col.row()
                    info.scale_y = 0.8
                    info.label(text=tx(OP.PATTERN_ACTION))
            elif key == 'diagnosis_display':
                # The heading names the enum; keep the value and its destination visible.
                row = line.row(align=True)
                if view is None:
                    where(row, key, mode)
                row.prop(props, key, text='')
            else:
                draw_setting(line, context, key, destination=view is None)
            if view is not None and entry['domain'] in ('BOTH', 'MODE'):
                line.label(text='', icon='LINKED')
