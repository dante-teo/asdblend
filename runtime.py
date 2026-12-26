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
    if falloff < 0:
        raise ValueError('Need nonnegative falloff')
    _check_mask(obj,mask)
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
    return _apply_deltas(obj,changes,key)


def _check_mask(obj, mask, edit=True):
    if obj.type != 'MESH' or obj.mode != 'OBJECT' or (edit and obj.data.users != 1) or not mask:
        raise ValueError('Need nonempty mesh mask in object mode, edits require single-user data')
    size = len(obj.data.vertices)
    if any(not 0 <= i < size or not 0 <= w <= 1 for i,w in mask.items()):
        raise ValueError('Invalid index or weight')


def _apply_deltas(obj, changes, key):
    mesh = obj.data
    verts = mesh.vertices
    if key is not None and (not isinstance(key, str) or not key.strip()):
        raise ValueError('Expected a nonblank shape key name')
    if mesh.shape_keys and (key is None or not mesh.shape_keys.use_relative or key in mesh.shape_keys.key_blocks):
        raise ValueError('Use a fresh key name with relative shape keys')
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


def _mesh_parts(obj, evaluated, recursive):
    deps = _b.context.evaluated_depsgraph_get()
    for part in [obj] + (children(obj, True) if recursive else []):
        if part.type not in {'MESH','CURVE','SURFACE','FONT','META'}:
            continue
        source = part.evaluated_get(deps) if evaluated else part
        data = source.to_mesh()
        try:
            if data and data.vertices:
                yield source.matrix_world, data.vertices
        finally:
            source.to_mesh_clear()


def _coords(verts):
    import numpy as np
    coords = np.empty(len(verts)*3,dtype=np.float32)
    verts.foreach_get('co',coords)
    return coords.reshape(-1,3)


def _measure(obj, evaluated, recursive, transform=None, camera=None):
    import numpy as np
    if camera:
        frame = camera.data.view_frame(scene=_b.context.scene)
        lo,hi = _extents(frame)
        transform = camera.matrix_world.normalized().inverted()
    lower,upper = np.full(3,np.inf),np.full(3,-np.inf)
    for world,verts in _mesh_parts(obj,evaluated,recursive):
        matrix = np.asarray(transform @ world if transform is not None else world,dtype=np.float64)
        coords = _coords(verts)
        # Bound the temporary float64 working set for dense evaluated meshes.
        for i in range(0,len(verts),65536):
            p = matrix[:3,:3] @ coords[i:i+65536].T + matrix[:3,3,None]
            if camera:
                p[2] *= -1
                if p[2].min()<=0:
                    raise ValueError('Geometry crosses or lies behind camera plane')
                if camera.data.type=='PERSP':
                    p[:2] *= -lo.z/p[2]
                p[0] = (p[0]-lo.x)/(hi.x-lo.x)
                p[1] = (p[1]-lo.y)/(hi.y-lo.y)
            lower = np.minimum(lower,p.min(axis=1))
            upper = np.maximum(upper,p.max(axis=1))
    if lower[0]==np.inf:
        raise ValueError('No geometry to measure')
    return _Bounds(_Vector(lower),_Vector(upper))


def _vertices(obj, evaluated, recursive):
    for world,verts in _mesh_parts(obj,evaluated,recursive):
        for v in verts:
            yield world @ v.co


def bbox(obj, space='world', evaluated=True, recursive=False):
    """Return axis-aligned min/max Vectors in BU from mesh-convertible vertices, optionally including descendants. Local uses root axes. Linear scan, no instances. | b=bbox(lookup("Cube"))"""
    if space not in ('world','local'):
        raise ValueError(space)
    inv = None
    if space == 'local':
        deps = _b.context.evaluated_depsgraph_get()
        inv = (obj.evaluated_get(deps) if evaluated else obj).matrix_world.inverted()
    return _measure(obj,evaluated,recursive,transform=inv)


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
    if cam.data.type not in ('PERSP','ORTHO'):
        raise ValueError('Expected perspective or orthographic camera')
    _b.context.view_layer.update()
    return _measure(obj,True,recursive,camera=cam)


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


# Category: geometry
def _xyz(p):
    v = _Vector(p)
    if len(v) != 3 or not all(map(_math.isfinite, v)):
        raise ValueError('Expected a finite XYZ point')
    return v


def grid(columns, rows, sample, wrap=False, name='Grid'):
    """Link a quad mesh from sample(u,v) on [0,1]². Counts are vertices per row and column. wrap joins the last column back to u=0. Return Object. | fn wave(u,v) { return (u,v,u*v) }
o=grid(16,12,wave)"""
    if columns < (3 if wrap else 2) or rows < 2:
        raise ValueError('Need at least two rows and two columns (three when wrapped)')
    steps = columns if wrap else columns-1
    points = [_xyz(sample(x/steps,y/(rows-1))) for y in range(rows) for x in range(columns)]
    return mesh(points,_quads(columns,rows,wrap),name=name)


def _quads(n, rows, wrap):
    faces = []
    for j in range(rows-1):
        for i in range(n if wrap else n-1):
            a, b = j*n+i, j*n+(i+1)%n
            faces.append((a,b,b+n,a+n))
    return faces


def loft(sections, resolution=32, caps=True, name='Loft'):
    """Join ascending elliptical rings (z,rx,ry) or (x,y,z,rx,ry) in local BU with quads and optional end caps. Return mesh Object. | head=loft([(0,.4,.3),(.6,.6,.5),(1,.2,.2)],resolution:48)"""
    points = []
    prev = -_math.inf
    levels = list(sections)
    if resolution < 3 or len(levels) < 2:
        raise ValueError('Need two sections and at least three vertices per ring')
    for row in levels:
        x,y,z,rx,ry = (0,0,*row) if len(row) == 3 else row
        if not all(map(_math.isfinite,(x,y,z,rx,ry))) or min(rx,ry) <= 0 or z <= prev:
            raise ValueError('Expected increasing finite z and positive radii')
        prev = z
        for i in range(resolution):
            a = _math.tau*i/resolution
            points.append((x+rx*_math.cos(a),y+ry*_math.sin(a),z))
    faces = _quads(resolution,len(levels),True)
    if caps:
        faces += [tuple(reversed(range(resolution))),tuple(range(len(points)-resolution,len(points)))]
    return mesh(points,faces,name=name)


def ellipsoid(radii, center=(0,0,0), segments=32, name='Ellipsoid'):
    """Create unit-scale UV mesh Object at center with XYZ radii in BU. | eye=ellipsoid((12mm,11mm,12mm))"""
    radii, center = _xyz(radii), _xyz(center)
    if min(radii) <= 0 or type(segments) != int or segments < 3:
        raise ValueError('Expected positive radii and at least three segments')
    obj = sphere(1,segments)
    obj.name = name
    obj.location = center
    obj.data.transform(_Matrix.Diagonal((*radii,1)))
    obj.data.update()
    return obj


# Category: spatial
def near(obj, center, radius, falloff='smooth', space='local'):
    """Return a mask within a scalar or XYZ radius of center on base mesh vertices. Local or world BU. Smooth, linear or constant weights. | patch=near(lookup("Cube"),(1,1,1),.5)"""
    if obj.type != 'MESH' or space not in ('world','local') or falloff not in ('smooth',smooth,'linear','constant'):
        raise ValueError('Expected mesh, local/world space and smooth, linear or constant falloff')
    r = _xyz((radius,)*3 if isinstance(radius,(int,float)) else radius)
    center = _xyz(center)
    if min(r) <= 0:
        raise ValueError('Expected positive radius')
    _b.context.view_layer.update()
    import numpy as np
    p = _coords(obj.data.vertices).astype(np.float64)
    if space=='world':
        m = np.asarray(obj.matrix_world)
        p = p @ m[:3,:3].T + m[:3,3]
    t = 1 - np.linalg.norm((p-center)/r,axis=1)
    indices = np.flatnonzero(t>0)
    t = t[indices]
    weights = np.ones_like(t) if falloff=='constant' else t if falloff=='linear' else t*t*(3-2*t)
    return obj,dict(zip(indices.tolist(),weights.tolist()))


def deform(selection, offset, key=None):
    """Move selected vertices by weighted local XYZ BU or offset(position,normal) deltas. Optional fresh relative shape key. Return key or None. | deform(near(lookup("Cube"),(1,1,1),.5),(0,0,2cm),key:"Lift")"""
    obj, mask = selection
    _check_mask(obj,mask)
    verts = obj.data.vertices
    changes = [(i,_xyz(offset(verts[i].co.copy(),verts[i].normal.copy()) if callable(offset) else offset)*w) for i,w in mask.items()]
    return _apply_deltas(obj,changes,key)


def inflate(selection, amount, falloff=0, key=None):
    """Inflate a weighted mask along base normals by local BU. Optional radius as in displace, or smooth to ease mask weights. Return shape key or None. | o=sphere()
inflate(near(o,(0,0,1),.4),1cm,key:"Cap")"""
    if falloff is smooth or falloff == 'smooth':
        obj,mask = selection
        _check_mask(obj,mask)
        return displace((obj,{i:w*w*(3-2*w) for i,w in mask.items()}),amount,key=key)
    return displace(selection,amount,falloff,key)


def surfaceSampler(obj):
    """Snapshot evaluated mesh in world BU. Return a reusable ray function (origin,direction,distance) giving (point,normal,face,distance) or None on miss. | hit=surfaceSampler(lookup("Cube"))
p=hit((0,0,3),(0,0,-1))[0]"""
    from mathutils.bvhtree import BVHTree
    source = obj.evaluated_get(_b.context.evaluated_depsgraph_get())
    data = source.to_mesh()
    try:
        if not data or not data.polygons:
            raise ValueError('Need a surface')
        tree = BVHTree.FromPolygons([source.matrix_world @ v.co for v in data.vertices],
                                    [tuple(f.vertices) for f in data.polygons])
    finally:
        source.to_mesh_clear()
    def query(origin,direction=(0,0,-1),distance=1e30):
        ray = _xyz(direction)
        if not ray.length or not _math.isfinite(distance) or distance <= 0:
            raise ValueError('Expected nonzero direction and positive distance')
        result = tree.ray_cast(_xyz(origin),ray.normalized(),distance)
        return result if result[0] is not None else None
    return query


# Category: material
def paint(selection, name, color, base=(0,0,0,1)):
    """Blend linear RGBA color or color(localPosition) into a point FLOAT_COLOR attribute by mask weights. New attributes start at base. Return attribute. | o=sphere()
paint(near(o,(0,0,1),.4),"Blush",#ed877a)"""
    obj,mask = selection
    _check_mask(obj,mask)
    data = obj.data
    attr = data.attributes.get(name)
    if not name.strip() or (attr and (attr.domain != 'POINT' or attr.data_type != 'FLOAT_COLOR')):
        raise ValueError('Expected nonblank point FLOAT_COLOR name')
    def rgba(c):
        c = tuple(c)
        if len(c) != 4 or not all(map(_math.isfinite,c)):
            raise ValueError('Expected finite RGBA')
        return c
    values = [(i,w,rgba(color(data.vertices[i].co.copy()) if callable(color) else color)) for i,w in mask.items()]
    if not attr:
        initial = rgba(base)
        attr = data.color_attributes.new(name=name,type='FLOAT_COLOR',domain='POINT')
        attr.data.foreach_set('color',initial*len(data.vertices))
    for i,w,c in values:
        value = attr.data[i]
        value.color = [a+(b-a)*w for a,b in zip(value.color,c)]
    data.update()
    return attr


def procedural(base=(.8,.8,.8,1), tint=None, scale=20, bump=0, rough=.5, sss=0, attribute=None, name='Procedural'):
    """Principled Material with optional painted color attribute instead of base, noise tint and micro-bump distance in BU. Scale uses generated coordinates. | m=procedural(#c87c64,#edaa89,scale:90,bump:.2mm,sss:.12)"""
    if not all(map(_math.isfinite,(scale,bump))) or scale <= 0 or bump < 0:
        raise ValueError('Need positive noise scale and nonnegative bump')
    if isinstance(base,_b.types.Image):
        raise ValueError('Use linear RGBA base or a painted attribute')
    mat = material(base=base,rough=rough,sss=sss)
    mat.name = name
    shader = findNode(mat,'ShaderNodeBsdfPrincipled')
    color = None
    if attribute:
        color = node(mat,'ShaderNodeVertexColor')
        color.layer_name = attribute
        color.location = (-760,420)
    if tint is not None or bump:
        noise = setInput(node(mat,'ShaderNodeTexNoise'),'Scale',scale)
        noise.location = (-760,100)
    if tint is not None:
        mix = node(mat,'ShaderNodeMixRGB')
        mix.location = (-480,400)
        setInput(mix,'Color2',tint)
        link(noise,'Fac',mix,'Fac')
        if color:
            link(color,'Color',mix,'Color1')
        else:
            setInput(mix,'Color1',base)
        color = mix
    if color:
        link(color,'Color',shader,'Base Color')
    if bump:
        detail = setInput(node(mat,'ShaderNodeBump'),'Distance',bump)
        detail.location = (-480,30)
        link(noise,'Fac',detail,'Height')
        link(detail,'Normal',shader,'Normal')
    return mat

# Category: grooming
_Root = _namedtuple('Root','position normal')


def scatter(surface, count, seed=0):
    """Sample seeded world-space (position,normal) roots by triangle area. Object uses evaluated mesh. Weighted selection uses linearly interpolated density on the base mesh. | roots=scatter(sphere(),100,seed:7)"""
    from random import Random
    from itertools import accumulate
    from bisect import bisect_right
    if type(count) != int or count < 1:
        raise ValueError('Expected positive integer count')
    rng = Random(seed)
    _b.context.view_layer.update()
    if isinstance(surface,_b.types.Object):
        obj = surface.evaluated_get(_b.context.evaluated_depsgraph_get())
        mask = None
    else:
        obj,mask = surface
        _check_mask(obj,mask,edit=False)
    if obj.type != 'MESH':
        raise ValueError('Need a mesh')
    data = obj.data
    data.calc_loop_triangles()
    points = [obj.matrix_world @ v.co for v in data.vertices]
    cells, masses = [], []
    for tri in data.loop_triangles:
        ids = tri.vertices
        weights = [mask.get(i,0) for i in ids] if mask is not None else (1,1,1)
        if not sum(weights):
            continue
        a,b,c = [points[i] for i in ids]
        normal = (b-a).cross(c-a)
        mass = normal.length * sum(weights)
        if mass:
            cells.append((a,b,c,normal.normalized(),weights))
            masses.append(mass)
    if not cells:
        raise ValueError('No nonzero surface area under mask')
    totals = list(accumulate(masses))
    roots = []
    for _ in range(count):
        a,b,c,n,w = cells[min(len(cells)-1,bisect_right(totals,rng.random()*totals[-1]))]
        # Linear density is a mixture of three Dirichlet(2,1,1) permutations.
        k = rng.choices(range(3),weights=w)[0]
        weights = [rng.expovariate(1.) for i in range(3)]
        weights[k] += rng.expovariate(1.)
        p = (a*weights[0]+b*weights[1]+c*weights[2])/sum(weights)
        roots.append(_Root(p,n.copy()))
    return roots


def strands(paths, radius=.001, taper=0, name='Strands', material=None):
    """Batch XYZ paths into one 3D POLY curve Object. Optional fourth value per point multiplies radius in BU. Taper 0 is constant, 1 ends at zero. | hair=strands([[(0,0,0),(0,0,.2)]],radius:.1mm,taper:.9)"""
    if not _math.isfinite(radius) or radius <= 0 or not 0 <= taper <= 1:
        raise ValueError('Expected positive radius and taper in [0,1]')
    data = _b.data.curves.new(name,'CURVE')
    try:
        data.dimensions = '3D'
        data.bevel_depth = radius
        data.bevel_resolution = 0
        if material is not None:
            data.materials.append(material)
        for path in paths:
            points = list(path)
            if len(points) < 2:
                raise ValueError('Expected two or more points in each path')
            spline = data.splines.new('POLY')
            spline.points.add(len(points)-1)
            for i,(p,co) in enumerate(zip(spline.points,points)):
                x,y,z,w = (*co,1) if len(co) == 3 else co
                if w < 0 or not all(map(_math.isfinite,(x,y,z,w))):
                    raise ValueError('Expected finite XYZ and nonnegative radius multiplier')
                p.co = (x,y,z,1)
                p.radius = w*(1-taper*i/(len(points)-1))
        if not data.splines:
            raise ValueError('No strands')
    except Exception:
        _b.data.curves.remove(data)
        raise
    obj = _b.data.objects.new(name,data)
    _b.context.collection.objects.link(obj)
    return obj


def groom(roots, guides=None, length=.1, radius=.001, taper=.9, variation=0, seed=0, name='Groom', material=None):
    """Grow scatter roots along normals by length BU or follow nearest world XYZ guide path at its own length. Seeded fractional length variation. Return one tapered curve Object. | hair=groom(scatter(sphere(),120),length:3cm,variation:.2,seed:5)"""
    from random import Random
    if not _math.isfinite(length) or length <= 0 or not 0 <= variation < 1:
        raise ValueError('Need positive length and variation in [0,1)')
    rng = Random(seed)
    if guides is not None:
        guides = [[_xyz(p) for p in line] for line in guides]
        if not guides or any(len(line) < 2 for line in guides):
            raise ValueError('Need guides with at least two points each')
        tree = _Tree(len(guides))
        for i,line in enumerate(guides):
            tree.insert(line[0],i)
        tree.balance()
    def paths():
        for point,normal in roots:
            point = _xyz(point)
            factor = rng.uniform(1-variation,1+variation)
            if guides is None:
                yield (point,point+_xyz(normal).normalized()*(length*factor))
            else:
                guide = guides[tree.find(point)[1]]
                yield [point+(p-guide[0])*factor for p in guide]
    return strands(paths(),radius,taper,name,material)

# Category: camera
def _pixels(size):
    if size is None:
        r = _b.context.scene.render
        size = (r.resolution_x*r.resolution_percentage//100,r.resolution_y*r.resolution_percentage//100)
    w,h = size
    if w <= 0 or h <= 0:
        raise ValueError('Expected positive pixel size')
    return w,h


def landmarks(cam, points, size=None):
    """Project world XYZ points or Object origins to top-left pixel coordinates at current framing. Optional (width,height) scales coordinates only. | xy=landmarks(lookup("Camera"),[lookup("Cube")])"""
    from bpy_extras.object_utils import world_to_camera_view
    _b.context.view_layer.update()
    if cam.type != 'CAMERA' or cam.data.type not in ('PERSP','ORTHO'):
        raise ValueError('Expected perspective or orthographic camera')
    w,h = _pixels(size)
    out = []
    for p in points:
        v = world_to_camera_view(_b.context.scene,cam,_point(p))
        if v.z <= 0:
            raise ValueError('Landmark behind camera')
        out.append((v.x*w,(1-v.y)*h))
    return out


def alignCamera(cam, points, pixels, size=None):
    """Fit lens or orthographic scale and XY shift by least squares to top-left reference pixels. Fixed pose, single-user camera. Return RMS error in pixels. | error=alignCamera(lookup("Camera"),[(-1,0,0),(1,0,0)],[(80,90),(200,90)],size:(320,180))"""
    import numpy as np
    points = list(points)
    target = np.asarray(pixels,dtype=float)
    if len(points) < 2 or target.shape != (len(points),2) or not np.isfinite(target).all():
        raise ValueError('Need at least two matching finite pixel pairs')
    src = np.asarray(landmarks(cam,points,size))
    data = cam.data
    if data.users != 1 or data.library or data.animation_data:
        raise ValueError('Need a local single-user camera without animated data')
    delta = src-src.mean(axis=0)
    norm = (delta*delta).sum()
    if norm < 1e-10:
        raise ValueError('Coincident projected landmarks')
    factor = (delta*(target-target.mean(axis=0))).sum()/norm
    if factor <= 0:
        raise ValueError('Need positive fitted scale')
    attr = 'lens' if data.type == 'PERSP' else 'ortho_scale'
    initial = getattr(data,attr),data.shift_x,data.shift_y
    try:
        zoom = initial[0]*factor if attr == 'lens' else initial[0]/factor
        setattr(data,attr,zoom)
        if not _math.isclose(getattr(data,attr),zoom,rel_tol=1e-5):
            raise ValueError('Scale outside camera limits')
        data.shift_x = data.shift_y = 0
        origin = np.mean(landmarks(cam,points,size),axis=0)
        data.shift_x = data.shift_y = 1
        step = np.mean(landmarks(cam,points,size),axis=0)-origin
        shift = (target.mean(axis=0)-origin)/step
        data.shift_x,data.shift_y = shift
        if not np.allclose(shift,(data.shift_x,data.shift_y)):
            raise ValueError('Shift outside camera limits')
        fitted = np.asarray(landmarks(cam,points,size))
        ideal = delta*factor+target.mean(axis=0)
        if not np.allclose(fitted,ideal,rtol=0,atol=max(.001,max(_pixels(size))*1e-5)):
            raise ValueError('Camera precision insufficient for this fit')
        residual = fitted-target
        return float(np.sqrt((residual**2).sum()/len(points)))
    except Exception:
        setattr(data,attr,initial[0])
        data.shift_x,data.shift_y = initial[1:]
        raise


# Component ownership survives saving, re-opening and checkpoint rollback.
_registry = '_asdblend_components'
_owned = '_asdblend_id'


def _components():
    import json
    return json.loads(_b.context.scene.get(_registry,'{}'))


def _component_ids():
    for kind in ('objects','meshes','curves','materials','cameras','lights','armatures','metaballs','lattices','grease_pencils','hair_curves','pointclouds','node_groups','actions'):
        yield from getattr(_b.data,kind,())


def _dirty_components(entries, previous, targets, found):
    # Follow prerequisites when a block is requested. Only a rebuild
    # invalidates consumers, including those whose dependencies changed.
    deps = {name:inputs for name,inputs,_,_ in entries}
    consumers = {name:set() for name in deps}
    stale = set(targets)
    for name,inputs,digest,_ in entries:
        old = previous.get(name,{})
        for source in set(inputs).union(old.get('deps',())):
            if source in consumers:
                consumers[source].add(name)
        if digest!=old.get('digest') or any(t not in found for t in old.get('ids',{})):
            stale.add(name)

    pending = set(targets or deps)
    visited,dirty = set(),set()
    while pending:
        name = pending.pop()
        if name not in visited:
            visited.add(name)
            pending.update(deps[name])
        if name in stale and name not in dirty:
            dirty.add(name)
            stale.update(consumers[name])
            pending.update(consumers[name])
    for name,old in previous.items():
        if name not in deps and dirty.intersection(old['deps']):
            raise ValueError(f'Include dependent component {name} in this build')
    return dirty


def _replacement_ids(scene,previous,dirty,found):
    remove = set()
    for name in dirty:
        for token,label in previous.get(name,{}).get('ids',{}).items():
            matches = found.get(token,[])
            if len(matches)>1:
                raise ValueError(f'{name}: duplicate ownership of {label}')
            if matches:
                remove.add(matches[0])
    if remove:
        # Scene and ordinary collection membership are expected. Other
        # consumers (e.g. a constraint, parent or shared mesh) need the
        # declaring component in the same rebuild.
        allowed = remove | {scene,*scene.collection.children_recursive}
        for item,users in _b.data.user_map(subset=remove).items():
            external = users - allowed
            if external:
                user = next(iter(external))
                raise ValueError(f'{item.name} still used by {user.name}, include dependent or detach it')
    return remove


def _rebuild(entries, options):
    import json
    from uuid import uuid4
    scene = _b.context.scene
    previous = _components()
    targets = set(options.get('targets',()))
    names = {name for name,_,_,_ in entries}
    if not targets <= names:
        raise ValueError('Unknown component: '+', '.join(sorted(targets-names)))
    # Never infer ownership from an object's display name. A manual
    # duplicate can inherit its source's custom properties.
    found = {}
    for item in _component_ids():
        if not item.library and _owned in item:
            found.setdefault(item[_owned],[]).append(item)
    dirty = _dirty_components(entries,previous,targets,found)
    remove = _replacement_ids(scene,previous,dirty,found)
    if dirty and 'backup' in options:
        options['backup']()
    if remove:
        _b.data.batch_remove(ids=remove)
    built,kept,skipped = [],[],[]
    for name,deps,digest,build in entries:
        if name not in dirty:
            (kept if name in previous else skipped).append(name)
            continue
        before = {item.session_uid for item in _component_ids()}
        build()
        _b.context.view_layer.update()
        refs = {}
        for item in _component_ids():
            if item.library or item.session_uid in before:
                continue
            token = uuid4().hex
            item[_owned] = token
            refs[token] = item.name
        if not refs:
            raise ValueError(f'Component {name} must create new data')
        previous[name] = dict(deps=deps,digest=digest,ids=refs)
        built.append(name)
    if built:
        scene[_registry] = json.dumps(previous)
    return dict(built=built,kept=kept,skipped=skipped)
