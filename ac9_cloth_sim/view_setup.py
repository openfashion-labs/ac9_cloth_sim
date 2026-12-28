# SPDX-License-Identifier: GPL-3.0-or-later
"""Operation-boundary setup for the AC9 pattern/world viewports.

No registration timer, input interception, or drawing-time mutation. Native
collection visibility is the saved view state; this module stores no Area ID.
"""
import json
import bpy

from .i18n import tx
from . import pattern_view as PV
from . import garment_owner as GO

RESULTS = 'AC9_ClothSim_Results'
OWNED = 'ac9_cloth_sim_results'
SCREEN = 'ac9_cloth_sim_separated'
# Objects found directly under the Scene Collection go here when the Work Screen is set up. A collection can be
# hidden per view; an object directly under the Scene Collection cannot, so it would show in the pattern view.
# Avatars, accessories and collision objects brought in by the user often land there.
SCENE_OBJECTS = 'Scene Objects'
SCENE_OWNED = 'ac9_cloth_sim_scene_objects'


def _result_owned(context, obj, spec, *, owner=GO.CURRENT):
    if not spec or obj is None or obj.type != 'MESH' or obj.library is not None:
        return False
    if context.scene.objects.get(obj.name) != obj or not GO.owns(obj, GO.GARMENT, spec, context=context, owner=owner, legacy_name=spec['name'] if obj.name == 'AC9_Garment_' + spec['name'] else None):
        return False
    attr = obj.data.attributes.get('ac9_piece')
    if attr is None or attr.domain != 'FACE' or attr.data_type != 'INT' or len(attr.data) != len(obj.data.polygons):
        return False
    try:
        names = json.loads(obj.get('ac9_piece_names', '[]'))
        known = {p['name'] for p in spec.get('pieces', ())}
        from . import display_state
        return (bool(names) and all(isinstance(n, str) for n in names)
                and bool(display_state.result_names(obj) & known))
    except (ValueError, TypeError):
        return False


def _collection(context):
    coll = next((c for c in context.scene.collection.children if c.get(OWNED)), None)
    if coll is None:
        coll = bpy.data.collections.new(RESULTS)
        coll[OWNED] = True
        context.scene.collection.children.link(coll)
    return coll


def ensure_result(context, obj, spec, *, owner=GO.CURRENT):
    """Move only a verified root-linked result; preserve every user membership."""
    if not _result_owned(context, obj, spec, owner=owner) or context.scene.collection.objects.get(obj.name) != obj:
        return False
    coll = _collection(context)
    if coll.objects.get(obj.name) != obj:
        coll.objects.link(obj)
    context.scene.collection.objects.unlink(obj)
    return True


def ensure_accessory(context, obj, result, spec, *, owner=GO.CURRENT):
    """A generated button/zipper output shares its verified result's domain."""
    if not _result_owned(context, result, spec, owner=owner) or obj is None or obj.library is not None:
        return False
    if not any(obj.get(k) == result.name for k in ('ac9_buttons_of', 'ac9_zippers_of')):
        return False
    if context.scene.collection.objects.get(obj.name) != obj:
        return False
    coll = _collection(context)
    if coll.objects.get(obj.name) != obj:
        coll.objects.link(obj)
    context.scene.collection.objects.unlink(obj)
    return True


def organize_existing(context):
    """Explicit Work Screen action, never Load/F3: migrate known root results."""
    from . import dress
    moved = []
    for owner, spec in dress.garment_records():
        result = dress.garment(spec, context, owner=owner)
        if ensure_result(context, result, spec, owner=owner):
            moved.append(result.name)
        if _result_owned(context, result, spec, owner=owner):
            for obj in list(context.scene.collection.objects):
                if ensure_accessory(context, obj, result, spec, owner=owner):
                    moved.append(obj.name)
    return moved


def collect_root(context):
    """Explicit Work Screen action (user 2026-11-17): move every object directly under the Scene Collection into
    one collection of the add-on's, so both views can be separated. Nothing else about an object changes: its other
    collections, parent, hide and selection stay. A pattern piece found there only leaves the root (it is already
    in the pattern collection). Returns (moved names, the collection's name)."""
    scene = context.scene
    roots = list(scene.collection.objects)
    if not roots:
        return [], ''
    moved = [obj.name for obj in roots if _out_of_root(scene, obj)]
    coll = _scene_objects(scene, create=False)
    return moved, coll.name if coll is not None else ''


def _scene_objects(scene, create=True):
    coll = next((c for c in scene.collection.children if c.get(SCENE_OWNED)), None)
    if coll is None and create:
        coll = bpy.data.collections.new(SCENE_OBJECTS)
        coll[SCENE_OWNED] = True
        scene.collection.children.link(coll)
    return coll


def _out_of_root(scene, obj):
    """One object directly under the Scene Collection out of it: into the add-on's Scene Objects collection, or only
    unlinked when it is a pattern piece (already in the pattern collection). True when it went to Scene Objects."""
    if scene.collection.objects.get(obj.name) != obj:
        return False
    pattern = bpy.data.collections.get(PV.COLL_NAME)
    if pattern is not None and pattern in obj.users_collection:
        scene.collection.objects.unlink(obj)
        return False
    coll = _scene_objects(scene)
    if coll.objects.get(obj.name) != obj:
        coll.objects.link(obj)
    scene.collection.objects.unlink(obj)
    return True


def _pattern_views(context):
    """(window, area, region) of every view the Work Screen set up as the pattern view: an opted-in screen's 3D view
    with local collections where the pattern collection is shown (the 3D view beside it hides it)."""
    coll = bpy.data.collections.get(PV.COLL_NAME)
    if coll is None:
        return []
    out = []
    for win in context.window_manager.windows:
        if win.scene != context.scene or not win.screen.get(SCREEN):
            continue
        for area in win.screen.areas:
            if area.type != 'VIEW_3D' or not area.spaces.active.use_local_collections:
                continue
            reg = next((r for r in area.regions if r.type == 'WINDOW'), None)
            if reg is None:
                continue
            with context.temp_override(window=win, area=area, region=reg):
                node = next((n for n in _layers(bpy.context) if n.collection == coll), None)
                if node is not None and node.visible_get():
                    out.append((win, area, reg))
    return out


EMPTY_BOX = ((-0.75, -0.75), (0.75, 0.75))      # nothing to show yet: 1.5 m round the layout's origin
FRAME_MARGIN = 1.15                             # the box fills about 87 % of the view's width or height


def pattern_bounds(context):
    """(low, high) in the layout's coordinates (m) of what the pattern view shows: the pieces and the silhouettes.
    None when there is neither."""
    from mathutils import Vector
    from . import silhouette as SI
    boxes = []
    inv = PV.layout_matrix(context).inverted_safe()
    pts = [inv @ (ob.matrix_world @ Vector(c)) for ob in PV.piece_objects().values()
           if context.scene.objects.get(ob.name) == ob for c in ob.bound_box]
    if pts:
        boxes.append(((min(p.x for p in pts), min(p.y for p in pts)), (max(p.x for p in pts), max(p.y for p in pts))))
    try:
        b = SI.layout_bounds(context)
    except Exception:                   # a silhouette not read never stops the Work Screen: framed on the rest
        b = None
    if b is not None:
        boxes.append(((float(b[0][0]), float(b[0][1])), (float(b[1][0]), float(b[1][1]))))
    if not boxes:
        return None
    return ((min(b[0][0] for b in boxes), min(b[0][1] for b in boxes)),
            (max(b[1][0] for b in boxes), max(b[1][1] for b in boxes)))


def frame_pattern(context, area, bounds=None):
    """The pattern view `area` looking at `bounds` (layout m; default: the pieces and the silhouettes, or 1.5 m round
    the origin when there is nothing yet), whole and centered. Only where it looks and how far: the rotation and the
    projection stay. The workspace file's saved view looked 2.3 m to the side of the layout's origin, so the first view
    of the Work Screen showed nothing (user 2026-11-28)."""
    from mathutils import Vector
    lo, hi = bounds or pattern_bounds(context) or EMPTY_BOX
    reg = next((r for r in area.regions if r.type == 'WINDOW'), None)
    sp = area.spaces.active
    if reg is None or reg.width < 2 or reg.height < 2:
        return False
    w, h = max(hi[0] - lo[0], 0.05) * FRAME_MARGIN, max(hi[1] - lo[1], 0.05) * FRAME_MARGIN
    m = PV.layout_matrix(context)
    rv = sp.region_3d
    rv.view_location = m @ Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0.0))
    # an orthographic view shows dist * 72 / lens across the region's larger side (Blender's 36 mm sensor and the
    # viewport's zoom of 2: dist * 36 / lens framed it at less than half the size, GUI 2026-11-28)
    across = max(w, h * reg.width / reg.height) if reg.width >= reg.height else max(h, w * reg.height / reg.width)
    rv.view_distance = across * sp.lens / 72.0 / max(m.to_scale().x, 1e-9)
    area.tag_redraw()
    return True


def frame_if_unstarted(context):
    """The silhouettes just came (a body set, an avatar added) and nothing is drawn yet: the pattern views framed on
    them, where the first piece will be drawn. A view with pieces is left where the user has it."""
    if PV.piece_objects():
        return
    for _win, area, _reg in _pattern_views(context):
        frame_pattern(context, area)


def keep_out_of_pattern(context, thing):
    """An object or collection brought in after the Work Screen was set up (an added avatar, a body picked): kept out
    of the pattern view, and nothing else in any view changes (user 2026-11-28: changing the body must not set the
    views up again). An object directly under the Scene Collection goes into Scene Objects first, as the Work Screen
    does (one object cannot be hidden per view). Without a set-up Work Screen nothing happens."""
    views = _pattern_views(context)
    if not views or thing is None:
        return
    if isinstance(thing, bpy.types.Object):
        _out_of_root(context.scene, thing)
        colls = set(thing.users_collection)
    else:
        colls = {thing}
    pattern = bpy.data.collections.get(PV.COLL_NAME)
    colls.discard(pattern)
    colls.discard(context.scene.collection)
    context.view_layer.update()
    for win, area, reg in views:
        with context.temp_override(window=win, area=area, region=reg):
            for i, node in enumerate(_layers(bpy.context)):
                # the collection itself; its children follow it (a hidden parent hides them in the view)
                if node.collection in colls and node.visible_get():
                    bpy.ops.object.hide_collection(collection_index=i, toggle=True, extend=False)
        area.tag_redraw()


def _layers(context):
    out = []
    def walk(node):
        out.append(node)
        for child in node.children:
            walk(child)
    walk(context.view_layer.layer_collection)
    return out


def preflight(context):
    """Explain unsupported user structure without silently reorganizing it."""
    coll = bpy.data.collections.get(PV.COLL_NAME)
    if coll is None:
        return []
    notes = []
    nodes = [n for n in _layers(context) if n.collection == coll]
    if len(nodes) != 1 or context.scene.collection.children.get(coll.name) != coll:
        notes.append(tx('AC9 pattern collection must have one path directly under the scene'))
    allowed = {coll, *coll.children_recursive}
    for obj in coll.all_objects:
        if obj.name != PV.LAYOUT_NAME and not obj.get(PV.PIECE_PROP):
            notes.append(tx('AC9 pattern collection contains an unrelated object: {0}', obj.name))
        if set(obj.users_collection) - allowed:
            notes.append(tx('AC9 pattern has an additional collection membership: {0}', obj.name))
    for obj in context.scene.collection.objects:
        if not obj.hide_viewport and not obj.hide_get(view_layer=context.view_layer):
            notes.append(tx('AC9 cannot isolate this scene-root object without moving it: {0}', obj.name))
    if nodes and not nodes[0].is_visible:
        notes.append(tx('AC9 pattern collection is hidden or excluded; its setting was kept'))
    return notes


def configure(context, window, left, right):
    """Explicit Work Screen setup; preserve native Local View and other flags.

    The notes only explain what this setup cannot keep apart; they no longer stop it. Hiding the pattern
    collection in the 3D view never depends on objects outside it, and that is what keeps a move in the 3D view
    off the flat pieces (an object left directly under the Scene Collection only shows in the pattern view too)."""
    coll = PV._collection(context)
    context.view_layer.update()
    notes = preflight(context)
    layers = _layers(context)
    index = next((i for i, node in enumerate(layers) if node.collection == coll), None)
    if index is None:
        return notes + [tx('AC9 pattern collection is not in this view layer; the views were not separated')]
    node = layers[index]
    for area, is_pattern in ((left, False), (right, True)):
        space = area.spaces.active
        space.use_local_collections = True
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with context.temp_override(window=window, area=area, region=region):
            if is_pattern:
                bpy.ops.object.hide_collection(collection_index=index, toggle=False, extend=False)
            elif node.visible_get():
                bpy.ops.object.hide_collection(collection_index=index, toggle=True, extend=False)
    window.screen[SCREEN] = True
    return notes


def refresh(context):
    """New AC9 collection boundary: update pattern views already opted in.

    The pattern collection's native visibility identifies its domain, including
    an empty collection. No orientation, pointer, or screen-position guess.
    Deliberate manual collection changes and Local View are left intact.
    """
    coll = bpy.data.collections.get(PV.COLL_NAME)
    if coll is None:
        return
    context.view_layer.update()
    for win in context.window_manager.windows:
        if win.scene != context.scene or not win.screen.get(SCREEN):
            continue
        for area in win.screen.areas:
            if area.type != 'VIEW_3D' or not area.spaces.active.use_local_collections:
                continue
            reg = next((r for r in area.regions if r.type == 'WINDOW'), None)
            if reg is None:
                continue
            with context.temp_override(window=win, area=area, region=reg):
                layers = _layers(bpy.context)
                item = next(((i, n) for i, n in enumerate(layers) if n.collection == coll), None)
                if item is not None and item[1].visible_get():
                    bpy.ops.object.hide_collection(collection_index=item[0], toggle=False, extend=False)
