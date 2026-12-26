import bpy as _b
import math as _math
import os as _os
from mathutils import Vector as _Vector
from mathutils.kdtree import KDTree as _Tree

srgb, linear, cycles = 'sRGB', 'Non-Color', 'CYCLES'


# Category: values
def unit(n, suffix):
    """Number to radians or Blender units at current scene scale (NONE uses 1 m/BU). Pure. | x = unit(2,"mm")"""
    if suffix == 'deg':
        return _math.radians(n)
    if suffix == 'rad':
        return n
    u = _b.context.scene.unit_settings
    return n * dict(m=1, cm=.01, mm=.001, um=1e-6)[suffix] / (1 if u.system == 'NONE' else u.scale_length)


def rgb(hexcode):
    """sRGB #RRGGBB to linear RGBA tuple. Pure. | c = rgb("#ff8040")"""
    def convert(i):
        x = int(hexcode[i:i+2], 16) / 255
        return x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4
    return tuple(map(convert, (1, 3, 5))) + (1.,)


# Category: scene
def load(path):
    """Replace project from disk. Returns None. Reacquire all IDs. | load("base.blend")"""
    _b.ops.wm.open_mainfile(filepath=_os.path.abspath(path))


def save(path):
    """Write new .blend copy, refuse existing paths. Returns None. | save("copy.blend")"""
    path = _os.path.abspath(path)
    if not path.endswith('.blend') or _os.path.lexists(path):
        raise ValueError('Expected unused .blend path: ' + path)
    if 'FINISHED' not in _b.ops.wm.save_as_mainfile(filepath=path, copy=True):
        raise RuntimeError('save failed')


def lookup(name):
    """Return file Object by exact name, raises KeyError if absent. Pure. | o = lookup("Cube")"""
    return _b.data.objects[name]


# Category: geometry
def sphere(radius=1, segments=32):
    """Add active UV sphere at origin in BU, integer segments. Return Object. | o = sphere(1,segments:16)"""
    _b.ops.mesh.primitive_uv_sphere_add(radius=radius, segments=segments, location=(0,0,0))
    return _b.context.object


def subdiv(obj, levels=1):
    """Append subdivision modifier to Object with viewport and render levels. Return modifier. | subdiv(sphere(),2)"""
    mod = obj.modifiers.new('Subdivision', 'SUBSURF')
    mod.levels = mod.render_levels = levels
    return mod


def region(obj, name, weights):
    """Create vertex group from local index list, index to weight dict or vertex predicate. Return group. | region(sphere(),"tip",[0])"""
    if obj.vertex_groups.get(name) or obj.data.users != 1:
        raise ValueError('Need fresh group name and single-user mesh')
    if callable(weights):
        weights = [v.index for v in obj.data.vertices if weights(v)]
    if not isinstance(weights, dict):
        weights = dict.fromkeys(weights, 1.)
    if any(not 0 <= i < len(obj.data.vertices) or not 0 <= w <= 1 for i,w in weights.items()):
        raise ValueError('Invalid index or weight')
    g = obj.vertex_groups.new(name=name)
    for i,w in weights.items():
        g.add([i], w, 'REPLACE')
    return g


def select(obj, name):
    """Read group by exact name into (Object, index to positive weight dict). Pure snapshot. | o=sphere()
region(o,"tip",[0])
s=o@tip"""
    g = obj.vertex_groups[name]
    return obj, {v.index:a.weight for v in obj.data.vertices for a in v.groups if a.group == g.index and a.weight > 0}


def displace(selection, amount, falloff=0, key=None):
    """Move along base normals in local BU by amount times weight. Optional Euclidean smoothstep radius expands nearest mask outside seeds. Use a fresh nonblank key for a relative shape key. Omit key or pass None for direct edit returning None. | o=sphere()
region(o,"tip",[0])
displace(o@tip,1mm,key:"Lift")"""
    obj, mask = selection
    mesh = obj.data
    if mesh.users != 1 or obj.mode != 'OBJECT' or falloff < 0 or not mask:
        raise ValueError('Need single-user object mode mesh, nonempty mask and nonnegative falloff')
    if key is not None and (not isinstance(key, str) or not key.strip()):
        raise ValueError('Expected a nonblank shape key name')
    if mesh.shape_keys and (key is None or not mesh.shape_keys.use_relative or key in mesh.shape_keys.key_blocks):
        raise ValueError('Use a fresh key name with relative shape keys')
    verts = mesh.vertices
    weights = mask.copy()
    if falloff:
        tree = _Tree(len(mask))
        for i in mask:
            tree.insert(verts[i].co, i)
        tree.balance()
        for v in verts:
            if v.index not in mask:
                _, i, d = tree.find(v.co)
                if d < falloff:
                    x = 1 - d / falloff
                    weights[v.index] = mask[i] * x*x*(3-2*x)
    changes = [(i, verts[i].normal * (amount*w)) for i,w in weights.items()]
    result = None
    if key is not None:
        if not mesh.shape_keys:
            obj.shape_key_add(name='Basis', from_mix=False)
        result = obj.shape_key_add(name=key, from_mix=False)
        result.value = 1
    for i,delta in changes:
        (result.data if result else verts)[i].co += delta
    mesh.update()
    return result


def curve(points, radius=.01, closed=False, fill=False, extrude=0, profile=None):
    """Link POLY curve Object from XYZ triples with bevel radius in local BU. Fill flattens to XY. Extrude each side in BU. Optional curve profile overrides radius. Return Object. | c=curve([(0,0,0),(1,0,1)])"""
    data = _b.data.curves.new('Path','CURVE')
    data.dimensions = '2D' if fill else '3D'
    if fill:
        data.fill_mode = 'BOTH'
    data.extrude = extrude
    if profile is not None:
        data.bevel_mode = 'OBJECT'
        data.bevel_object = profile
    data.bevel_depth = radius
    spline = data.splines.new('POLY')
    spline.use_cyclic_u = closed or fill
    spline.points.add(len(points)-1)
    for p,co in zip(spline.points, points):
        x, y, z = co
        p.co = (x, y, 0 if fill else z, 1)
    obj = _b.data.objects.new('Path',data)
    _b.context.collection.objects.link(obj)
    return obj


# Category: material
def tex(path, space):
    """Load separate image with srgb or linear (Non-Color) interpretation. Return Image. | t=tex("base.png",srgb)"""
    image = _b.data.images.load(_os.path.abspath(path), check_existing=False)
    image.colorspace_settings.name = space
    return image


def material(base=(.8,.8,.8,1), rough=.5, sss=0, ior=1.5, normal=None, disp=None, scale=1, metallic=0, coat=0):
    """New Principled Material. Linear RGBA base, scalar roughness, subsurface weight, IOR. Images accepted for base/rough, tangent normal and height disp (scale in BU, midpoint .5). | m=material(base:#884422)"""
    mat = _b.data.materials.new('Surface')
    if not mat.node_tree:
        mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    def image_socket(image):
        node = nodes.new('ShaderNodeTexImage')
        node.image = image
        return node.outputs[0]
    for name,value in [('Base Color',base),('Roughness',rough),('Subsurface Weight',sss),('IOR',ior),('Metallic',metallic),('Coat Weight',coat)]:
        if isinstance(value, _b.types.Image):
            links.new(image_socket(value),shader.inputs[name])
        else:
            shader.inputs[name].default_value = value
    if normal is not None:
        n = nodes.new('ShaderNodeNormalMap')
        links.new(image_socket(normal), n.inputs['Color'])
        links.new(n.outputs[0], shader.inputs['Normal'])
    if disp is not None:
        n = nodes.new('ShaderNodeDisplacement')
        n.inputs['Scale'].default_value = scale
        links.new(image_socket(disp), n.inputs['Height'])
        links.new(n.outputs[0], next(x for x in nodes if x.type=='OUTPUT_MATERIAL').inputs['Displacement'])
    return mat


def assign(obj, mat):
    """Append Material to data slots. Return None. Existing polygon indices unchanged. | assign(sphere(),material())"""
    obj.data.materials.append(mat)


# Category: camera
def camera(at, target=(0,0,0), lens=50):
    """Add active perspective camera Object aimed from at toward target in world BU, lens in mm. Return Object. | cam=camera((0,-5,2))"""
    _b.ops.object.camera_add(location=at)
    cam = _b.context.object
    cam.rotation_euler = (_Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.lens = lens
    _b.context.scene.camera = cam
    return cam


# Category: lighting
def light(at, power=500, type="POINT", color=None, size=None, target=None):
    """Add active native light at world XYZ BU with Blender energy, optional linear color, area size BU and aim target. Return Object. | light((2,-2,3))"""
    _b.ops.object.light_add(type=type, location=at)
    obj = _b.context.object
    obj.data.energy = power
    if color is not None:
        obj.data.color = color[:3]
    if size is not None:
        obj.data.size = size
    if target is not None:
        lookAt(obj,target)
    return obj


# Category: render
def render(out, camera=None, samples=8, size=256, engine=cycles, overwrite=False, frames=None, denoise=None, fps=None):
    """Set scene camera if supplied, engine, Cycles samples, optional denoise and fps, integer or (width,height) size. None keeps engine, size or samples. Write PNG or numbered PNGs in directory for frames. Explicit overwrite=True replaces the destination entry. Return None. | camera((0,-5,2))
render(out:"view.png")"""
    import tempfile
    import shutil
    s = _b.context.scene
    if frames is not None:
        numbers = list(frames)
        if not numbers or any(type(f) is not int for f in numbers) or len(set(numbers)) != len(numbers):
            raise ValueError('Expected distinct integer frames')
        limits = s.bl_rna.functions['frame_set'].parameters['frame']
        for f in numbers:
            if not limits.hard_min <= f <= limits.hard_max:
                raise ValueError(f'Frame {f} outside Blender range [{limits.hard_min}, {limits.hard_max}]')
        paths = [_os.path.join(out,f'{f:04d}.png') for f in numbers]
        for dest in paths:
            if overwrite is not True and _os.path.lexists(dest):
                raise FileExistsError(dest)
        current, sub = s.frame_current, s.frame_subframe
        try:
            for f,dest in zip(numbers,paths):
                s.frame_set(f)
                render(dest,camera,samples,size,engine,overwrite,denoise=denoise,fps=fps)
        finally:
            s.frame_set(current,subframe=sub)
        return
    if not out.lower().endswith('.png'):
        raise ValueError('Expected .png')
    path = _os.path.abspath(out)
    if overwrite is not True and _os.path.lexists(path):
        raise FileExistsError(path)
    if camera is not None:
        s.camera = camera
    if engine is not None:
        s.render.engine = engine
    if samples is not None:
        s.cycles.samples = samples
    if denoise is not None:
        s.cycles.use_denoising = denoise
    if fps is not None:
        s.render.fps = fps
        s.render.fps_base = 1
    if size is not None:
        s.render.resolution_percentage = 100
        s.render.resolution_x, s.render.resolution_y = (size,size) if isinstance(size,int) else size
    s.render.image_settings.file_format = 'PNG'
    # Render privately so a file created during rendering also stays protected.
    parent = _os.path.dirname(path)
    _os.makedirs(parent, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as folder:
        image = _os.path.join(folder, 'render.png')
        s.render.filepath = image
        try:
            if 'FINISHED' not in _b.ops.render.render(write_still=True):
                raise RuntimeError('Render cancelled')
            if overwrite is True:
                _os.replace(image, path)
            else:
                with open(image, 'rb') as src, open(path, 'xb') as dest:
                    shutil.copyfileobj(src, dest)
        finally:
            s.render.filepath = path


from collections import namedtuple as _namedtuple
from mathutils import Matrix as _Matrix, Quaternion as _Quaternion
_Bounds = _namedtuple('Bounds', 'min max')


# Category: scene
def find(pattern='*', type=None, collection=None, visible=None):
    """Return active scene Objects matching case-insensitive glob, optional exact type, collection name (recursive) and view-layer visibility. | lights=find(type:"LIGHT")"""
    from fnmatch import fnmatchcase
    group = _b.data.collections[collection].all_objects if collection else None
    return [o for o in _b.context.scene.objects
            if fnmatchcase(o.name.casefold(), pattern.casefold())
            and (type is None or o.type == type)
            and (group is None or o.name in group)
            and (visible is None or o.visible_get() == visible)]


def children(obj, recursive=False):
    """Return direct or recursive child Objects as a list. | parts=children(lookup("Cube"),recursive:True)"""
    return list(obj.children_recursive if recursive else obj.children)


# Category: spatial
def _extents(points):
    it = iter(points)
    first = next(it, None)
    if first is None:
        raise ValueError('No geometry to measure')
    lo, hi = first.copy(), first.copy()
    for p in it:
        for i,x in enumerate(p):
            lo[i], hi[i] = min(lo[i], x), max(hi[i], x)
    return _Bounds(lo, hi)


def _vertices(obj, evaluated, recursive):
    deps = _b.context.evaluated_depsgraph_get()
    for part in [obj] + (children(obj, True) if recursive else []):
        if part.type not in {'MESH','CURVE','SURFACE','FONT','META'}:
            continue
        source = part.evaluated_get(deps) if evaluated else part
        data = source.to_mesh()
        try:
            if data:
                for v in data.vertices:
                    yield source.matrix_world @ v.co
        finally:
            source.to_mesh_clear()


def bbox(obj, space='world', evaluated=True, recursive=False):
    """Return axis-aligned min/max Vectors in BU from mesh-convertible vertices, optionally including descendants. Local uses root axes. Linear scan, no instances. | b=bbox(lookup("Cube"))"""
    if space not in ('world','local'):
        raise ValueError(space)
    points = _vertices(obj, evaluated, recursive)
    if space == 'local':
        deps = _b.context.evaluated_depsgraph_get()
        inv = (obj.evaluated_get(deps) if evaluated else obj).matrix_world.inverted()
        points = (inv @ p for p in points)
    return _extents(points)


def centerOf(obj, **options):
    """Return bounds midpoint Vector in BU using bbox options. | p=centerOf(sphere())"""
    b = bbox(obj, **options)
    return (b.min + b.max) / 2


def _point(value):
    return value.matrix_world.translation if isinstance(value, _b.types.Object) else _Vector(value)


def directionTo(a, b):
    """Return normalized world Vector between object origins or XYZ points. | d=directionTo((0,0,1),(0,0,0))"""
    _b.context.view_layer.update()
    delta = _point(b) - _point(a)
    if not delta.length:
        raise ValueError('Coincident points')
    return delta.normalized()


def parent(obj, target, keepWorld=True):
    """Parent one Object or iterable to Object, preserving world transforms by default. Ordinary object parenting only. Return None. | parent(sphere(),lookup("Cube"))"""
    parts = [obj] if isinstance(obj, _b.types.Object) else list(obj)
    ancestor = target
    while ancestor:
        if ancestor in parts:
            raise ValueError('Parent cycle')
        ancestor = ancestor.parent
    _b.context.view_layer.update()
    inverse = target.matrix_world.inverted() if keepWorld else _Matrix.Identity(4)
    for part in parts:
        if part.constraints or part.parent_type != 'OBJECT':
            raise ValueError('Requires unconstrained object parenting')
    for part in parts:
        prev = part.matrix_parent_inverse.copy() if part.parent else _Matrix.Identity(4)
        if keepWorld and part.parent:
            prev = part.parent.matrix_world @ prev
        part.parent = target
        part.matrix_parent_inverse = inverse @ prev if keepWorld else inverse
    _b.context.view_layer.update()


def move(obj, offset, space='world'):
    """Translate unconstrained Object in world or local axes by XYZ BU, ignoring local scale. Return Object. | move(sphere(),(0,0,1))"""
    if space not in ('world','local'):
        raise ValueError(space)
    _b.context.view_layer.update()
    if obj.constraints or obj.parent_type != 'OBJECT':
        raise ValueError('Requires unconstrained object parenting')
    v = _Vector(offset)
    if space == 'local':
        v = obj.matrix_world.to_quaternion() @ v
    if obj.parent:
        v = (obj.parent.matrix_world @ obj.matrix_parent_inverse).to_3x3().inverted() @ v
    obj.location += v
    return obj


def rotate(obj, angle, axis='Z', pivot=None):
    """Rotate Object around world axis in radians at own origin or supplied world XYZ/Object origin. Return Object. | rotate(sphere(),20deg,pivot:(1,0,0))"""
    _b.context.view_layer.update()
    p = _point(obj if pivot is None else pivot)
    obj.matrix_world = _Matrix.Translation(p) @ _Matrix.Rotation(angle,4,axis) @ _Matrix.Translation(-p) @ obj.matrix_world
    return obj


def raycast(origin, direction, distance=1e30):
    """Return Blender scene ray_cast tuple (hit, location, normal, face index, Object, matrix) in world BU on evaluated geometry. | hit=raycast((0,0,4),(0,0,-1))"""
    return _b.context.scene.ray_cast(_b.context.evaluated_depsgraph_get(), origin, direction, distance=distance)


# Category: camera
def lookAt(obj, target):
    """Aim world -Z with Y up at XYZ/Object origin once. Return Object. Use unconstrained transforms without shear. | lookAt(lookup("Camera"),(0,0,0))"""
    q = directionTo(obj, target).to_track_quat('-Z','Y')
    m = obj.matrix_world
    obj.matrix_world = _Matrix.LocRotScale(m.translation,q,m.to_scale())
    return obj


def focusOn(cam, target):
    """Enable depth of field on camera data and set focus Object (shared data affected). Return camera. | focusOn(lookup("Camera"),lookup("Cube"))"""
    cam.data.dof.focus_object = target
    cam.data.dof.use_dof = True
    return cam


def project(cam, position):
    """Return normalized camera XYZ Vector for world point or Object origin, bottom left (0,0), signed depth BU. No occlusion. | p=project(lookup("Camera"),(0,0,0))"""
    from bpy_extras.object_utils import world_to_camera_view
    _b.context.view_layer.update()
    if cam.data.type not in ('PERSP','ORTHO'):
        raise ValueError('Expected perspective or orthographic camera')
    return world_to_camera_view(_b.context.scene, cam, _point(position))


def screenBounds(cam, obj, recursive=False):
    """Return unclipped project min/max Vectors over evaluated vertices. Reject points behind camera. No visibility test. | b=screenBounds(lookup("Camera"),lookup("Cube"))"""
    from bpy_extras.object_utils import world_to_camera_view
    project(cam, obj)
    b = _extents(world_to_camera_view(_b.context.scene,cam,p) for p in _vertices(obj, True, recursive))
    if b.min.z <= 0:
        raise ValueError('Geometry crosses or lies behind camera plane')
    return b


def fitCamera(cam, objects, margin=.1):
    """Move unparented unshifted perspective camera along its existing axes to fit evaluated vertices. Margin per edge in normalized frame. Return camera. | fitCamera(lookup("Camera"),[lookup("Cube")])"""
    _b.context.view_layer.update()
    data = cam.data
    if cam.parent or cam.constraints or data.type != 'PERSP' or data.shift_x or data.shift_y or not 0 <= margin < .5:
        raise ValueError('Need free centered perspective camera and 0 <= margin < .5')
    q = cam.matrix_world.to_quaternion()
    inv = q.inverted()
    b = _extents(inv @ p for o in objects for p in _vertices(o,True,False))
    half = (b.max-b.min)/2
    edge = data.view_frame(scene=_b.context.scene)[0]
    d = max(half.x/abs(edge.x),half.y/abs(edge.y))*abs(edge.z)/(1-2*margin)
    center = (b.min+b.max)/2
    center.z = b.max.z + max(d, data.clip_start)
    cam.matrix_world.translation = q @ center
    return cam


# Category: animation
def _channels(owner):
    ad = owner.animation_data
    if ad and ad.action and ad.action_slot:
        for layer in ad.action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(ad.action_slot)
                if bag:
                    yield from bag.fcurves


def _property(owner, path):
    base, dot, component = path.rpartition('.')
    if dot and component in ('x','y','z','w'):
        value = owner.path_resolve(base)
        order = 'wxyz' if isinstance(value, _Quaternion) else 'xyz'
        index = order.find(component)
        if index < 0 or index >= len(value):
            raise ValueError('Invalid vector component '+path)
        return base, index
    return path, -1


def _editable(owner):
    ad = owner.animation_data
    if ad and ad.action:
        a = ad.action
        users = a.users - int(a.use_fake_user)
        if users > 1:
            reason = f'shared action with {users} real users'
        elif len(a.layers) != 1:
            reason = f'expected one layer, found {len(a.layers)}'
        elif len(a.layers[0].strips) != 1:
            reason = f'expected one strip, found {len(a.layers[0].strips)}'
        elif not ad.action_slot:
            reason = 'no active action slot'
        elif ad.use_tweak_mode:
            reason = 'NLA tweak mode is active'
        else:
            return
        slot = ad.action_slot.identifier if ad.action_slot else 'none'
        raise ValueError(f'Cannot edit action "{a.name}": {reason} '
                         f'(owner={owner.id_type}, slot={slot})')


def _matches_channel(fc, prop, index):
    return fc.data_path == prop and index in (-1, fc.array_index)


def _frame32(frame):
    # Blender stores keyframe coordinates as single-precision floats.
    from array import array
    return array('f', [frame])[0]


def _inserted_key(points, frame):
    # Blender 5.3 checks the endpoints before binary search. Two nearby
    # keys can both be within its 0.01-frame replacement tolerance.
    if not points:
        return None
    for point in (points[0], points[-1]):
        if abs(point.co.x - frame) <= .01:
            return point
    lo, hi = 0, len(points)
    while lo < hi:
        mid = (lo + hi) // 2
        point = points[mid]
        delta = point.co.x - frame
        if abs(delta) <= .01:
            return point
        if delta < 0:
            lo = mid + 1
        else:
            hi = mid
    return None


def keys(owner, path, values, interpolation=None):
    """Insert (frame,value) pairs on native ID RNA property, optionally .x/.y/.z component. Updates named keys only, leaves last value. Existing actions must be single-user with one layer, one strip and an active slot outside tweak mode. Return None. | keys(lookup("Cube"),"location.y",[(1,0),(20,1m)],interpolation:"LINEAR")"""
    _editable(owner)
    prop, index = _property(owner, path)
    if interpolation is not None and interpolation not in _b.types.Keyframe.bl_rna.properties['interpolation'].enum_items.keys():
        raise ValueError(interpolation)
    import re
    custom = re.fullmatch(r'\["([^"]+)"\]',prop)
    base,_,attr = prop.rpartition('.')
    target = owner.path_resolve(base) if base and not custom else owner
    values = list(values)
    if any(not _math.isfinite(f) for f,_ in values):
        raise ValueError('Expected finite keyframe times')
    for frame,value in values:
        if custom:
            owner[custom[1]] = value
        elif index == -1:
            setattr(target,attr,value)
        else:
            getattr(target,attr)[index] = value
        if not owner.keyframe_insert(data_path=prop,index=index,frame=frame):
            raise ValueError('Cannot key '+path)
        if interpolation:
            stored = _frame32(frame)
            for fc in _channels(owner):
                if _matches_channel(fc, prop, index):
                    point = _inserted_key(fc.keyframe_points, stored)
                    if point is not None:
                        point.interpolation = interpolation
    if interpolation:
        for fc in _channels(owner):
            if _matches_channel(fc, prop, index):
                fc.update()


def clearKeys(owner, path, start=None, end=None):
    """Remove only matching active action keys in inclusive frame range. Omitted endpoints unbounded. Keep curves and other properties. Existing actions must be single-user with one layer, one strip and an active slot outside tweak mode. Return count. | n=clearKeys(lookup("Cube"),"location.y",1,20)"""
    _editable(owner)
    prop, index = _property(owner, path)
    if start is not None:
        start = _frame32(start)
    if end is not None:
        end = _frame32(end)
    n = 0
    for fc in list(_channels(owner)):
        if _matches_channel(fc, prop, index):
            points = fc.keyframe_points
            for i in reversed(range(len(points))):
                f = points[i].co.x
                if (start is None or start <= f) and (end is None or end >= f):
                    points.remove(points[i], fast=True)
                    n += 1
            fc.update()
    return n


# Category: material
def uniqueMaterial(obj, slot=0):
    """Copy material at slot index into an object-linked override, preserving shared mesh and other users. Return new Material. | m=uniqueMaterial(lookup("Cube"))"""
    s = obj.material_slots[slot]
    if not s.material:
        raise ValueError('Empty material slot')
    return _override_slot(s, s.material.copy())


def replaceMaterial(obj, mat, slot=0):
    """Set existing slot to object-linked Material without changing shared mesh data. Return Material. | m=replaceMaterial(lookup("Cube"),material())"""
    return _override_slot(obj.material_slots[slot], mat)


def _override_slot(slot, mat):
    slot.link = 'OBJECT'
    slot.material = mat
    return mat


def _tree(source):
    return getattr(source,'node_tree',source)


def node(source, type):
    """Add and return native Node by Blender identifier in material, world or tree. | n=node(material(),"ShaderNodeTexNoise")"""
    return _tree(source).nodes.new(type)


def findNode(source, type):
    """Return unique Node by Blender identifier. Fail if missing or ambiguous. | shader=findNode(material(),"ShaderNodeBsdfPrincipled")"""
    matches = [n for n in _tree(source).nodes if n.bl_idname == type]
    if len(matches)!=1:
        raise ValueError(f'{type}: expected one node, found {len(matches)}')
    return matches[0]


def _socket(sockets, name):
    candidates = [s for s in sockets if s.identifier == name] or [s for s in sockets if s.name == name]
    if len(candidates)!=1:
        raise ValueError(f'Missing or ambiguous socket: {name}')
    return candidates[0]


def setInput(n, name, value):
    """Set unlinked input default by identifier or name. Return Node. | setInput(node(material(),"ShaderNodeTexNoise"),"Scale",18)"""
    socket = _socket(n.inputs,name)
    if socket.is_linked:
        raise ValueError(f'{n.name}.{name} already linked')
    socket.default_value = value
    return n


def link(src, output, dst, input):
    """Connect sockets by identifier or name in one tree. Refuse occupied inputs. Return NodeLink. | m=material()
link(node(m,"ShaderNodeTexNoise"),"Fac",findNode(m,"ShaderNodeBsdfPrincipled"),"Roughness")"""
    socket = _socket(dst.inputs,input)
    if src.id_data != dst.id_data or socket.is_linked:
        raise ValueError(f'Cross-tree or occupied input: {dst.name}.{input}')
    return src.id_data.links.new(_socket(src.outputs,output),socket)


# Category: geometry
def mesh(vertices, faces=(), edges=(), name='Mesh'):
    """Link and return native mesh Object from local XYZ BU and zero-based index tuples in current collection. Supply valid topology. | o=mesh([(0,0,0),(1,0,0),(0,1,0)],faces:[(0,1,2)])"""
    data = _b.data.meshes.new(name)
    data.from_pydata(vertices,edges,faces)
    data.update()
    o = _b.data.objects.new(name,data)
    _b.context.collection.objects.link(o)
    return o


def box(width, depth, height):
    """Link centered XYZ box in BU with unit scale. Return Object. | o=box(4m,2m,85cm)"""
    return mesh([(x*width/2,y*depth/2,z*height/2) for z in (-1,1) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))],
                [(3,2,1,0),(4,5,6,7)] + [(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)],name='Box')


def plane(width, depth):
    """Link centered XY quad in BU without UVs. Return Object. | o=plane(2m,3m)"""
    return mesh([(x*width/2,y*depth/2,0) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))],[(0,1,2,3)],name='Plane')


def cylinder(radius, depth, vertices=32):
    """Add active Z cylinder at origin in BU. Return Object. | o=cylinder(3cm,8cm)"""
    _b.ops.mesh.primitive_cylinder_add(vertices=vertices,radius=radius,depth=depth,location=(0,0,0))
    return _b.context.object


def modifier(obj, type, **properties):
    """Append native modifier by type with explicit properties. Return modifier. | m=modifier(box(1,1,1),"BEVEL",width:2cm)"""
    m = obj.modifiers.new(type,type)
    try:
        for k,v in properties.items():
            setattr(m,k,v)
    except Exception:
        obj.modifiers.remove(m)
        raise
    return m


def bevel(obj, width, segments=3):
    """Append bevel in local BU. Return modifier. | bevel(box(1,1,1),2cm)"""
    return modifier(obj,'BEVEL',width=width,segments=segments)


def solidify(obj, thickness):
    """Append solidify in local BU. Return modifier. | solidify(plane(1,1),5mm)"""
    return modifier(obj,'SOLIDIFY',thickness=thickness)


def boolean(obj, cutter, operation='DIFFERENCE'):
    """Append Boolean modifier without hiding cutter. Return modifier. | boolean(box(1,1,1),sphere(.6))"""
    return modifier(obj,'BOOLEAN',object=cutter,operation=operation)


def smooth(obj):
    """Enable face smoothing on single-user Mesh. Return Object. | smooth(cylinder(1,2))"""
    if obj.data.users != 1:
        raise ValueError('Shared mesh')
    for face in obj.data.polygons:
        face.use_smooth = True
    return obj


# Category: scene
def missingAssets():
    """Return missing external paths from Blender file path map, excluding packed files. No sequence or UDIM expansion. | paths=missingAssets()"""
    return sorted({p for p in _b.utils.blend_paths(absolute=True,packed=False) if p and not _os.path.exists(p)})


# Category: lighting
def environment(path, strength=1, rotation=0):
    """Assign a new HDRI World, leaving previous world data intact. Rotation around Z in radians. Return World. | world=environment("studio.exr",rotation:35deg)"""
    image = _b.data.images.load(_os.path.abspath(path),check_existing=False)
    world = _b.data.worlds.new('Environment')
    if not world.node_tree:
        world.use_nodes = True
    coords = node(world,'ShaderNodeTexCoord')
    mapping = node(world,'ShaderNodeMapping')
    setInput(mapping,'Rotation',(0,0,rotation))
    texture = node(world,'ShaderNodeTexEnvironment')
    texture.image = image
    bg = findNode(world,'ShaderNodeBackground')
    setInput(bg,'Strength',strength)
    link(coords,'Generated',mapping,'Vector')
    link(mapping,'Vector',texture,'Vector')
    link(texture,'Color',bg,'Color')
    _b.context.scene.world = world
    return world


# Category: render
def _devices():
    prefs = _b.context.preferences.addons['cycles'].preferences
    types = [k for k,*_ in prefs.get_device_types(_b.context) if k != 'NONE']
    prefs.refresh_devices()
    return prefs, types


def device(backend):
    """Select CPU or available Cycles GPU backend for current session, enabling matching devices only. No preferences saved. Return None. | device("CPU")"""
    scene = _b.context.scene
    if backend == 'CPU':
        scene.cycles.device = 'CPU'
        return
    prefs, types = _devices()
    if backend not in types or not any(d.type == backend for d in prefs.devices):
        raise ValueError('Unavailable Cycles backend '+backend)
    prefs.compute_device_type = backend
    for d in prefs.devices:
        d.use = d.type == backend
    scene.cycles.device = 'GPU'
