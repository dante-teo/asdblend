import bpy as _b
import math as _math
import os as _os
from mathutils import Vector as _Vector
from mathutils.kdtree import KDTree as _Tree

srgb, linear, cycles = 'sRGB', 'Non-Color', 'CYCLES'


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


def curve(points, radius=.01):
    """Link POLY curve Object from XYZ triples with circular bevel radius in local BU. Return Object. | c=curve([(0,0,0),(1,0,1)])"""
    data = _b.data.curves.new('Path','CURVE')
    data.dimensions = '3D'
    data.bevel_depth = radius
    spline = data.splines.new('POLY')
    spline.points.add(len(points)-1)
    for p,co in zip(spline.points, points):
        p.co = (*co,1)
    obj = _b.data.objects.new('Path',data)
    _b.context.collection.objects.link(obj)
    return obj


def tex(path, space):
    """Load separate image with srgb or linear (Non-Color) interpretation. Return Image. | t=tex("base.png",srgb)"""
    image = _b.data.images.load(_os.path.abspath(path), check_existing=False)
    image.colorspace_settings.name = space
    return image


def material(base=(.8,.8,.8,1), rough=.5, sss=0, ior=1.5, normal=None, disp=None, scale=1):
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
    for name,value in [('Base Color',base),('Roughness',rough),('Subsurface Weight',sss),('IOR',ior)]:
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


def camera(at, target=(0,0,0), lens=50):
    """Add active perspective camera Object aimed from at toward target in world BU, lens in mm. Return Object. | cam=camera((0,-5,2))"""
    _b.ops.object.camera_add(location=at)
    cam = _b.context.object
    cam.rotation_euler = (_Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.lens = lens
    _b.context.scene.camera = cam
    return cam


def light(at, power=500):
    """Add point light at world XYZ in BU with power in watts. Return Object. | light((2,-2,3))"""
    _b.ops.object.light_add(type='POINT', location=at)
    obj = _b.context.object
    obj.data.energy = power
    return obj


def render(out, camera=None, samples=8, size=256, engine=cycles, overwrite=False):
    """Set scene camera Object if supplied, engine, Cycles samples and square pixel size. Write a new PNG. Explicit overwrite=True replaces the destination entry. Return None. | camera((0,-5,2))
render(out:"view.png")"""
    import tempfile
    import shutil
    if not out.lower().endswith('.png'):
        raise ValueError('Expected .png')
    path = _os.path.abspath(out)
    if overwrite is not True and _os.path.lexists(path):
        raise FileExistsError(path)
    s = _b.context.scene
    if camera is not None:
        s.camera = camera
    s.render.engine = engine
    s.cycles.samples = samples
    s.render.resolution_percentage = 100
    s.render.resolution_x = s.render.resolution_y = size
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
