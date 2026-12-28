# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit, reversible studio lighting. Never assigned by shading/theme changes."""
import json
import math
import uuid
import bpy
from mathutils import Vector
from .i18n import CTX, rpt, tip
from . import messages as MSG

STATE = 'ac9_studio_preview'
BACKDROP = (.30, .315, .33, 1.)
BACKDROP_MARK = 'ac9_studio_backdrop'
SETTINGS = {
    'render.engine': 'BLENDER_EEVEE',
    'view_settings.view_transform': 'AgX',
    'view_settings.look': 'None',
    'view_settings.exposure': .65,
    'view_settings.gamma': 1.,
    'render.film_transparent': False,
    'eevee.taa_samples': 64,
    'eevee.use_taa_reprojection': True,
    'eevee.use_shadow_jitter_viewport': False,
    'eevee.shadow_ray_count': 4,
    'eevee.shadow_step_count': 12,
}


def _angle_get(self):
    rig = _rig(self)
    return rig.rotation_euler.z if rig else 0.


def _angle_set(self, value):
    reason = rotation_reason(self.id_data)
    if reason:
        raise MSG.error(ValueError, MSG.message(reason))
    _rig(self).rotation_euler.z = value


class AC9StudioLightState(bpy.types.PropertyGroup):
    object: bpy.props.PointerProperty(type=bpy.types.Object)
    viewport: bpy.props.BoolProperty()
    render: bpy.props.BoolProperty()


class AC9StudioObject(bpy.types.PropertyGroup):
    object: bpy.props.PointerProperty(type=bpy.types.Object)


class AC9StudioState(bpy.types.PropertyGroup):
    active: bpy.props.BoolProperty(default=False)
    owner: bpy.props.PointerProperty(type=bpy.types.Scene)
    original_world: bpy.props.PointerProperty(type=bpy.types.World)
    studio_world: bpy.props.PointerProperty(type=bpy.types.World)
    collection: bpy.props.PointerProperty(type=bpy.types.Collection)
    lights: bpy.props.CollectionProperty(type=AC9StudioLightState)
    objects: bpy.props.CollectionProperty(type=AC9StudioObject)
    settings: bpy.props.StringProperty(default='')
    display_session: bpy.props.StringProperty(default='')
    display_previous: bpy.props.StringProperty(default='')
    light_rotation: bpy.props.FloatProperty(name='Light Rotation', subtype='ANGLE', unit='ROTATION',
        soft_min=-math.pi, soft_max=math.pi, get=_angle_get, set=_angle_set, options={'SKIP_SAVE'},
        description='Rotate the three studio lights together around the body. Keep the floor, garment and background fixed')


def state(scene):
    return getattr(scene, STATE)


def _owner(scene, path):
    obj = scene
    parts = path.split('.')
    for key in parts[:-1]:
        obj = getattr(obj, key)
    return obj, parts[-1]


def _get(scene, path):
    obj, key = _owner(scene, path)
    return getattr(obj, key)


def _set(scene, path, value):
    obj, key = _owner(scene, path)
    setattr(obj, key, value)


def _same(a, b):
    return abs(a-b) < 1e-6 if isinstance(a, float) and isinstance(b, (int, float)) else a == b


def prepare_reason(scene):
    if not scene or not scene.is_editable:
        return 'The scene is read-only'
    st = state(scene)
    if st.owner and st.owner != scene:
        return 'This studio setup belongs to another scene: use it in that scene'
    if st.active:
        return 'Studio lighting is already prepared'
    managed = {item.object for item in st.objects if item.object}
    if st.collection or st.studio_world or len(st.objects):
        if (not st.collection or not st.studio_world or len(st.objects) not in (4,5) or len(managed) != len(st.objects)
                or st.collection.name not in scene.collection.children
                or any(not _exclusive(scene, ob) or ob.name not in st.collection.objects for ob in managed)):
            return 'The studio objects were moved, shared or removed; restore their original links first'
        reason = _rig_reason(scene)
        if reason:
            return reason
    for ob in scene.objects:
        if ob.type == 'LIGHT' and ob not in managed:
            if not ob.is_editable:
                return 'Make the linked lights local before preparing studio lighting'
            if len(ob.users_scene) > 1:
                return 'The lights are shared with another scene; make a single-user copy first'
    return ''


def _exclusive(scene, ob):
    return ob is not None and ob.is_editable and ob.name in scene.objects and tuple(ob.users_scene) == (scene,)


def _rig(st):
    return next((i.object for i in st.objects if i.object and i.object.type == 'EMPTY'),None)


def _rig_reason(scene):
    st = state(scene)
    objects = [i.object for i in st.objects]
    if (len(objects) not in (4,5) or any(ob is None for ob in objects)
            or sum(ob.type=='LIGHT' for ob in objects)!=3 or sum(ob.type=='MESH' for ob in objects)!=1):
        return 'The studio objects were moved, shared or removed; restore their original links first'
    lights = [ob for ob in objects if ob.type=='LIGHT']
    rig = _rig(st)
    if len(objects)==4:
        if any(ob.parent or ob.children for ob in lights):
            return 'Remove custom parenting from the studio lights before preparing them'
        return ''
    if (not rig or not _exclusive(scene,rig) or not st.collection or rig.name not in st.collection.objects
            or rig.parent or rig.constraints or any(ob.parent!=rig or ob.children for ob in lights)
            or set(rig.children)!=set(lights)):
        return 'Keep only the three studio lights under their original rotation control'
    if any(not _exclusive(scene,ob) or ob.name not in st.collection.objects for ob in lights):
        return 'The studio objects were moved, shared or removed; restore their original links first'
    return ''


def rotation_reason(scene):
    if not scene or not scene.is_editable:
        return 'The scene is read-only'
    st = state(scene)
    if not st.active:
        return 'Prepare studio lighting first'
    if st.owner != scene:
        return 'This studio setup belongs to another scene: use it in that scene'
    reason = _rig_reason(scene)
    if reason:
        return reason
    if not _rig(st):
        return 'Restore and prepare studio lighting to enable rotation'
    rig = _rig(st)
    if rig.rotation_mode != 'XYZ' or rig.lock_rotation[2] or rig.animation_data:
        return 'Use XYZ rotation and unlock the studio control without animation to rotate it here'
    return ''


def _add_rig(scene, created):
    st = state(scene)
    if _rig(st):
        return
    reason = _rig_reason(scene)
    if reason:
        raise MSG.error(ValueError,MSG.message(reason))
    origin, scale = _bounds(scene)
    rig = bpy.data.objects.new('AC9 Studio Light Rotation',None)
    created.append(rig)
    from mathutils import Matrix
    lights = [i.object for i in st.objects if i.object.type=='LIGHT']
    before = [(light,light.matrix_parent_inverse.copy()) for light in lights]
    try:
        st.collection.objects.link(rig)
        rig.matrix_world = Matrix.Translation(origin)
        rig.empty_display_type = 'PLAIN_AXES'
        rig.empty_display_size = .15*scale
        for light in lights:
            light.parent = rig
            light.matrix_parent_inverse = Matrix.Translation(-origin)
        st.objects.add().object = rig
    except Exception:
        for light,inverse in before:
            light.parent = None
            light.matrix_parent_inverse = inverse
        created.remove(rig)
        bpy.data.objects.remove(rig,do_unlink=True)
        raise


def _bounds(scene):
    body = getattr(getattr(scene, 'ac9_cloth_sim', None), 'body', None)
    if body and body.type == 'MESH' and body.name in scene.objects:
        points = [body.matrix_world @ Vector(p) for p in body.bound_box]
        if all(math.isfinite(v) for p in points for v in p):
            lo = Vector(tuple(min(p[i] for p in points) for i in range(3)))
            hi = Vector(tuple(max(p[i] for p in points) for i in range(3)))
            if hi.z-lo.z > .01:
                return Vector(((lo.x+hi.x)/2, (lo.y+hi.y)/2, lo.z)), (hi.z-lo.z)/1.7
    return Vector((0, 0, 0)), 1.


def _resources(scene):
    st = state(scene)
    if st.collection and st.studio_world and len(st.objects) in (4,5) and all(i.object for i in st.objects):
        _add_rig(scene, [])
        _upgrade_backdrop(scene, st)
        return _upgrade_floor(st)
    created = []
    try:
        _create_resources(scene, created)
    except Exception:
        st.objects.clear()
        st.collection = None
        st.studio_world = None
        bpy.data.batch_remove(ids=tuple(created))
        raise


def _create_resources(scene, created):
    st = state(scene)
    def track(data):
        created.append(data)
        return data
    st.objects.clear()
    coll = track(bpy.data.collections.new('AC9 Studio'))
    scene.collection.children.link(coll)
    st.collection = coll
    origin, scale = _bounds(scene)
    target = origin + Vector((0, 0, .7*scale))
    for name, xyz, energy, size in (
        ('AC9 Studio Key', (-2, -3, 3), 112.5, 3.),
        ('AC9 Studio Fill', (2, -1, 2.2), 45., 2.5),
        ('AC9 Studio Rim', (0, 2, 2.5), 87.5, 2.),
    ):
        data = track(bpy.data.lights.new(name, 'AREA'))
        data.energy = energy*scale*scale
        data.shape = 'DISK'
        data.size = size*scale
        data.use_shadow_jitter = True
        ob = track(bpy.data.objects.new(name, data))
        coll.objects.link(ob)
        ob.location = origin + Vector(xyz)*scale
        ob.rotation_euler = (target-ob.location).to_track_quat('-Z', 'Y').to_euler()
        st.objects.add().object = ob
    z = origin.z-.008*scale
    x, y = origin.x, origin.y
    extent = 20*scale
    mesh = track(bpy.data.meshes.new('AC9 Studio Floor'))
    mesh.from_pydata([(x-extent, y-extent, z), (x+extent, y-extent, z),
                     (x+extent, y+extent, z), (x-extent, y+extent, z)], [], [(0, 1, 2, 3)])
    floor = track(bpy.data.objects.new('AC9 Studio Floor', mesh))
    coll.objects.link(floor)
    mat = track(bpy.data.materials.new('AC9 Studio Floor'))
    mat.use_nodes = True
    mat.node_tree.nodes.clear()
    bsdf = mat.node_tree.nodes.new('ShaderNodeBsdfPrincipled')
    output = mat.node_tree.nodes.new('ShaderNodeOutputMaterial')
    mat.node_tree.links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    bsdf.inputs['Base Color'].default_value = (.62, .635, .65, 1.)
    bsdf.inputs['Roughness'].default_value = .85
    st.objects.add().object = floor
    world = track(bpy.data.worlds.new('AC9 Studio World'))
    world.use_nodes = True
    world.node_tree.nodes.clear()
    background = world.node_tree.nodes.new('ShaderNodeBackground')
    output = world.node_tree.nodes.new('ShaderNodeOutputWorld')
    world.node_tree.links.new(background.outputs['Background'], output.inputs['Surface'])
    background.inputs['Color'].default_value = (.65, .70, .78, 1.)
    background.inputs['Strength'].default_value = .0625
    st.studio_world = world
    _backdrop(world, mat)
    _soft_floor(mat)
    mesh.materials.append(mat)
    coll[BACKDROP_MARK] = 1
    _add_rig(scene, created)


def _backdrop(world, material):
    """A neutral camera background and a softly lit floor; keep the lighting World.

    A modest floor emission fills distant unlit areas instead of exposing a dark
    horizon. The diffuse component still receives the studio lights and shadows.
    Cloth and skin shaders are never changed.
    """
    tree = world.node_tree
    lighting = next(n for n in tree.nodes if n.type == 'BACKGROUND')
    output = next(n for n in tree.nodes if n.type == 'OUTPUT_WORLD')
    camera = tree.nodes.new('ShaderNodeBackground')
    camera.inputs['Color'].default_value = BACKDROP
    camera.inputs['Strength'].default_value = 1.
    path = tree.nodes.new('ShaderNodeLightPath')
    mix = tree.nodes.new('ShaderNodeMixShader')
    tree.links.new(path.outputs['Is Camera Ray'], mix.inputs[0])
    tree.links.new(lighting.outputs['Background'], mix.inputs[1])
    tree.links.new(camera.outputs['Background'], mix.inputs[2])
    tree.links.new(mix.outputs[0], output.inputs['Surface'])
    bsdf = next(n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Emission Color'].default_value = BACKDROP
    bsdf.inputs['Emission Strength'].default_value = 1.


def _soft_floor(material):
    """Keep the nearby studio floor, fade its distance and hide its underside.

    Generated XY makes the camera fade follow the finite floor at any body scale.
    Only camera rays fade into the same emission as the studio camera World.
    The original floor shading and its shadow-culling setting remain intact.
    """
    if (not material.is_editable or material.users or not material.use_nodes
            or sorted(n.type for n in material.node_tree.nodes) != ['BSDF_PRINCIPLED', 'OUTPUT_MATERIAL']):
        raise ValueError('Expected an untouched studio floor material')
    tree = material.node_tree
    output = next(n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL')
    if len(output.inputs['Surface'].links) != 1:
        raise ValueError('The studio floor surface must have one shader')
    original = output.inputs['Surface'].links[0].from_socket
    coords = tree.nodes.new('ShaderNodeTexCoord')
    center = tree.nodes.new('ShaderNodeVectorMath');center.operation = 'SUBTRACT'
    center.inputs[1].default_value = (.5, .5, 0.)
    xy = tree.nodes.new('ShaderNodeVectorMath');xy.operation = 'MULTIPLY'
    xy.inputs[1].default_value = (1., 1., 0.)
    length = tree.nodes.new('ShaderNodeVectorMath');length.operation = 'LENGTH'
    fade = tree.nodes.new('ShaderNodeMapRange');fade.interpolation_type = 'SMOOTHSTEP';fade.clamp = True
    # The floor is 40 * body-scale units wide: keep the central 3, finish at 12.
    fade.inputs['From Min'].default_value = .075
    fade.inputs['From Max'].default_value = .30
    path = tree.nodes.new('ShaderNodeLightPath')
    camera = tree.nodes.new('ShaderNodeMath');camera.operation = 'MULTIPLY'
    background = tree.nodes.new('ShaderNodeEmission')
    background.inputs['Color'].default_value = BACKDROP
    background.inputs['Strength'].default_value = 1.
    mix = tree.nodes.new('ShaderNodeMixShader')
    tree.links.new(coords.outputs['Generated'], center.inputs[0])
    tree.links.new(center.outputs['Vector'], xy.inputs[0])
    tree.links.new(xy.outputs['Vector'], length.inputs[0])
    tree.links.new(length.outputs['Value'], fade.inputs['Value'])
    tree.links.new(fade.outputs['Result'], camera.inputs[0])
    tree.links.new(path.outputs['Is Camera Ray'], camera.inputs[1])
    tree.links.new(camera.outputs[0], mix.inputs[0])
    tree.links.new(original, mix.inputs[1])
    tree.links.new(background.outputs['Emission'], mix.inputs[2])
    tree.links.new(mix.outputs[0], output.inputs['Surface'])
    material.use_backface_culling = True


def _upgrade_floor(st):
    """Explicit prepare only: upgrade an exclusive, unchanged old studio floor."""
    floors = [i.object for i in st.objects if i.object and i.object.type == 'MESH']
    if len(floors) != 1:
        return
    floor = floors[0]
    if (not floor.data.is_editable or floor.data.users != 1 or len(floor.material_slots) != 1
            or floor.material_slots[0].link != 'DATA'):
        return
    material = floor.data.materials[0]
    if (not material or not material.is_editable or material.users != 1 or not material.use_nodes
            or material.animation_data or material.node_tree.animation_data
            or material.use_backface_culling
            or sorted(n.type for n in material.node_tree.nodes) != ['BSDF_PRINCIPLED','OUTPUT_MATERIAL']):
        return
    # A changed camera background must not acquire a mismatching floor fade.
    world = st.studio_world
    if not world or not world.use_nodes or world.animation_data or world.node_tree.animation_data:
        return
    if (any(n.mute for n in world.node_tree.nodes)
            or any(not l.is_valid or l.is_muted for l in world.node_tree.links)):
        return
    outputs = [n for n in world.node_tree.nodes if n.type == 'OUTPUT_WORLD' and n.is_active_output]
    if len(outputs) != 1 or outputs[0].target != 'ALL' or not outputs[0].inputs['Surface'].is_linked:
        return
    mix = outputs[0].inputs['Surface'].links[0].from_node
    if mix.type != 'MIX_SHADER' or not mix.inputs[2].is_linked or not mix.inputs[0].is_linked:
        return
    camera = mix.inputs[2].links[0].from_node
    ray = mix.inputs[0].links[0].from_socket
    if (camera.type != 'BACKGROUND' or ray.node.type != 'LIGHT_PATH' or ray.name != 'Is Camera Ray'
            or camera.inputs['Color'].is_linked or camera.inputs['Strength'].is_linked
            or any(abs(a-b)>1e-5 for a,b in zip(camera.inputs['Color'].default_value,BACKDROP))
            or not _same(camera.inputs['Strength'].default_value,1.)):
        return
    if not _default_floor(material):
        return
    candidate = material.copy()
    try:
        _soft_floor(candidate)
        floor.data.materials[0] = candidate
        return floor, material, candidate
    except Exception:
        bpy.data.materials.remove(candidate)
        raise


def _default_floor(material, *, legacy=False):
    reference = bpy.data.materials.new('AC9 Studio Floor Check')
    try:
        reference.use_nodes = True
        bsdf = next(n for n in reference.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
        bsdf.inputs['Base Color'].default_value = (.62,.635,.65,1.)
        bsdf.inputs['Roughness'].default_value = .85
        bsdf.inputs['Emission Color'].default_value = (1.,1.,1.,1.) if legacy else BACKDROP
        bsdf.inputs['Emission Strength'].default_value = 0. if legacy else 1.
        def signature(mat):
            def value(socket):
                val = getattr(socket,'default_value',None)
                return tuple(round(float(v),5) for v in val) if hasattr(val,'__len__') and not isinstance(val,str) else round(val,5) if isinstance(val,float) else val
            return (sorted((n.type,n.mute,getattr(n,'target',None),getattr(n,'is_active_output',None),
                            tuple((s.identifier,value(s)) for s in n.inputs)) for n in mat.node_tree.nodes),
                    sorted((l.from_node.type,l.from_socket.identifier,l.to_node.type,l.to_socket.identifier,
                            l.is_valid,l.is_muted) for l in mat.node_tree.links))
        return signature(material) == signature(reference)
    finally:
        bpy.data.materials.remove(reference)


def _upgrade_backdrop(scene, st):
    """Upgrade an untouched legacy setup only on explicit preparation, never Load.

    A user's edited/shared floor or World is retained. The original studio had
    exactly two World/material nodes with these parameters.
    """
    if st.collection.get(BACKDROP_MARK) or not st.studio_world.is_editable:
        return
    world = st.studio_world
    if world.animation_data or (world.use_nodes and world.node_tree.animation_data):
        return
    if (st.original_world == world or world.users != 1
            or any(s != scene and world in (s.world,state(s).studio_world,state(s).original_world) for s in bpy.data.scenes)):
        return
    floors = [i.object for i in st.objects if i.object and i.object.type == 'MESH']
    if (len(floors) != 1 or not floors[0].data.is_editable or floors[0].data.users != 1
            or len(floors[0].data.materials) != 1):
        return
    mat = floors[0].data.materials[0]
    if (mat is None or not mat.is_editable or mat.users != 1 or not mat.use_nodes or not world.use_nodes
            or mat.animation_data or mat.node_tree.animation_data
            or floors[0].material_slots[0].link != 'DATA' or floors[0].material_slots[0].material != mat):
        return
    wn, mn = world.node_tree.nodes, mat.node_tree.nodes
    if (any(n.mute for n in wn) or any(not l.is_valid or l.is_muted for l in world.node_tree.links)
            or any(n.type=='OUTPUT_WORLD' and (not n.is_active_output or n.target!='ALL') for n in wn)):
        return
    if sorted(n.type for n in wn) != ['BACKGROUND', 'OUTPUT_WORLD'] or sorted(n.type for n in mn) != ['BSDF_PRINCIPLED', 'OUTPUT_MATERIAL']:
        return
    bg = next(n for n in wn if n.type == 'BACKGROUND')
    bsdf = next(n for n in mn if n.type == 'BSDF_PRINCIPLED')
    wo = next(n for n in wn if n.type == 'OUTPUT_WORLD')
    mo = next(n for n in mn if n.type == 'OUTPUT_MATERIAL')
    def connected(tree, source, output):
        return (len(tree.links) == 1 and tree.links[0].from_node == source
                and tree.links[0].to_node == output and tree.links[0].to_socket == output.inputs['Surface'])
    def close(a, b):
        return all(abs(x-y) < 1e-5 for x,y in zip(a,b))
    if (not close(bg.inputs['Color'].default_value, (.65,.70,.78,1.))
            or not connected(world.node_tree,bg,wo) or not connected(mat.node_tree,bsdf,mo)
            or not close(bsdf.inputs['Emission Color'].default_value, (1.,1.,1.,1.))
            or not _same(bg.inputs['Strength'].default_value, .0625)
            or not close(bsdf.inputs['Base Color'].default_value, (.62,.635,.65,1.))
            or any(not _same(bsdf.inputs[k].default_value, value) for k,value in
                   (('Roughness',.85),('Metallic',0.),('Emission Strength',0.),('Alpha',1.),
                    ('Coat Weight',0.),('Transmission Weight',0.)))):
        return
    if not _default_floor(mat, legacy=True):
        return
    _backdrop(world, mat)
    st.collection[BACKDROP_MARK] = 1


def prepare(scene, *, context=None):
    reason = prepare_reason(scene)
    if reason:
        raise MSG.error(ValueError, MSG.message(reason))
    st = state(scene)
    st.display_previous = st.display_session
    st.display_session = uuid.uuid4().hex
    st.lights.clear()
    st.owner = scene
    st.original_world = scene.world
    values = {key: {'before': _get(scene, key), 'after': value} for key, value in SETTINGS.items()}
    st.settings = json.dumps(values)
    # Mark first: a failed application can still be restored explicitly.
    st.active = True
    floor_change = None
    try:
        floor_change = _resources(scene)
        managed = {item.object for item in st.objects}
        for ob in scene.objects:
            if ob.type == 'LIGHT' and ob not in managed:
                item = st.lights.add()
                item.object = ob
                item.viewport, item.render = ob.hide_viewport, ob.hide_render
                ob.hide_viewport = ob.hide_render = True
        for ob in managed:
            ob.hide_viewport = ob.hide_render = False
        scene.world = st.studio_world
        for key, value in SETTINGS.items():
            _set(scene, key, value)
        if context is not None:
            from . import view_setup, studio_surface
            view_setup.keep_out_of_pattern(context, st.collection)
            return studio_surface.prepare(context)
    except Exception:
        try:
            if floor_change:
                floor, original, candidate = floor_change
                if floor.data.materials[0] == candidate:
                    floor.data.materials[0] = original
                if candidate.users == 0:
                    bpy.data.materials.remove(candidate)
        finally:
            restore(scene)
        raise


def _restore_values(text):
    values = json.loads(text)
    if not isinstance(values, dict) or not set(values) <= set(SETTINGS):
        raise ValueError('Invalid studio restoration fields')
    for key, pair in values.items():
        if not isinstance(pair, dict) or set(pair) != {'before', 'after'} or not _same(pair['after'], SETTINGS[key]):
            raise ValueError('Invalid studio restoration values')
        value, expected = pair['before'], SETTINGS[key]
        if isinstance(expected, bool):
            valid = type(value) is bool
        elif isinstance(expected, int):
            valid = type(value) is int
        elif isinstance(expected, float):
            valid = type(value) in (int, float) and math.isfinite(value)
        else:
            valid = type(value) is str and len(value) <= 128
        if not valid:
            raise ValueError('Invalid studio restoration types')
    return values


def restore(scene):
    st = state(scene)
    if not st.active:
        return 0
    if not scene.is_editable or st.owner != scene:
        return 1
    errors, skipped = 0, 0
    try:
        values = _restore_values(st.settings)
    except (TypeError, ValueError):
        values = None
        errors += 1
    pending = {}
    if values is not None:
        authored_transform = ('view_settings.view_transform' in values
            and not _same(_get(scene, 'view_settings.view_transform'), values['view_settings.view_transform']['after']))
        for key, pair in values.items():
            try:
                current = _get(scene, key)
                if _same(current, pair['before']):
                    continue
                if not _same(current, pair['after']) or (key == 'view_settings.look' and authored_transform):
                    skipped += 1
                    continue
                _set(scene, key, pair['before'])
            except (AttributeError, RuntimeError, TypeError, ValueError):
                pending[key] = pair
                errors += 1
        st.settings = json.dumps(pending)
    try:
        if scene.world == st.studio_world:
            scene.world = st.original_world
        elif scene.world != st.original_world:
            skipped += 1
    except (RuntimeError, TypeError):
        errors += 1
    done = []
    for index, item in enumerate(st.lights):
        ob = item.object
        if ob is None:
            done.append(index)
            continue
        if not _exclusive(scene, ob):
            errors += 1
            continue
        try:
            if ob.hide_viewport:
                ob.hide_viewport = item.viewport
            if ob.hide_render:
                ob.hide_render = item.render
            done.append(index)
        except (RuntimeError, TypeError):
            errors += 1
    for index in reversed(done):
        st.lights.remove(index)
    for item in st.objects:
        ob = item.object
        if ob is None:
            continue
        if not _exclusive(scene, ob) or not st.collection or ob.name not in st.collection.objects:
            errors += 1
            continue
        try:
            ob.hide_viewport = ob.hide_render = True
        except (RuntimeError, TypeError):
            errors += 1
    if not errors:
        st.active = False
        st.settings = ''
        from . import studio_surface
        studio_surface.restore(scene)
    return skipped + errors


class AC9_OT_StudioPrepare(bpy.types.Operator):
    bl_idname = 'ac9_cloth_sim.studio_prepare'
    bl_label = 'Prepare and Show Studio Lighting'
    bl_description = 'Prepare studio lighting and a floor, then show them in the left 3D view using Rendered shading. Temporarily disable existing lights. Cloth and skin materials stay unchanged'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        reason = prepare_reason(context.scene)
        if reason:
            cls.poll_message_set(rpt(reason))
        return not reason

    def execute(self, context):
        try:
            shown = prepare(context.scene, context=context)
        except (ValueError, RuntimeError, TypeError) as error:
            self.report({'WARNING'}, MSG.message('Studio lighting could not be prepared: {0}', MSG.exception_message(error)))
            return {'FINISHED'}   # any residual change remains undoable
        if shown:
            self.report({'INFO'}, MSG.message('Studio lighting is ready'))
        else:
            self.report({'INFO'}, MSG.message('Studio lighting is ready. Use Rendered shading to see it'))
        return {'FINISHED'}


class AC9_OT_StudioRestore(bpy.types.Operator):
    bl_idname = 'ac9_cloth_sim.studio_restore'
    bl_label = 'Restore Scene Lighting'
    bl_description = 'Restore the original World, lights and display settings, including native object outlines. Keep later manual changes and keep the studio objects hidden for reuse'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if not context.scene or not state(context.scene).active:
            cls.poll_message_set(rpt('Prepare studio lighting first'))
            return False
        if state(context.scene).owner != context.scene:
            cls.poll_message_set(rpt('This studio setup belongs to another scene: use it in that scene'))
            return False
        return context.scene.is_editable

    def execute(self, context):
        skipped = restore(context.scene)
        if state(context.scene).active:
            self.report({'WARNING'}, MSG.message('Some studio settings could not be restored; the restoration data was kept'))
        elif skipped:
            self.report({'INFO'}, MSG.message('Lighting restored; later changes to display settings were kept'))
        return {'FINISHED'}


class AC9_OT_StudioRotationInfo(bpy.types.Operator):
    bl_idname = 'ac9_cloth_sim.studio_rotation_info'
    bl_label = 'Light Rotation'
    bl_options = {'INTERNAL'}

    @classmethod
    def description(cls, context, props):
        from . import studio_surface
        return tip(rotation_reason(context.scene) or studio_surface.preview_reason(context))

    def execute(self, context):
        return {'CANCELLED'}


class AC9_PT_Studio(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'AC9 Cloth Sim'
    bl_label = 'Studio'
    bl_order = -99
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        from .toolbar import _work_view
        return _work_view(context)=='PATTERN'

    def draw(self, context):
        layout = self.layout
        layout.operator(AC9_OT_StudioPrepare.bl_idname, icon='LIGHT_AREA')
        layout.operator(AC9_OT_StudioRestore.bl_idname, icon='LOOP_BACK')
        row = layout.row(align=True)
        reason = rotation_reason(context.scene)
        field = row.row(align=True)
        field.enabled = not reason
        field.prop(state(context.scene),'light_rotation',text='Light Rotation',text_ctxt=CTX)
        from . import studio_surface
        if reason or studio_surface.preview_reason(context):
            row.operator(AC9_OT_StudioRotationInfo.bl_idname,text='',icon='INFO',emboss=False)


CLASSES = (AC9StudioLightState, AC9StudioObject, AC9StudioState, AC9_OT_StudioPrepare, AC9_OT_StudioRestore,
           AC9_OT_StudioRotationInfo, AC9_PT_Studio)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    setattr(bpy.types.Scene, STATE, bpy.props.PointerProperty(type=AC9StudioState))


def unregister():
    delattr(bpy.types.Scene, STATE)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
