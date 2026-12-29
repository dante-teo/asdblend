# A host may run standalone Python with input bindings in exec(code, env).
# New public helper names must not silently replace those inputs. Ordinary
# assignments in the script still follow Python's normal shadowing rules.
_host_inputs = {k:v for k,v in globals().items() if isinstance(k,str) and not k.startswith('_')}


from contextlib import contextmanager as _contextmanager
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


def preset(fn, /, *args, **defaults):
    """Return a callable with fixed leading arguments and overridable keyword defaults. Works with helpers and user functions. Values are captured by reference. | shelf=preset(box,90cm,30cm,2cm,parent:group("Rack"),bevel:2mm)
for z in range(4) { shelf(at:(0,0,z*35cm)) }"""
    from functools import partial
    return partial(fn,*args,**defaults)


def _asset_path(path):
    # An SVG import leaves only native curves. Record its source, as well
    # as images, fonts and sounds, while a portable project is being built.
    import sys
    path = _os.path.abspath(path)
    record = getattr(sys.modules.get('asdblend'),'_record_input',None)
    if record:
        record(path)
    return path


# Category: scene
def load(path):
    """Replace project from disk. Returns None. Reacquire all IDs. | load("base.blend")"""
    _b.ops.wm.open_mainfile(filepath=_asset_path(path))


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
def sphere(radius=1, segments=32, collection=None):
    """Add active UV sphere at origin in BU, integer segments. Return Object. | o = sphere(1,segments:16)"""
    with _creation_layer(collection):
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


def curve(points, radius=.01, closed=False, fill=False, extrude=0, profile=None, collection=None, *, name='Path', parent=None, at=(0,0,0), rotation=(0,0,0), material=None, bezier=False, resolution=None, bevelResolution=None, caps=False):
    """Editable POLY or auto-handle Bezier curve from local XYZ points, radius and extrusion in BU. Fill flattens Z. Optional profile overrides radius. Set path resolution, bevel resolution and end caps. Return Object. | cable=curve([(0,0,0),(.5,0,.2),(1,0,0)],radius:4mm,bezier:True,caps:True)"""
    target,place_object = _placement(parent,collection,at,rotation,material)
    if resolution is not None:
        _count(resolution,1)
    if bevelResolution is not None:
        _count(bevelResolution,0)
    points = [_xyz(p) for p in points]
    if not points:
        raise ValueError('Expected curve points')
    data = _b.data.curves.new(name,'CURVE')
    if resolution is not None:
        data.resolution_u = resolution
    if bevelResolution is not None:
        data.bevel_resolution = bevelResolution
    data.use_fill_caps = caps
    data.dimensions = '2D' if fill else '3D'
    if fill:
        data.fill_mode = 'BOTH'
    data.extrude = extrude
    if profile is not None:
        data.bevel_mode = 'OBJECT'
        data.bevel_object = profile
    data.bevel_depth = radius
    spline = data.splines.new('BEZIER' if bezier else 'POLY')
    spline.use_cyclic_u = closed or fill
    controls = spline.bezier_points if bezier else spline.points
    controls.add(len(points)-1)
    for p,(x,y,z) in zip(controls,points):
        co = (x,y,0 if fill else z)
        if bezier:
            p.co = co
            p.handle_left_type = p.handle_right_type = 'AUTO'
        else:
            p.co = (*co,1)
    obj = _b.data.objects.new(name,data)
    target.objects.link(obj)
    return place_object(obj)


# Category: material
def tex(path, space):
    """Load separate image with srgb or linear (Non-Color) interpretation. Return Image. | t=tex("base.png",srgb)"""
    image = _b.data.images.load(_asset_path(path), check_existing=False)
    image.colorspace_settings.name = space
    return image


def material(base=(.8,.8,.8,1), rough=.5, sss=0, ior=1.5, normal=None, disp=None, scale=1, metallic=0, coat=0, transmission=0, anisotropy=0, alpha=1):
    """New Principled Material. Linear RGBA base, scalar roughness, subsurface weight, IOR, transmission, anisotropy and separate opacity. Images accepted for base/rough, tangent normal and height disp (scale in BU, midpoint .5). | m=material(base:#884422)"""
    mat = _b.data.materials.new('Surface')
    if not mat.node_tree:
        mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    def image_socket(image):
        node = nodes.new('ShaderNodeTexImage')
        node.image = image
        return node.outputs[0]
    _surface_inputs(shader,base,rough,sss,ior,metallic,coat,transmission,anisotropy,alpha)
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
def camera(at, target=(0,0,0), lens=50, collection=None):
    """Add active perspective camera Object aimed from at toward target in world BU, lens in mm. Return Object. | cam=camera((0,-5,2))"""
    with _creation_layer(collection):
        _b.ops.object.camera_add(location=at)
    cam = _b.context.object
    cam.rotation_euler = (_Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.lens = lens
    _b.context.scene.camera = cam
    return cam


# Category: lighting
def light(at, power=500, type="POINT", color=None, size=None, target=None, collection=None):
    """Add active native light at world XYZ BU with Blender energy, optional linear color, area size BU and aim target. Return Object. | light((2,-2,3))"""
    with _creation_layer(collection):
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
@_contextmanager
def _settings(owner, **values):
    previous = {k:getattr(owner,k) for k in values}
    try:
        for k,v in values.items():
            setattr(owner,k,v)
        yield
    finally:
        for k,v in previous.items():
            setattr(owner,k,v)


@_contextmanager
def _camera_view(scene,cam):
    from contextlib import ExitStack
    # Blender reselects bound cameras at render time, overriding scene.camera.
    with ExitStack() as stack:
        for marker in scene.timeline_markers:
            if marker.camera:
                stack.enter_context(_settings(marker,camera=None))
        stack.enter_context(_settings(scene,camera=cam))
        yield


def _check_compositor(scene):
    # Extra File Output nodes can write to unrelated, pre-existing paths.
    if not scene.render.use_compositing:
        return
    seen = set()
    def check(tree):
        if not tree or tree in seen:
            return
        seen.add(tree)
        for n in tree.nodes:
            if n.type=='OUTPUT_FILE' and not n.mute:
                raise ValueError(f'Disable compositor File Output node {n.name} before rendering')
            if n.type=='GROUP':
                check(n.node_tree)
    if not hasattr(scene,'compositor_effects'):
        check(getattr(scene,'compositing_node_group',None))
    for effect in getattr(scene,'compositor_effects',()):
        if effect.enable_for_render:
            check(effect.node_group)


def _render_still(scene,cam,size,crop,path,samples=None,native=True,depth=8):
    from contextlib import ExitStack
    w,h = size
    x,y,width,height = crop
    # Blender truncates normalized borders to integral pixels. Stay inside
    # the intended pixel even for non-power-of-two dimensions.
    def border(value,axis):
        return min(1.,(value+.125)/axis) if value else 0.
    render = scene.render
    if native:
        _check_compositor(scene)
    with _camera_view(scene,cam), ExitStack() as stack:
        if not native:
            stack.enter_context(_settings(render,engine='CYCLES',use_compositing=False))
            stack.enter_context(_settings(scene.cycles,use_denoising=False,device='CPU'))
        if samples is not None:
            if render.engine!='CYCLES':
                raise ValueError('Sample override requires Cycles')
            stack.enter_context(_settings(scene.cycles,samples=samples,
                adaptive_min_samples=min(samples,scene.cycles.adaptive_min_samples)))
            if scene.cycles.samples!=samples:
                raise ValueError('Sample count outside Blender range')
        stack.enter_context(_settings(render,resolution_percentage=100,resolution_x=w,resolution_y=h,
            filepath=str(path),use_file_extension=True,use_border=(crop!=(0,0,w,h)),
            use_crop_to_border=True,border_min_x=border(x,w),border_max_x=border(x+width,w),
            border_min_y=border(h-y-height,h),border_max_y=border(h-y,h),
            use_sequencer=False,use_multiview=False,use_stamp=False))
        if (render.resolution_x,render.resolution_y)!=(w,h):
            raise ValueError('Size outside Blender resolution range')
        img = render.image_settings
        stack.enter_context(_settings(img,media_type='IMAGE',file_format='PNG',color_mode=img.color_mode if native else 'RGBA',
                                       color_depth=str(depth)))
        if 'FINISHED' not in _b.ops.render.render(write_still=True,scene=scene.name):
            raise RuntimeError('Render cancelled')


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


def _sha256(path):
    import hashlib
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def _render_inputs():
    from pathlib import Path
    # Hash each referenced file once, including linked libraries. Other
    # dependencies (drivers, sequences, simulation caches) need a revision.
    packed = _packed_strip_paths()
    paths = {p for p in _b.utils.blend_paths(absolute=True,packed=False) if _os.path.normpath(p) not in packed}
    if _b.data.filepath:
        paths.add(_b.data.filepath)
    return {str(path):_sha256(path) if path.is_file() else None
            for path in sorted({Path(p).absolute() for p in paths if p})}


def _png_ok(path,size,depth):
    import struct
    if path.stat().st_size<45:
        return False
    with path.open('rb') as stream:
        header = stream.read(25)
        stream.seek(-12,2)
        return (header[:16]==b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR' and
                struct.unpack('>IIB',header[16:])==(*size,depth) and
                stream.read()==b'\0\0\0\0IEND\xaeB`\x82')


def _batch_receipts(root,data):
    import hashlib
    digest = hashlib.sha256(data).hexdigest()
    return digest,root/('.frames-'+digest[:20])


def _batch_directory(root,config,resume):
    import json, tempfile
    data = json.dumps(config,sort_keys=True,allow_nan=False,indent=2).encode()
    manifest = root/'asdblend.json'
    if root.is_symlink():
        raise ValueError('Expected a real output directory')
    root.mkdir(parents=True,exist_ok=True)
    if manifest.is_symlink():
        raise ValueError('Unsafe batch manifest')
    if manifest.exists():
        if not resume:
            raise FileExistsError(f'Batch exists at {root}. Use resume with matching inputs')
        if manifest.read_bytes()!=data:
            raise ValueError('Render inputs or settings changed. Choose a new output directory')
    else:
        if any(root.iterdir()):
            raise FileExistsError(f'Expected an empty batch directory: {root}')
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            staged = _os.path.join(tmp,'manifest')
            with open(staged,'xb') as handle:
                handle.write(data)
            _os.link(staged,manifest)
    _,receipts = _batch_receipts(root,data)
    if receipts.is_symlink():
        raise ValueError('Unsafe frame cache directory')
    receipts.mkdir(exist_ok=True)
    return receipts


def _receipt(path):
    return not path.is_symlink() and path.is_file() and path.stat().st_size==0


def _check_frame(path,receipts,size,depth,name=None):
    # A staged movie frame can have a different name from its batch receipt.
    digest = _sha256(path)
    proof = receipts/((name or path.name)+'.'+digest)
    return digest,_receipt(proof) and _png_ok(path,size,depth)


def _batch_plan(root,receipts,schedule,size,depth,repair):
    # Check every selected destination before writing the first frame.
    todo,skipped = [],[]
    for number,time,index in schedule:
        path = root/f'{number:04d}.png'
        damaged = None
        if _os.path.lexists(path):
            if path.is_symlink() or not path.is_file():
                raise FileExistsError(f'Unsafe frame destination: {path}')
            digest,verified = _check_frame(path,receipts,size,depth)
            if verified:
                skipped.append(number)
                continue
            # A checksum proves content, not ownership of a replacement at
            # the same path. Only repair the inode we actually published.
            owner = receipts/(path.name+'.owner')
            original = path.lstat()
            if (not repair or owner.is_symlink() or not owner.is_file() or
                    not _os.path.samestat(original,owner.lstat())):
                raise FileExistsError(f'Unverified frame {path}. Preserve it before retrying')
            damaged = (original,digest)
        todo.append((number,time,index,path,damaged))
    return todo,skipped


def _publish_frame(staged,path,receipts,size,depth,damaged):
    from uuid import uuid4
    if not _png_ok(staged,size,depth):
        raise ValueError(f'Incomplete or unexpected PNG: {path}')
    proof = receipts/(path.name+'.'+_sha256(staged))
    if _os.path.lexists(proof) and not _receipt(proof):
        raise FileExistsError(f'Unsafe frame receipt: {proof}')
    owner = receipts/(path.name+'.owner')
    if _os.path.lexists(owner) and (owner.is_symlink() or not owner.is_file()):
        raise FileExistsError(f'Unsafe frame owner: {owner}')
    backup = None
    if damaged:
        original,digest = damaged
        if not _os.path.samestat(original,path.lstat()) or _sha256(path)!=digest:
            raise FileExistsError(f'Frame changed during repair: {path}')
        backup = path.with_name(path.name+'.damaged-'+uuid4().hex)
        _os.link(path,backup)
        if not all(_os.path.samestat(original,p.lstat()) for p in (path,backup)):
            raise FileExistsError(f'Frame changed during repair: {path}')
        path.unlink()
    elif _os.path.lexists(path):
        raise FileExistsError(f'Frame appeared during rendering: {path}')
    # Keep a hard link for identity even after the numbered path is
    # deleted. Stage it privately so replacement of an old link is atomic.
    identity = staged.with_suffix('.owner')
    _os.link(staged,identity)
    _os.replace(identity,owner)
    # Publish the receipt first so an interrupted render can be retried.
    created = not proof.exists()
    if created:
        proof.touch(exist_ok=False)
    try:
        _os.link(staged,path)
    except OSError:
        if created:
            proof.unlink()
        raise
    staged.unlink()
    return backup


def _source_frames(frames,start,source_fps,fps):
    step = source_fps/fps if fps is not None else 1
    return step,(start+(n-start)*step for n in frames)


def _batch_timing(scene,frames,fps):
    from fractions import Fraction
    render = scene.render
    start = scene.frame_start
    rate = render.fps/render.fps_base
    base = render.frame_map_old/render.frame_map_new
    step,times = _source_frames(frames,start,rate,fps)
    source = _times(times)
    # Sampling poses at subframes alone doesn't reproduce Cycles motion
    # blur at the new rate. Use Blender time remapping for the full shutter
    # interval, keeping the first output number aligned to the scene start.
    if step==1:
        return source,source,{}
    scale = step*base
    ratio = Fraction(scale).limit_denominator(900)
    if not 1<=ratio.numerator<=900 or not _math.isclose(float(ratio),scale,rel_tol=1e-7):
        raise ValueError('Frame-rate ratio cannot be represented by Blender time remapping (1..900)')
    offset = start/step-start
    output = _times([n+offset for n in frames])
    return source,output,dict(frame_map_old=ratio.numerator,frame_map_new=ratio.denominator)


def _batch_config(s,camera,size,samples,depth,fps,revision,remap):
    render = s.render
    markers = [(m.frame,m.camera.name) for m in s.timeline_markers if m.camera]
    return dict(format=1,blender=_b.app.version_string,build=_b.app.build_hash.decode(),
                  revision=revision,inputs=_render_inputs(),
                  scene=s.name,camera=camera.name if camera else None,engine=render.engine,
                  defaultCamera=s.camera.name if s.camera and not camera and not markers else None,
                  cameraMarkers=[] if camera else markers,remap=[render.frame_map_old,render.frame_map_new],
                  deliveryRemap=remap,
                  resolution=list(size),depth=depth,sourceFPS=render.fps/render.fps_base,fps=fps,start=s.frame_start,
                  pixelAspect=[render.pixel_aspect_x,render.pixel_aspect_y],
                  colorMode=render.image_settings.color_mode,transparent=render.film_transparent,
                  samples=samples if samples is not None else s.cycles.samples,
                  denoise=s.cycles.use_denoising,compositor=render.use_compositing,
                  device=s.cycles.device,view=s.view_settings.view_transform)


def _sample_overrides(scene,overrides):
    if overrides is None:
        return {}
    if not isinstance(overrides,dict):
        raise ValueError('Expected sample overrides by output frame')
    result = {}
    for n,value in overrides.items():
        if type(n)!=int:
            raise ValueError('Expected integer override frames')
        _times([n])
        if isinstance(value,dict) and set(value)=={'samples'}:
            value = value['samples']
        _count(value,1)
        if scene.render.engine!='CYCLES' or value>scene.cycles.bl_rna.properties['samples'].hard_max:
            raise ValueError('Need valid Cycles samples for overrides')
        result[n] = value
    return result


def renderBatch(out, frames, revision, scene=None, camera=None, size=None, samples=None, depth=16, fps=None, resume=False, repair=False, progress=None, overrides=None):
    """Render numbered PNGs in a dedicated directory with scene settings. Supply a revision string for in-memory edits and untracked assets. Size is (width,height) or native. Optional fps remaps time from scene start including the shutter interval. Set overrides to a mapping of output numbers to Cycles sample counts. Resume verified files. Repair backs up files damaged in place and rejects replacements. Return frame lists. | py { import bpy }
bpy.context.scene.render.engine=cycles
job=renderBatch("proofs",[1,2],"draft",size:(32,18),samples:1)"""
    from pathlib import Path
    from tempfile import TemporaryDirectory
    if not isinstance(revision,str) or not revision.strip():
        raise ValueError('Supply a nonblank render revision')
    if repair and not resume:
        raise ValueError('Repair requires resume')
    if depth not in (8,16) or type(depth)!=int:
        raise ValueError('Choose 8 or 16 bit PNG')
    if samples is not None:
        _count(samples,1)
    if fps is not None and (type(fps) not in (int,float) or not _math.isfinite(fps) or fps<=0):
        raise ValueError('Expected positive finite fps')
    frames = _times(frames)
    if any(type(n)!=int for n in frames):
        raise ValueError('Batch frame numbers must be integers. Use fps for subframes')
    root = Path(out).absolute()
    s, = _scene_list(scene)
    with _active_scene(s):
        render = s.render
        width,height = _pixels(size)
        for key,value in [('resolution_x',width),('resolution_y',height)]:
            prop = render.bl_rna.properties[key]
            if type(value)!=int or not prop.hard_min<=value<=prop.hard_max:
                raise ValueError('Expected valid integer output dimensions')
        if samples is not None and render.engine!='CYCLES':
            raise ValueError('Sample override requires Cycles')
        _check_compositor(s)
        if isinstance(camera,str):
            camera = s.objects[camera]
        if camera is not None and (camera.type!='CAMERA' or s.objects.get(camera.name)!=camera):
            raise ValueError('Expected a camera in the specified scene')
        times,indices,remap = _batch_timing(s,frames,fps)
        size = (width,height)
        config = _batch_config(s,camera,size,samples,depth,fps,revision,remap)
        per_frame = _sample_overrides(s,overrides)
        if per_frame:
            config['sampleOverrides'] = {str(f):v for f,v in per_frame.items()}
        receipts = _batch_directory(root,config,resume)
        todo,skipped = _batch_plan(root,receipts,zip(frames,times,indices),size,depth,repair)
        result = dict(output=str(root),rendered=[],skipped=skipped,backups=[],paused=False)
        if not todo:
            return result
        with _at_frames(s), TemporaryDirectory(dir=root) as folder:
            for number,time,index,path,damaged in todo:
                if (root/'PAUSE').exists():
                    result['paused'] = True
                    break
                # Camera markers are located in the source timeline.
                if config['cameraMarkers']:
                    _set_time(s,time)
                cam = camera or s.camera
                staged = Path(folder)/path.name
                with _settings(render,**remap):
                    _set_time(s,index)
                    if not cam or cam.type!='CAMERA':
                        raise ValueError(f'No active camera at {time}')
                    if progress:
                        progress(number,time,str(path))
                    _render_still(s,cam,(width,height),(0,0,width,height),staged,per_frame.get(number,samples),depth=depth)
                backup = _publish_frame(staged,path,receipts,size,depth,damaged)
                if backup:
                    result['backups'].append(str(backup))
                result['rendered'].append(number)
        return result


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


def mobility(obj, role=None):
    """Set an Object's STATIC, MOVABLE or DYNAMIC tag and return its effective role. Omit role to read. Dynamic or movable ancestors override static. Untagged defaults to UNCLASSIFIED. | mobility(lookup("Notebook"),"MOVABLE")"""
    key = 'asdblend_mobility'
    if role is not None:
        if role not in ('STATIC','MOVABLE','DYNAMIC'):
            raise ValueError('Expected STATIC, MOVABLE or DYNAMIC')
        obj[key] = role
    target = obj
    result = 'UNCLASSIFIED'
    while obj is not None:
        tag = obj.get(key)
        if tag == 'DYNAMIC':
            return tag
        if tag == 'MOVABLE' or (tag == 'STATIC' and obj == target):
            result = tag
        obj = obj.parent
    return result


def _motion_source(obj):
    while obj is not None:
        for owner in (obj,obj.data,getattr(obj.data,'shape_keys',None)):
            ad = getattr(owner,'animation_data',None)
            if ad and (ad.action or ad.drivers or ad.nla_tracks):
                return obj.name
        if obj.constraints or obj.rigid_body or any(
                m.type in ('ARMATURE','NODES','CLOTH','SOFT_BODY','FLUID','MESH_CACHE',
                           'MESH_SEQUENCE_CACHE','WAVE','BUILD') for m in obj.modifiers):
            return obj.name
        obj = obj.parent


def staticMeshes():
    """List active scene mesh Objects explicitly tagged STATIC themselves, excluding movable or dynamic branches, hide_render objects and common motion sources. No selection, join or bake. | walls=staticMeshes()"""
    return [o for o in _b.context.scene.objects if o.type=='MESH' and not o.hide_render
            and mobility(o)=='STATIC' and _motion_source(o) is None]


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
        if part.type not in {'MESH','CURVE','SURFACE','FONT','META','CURVES'}:
            continue
        source = part.evaluated_get(deps) if evaluated else part
        if part.type=='CURVES':
            if len(source.data.points):
                yield source.matrix_world, source.data.points
            continue
        data = source.to_mesh()
        try:
            if data and data.vertices:
                yield source.matrix_world, data.vertices
        finally:
            source.to_mesh_clear()


def _coords(verts):
    import numpy as np
    coords = np.empty(len(verts)*3,dtype=np.float32)
    verts.foreach_get('position' if len(verts) and isinstance(verts[0],_b.types.CurvePoint) else 'co',coords)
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
            yield world @ (v.position if isinstance(v,_b.types.CurvePoint) else v.co)


def bbox(obj, space='world', evaluated=True, recursive=False):
    """Return axis-aligned min/max Vectors in BU from mesh-convertible vertices and native hair control points (no radius), optionally including descendants. Local uses root axes. Linear scan, no instances. | b=bbox(lookup("Cube"))"""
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


def _editable(owner, slot):
    ad = owner.animation_data
    if ad and ad.action:
        a = ad.action
        users = a.users - int(a.use_fake_user)
        if users > 1 and slot is None:
            reason = f'shared action with {users} real users'
        elif len(a.layers) != 1:
            reason = f'expected one layer, found {len(a.layers)}'
        elif len(a.layers[0].strips) != 1:
            reason = f'expected one strip, found {len(a.layers[0].strips)}'
        elif not ad.action_slot:
            reason = 'no active action slot'
        elif ad.use_tweak_mode:
            reason = 'NLA tweak mode is active'
        elif slot is not None and slot not in (ad.action_slot,ad.action_slot.identifier):
            reason = 'requested slot is not the active slot'
        elif slot is not None and (ad.action_slot.users()!=[owner] or owner.user_of_id(a)!=1):
            reason = 'slot must have exactly one binding to this owner'
        else:
            return
        active = ad.action_slot.identifier if ad.action_slot else 'none'
        raise ValueError(f'Cannot edit action "{a.name}": {reason} '
                         f'(owner={owner.id_type}, slot={active})')
    if slot is not None:
        raise ValueError('Cannot select a slot without an active action')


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


def keys(owner, path, values, interpolation=None, slot=None):
    """Insert (frame,value) pairs on native ID RNA property, optionally .x/.y/.z component. Updates named keys only, leaves last value. Require a single-user action by default. For shared actions pass the unique active slot or its identifier. One layer and strip, no tweak mode. Return None. | keys(lookup("Cube"),"location.y",[(1,0),(20,1m)],interpolation:"LINEAR")"""
    _editable(owner,slot)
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


def clearKeys(owner, path, start=None, end=None, slot=None):
    """Remove matching keys in inclusive frame range. Omitted endpoints unbounded. Keep curves and other properties. Require a single-user action by default. For shared actions pass the unique active slot or its identifier. One layer and strip, no tweak mode. Return count. | n=clearKeys(lookup("Cube"),"location.y",1,20)"""
    _editable(owner,slot)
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


# Category: animation
def _scene_list(scenes):
    if scenes is None:
        return [_b.context.scene]
    if isinstance(scenes,(str,_b.types.Scene)):
        scenes = [scenes]
    result = [_b.data.scenes[s] if isinstance(s,str) else s for s in scenes]
    if not result or any(not isinstance(s,_b.types.Scene) for s in result) or len(set(result))!=len(result):
        raise ValueError('Expected one or more distinct scenes')
    return result


def _times(frames):
    limits = _b.context.scene.bl_rna.functions['frame_set'].parameters['frame']
    result = list(frames)
    if not result or any(type(f) not in (int,float) or not limits.hard_min<=f<=limits.hard_max for f in result):
        raise ValueError('Expected finite frame times inside Blender range')
    if len(set(result))!=len(result):
        raise ValueError('Expected distinct frame times')
    return result


def _current_frame(scene):
    # Use the scene timeline, before Blender applies render time remapping.
    return scene.frame_current+scene.frame_subframe


def _set_time(scene,frame):
    whole = _math.floor(frame)
    scene.frame_set(whole,subframe=frame-whole)


@_contextmanager
def _active_scene(scene):
    window = _b.context.window
    previous = window.scene
    if previous!=scene:
        window.scene = scene
    try:
        yield scene
    finally:
        if window.scene!=previous:
            window.scene = previous


@_contextmanager
def _at_frames(scene):
    current = _current_frame(scene)
    camera = scene.camera
    try:
        yield
    finally:
        _set_time(scene,current)
        scene.camera = camera


def sampleTimeline(frames, sample, scenes=None):
    """Evaluate sample(scene,frame) in each named or native scene at integer or fractional frames. Return scene/frame/value dictionaries in input order. Restore frame and active scene, re-evaluating animation. Return snapshots from the callback. | fn lens(s,f) { return s.camera.data.lens }
rows=sampleTimeline([1,1.5,2],lens)"""
    times = _times(frames)
    rows = []
    for scene in _scene_list(scenes):
        with _active_scene(scene), _at_frames(scene):
            for frame in times:
                _set_time(scene,frame)
                try:
                    rows.append(dict(scene=scene.name,frame=frame,value=sample(scene,frame)))
                except Exception as exc:
                    exc.add_note(f'In scene {scene.name} at frame {frame}')
                    raise
    return rows


def checkTimeline(frames, measure, minimum=None, maximum=None, scenes=None, name='value', raiseOnFail=True):
    """Check a finite scalar measure(scene,frame) against inclusive limits. Return sample count, extrema with scenes and frames, failure count and worst violation. Raise on failure unless disabled. | fn lens(s,f) { return s.camera.data.lens }
stats=checkTimeline([1,2],lens,minimum:1)"""
    if (minimum is None and maximum is None or
        any(not _math.isfinite(v) for v in (minimum,maximum) if v is not None) or
        minimum is not None and maximum is not None and minimum>maximum):
        raise ValueError('Supply ordered finite lower and/or upper limits')
    rows = sampleTimeline(frames,measure,scenes)
    worst,failures = None,0
    for row in rows:
        value = row['value'] = float(row['value'])
        if not _math.isfinite(value):
            raise ValueError(f"Non-finite {name} in {row['scene']} at frame {row['frame']}")
        error = max(minimum-value if minimum is not None else 0,value-maximum if maximum is not None else 0)
        if error>0:
            failures += 1
            if worst is None or error>worst['error']:
                worst = dict(row,error=error)
    if failures and raiseOnFail:
        raise ValueError(f"{name} outside [{minimum}, {maximum}] in {worst['scene']} at frame {worst['frame']}: {worst['value']}")
    key = lambda row:row['value']
    return dict(passed=not failures,samples=len(rows),minimum=min(rows,key=key),maximum=max(rows,key=key),
                failures=failures,worst=worst)


def _subject(subject,scene,frame):
    value = subject(scene,frame) if callable(subject) else subject
    if isinstance(value,str):
        return scene.objects[value]
    if isinstance(value,_b.types.Object) and scene.objects.get(value.name)!=value:
        raise ValueError(f'{value.name} is not in {scene.name}')
    return value


def checkContact(a, b, frames, tolerance=.001, scenes=None, raiseOnFail=True):
    """Check world distance in BU between two object origins, names, XYZ points or callbacks (scene,frame) returning any of these. Return checkTimeline report. | gap=checkContact("Cube",(0,0,0),[1,1.5])"""
    if tolerance<0:
        raise ValueError('Expected nonnegative tolerance')
    def distance(s,f):
        p,q = (_xyz(_point(_subject(x,s,f))) for x in (a,b))
        return (p-q).length
    return checkTimeline(frames,distance,maximum=tolerance,scenes=scenes,name='contact gap',raiseOnFail=raiseOnFail)


def checkFraming(obj, frames, margin=0, camera=None, scenes=None, recursive=False, raiseOnFail=True):
    """Check the tightest margin in output pixels over evaluated vertices or hair control points. Use object/camera names or Objects, default scene camera. No occlusion test. Return checkTimeline report. | margins=checkFraming("Cube",[1,2],margin:2)"""
    def clearance(s,f):
        cam = s.camera if camera is None else _subject(camera,s,f)
        if not cam or cam.type!='CAMERA':
            raise ValueError('Expected a camera')
        cam = cam.evaluated_get(_b.context.evaluated_depsgraph_get())
        lo,hi = screenBounds(cam,_subject(obj,s,f),recursive)
        w,h = _pixels(None)
        return min(lo.x*w,(1-hi.x)*w,lo.y*h,(1-hi.y)*h)
    return checkTimeline(frames,clearance,minimum=margin,scenes=scenes,name='frame margin',raiseOnFail=raiseOnFail)


def _focus_distance(cam):
    dof = cam.data.dof
    target = dof.focus_object
    if target is None:
        return dof.focus_distance
    point = target.matrix_world.translation
    if dof.focus_subtarget and target.pose:
        bone = target.pose.bones.get(dof.focus_subtarget)
        if bone:
            point = target.matrix_world @ bone.head
    # Blender focuses on a plane perpendicular to the camera's optical axis.
    axis = cam.matrix_world.col[2].xyz.normalized()
    return abs((point-cam.matrix_world.translation).dot(axis))


def checkCamera(frames, scenes=None, maxMove=None, maxTurn=None, maxLens=None, maxFocus=None, raiseOnFail=True):
    """Check active camera continuity at ascending times. Report cuts and peak changes per frame in BU, radians, mm and DOF focus distance BU (evaluated object or bone depth, otherwise manual distance). Cuts and exceeded limits fail. | travel=checkCamera([1,1.5,2],maxTurn:5deg)"""
    from itertools import pairwise
    limits = dict(move=maxMove,turn=maxTurn,lens=maxLens,focus=maxFocus)
    times = _times(frames)
    if len(times)<2 or times!=sorted(times):
        raise ValueError('Expected at least two increasing frame times')
    if any(not _math.isfinite(v) or v<0 for v in limits.values() if v is not None):
        raise ValueError('Expected finite nonnegative camera limits')
    def pose_at(s,f):
        if not s.camera:
            raise ValueError('No active camera')
        cam = s.camera.evaluated_get(_b.context.evaluated_depsgraph_get())
        return (cam.name, cam.matrix_world.translation.copy(), cam.matrix_world.to_quaternion(),
                cam.data.lens, _focus_distance(cam))
    rows = sampleTimeline(times,pose_at,scenes)
    peaks,cuts = {},[]
    for prev,row in pairwise(rows):
        if prev['scene']!=row['scene']:
            continue
        a,p,r,l,d = prev['value']
        b,q,t,m,e = row['value']
        where = dict(scene=row['scene'],start=prev['frame'],frame=row['frame'])
        if a!=b:
            cuts.append(dict(where,previous=a,camera=b))
        # atan2 retains small turns that round to zero in acos(w).
        delta = r.rotation_difference(t)
        angle = 2*_math.atan2(_math.hypot(delta.x,delta.y,delta.z),abs(delta.w))
        changes = dict(move=(q-p).length,turn=angle,lens=abs(l-m),focus=abs(d-e))
        elapsed = row['frame']-prev['frame']
        for key,change in changes.items():
            value = change/elapsed
            if not _math.isfinite(value):
                raise ValueError(f'Non-finite camera {key} at {where}')
            if key not in peaks or peaks[key]['value']<value:
                peaks[key] = dict(where,value=value)
    exceeded = [k for k,v in limits.items() if v is not None and peaks[k]['value']>v]
    if raiseOnFail and (cuts or exceeded):
        if cuts:
            raise ValueError(f'Camera cut at {cuts[0]}')
        key = exceeded[0]
        raise ValueError(f'Camera {key} exceeds {limits[key]} at {peaks[key]}')
    return dict(passed=not cuts and not exceeded,samples=len(rows),cuts=cuts,peaks=peaks,exceeded=exceeded)


# Category: animation
def _marker(scene,name):
    if not isinstance(name,str) or not name.strip() or '\0' in name or len(name.encode())>63:
        raise ValueError('Expected a nonblank marker name of at most 63 bytes')
    matches = [m for m in scene.timeline_markers if m.name==name]
    if len(matches)>1 or matches and matches[0].camera:
        raise ValueError('Ambiguous or camera-bound marker: '+name)
    return matches[0] if matches else None


def beat(name, frame=None, scene=None):
    """Set or read a unique ordinary timeline marker in a scene. Return its integer frame for relative timing. Refuse camera markers. | end=beat("Landing",24)
keys(lookup("Cube"),"location.z",[(end-6,1),(end,0)])"""
    s, = _scene_list(scene)
    marker = _marker(s,name)
    if frame is None:
        if marker is None:
            raise KeyError(name)
        return marker.frame
    if type(_times([frame])[0])!=int:
        raise ValueError('Expected an integer marker frame')
    if marker is None:
        marker = s.timeline_markers.new(name,frame=frame)
    else:
        marker.frame = frame
    return marker.frame


def _ordered(frames):
    times = _times(frames)
    if any(_frame32(b)-_frame32(a)<=.01 for a,b in zip(times,times[1:])):
        raise ValueError('Expected increasing times separated by more than .01 frame')
    return times


def _easing(ease,count):
    if isinstance(ease,str):
        ease = [ease]*count
    modes = []
    for spec in ease:
        mode,sep,direction = spec.upper().partition(':')
        if mode=='SMOOTH':
            mode = 'BEZIER'
        native = _b.types.Keyframe.bl_rna.properties
        if (mode not in native['interpolation'].enum_items.keys() or
            sep and (mode in ('BEZIER','CONSTANT','LINEAR') or direction not in ('IN','OUT','IN_OUT'))):
            raise ValueError('Unknown Blender easing '+spec)
        modes.append((mode,'EASE_'+direction if sep else 'AUTO'))
    if len(modes)!=count:
        raise ValueError('Expected one easing per segment')
    return modes


def _repeat_ease(ease,count):
    # Freeze one-shot iterators before preflight or writing any of the tracks.
    specs = ease if isinstance(ease,str) else tuple(ease)
    _easing(specs,count)
    return specs


def animate(owner, path, values, ease='BEZIER', slot=None):
    """Insert ordered (frame,value) pairs using Blender easing names, optionally with :IN, :OUT or :IN_OUT. Accept one name or a list per segment. Preserve unrelated keys and a preexisting final key's outgoing easing. Return owner. | animate(lookup("Cube"),"location.z",[(1,2),(12,0),(20,1)],ease:["CUBIC:IN","BACK:OUT"])"""
    values = list(values)
    times = _ordered(f for f,v in values)
    if len(times)<2:
        raise ValueError('Expected at least two keys')
    modes = _easing(ease,len(times)-1)
    keys(owner,path,values,slot=slot)
    prop,index = _property(owner,path)
    for curve in _channels(owner):
        if _matches_channel(curve,prop,index):
            for t,(mode,direction) in zip(times,modes):
                k = _inserted_key(curve.keyframe_points,_frame32(t))
                if k is None:
                    raise ValueError('Missing key on '+path)
                k.interpolation = mode
                k.easing = direction
            curve.update()
    return owner


def stagger(owners, path, values, delay=1, ease='BEZIER', variation=0, seed=0):
    """Repeat an animation on distinct IDs with a frame delay and seeded fractional amplitude variation around the first value. Return start times. | starts=stagger([sphere(),sphere()],"scale.z",[(1,1),(9,2)],delay:3,variation:.1)"""
    from random import Random
    owners,values = list(owners),list(values)
    if not owners or len(set(owners))!=len(owners) or not 0<=variation<=1:
        raise ValueError('Need distinct owners and variation in [0,1]')
    rng = Random(seed)
    rows = []
    for i,owner in enumerate(owners):
        _editable(owner,None)
        factor = 1+rng.uniform(-variation,variation)
        rows.append([(f+i*delay,mix(values[0][1],v,factor) if variation else v) for f,v in values])
        _ordered(f for f,v in rows[-1])
    ease = _repeat_ease(ease,len(values)-1)
    for owner,row in zip(owners,rows):
        animate(owner,path,row,ease)
    return [row[0][0] for row in rows]


def settle(start, end, value, amplitude, cycles=2, damping=5, step=1):
    """Return (frame,value) pairs for a damped sine about a scalar, starting and landing exactly at value. Use integer times, positive integer cycles and linear interpolation. | animate(lookup("Cube"),"location.z",settle(1,25,0,.2),ease:"LINEAR")"""
    _count(cycles,1)
    _count(step,1)
    if (type(start)!=int or type(end)!=int or end-start<4*cycles*step
        or damping<0 or not all(map(_math.isfinite,(value,amplitude,damping)))):
        raise ValueError('Need finite values, nonnegative damping and at least four intervals per cycle')
    _ordered([start,end])
    result = []
    for f in range(start,end,step):
        t = (f-start)/(end-start)
        result.append((f,value+amplitude*_math.exp(-damping*t)*_math.sin(_math.tau*cycles*t)))
    return result+[(end,value)]


def _group_slot(owner,owners):
    # Blender can bind object and camera-data animation to the same Action.
    # Only opt in when every user belongs to this edit and has its own slot.
    ad = owner.animation_data
    if ad and ad.action and ad.action.users-int(ad.action.use_fake_user)>1:
        users = [u for slot in ad.action.slots for u in slot.users()]
        if (len(users)==ad.action.users-int(ad.action.use_fake_user) and set(users)<=set(owners)
            and all(u.animation_data and u.animation_data.action==ad.action for u in users)):
            _editable(owner,ad.action_slot)
            return ad.action_slot
    _editable(owner,None)


def retime(owners, start, end, offset=0, scale=1, markers=(), scene=None):
    """Move keys in [start,end] by offset frames and scale time around start. Supply IDs or (ID,path) pairs, optionally named ordinary markers in one scene. Refuse collisions, reordered keys and actions shared outside the group. Return moved key and marker counts. | o=lookup("Cube")
animate(o,"location.z",[(1,0),(9,1)])
result=retime([o],1,9,offset:2,scale:1.5)"""
    s, = _scene_list(scene)
    if scale<=0 or start>end or not all(map(_math.isfinite,(scale,offset,start,end))):
        raise ValueError('Expected finite ordered range and positive scale')
    def at(t):
        return start+offset+(t-start)*scale
    changes,selected = [],set()
    owners = list(owners)
    group = [row[0] if isinstance(row,(list,tuple)) else row for row in owners]
    for item in owners:
        if isinstance(item,(list,tuple)):
            owner,path = item
            prop,index = _property(owner,path)
        else:
            owner,prop = item,None
        _group_slot(owner,group)
        for c in _channels(owner):
            if c in selected or prop is not None and not _matches_channel(c,prop,index):
                continue
            selected.add(c)
            if c.lock or c.sampled_points:
                raise ValueError('Cannot retime locked or sampled channels')
            times = [k.co.x for k in c.keyframe_points]
            targets = [at(t) if start<=t<=end else t for t in times]
            if times:
                _ordered(targets)
            changes.append((c,[(i,at(k.handle_left.x),targets[i],at(k.handle_right.x))
                               for i,k in enumerate(c.keyframe_points) if start<=times[i]<=end]))
    beats = {}
    for name in markers:
        m = _marker(s,name)
        if m is None or not start<=m.frame<=end:
            raise ValueError('Expected marker in retime range: '+name)
        f = _times([at(m.frame)])[0]
        if int(f)!=f:
            raise ValueError('Retime must leave markers at integer frames')
        beats[m] = int(f)
    for c,updates in changes:
        for i,left,t,right in updates:
            k = c.keyframe_points[i]
            k.co.x,k.handle_left.x,k.handle_right.x = t,left,right
        if updates:
            c.update()
    for m,f in beats.items():
        m.frame = f
    return dict(keys=sum(len(row) for c,row in changes),markers=len(beats))


# Category: camera
def _free_transform(obj):
    if (obj.parent or obj.constraints or obj.rotation_mode in ('QUATERNION','AXIS_ANGLE')
        or obj.delta_location.length or any(obj.delta_rotation_euler) or min(obj.scale)<=0
        or not obj.is_editable or _b.context.scene.objects.get(obj.name)!=obj):
        raise ValueError('Need a free, editable Euler object without delta transforms in the current scene')


def _shot_camera(cam):
    _free_transform(cam)
    if cam.type!='CAMERA' or cam.data.type!='PERSP' or cam.data.users!=1 or not cam.data.is_editable:
        raise ValueError('Expected a single-user perspective camera')
    for owner in (cam,cam.data):
        _group_slot(owner,(cam,cam.data))
        if owner.animation_data and (owner.animation_data.drivers or owner.animation_data.nla_tracks):
            raise ValueError('Use a camera without drivers or NLA tracks')


def _aim_rotation(delta,previous):
    forward = _direction(delta)
    q = delta.to_track_quat('-Z','Y')
    if previous is None:
        return q
    # Across the vertical pole the world-up solution changes by 180 degrees.
    # Use the closest roll to the transported previous camera, including at the pole.
    z,y = _Vector((0,0,-1)),_Vector((0,1,0))
    transported = (previous @ z).rotation_difference(forward) @ previous
    if abs(forward.z)>.999999:
        return transported
    if (transported @ y).dot(q @ y)<0:
        return q @ _Quaternion(z,_math.pi)
    return q


def _check_track_edges(owner,path,times):
    # clearKeys removes the closed interval. Blender may then reuse a key
    # just outside it when inserting the first or last replacement.
    start,end = _frame32(times[0]),_frame32(times[-1])
    prop,index = _property(owner,path)
    for curve in _channels(owner):
        if not _matches_channel(curve,prop,index):
            continue
        for key in curve.keyframe_points:
            t = key.co.x
            if 0<start-t<=.01 or 0<t-end<=.01:
                raise ValueError(f'{owner.name}.{path} key at {t:g} outside replacement range is too close to an endpoint')


def _check_bake_edges(cam,times,focus):
    _check_track_edges(cam,'rotation_euler',times)
    if focus is not None:
        _check_track_edges(cam.data,'dof.focus_distance',times)


def _replace_track(owner,path,rows,interpolation='BEZIER',group=()):
    slot = _group_slot(owner,group)
    clearKeys(owner,path,rows[0][0],rows[-1][0],slot=slot)
    if len(rows)==1:
        keys(owner,path,rows,interpolation=interpolation,slot=slot)
    else:
        animate(owner,path,rows,ease=interpolation,slot=slot)


def bakeCamera(cam, target, frames, focus='target'):
    """Replace aim and manual DOF keys in an increasing sample range on a free Euler perspective camera. Target and focus accept objects, names, XYZ or (scene,frame) callbacks. Focus defaults to aim, None preserves DOF. Reject nearby keys outside the replacement interval. Return camera. | c=lookup("Camera")
bakeCamera(c,lookup("Cube"),range(1,11))"""
    _shot_camera(cam)
    times = _ordered(frames)
    _check_bake_edges(cam,times,focus)
    return _bake_camera(cam,target,times,focus)


def _bake_camera(cam,target,times,focus):
    rotations,distances = [],[]
    scene = _b.context.scene
    prev = None
    with _at_frames(scene):
        for f in times:
            _set_time(scene,f)
            at = cam.matrix_world.translation
            aim = _xyz(_point(_subject(target,scene,f)))
            q = _aim_rotation(aim-at,prev)
            e = q.to_euler(cam.rotation_mode,rotations[-1][1]) if prev else q.to_euler(cam.rotation_mode)
            rotations.append((f,e))
            prev = q
            if focus is not None:
                if isinstance(focus,str) and focus=='target':
                    depth = (aim-at).length
                else:
                    depth = (_xyz(_point(_subject(focus,scene,f)))-at).dot(_direction(aim-at))
                if depth<=0:
                    raise ValueError(f'Focus must be in front of camera at frame {f}')
                distances.append((f,depth))
        _replace_track(cam,'rotation_euler',rotations,group=(cam,cam.data))
        if distances:
            cam.data.dof.focus_object = None
            cam.data.dof.use_dof = True
            _replace_track(cam.data,'dof.focus_distance',distances,group=(cam,cam.data))
    return cam


def cameraPath(cam, poses, focus='target', ease='BEZIER', step=1, constantSpeed=False, aim=None):
    """Key (integer frame, world XYZ, aim XYZ or moving subject, lens mm) poses. Bake aim and focus every step including endpoints. Optional arc-length travel ignores interior position times. Reject nearby keys outside the replacement interval. Return the editable aim Empty, reusable for revisions. | c=camera((0,-4,1))
goal=cameraPath(c,[(1,(0,-4,1),(0,0,0),45),(9,(1,-3,1),(0,0,1),50)])"""
    _shot_camera(cam)
    _count(step,1)
    poses = list(poses)
    if len(poses)<2:
        raise ValueError('Expected at least two poses')
    fs,positions,targets,lenses = zip(*poses,strict=True)
    times = _ordered(fs)
    ease = _repeat_ease(ease,len(times)-1)
    if any(type(f)!=int for f in times):
        raise ValueError('Use integer pose frames')
    limits = cam.data.bl_rna.properties['lens']
    if any(not limits.hard_min<=l<=limits.hard_max for l in lenses):
        raise ValueError('Lens outside Blender range')
    start,end = times[0],times[-1]
    samples = sorted(set(range(start,end,step))|set(times))
    positions = list(map(_xyz,positions))
    movement = list(zip(times,positions))
    if constantSpeed:
        travel = spline(positions)
        movement = [(f,travel((f-start)/(end-start))) for f in samples]
    scene = _b.context.scene
    if aim is not None:
        _free_transform(aim)
        _editable(aim,None)
        if aim.type!='EMPTY':
            raise ValueError('Expected a free aim Empty')
        _check_track_edges(aim,'location',times)
    _check_track_edges(cam,'location',times)
    _check_track_edges(cam.data,'lens',times)
    _check_bake_edges(cam,times,focus)
    dynamic = any(isinstance(t,(str,_b.types.Object)) or callable(t) for t in targets)
    if dynamic:
        from bisect import bisect_right
        def follow(s,f):
            i = min(len(times)-2,bisect_right(times,f)-1)
            a,b = (_xyz(_point(_subject(t,s,f))) for t in targets[i:i+2])
            return a.lerp(b,smoothstep(times[i],times[i+1],f))
        goals = [(r['frame'],r['value']) for r in sampleTimeline(samples,follow)]
    else:
        goals = list(zip(times,map(_xyz,targets)))
    if aim is None:
        aim = _b.data.objects.new(cam.name+' aim',None)
        scene.collection.objects.link(aim)
    with _at_frames(scene):
        _replace_track(cam,'location',movement,'LINEAR' if constantSpeed else ease,(cam,cam.data))
        _replace_track(cam.data,'lens',list(zip(times,lenses)),ease,(cam,cam.data))
        _replace_track(aim,'location',goals,'LINEAR' if dynamic else ease)
        _bake_camera(cam,aim,samples,focus)
    return aim


def composeCamera(cam, obj, anchor=(.5,.5), width=.8, recursive=False):
    """Translate a free perspective camera at fixed orientation and lens. Center evaluated projected bounds at normalized bottom-left anchor with given frame width fraction. Reject depth clipping. Return camera. | c=lookup("Camera")
composeCamera(c,lookup("Cube"),anchor:(.5,.6),width:.4)"""
    import numpy as np
    _b.context.view_layer.update()
    _free_transform(cam)
    x,y = anchor
    if (cam.type!='CAMERA' or cam.data.type!='PERSP' or not 0<width<=1 or not 0<=x<=1 or not 0<=y<=1):
        raise ValueError('Expected a perspective camera, normalized anchor and positive width up to 1')
    inv = cam.matrix_world.to_quaternion().inverted().to_matrix()
    points = []
    for world,verts in _mesh_parts(obj,True,recursive):
        mat = np.asarray(inv.to_4x4() @ world,dtype=np.float64)
        points.append(mat[:3,:3] @ _coords(verts).T+mat[:3,3,None])
    if not points:
        raise ValueError('Need geometry to compose')
    px,py,pz = np.concatenate(points,axis=1)
    lo,hi = _extents(cam.data.view_frame(scene=_b.context.scene))
    # At dolly position z each point bounds the allowed horizontal translation.
    # Equate the tightest two bounds to fill the requested width exactly.
    left,right = [(lo.x+t*(hi.x-lo.x))/-lo.z for t in (x-width/2,x+width/2)]
    low,high = (px+right*pz).max(),(px+left*pz).min()
    z = (low-high)/(right-left)
    depth = z-pz
    if not (depth.min()>=cam.data.clip_start and depth.max()<=cam.data.clip_end):
        raise ValueError('Requested composition exceeds camera clipping range')
    slope = (lo.y+y*(hi.y-lo.y))/-lo.z
    a,b = (py-slope*depth).min(),(py-slope*depth).max()
    for _ in range(40):
        mid = (a+b)*.5
        projected = (py-mid)/depth
        if projected.min()+projected.max()>2*slope:
            a = mid
        else:
            b = mid
    cam.location = inv.transposed() @ _Vector((low-right*z,(a+b)*.5,z))
    _b.context.view_layer.update()
    return cam


# Category: validation
def _camera_at(s,f,camera):
    cam = s.camera if camera is None else _subject(camera,s,f)
    if not cam or cam.type!='CAMERA' or cam.data.type not in ('PERSP','ORTHO'):
        raise ValueError('Expected a perspective or orthographic camera')
    return cam.evaluated_get(_b.context.evaluated_depsgraph_get())


def _observed(value,s,f):
    result = _subject(value,s,f)
    if isinstance(result,_b.types.Object) and not result.visible_get():
        raise ValueError('Target hidden in the current view layer: '+result.name)
    return result


def _triangle_surface(obj,recursive,visible=None,allow_hidden=False):
    from mathutils.bvhtree import BVHTree
    points,faces = [],[]
    deps = _b.context.evaluated_depsgraph_get()
    hidden = included = False
    for part in [obj]+(children(obj,True) if recursive else []):
        if part.type not in ('MESH','CURVE','SURFACE','FONT','META'):
            continue
        if (visible is not None and part not in visible) or not part.visible_get():
            hidden = True
            continue
        included = True
        source = part.evaluated_get(deps)
        data = source.to_mesh()
        try:
            if data and data.polygons:
                data.calc_loop_triangles()
                start = len(points)
                points.extend(source.matrix_world @ v.co for v in data.vertices)
                faces.extend(tuple(start+i for i in t.vertices) for t in data.loop_triangles if t.area>0)
        finally:
            source.to_mesh_clear()
    if allow_hidden and hidden and not included:
        return None
    if not faces:
        raise ValueError('No nondegenerate surface triangles on '+obj.name)
    return BVHTree.FromPolygons(points,faces,all_triangles=True),points,faces


def _surface_gap(a,b):
    from mathutils.geometry import intersect_line_line
    if len(a[2])>len(b[2]):
        a,b = b,a
    ta,va,fa = a
    tb,vb,fb = b
    if ta.overlap(tb):
        return 0.
    # Closest features on disjoint triangles are vertex-face or edge-edge.
    # Use only vertices referenced by faces, skipping loose guide geometry.
    best = min(tree.find_nearest(verts[i])[3] for tree,verts,faces in ((ta,vb,fb),(tb,va,fa))
               for i in {j for face in faces for j in face})
    if not best:
        return 0.
    def edges(face):
        i,j,k = face
        return ((i,j),(j,k),(k,i))
    seen = set()
    for face in fa:
        for i,j in edges(face):
            if (i,j) in seen:
                continue
            seen.add((i,j))
            seen.add((j,i))
            p,q = va[i],va[j]
            # Any closer edge must touch this midpoint sphere. Parallel and
            # endpoint solutions are already bounded by the vertex tests.
            for _,_,index,_ in tb.find_nearest_range((p+q)*.5,(p-q).length*.5+best):
                for k,l in edges(fb[index]):
                    r,t = vb[k],vb[l]
                    pair = intersect_line_line(p,q,r,t)
                    if pair:
                        x,y = pair
                        if (x-p).dot(x-q)<=0 and (y-r).dot(y-t)<=0:
                            best = min(best,(x-y).length)
    return best


def checkClearance(a, b, frames, minimum=.001, scenes=None, recursive=False, raiseOnFail=True):
    """Check minimum gap in BU between evaluated triangle surfaces. Intersections give zero. Does not classify containment, hair or instances. Prefer small collision proxies. Return checkTimeline report. | tool=move(box(.5,.5,.5),(2,0,0))
gap=checkClearance("Cube",tool,[1,2],minimum:.1)"""
    if not _math.isfinite(minimum) or minimum<=0:
        raise ValueError('Expected positive clearance')
    def gap(s,f):
        x,y = _observed(a,s,f),_observed(b,s,f)
        if x==y or recursive and (x in y.children_recursive or y in x.children_recursive):
            raise ValueError('Check distinct surfaces')
        return _surface_gap(_triangle_surface(x,recursive),_triangle_surface(y,recursive))
    return checkTimeline(frames,gap,minimum=minimum,scenes=scenes,name='clearance',raiseOnFail=raiseOnFail)


def _camera_objects(scene):
    # Viewport ray casts include render-disabled and shadow-only scenery.
    # A linked object may also occur in another enabled collection.
    visible,seen = set(),set()
    def visit(c):
        if c.hide_render or c in seen:
            return
        seen.add(c)
        visible.update(o for o in c.objects if not o.hide_render and
                       (scene.render.engine!='CYCLES' or o.visible_camera))
        for child in c.children:
            visit(child)
    visit(scene.collection)
    return visible


def _camera_hit(scene,deps,start,direction,length,visible):
    # Float32 world positions need a small advance past a skipped face.
    for _ in range(512):
        if length<=0:
            return None
        hit,p,_,_,other,_ = scene.ray_cast(deps,start,direction,distance=length)
        if not hit:
            return None
        if other in visible:
            return other
        advance = max(1e-7,p.length*4e-7)
        length -= (p-start).length+advance
        start = p+direction*advance
    raise ValueError('Too many camera-invisible surfaces along the same ray')


def _coverage(obj,frames,scenes,camera,grid,recursive,blocker,limit,raiseOnFail):
    _count(grid,1)
    if not 0<=limit<=1:
        raise ValueError('Expected fraction in [0,1]')
    detail = []
    def measure(s,f):
        subject = _observed(obj,s,f)
        cam = _camera_at(s,f,camera)
        visible = _camera_objects(s)
        target = _triangle_surface(subject,recursive,visible)[0]
        members = {subject,*children(subject,True)} if recursive else {subject}
        # Exclude hidden proxy meshes from the grid as well as from the rays.
        lo,hi = _extents(p for o in members if o in visible and o.visible_get()
                         and o.type in ('MESH','CURVE','SURFACE','FONT','META')
                         for p in screenBounds(cam,o))
        obstacle = None
        if blocker is not None:
            other = _subject(blocker,s,f)
            if subject==other or recursive and (subject in other.children_recursive or other in subject.children_recursive):
                raise ValueError('Expected a separate blocker')
            surface = _triangle_surface(other,recursive,visible,allow_hidden=True)
            if surface is not None:
                obstacle = surface[0]
        data = cam.data
        low,high = _extents(data.view_frame(scene=s))
        rotation = cam.matrix_world.to_quaternion()
        at = cam.matrix_world.translation
        total = offscreen = blocked = 0
        names = {}
        deps = _b.context.evaluated_depsgraph_get()
        for i in range(grid):
            u = lo.x+(hi.x-lo.x)*(i+.5)/grid
            for j in range(grid):
                v = lo.y+(hi.y-lo.y)*(j+.5)/grid
                x = low.x+(high.x-low.x)*u
                y = low.y+(high.y-low.y)*v
                if data.type=='PERSP':
                    origin = at
                    ray = _Vector((x,y,low.z)).normalized()
                else:
                    origin = at+rotation @ _Vector((x,y,0))
                    ray = _Vector((0,0,-1))
                direction = rotation @ ray
                distance = target.ray_cast(origin,direction)[3]
                if distance is None:
                    continue
                total += 1
                near = data.clip_start/-ray.z
                if not (0<=u<=1 and 0<=v<=1 and near<=distance<=data.clip_end/-ray.z):
                    offscreen += 1
                    continue
                start = origin+direction*near
                length = distance-near
                if blocker is not None:
                    hit = obstacle is not None and obstacle.ray_cast(start,direction,length)[0] is not None
                else:
                    other = _camera_hit(s,deps,start,direction,length,visible)
                    hit = other is not None and other not in members
                    if hit:
                        names[other.name] = names.get(other.name,0)+1
                blocked += int(hit)
        if not total:
            raise ValueError('No silhouette samples. Increase the grid or choose proxy geometry')
        detail.append(dict(scene=s.name,frame=f,hits=total,offscreen=offscreen,blocked=blocked,blockers=names))
        return blocked/total if blocker is not None else (total-offscreen-blocked)/total
    bounds = dict(maximum=limit,name='occlusion') if blocker is not None else dict(minimum=limit,name='visibility')
    result = checkTimeline(frames,measure,scenes=scenes,raiseOnFail=raiseOnFail,**bounds)
    result['coverage'] = detail
    return result


def checkVisibility(obj, frames, minimum=.95, grid=12, camera=None, scenes=None, recursive=False, raiseOnFail=True):
    """Estimate visible fraction of a projected surface by grid rays. Count clipping and nearer geometry as hidden. Skip render-disabled objects and Cycles camera exclusions. Return a timeline report with coverage and blocker counts. No opacity or shading. | visible=checkVisibility("Cube",[1],grid:8)"""
    return _coverage(obj,frames,scenes,camera,grid,recursive,None,minimum,raiseOnFail)


def checkOcclusion(obj, blocker, frames, maximum=0, grid=12, camera=None, scenes=None, recursive=False, raiseOnFail=True):
    """Estimate the fraction of subject silhouette samples blocked by one evaluated surface. Hidden blockers contribute zero. Ignore other geometry and offscreen obstruction. Return a timeline report with coverage. | side=move(box(.2,.2,.2),(3,0,0))
occlusion=checkOcclusion("Cube",side,[1])"""
    if blocker is None:
        raise ValueError('Select a blocker')
    return _coverage(obj,frames,scenes,camera,grid,recursive,blocker,maximum,raiseOnFail)


def checkFocus(subject, frames, tolerance=.01, camera=None, scenes=None, raiseOnFail=True, maxBlurPixels=None):
    """Check subject depth error in BU with DOF on. If maxBlurPixels is supplied, instead bound the approximate thin-lens blur diameter in output pixels for perspective cameras. | c=focusOn(lookup("Camera"),lookup("Cube"))
focus=checkFocus("Cube",[1])"""
    limit = tolerance if maxBlurPixels is None else maxBlurPixels
    if not _math.isfinite(limit) or limit<0:
        raise ValueError('Expected nonnegative focus tolerance')
    def measure(s,f):
        c = _camera_at(s,f,camera)
        data = c.data
        if not data.dof.use_dof:
            raise ValueError('Depth of field disabled')
        point = _point(_observed(subject,s,f))
        axis = c.matrix_world.col[2].xyz.normalized()
        z = (c.matrix_world.translation-point).dot(axis)
        if z<=0:
            raise ValueError('Subject behind camera')
        distance = _focus_distance(c)
        if maxBlurPixels is None:
            return abs(z-distance)
        focal = unit(data.lens,'mm')
        if data.type!='PERSP' or distance<=focal or data.dof.aperture_fstop<=0:
            raise ValueError('Need perspective focus beyond focal length and positive aperture number')
        lo,hi = _extents(data.view_frame(scene=s))
        w,h = _pixels(None)
        pixels = max(w/(hi.x-lo.x),h/(hi.y-lo.y))*abs(lo.z)
        return pixels*focal*abs(distance-z)/(data.dof.aperture_fstop*z*(distance-focal))
    return checkTimeline(frames,measure,maximum=limit,scenes=scenes,name='blur pixels' if maxBlurPixels is not None else 'focus distance error',raiseOnFail=raiseOnFail)


def _motion_report(subject,frames,scenes,camera,screen,speed,acceleration,jerk,raiseOnFail,hold=None):
    times = _ordered(frames)
    limits = dict(displacement=hold) if hold is not None else dict(speed=speed,acceleration=acceleration,jerk=jerk)
    for i,(key,limit) in enumerate(limits.items()):
        if limit is not None and (len(times)<i+2 or not _math.isfinite(limit) or limit<0):
            raise ValueError(f'Need nonnegative {key} limit and at least {i+2} samples')
    if len(times)<2:
        raise ValueError('Need at least two frames')
    def position(s,f):
        p = _point(_observed(subject,s,f))
        if screen:
            return _Vector(landmarks(_camera_at(s,f,camera),[p])[0])
        return _xyz(p)
    peaks = {}
    scenes = _scene_list(scenes)
    for scene in scenes:
        rows = sampleTimeline(times,position,scene)
        values = [r['value'] for r in rows]
        for i,key in enumerate(limits):
            if len(values)<2:
                break
            if key=='displacement':
                values = [p-values[0] for p in values[1:]]
            else:
                # Factorial-scaled divided differences handle irregular spacing.
                order = i+1
                values = [(b-a)*order/(times[j+order]-times[j])
                          for j,(a,b) in enumerate(zip(values,values[1:]))]
            for j,v in enumerate(values):
                value = v.length
                if not _math.isfinite(value):
                    raise ValueError('Nonfinite motion')
                if key not in peaks or value>peaks[key]['value']:
                    peaks[key] = dict(scene=scene.name,start=times[0 if key=='displacement' else j],
                                      frame=times[j+i+1],value=value)
    exceeded = [key for key,limit in limits.items() if limit is not None and peaks[key]['value']>limit]
    if exceeded and raiseOnFail:
        key = exceeded[0]
        raise ValueError(f'{key} exceeds {limits[key]} at {peaks[key]}')
    return dict(passed=not exceeded,samples=len(times)*len(scenes),peaks=peaks,exceeded=exceeded)


def checkMotion(subject, frames, maxSpeed=None, maxAcceleration=None, maxJerk=None, scenes=None, raiseOnFail=True):
    """Report peak finite differences of a world point or object origin in BU per frame, per frame squared and cubed at ascending times. Optional upper limits. | report=checkMotion("Cube",[1,2,3,4],maxAcceleration:.1)"""
    return _motion_report(subject,frames,scenes,None,False,maxSpeed,maxAcceleration,maxJerk,raiseOnFail)


def checkScreenMotion(subject, frames, maxPixels=None, maxAcceleration=None, maxJerk=None, camera=None, scenes=None, raiseOnFail=True):
    """Check projected point speed, acceleration and jerk in pixels per frame and higher differences, including lens and camera motion. Return peaks and exceeded limits. | report=checkScreenMotion("Cube",[1,2],maxPixels:1)"""
    return _motion_report(subject,frames,scenes,camera,True,maxPixels,maxAcceleration,maxJerk,raiseOnFail)


def checkHold(subject, frames, maxPixels=1, camera=None, scenes=None, raiseOnFail=True):
    """Bound total projected displacement of a point from its first position in output pixels. Return peak drift per sampled sequence. | report=checkHold("Cube",[1,2,3],maxPixels:1)"""
    if maxPixels is None:
        raise ValueError('Expected a hold threshold')
    return _motion_report(subject,frames,scenes,camera,True,None,None,None,raiseOnFail,hold=maxPixels)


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
def _collection(target):
    if target is None:
        return _b.context.collection
    if isinstance(target,str):
        target = _b.data.collections[target]
    if not isinstance(target,_b.types.Collection) or not target.is_editable:
        raise ValueError('Expected an editable Collection or its name')
    return target


@_contextmanager
def _creation_layer(collection):
    # Primitive operators use the active layer, ignoring a temporary
    # context.collection override. Restore the caller's layer on every exit.
    if collection is None:
        yield
        return
    target = _collection(collection)
    view = _b.context.view_layer
    pending = [view.layer_collection]
    while pending:
        layer = pending.pop()
        # On reopen Blender can report the master layer as invisible while
        # its children are visible. Test the target, not the whole subtree.
        if layer.collection==target and layer.is_visible:
            previous = view.active_layer_collection
            try:
                view.active_layer_collection = layer
                if view.active_layer_collection!=layer:
                    raise ValueError(f'Cannot activate collection {target.name}')
                yield
            finally:
                view.active_layer_collection = previous
            return
        pending.extend(layer.children)
    raise ValueError(f'Collection {target.name} must be visible in the current view layer')


def mesh(vertices, faces=(), edges=(), name='Mesh', collection=None):
    """Link and return native mesh Object from local XYZ BU and zero-based index tuples in the given collection (default current). Supply valid topology. | o=mesh([(0,0,0),(1,0,0),(0,1,0)],faces:[(0,1,2)])"""
    target = _collection(collection)
    data = _b.data.meshes.new(name)
    data.from_pydata(vertices,edges,faces)
    data.update()
    o = _b.data.objects.new(name,data)
    target.objects.link(o)
    return o


def _placement(parent, collection, at, rotation, material=None, edge=0, segments=3):
    if parent is not None:
        if not isinstance(parent,_b.types.Object):
            raise ValueError('Expected an Object parent')
        if collection is None:
            owners = parent.users_collection
            if len(owners)!=1:
                raise ValueError('Specify collection for a parent without exactly one collection')
            collection = owners[0]
    if material is not None and not isinstance(material,_b.types.Material):
        raise ValueError('Expected a Material')
    if not _math.isfinite(edge) or edge<0:
        raise ValueError('Expected a nonnegative finite bevel width')
    if edge:
        _count(segments,1)
    position,angles = _xyz(at),_xyz(rotation)

    def place_object(obj, *, shared=False):
        obj.parent = parent
        obj.location = position
        obj.rotation_mode = "XYZ"
        obj.rotation_euler = angles
        if material is not None and not shared:
            assign(obj,material)
        if edge:
            bevel(obj,edge,segments)
        return obj

    return _collection(collection),place_object


def group(name, at=(0,0,0), parent=None, rotation=(0,0,0), collection=None):
    """Start an editable Empty at local XYZ with XYZ Euler radians. New children inherit the parent's sole collection unless overridden. Return Object. | desk=group("Desk",at:(2m,0,0),rotation:(0,0,30deg))"""
    target,place_object = _placement(parent,collection,at,rotation)
    o = _b.data.objects.new(name,None)
    target.objects.link(o)
    return place_object(o)


def part(obj, parent, at=(0,0,0), rotation=(0,0,0), name=None, material=None, bevel=0, segments=3, collection=None):
    """Place a fresh unparented Object in a group. Set local position and XYZ Euler rotation in radians and move its single collection link. Optional first Material and mesh bevel in BU. Return the same Object. | desk=group("Desk")
knob=part(sphere(),desk,at:(0,-30cm,60cm),name:"Pull")"""
    target,place_object = _placement(parent,collection,at,rotation,material,bevel,segments)
    if not isinstance(obj,_b.types.Object) or obj==parent or obj.parent or len(obj.users_collection)!=1 or not obj.is_editable:
        raise ValueError('Expected a fresh unparented object in one collection')
    ancestor = parent
    while ancestor is not None:
        if ancestor==obj:
            raise ValueError('Cannot parent an ancestor to its descendant')
        ancestor = ancestor.parent
    if material is not None and (not hasattr(obj.data,'materials') or obj.data.users!=1 or obj.data.materials):
        raise ValueError('Expected unshared data without materials')
    if bevel and obj.type!='MESH':
        raise ValueError('Bevel needs a mesh')
    previous = obj.users_collection[0]
    if target!=previous:
        target.objects.link(obj)
        previous.objects.unlink(obj)
    if name is not None:
        obj.name = name
    obj.matrix_parent_inverse.identity()
    return place_object(obj)


def box(width, depth, height, collection=None, *, name='Box', parent=None, at=(0,0,0), rotation=(0,0,0), material=None, bevel=0, segments=3, corner=0, cache=None):
    """Centered XYZ box in BU. Set local position, Euler radians, Material, XY corner radius and editable edge bevel. Pass a fresh dict per build to share meshes by dimensions, corner and Material, including subsequent UV edits. Return Object. | desk=group("Desk")
top=box(120cm,60cm,4cm,name:"Top",parent:desk,at:(0,0,74cm),material:material(#845835),bevel:4mm)"""
    target,place_object = _placement(parent,collection,at,rotation,material,bevel,segments)
    key = (width,depth,height,corner,material)
    if cache is not None and not isinstance(cache,dict):
        raise ValueError('Expected a box cache dictionary')
    if cache is not None and key in cache:
        data = cache[key]
        if not isinstance(data,_b.types.Mesh):
            raise ValueError('Expected a mesh in box cache')
        o = _b.data.objects.new(name,data)
        target.objects.link(o)
        return place_object(o,shared=True)
    if corner:
        o = extrude(roundedRect(width,depth,corner),height,name=name,collection=target)
        for v in o.data.vertices:
            v.co.z -= height/2
        o.data.update()
    else:
        o = mesh([(x*width/2,y*depth/2,z*height/2) for z in (-1,1) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))],
                 [(3,2,1,0),(4,5,6,7)] + [(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)],name=name,collection=target)
    if cache is not None:
        cache[key] = o.data
    return place_object(o)


def grainUV(obj, sheet=(1,1), offset=(.5,.5), limit=(1,1), name='Grain'):
    """Map each axis-aligned box face with U along its longer edge in mesh space. Sheet size in BU, offset within unused space and maximum UV span in (0,1]. Return a new UV layer. Refuse shared or already named data. | plank=box(1,.2,.04)
grainUV(plank,sheet:(2m,1m))"""
    if obj.type!='MESH' or obj.data.users!=1 or not obj.data.is_editable or name in obj.data.uv_layers:
        raise ValueError('Expected an editable single-user mesh and fresh UV name')
    if (any(len(pair)!=2 or not all(map(_math.isfinite,pair)) for pair in (sheet,offset,limit))
            or min(sheet)<=0 or min(offset)<0 or max(offset)>1 or min(limit)<=0 or max(limit)>1):
        raise ValueError('Expected positive sheet sizes, normalized offsets and positive limits up to one')
    data = obj.data
    if len(data.vertices)!=8 or len(data.polygons)!=6:
        raise ValueError('Expected an axis-aligned box')
    bounds = [tuple(sorted(set(v.co[i] for v in data.vertices))) for i in range(3)]
    if any(len(axis)!=2 for axis in bounds) or any(len(f.vertices)!=4 or max(map(abs,f.normal))<.99999 for f in data.polygons):
        raise ValueError('Expected an axis-aligned box')
    size = [hi-lo for lo,hi in bounds]
    layer = data.uv_layers.new(name=name)
    for face in data.polygons:
        axes = sorted((i for i in range(3) if abs(face.normal[i])<.5),key=lambda i:-size[i])
        for j,i in enumerate(axes):
            span = min(limit[j],size[i]/sheet[j])
            for loop in face.loop_indices:
                point = data.vertices[data.loops[loop].vertex_index].co
                layer.data[loop].uv[j] = (point[i]-bounds[i][0])/size[i]*span+(1-span)*offset[j]
    return layer


def rod(start, end, radius, vertices=16, *, name='Rod', parent=None, material=None, bevel=0, segments=3, collection=None):
    """Capped cylinder between two parent-local XYZ endpoints in BU, smooth sides and editable bevel. Return mesh Object with midpoint origin. | rail=rod((0,0,0),(1,0,.5),2cm,bevel:2mm)"""
    a,b = _xyz(start),_xyz(end)
    delta = b-a
    if not delta.length or not _math.isfinite(radius) or radius<=0:
        raise ValueError('Expected distinct endpoints and positive finite radius')
    return disk(radius,delta.length,vertices,name=name,parent=parent,at=(a+b)/2,
                rotation=delta.to_track_quat('Z','Y').to_euler(),material=material,
                bevel=bevel,segments=segments,collection=collection)


def disk(radius, height, vertices=24, *, name='Disk', parent=None, at=(0,0,0), rotation=(0,0,0), material=None, bevel=0, segments=3, collection=None):
    """Centered solid cylinder along local Z in BU, flat ends, smooth sides and editable edge bevel. Return mesh Object. | hub=disk(10cm,8cm,at:(0,0,12cm),bevel:3mm)"""
    if not all(_math.isfinite(v) and v>0 for v in (radius,height)):
        raise ValueError('Expected positive finite radius and height')
    h = height/2
    return revolve([(0,-h),(radius,-h),(radius,h),(0,h)],resolution=vertices,caps=False,
                   name=name,collection=collection,parent=parent,at=at,rotation=rotation,
                   material=material,bevel=bevel,segments=segments,smooth=True)


def ring(radius, thickness, vertices=32, *, name='Ring', parent=None, at=(0,0,0), rotation=(0,0,0), material=None, collection=None):
    """Editable closed XY curve. Centerline radius and circular tube radius (thickness) in BU. Return curve Object. | rim=ring(20cm,5mm,rotation:(90deg,0,0))"""
    if not _math.isfinite(thickness) or thickness<=0:
        raise ValueError('Expected positive finite tube radius')
    return curve([(x,y,0) for x,y in ellipse(radius,radius,vertices)],thickness,closed=True,
                 name=name,parent=parent,at=at,rotation=rotation,material=material,collection=collection)


def plane(width, depth, collection=None):
    """Link centered XY quad in BU without UVs. Return Object. | o=plane(2m,3m)"""
    return mesh([(x*width/2,y*depth/2,0) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))],[(0,1,2,3)],name='Plane',collection=collection)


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
    obj.data.polygons.foreach_set('use_smooth',[True]*len(obj.data.polygons))
    return obj


# Category: audio
def sound(path, at=1, channel=None, volume=1, trim=0, duration=None, fadeIn=0, fadeOut=0, name=None, pack=False, scene=None):
    """Create a native sequencer Sound strip at an integer frame with optional source trim, duration and linear volume fades in frames. Pick a free channel unless supplied. Return strip. | cue=sound("tap.wav",at:8,volume:.8,pack:True)"""
    s, = _scene_list(scene)
    path = _asset_path(path)
    if not _os.path.isfile(path):
        raise FileNotFoundError(path)
    if type(at)!=int or any(type(n)!=int or n<0 for n in (trim,fadeIn,fadeOut)):
        raise ValueError('Expected integer start and nonnegative integer trim and fades')
    _times([at-trim])
    if duration is not None:
        _count(duration,1)
    max_channel = _b.types.SoundStrip.bl_rna.properties['channel'].hard_max
    if channel is not None and (type(channel)!=int or not 1<=channel<=max_channel):
        raise ValueError('Channel outside sequencer range')
    if not _math.isfinite(volume) or not 0<=volume<=_b.types.SoundStrip.bl_rna.properties['volume'].hard_max:
        raise ValueError('Invalid strip volume')
    if fadeIn or fadeOut:
        _editable(s,None)
    editor = s.sequence_editor or s.sequence_editor_create()
    existing = [(strip.channel,strip.left_handle,strip.right_handle) for strip in editor.strips]
    old = set(_b.data.sounds)
    strip = editor.strips.new_sound(name or _os.path.basename(path),path,channel or 1,at-trim)
    source = strip.sound
    try:
        length = strip.content_duration-trim
        count = length if duration is None else duration
        if not source or not 0<count<=length or fadeIn+fadeOut>count:
            raise ValueError('Requested trim, duration or fades exceed sound length')
        end = at+count
        _times([at,end])
        occupied = {ch for ch,a,b in existing if at<b and end>a}
        track = channel or next((i for i in range(1,max_channel+1) if i not in occupied),None)
        if not track or track in occupied:
            raise ValueError('Sound would overlap another strip on this channel')
        strip.left_handle,strip.right_handle = at,end
        strip.channel = track
        if (strip.left_handle,strip.right_handle,strip.channel)!=(at,end,track):
            raise ValueError('Cannot place strip at requested interval')
        strip.volume = volume
        if pack and not source.packed_file:
            source.pack()
            if not source.packed_file:
                raise ValueError('Unable to pack sound')
        if fadeIn or fadeOut:
            fades = {}
            if fadeIn:
                fades.update({at:0,at+fadeIn:volume})
            if fadeOut:
                fades.update({end-fadeOut:volume,end:0})
            with _active_scene(s),_at_frames(s):
                animate(s,strip.path_from_id('volume'),sorted(fades.items()),ease='LINEAR')
        return strip
    except Exception:
        editor.strips.remove(strip)
        if source and source not in old and not source.users:
            _b.data.sounds.remove(source)
        raise


# Category: scene
def _packed_strip_paths():
    # Blender also enumerates a Sound strip's backing path on the Scene,
    # even when the sound ID itself is packed and independent of that file.
    packed,external = set(),set()
    for s in _b.data.scenes:
        if s.sequence_editor:
            for strip in s.sequence_editor.strips_all:
                if strip.type=='SOUND' and strip.sound:
                    asset = strip.sound
                    path = _b.path.abspath(asset.filepath,library=asset.library)
                    (packed if asset.packed_file else external).add(_os.path.normpath(path))
                elif strip.type=='MOVIE':
                    external.add(_os.path.normpath(_b.path.abspath(strip.filepath,library=s.library)))
    return packed-external


def _packable():
    for asset in [*_b.data.images,*_b.data.fonts,*_b.data.sounds]:
        if asset.library or asset.packed_file or not asset.filepath or asset.filepath=='<builtin>':
            continue
        if isinstance(asset,_b.types.Image) and asset.source!='FILE':
            continue
        yield asset


def packAssets():
    """Pack local file-backed single images, fonts and sounds into the current project. Preflight missing paths. Return newly packed type, name and byte counts. Does not save. | packed=packAssets()"""
    assets = list(_packable())
    for asset in assets:
        path = _b.path.abspath(asset.filepath)
        if not _os.path.isfile(path):
            raise FileNotFoundError(path)
    result = []
    for asset in assets:
        asset.pack()
        if not asset.packed_file:
            raise ValueError('Packing failed: '+asset.name)
        result.append(dict(type=asset.id_type,name=asset.name,bytes=asset.packed_file.size))
    return result


def missingAssets():
    """Return missing external paths from Blender file path map, excluding packed files. No sequence or UDIM expansion. | paths=missingAssets()"""
    packed = _packed_strip_paths()
    return sorted({p for p in _b.utils.blend_paths(absolute=True,packed=False)
                   if p and _os.path.normpath(p) not in packed and not _os.path.exists(p)})


# Category: lighting
def environment(path, strength=1, rotation=0):
    """Assign a new HDRI World, leaving previous world data intact. Rotation around Z in radians. Return World. | world=environment("studio.exr",rotation:35deg)"""
    image = _b.data.images.load(_asset_path(path),check_existing=False)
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


def grid(columns, rows, sample, wrap=False, name='Grid', reverse=False, collection=None):
    """Link a quad mesh from sample(u,v) on [0,1]². Counts are vertices per row and column. wrap joins the seam. reverse reverses each complete quad tuple, including the first corner. Return Object. | fn wave(u,v) { return (u,v,u*v) }
o=grid(16,12,wave)"""
    if type(columns)!=int or type(rows)!=int or columns < (3 if wrap else 2) or rows < 2:
        raise ValueError('Need at least two rows and two columns (three when wrapped)')
    steps = columns if wrap else columns-1
    points = [_xyz(sample(x/steps,y/(rows-1))) for y in range(rows) for x in range(columns)]
    return mesh(points,_quads(columns,rows,wrap,reverse),name=name,collection=collection)


def _quads(n, rows, wrap, reverse=False):
    faces = []
    for j in range(rows-1):
        for i in range(n if wrap else n-1):
            a, b = j*n+i, j*n+(i+1)%n
            face = (a,b,b+n,a+n)
            faces.append(face[::-1] if reverse else face)
    return faces


def loft(sections, resolution=32, caps=True, name='Loft', collection=None):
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
    return mesh(points,faces,name=name,collection=collection)


def ellipsoid(radii, center=(0,0,0), segments=32, name='Ellipsoid', collection=None, *, parent=None, rotation=(0,0,0), material=None, smooth=False):
    """Create active unit-scale UV mesh with one radius or XYZ radii in BU. Center and Euler rotation are parent-local. Return Object. | wheel=ellipsoid((5cm,3cm,5cm),(0,0,5cm),smooth:True)"""
    radii = _xyz((radii,)*3 if isinstance(radii,(float,int)) else radii)
    target,place_object = _placement(parent,collection,center,rotation,material)
    if min(radii) <= 0 or type(segments) != int or segments < 3:
        raise ValueError('Expected positive radii and at least three segments')
    obj = sphere(1,segments,target if parent is not None else collection)
    obj.name = name
    obj.data.transform(_Matrix.Diagonal((*radii,1)))
    obj.data.update()
    if smooth:
        obj.data.polygons.foreach_set('use_smooth',[True]*len(obj.data.polygons))
    return place_object(obj)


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


def strands(paths, radius=.001, taper=0, name='Strands', material=None, collection=None):
    """Batch XYZ paths into one 3D POLY curve Object. Optional fourth value per point multiplies radius in BU. Taper 0 is constant, 1 ends at zero. | hair=strands([[(0,0,0),(0,0,.2)]],radius:.1mm,taper:.9)"""
    if not _math.isfinite(radius) or radius <= 0 or not 0 <= taper <= 1:
        raise ValueError('Expected positive radius and taper in [0,1]')
    target = _collection(collection)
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
    target.objects.link(obj)
    return obj


def hairCurves(paths, radius=.001, name='Hair', material=None, pointAttributes=None, curveAttributes=None, collection=None, sizes=None, splineType='CATMULL_ROM'):
    """Batch local XYZ paths into a native CURVES Object. With sizes, pass flat XYZ rows and strand lengths. Radius is scalar or one BU value per point. Named point/curve mappings take float, XYZ or RGBA rows. CATMULL_ROM or POLY. | hair=hairCurves([[(0,0,0),(0,0,.1)]],radius:[.001,0])"""
    import numpy as np
    target = _collection(collection)
    if splineType not in ('CATMULL_ROM','POLY'):
        raise ValueError('Expected CATMULL_ROM or POLY')
    if sizes is None:
        rows = [np.asarray(path,dtype='f') for path in paths]
        if not rows or any(row.ndim!=2 or row.shape[1]!=3 for row in rows):
            raise ValueError('Expected one or more paths of XYZ points')
        sizes = [len(row) for row in rows]
        paths = np.concatenate(rows)
    sizes = list(sizes)
    if not sizes or any(isinstance(n,bool) or not isinstance(n,(int,np.integer)) or n<2 for n in sizes):
        raise ValueError('Need at least two points per strand')
    count = sum(map(int,sizes))
    coords = np.asarray(paths,dtype='f',order='C')
    if coords.shape!=(count,3) or not np.isfinite(coords).all():
        raise ValueError('Expected finite XYZ points matching strand sizes')
    radii = np.asarray(radius,dtype='f',order='C')
    if radii.ndim==0:
        radii = np.full(count,radii,dtype='f')
    if radii.shape!=(count,) or not np.isfinite(radii).all() or (radii<0).any():
        raise ValueError('Expected finite nonnegative radius per point')
    data = _b.data.hair_curves.new(name)
    obj = None
    try:
        data.add_curves(list(map(int,sizes)))
        data.set_types(type=splineType)
        data.attributes['position'].data.foreach_set('vector',coords.ravel())
        data.attributes.new('radius','FLOAT','POINT').data.foreach_set('value',radii)
        for domain,length,attrs in [('POINT',count,pointAttributes),('CURVE',len(sizes),curveAttributes)]:
            for key,values in ({} if attrs is None else attrs).items():
                if not isinstance(key,str) or not key.strip() or key in data.attributes:
                    raise ValueError('Expected unique attribute name: '+str(key))
                values = np.asarray(values,dtype='f',order='C')
                formats = {(length,):('FLOAT','value'), (length,3):('FLOAT_VECTOR','vector'),
                           (length,4):('FLOAT_COLOR','color')}
                if values.shape not in formats or not np.isfinite(values).all():
                    raise ValueError(f'{key}: expected {length} finite {domain} values, XYZ or RGBA rows')
                kind,field = formats[values.shape]
                attr = data.attributes.new(key,kind,domain)
                if attr.name!=key:
                    raise ValueError('Invalid or reserved attribute name: '+key)
                attr.data.foreach_set(field,values.ravel())
        if material is not None:
            data.materials.append(material)
        obj = _b.data.objects.new(name,data)
        target.objects.link(obj)
        return obj
    except Exception:
        if obj is not None:
            _b.data.objects.remove(obj,do_unlink=True)
        _b.data.hair_curves.remove(data)
        raise


def groom(roots, guides=None, length=.1, radius=.001, taper=.9, variation=0, seed=0, name='Groom', material=None, collection=None):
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
    return strands(paths(),radius,taper,name,material,collection)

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


# Category: values
def mix(a, b, t):
    """Linear interpolation, including extrapolation. Return a scalar or a tuple for equal-length sequences. | p=mix((0,0,0),(1,2,3),.5)"""
    if isinstance(a,(int,float)):
        return a+(b-a)*t
    return tuple(x+(y-x)*t for x,y in zip(a,b,strict=True))


def clamp(x, low=0, high=1):
    """Limit a finite scalar to the inclusive ordered range. | w=clamp(1.5)"""
    if not low <= high or not all(map(_math.isfinite,(x,low,high))):
        raise ValueError('Expected finite value and ordered limits')
    return max(low,min(x,high))


def remap(x, a, b, c, d):
    """Map scalar x from [a,b] to [c,d] without clamping. Reversed ranges allowed. | degrees=remap(.25,0,1,-90,90)"""
    if a == b:
        raise ValueError('Empty input range')
    return c+(x-a)*(d-c)/(b-a)


def smoothstep(a, b, x):
    """Cubic transition from 0 at a to 1 at b, clamped outside. Reversed edges allowed. | w=smoothstep(0,1,.3)"""
    t = clamp(remap(x,a,b,0,1))
    return t*t*(3-2*t)


def profile(points, mode='smooth'):
    """Return a scalar function through increasing (t,value) pairs. Shape-preserving cubic or linear interpolation, constant past endpoints. | width=profile([(0,.2),(.5,1),(1,0)])
w=width(.7)"""
    from bisect import bisect_right
    pairs = list(points)
    if len(pairs)<2 or mode not in ('smooth','linear'):
        raise ValueError('Need two or more points and smooth or linear mode')
    x,y = zip(*pairs,strict=True)
    if not all(map(_math.isfinite,x+y)) or any(a>=b for a,b in zip(x,x[1:])):
        raise ValueError('Expected finite increasing coordinates and finite values')
    h = [b-a for a,b in zip(x,x[1:])]
    d = [(b-a)/step for a,b,step in zip(y,y[1:],h)]
    # Matching derivative at each knot. A sign change marks a local extremum.
    slopes = [d[0]]
    for i,(a,b) in enumerate(zip(d,d[1:])):
        w1,w2 = 2*h[i+1]+h[i], h[i+1]+2*h[i]
        slopes.append((w1+w2)/(w1/a+w2/b) if a*b>0 else 0)
    slopes.append(d[-1])
    def value(t):
        if not _math.isfinite(t):
            raise ValueError('Expected finite parameter')
        if t<=x[0]:
            return y[0]
        if t>=x[-1]:
            return y[-1]
        i = bisect_right(x,t)-1
        u = (t-x[i])/h[i]
        a,b = y[i:i+2]
        if mode=='linear':
            return a+(b-a)*u
        return a+(b-a)*u*u*(3-2*u)+h[i]*u*(1-u)*((1-u)*slopes[i]-u*slopes[i+1])
    return value


# Category: paths
def _count(n, minimum):
    if type(n)!=int or n<minimum:
        raise ValueError(f'Expected integer count >= {minimum}')
    return n


def _parameter(t):
    if not 0<=t<=1:
        raise ValueError('Expected parameter in [0,1]')
    return t


def _direction(delta):
    if not delta.length_squared or not all(map(_math.isfinite,delta)):
        raise ValueError('Degenerate tangent, surface or direction')
    return delta.normalized()


def _arc_sample(evaluate, steps, closed):
    # Invert a chord-length table, keeping the original interpolation curve.
    from bisect import bisect_right
    prev = evaluate(0)
    lengths = [0.]
    for i in range(1,steps+1):
        p = evaluate(i/steps)
        lengths.append(lengths[-1]+(p-prev).length)
        prev = p
    if not lengths[-1] or not _math.isfinite(lengths[-1]):
        raise ValueError('Need a finite nonzero path length')
    def at(t):
        d = _parameter(t)*lengths[-1]
        if t==0 or t==1:
            return evaluate(t)
        i = bisect_right(lengths,d)-1
        u = (d-lengths[i])/(lengths[i+1]-lengths[i])
        return evaluate((i+u)/steps)
    at.length = lengths[-1]
    at.closed = closed
    return at


def spline(points, closed=False, mode='smooth', samples=24):
    """Return path(t) as XYZ Vector by normalized arc length, t in [0,1]. Centripetal Catmull-Rom with samples chords per span, or linear. Read path.length in BU and path.closed. Omit repeated closing point. | path=spline([(0,0,0),(.5,0,1),(1,0,1)])
mid=path(.5)"""
    p = [_xyz(v) for v in points]
    _count(len(p),3 if closed else 2)
    _count(samples,2)
    if mode not in ('smooth','linear'):
        raise ValueError('Expected smooth or linear mode')
    n = len(p) if closed else len(p)-1
    if any(p[i]==p[(i+1)%len(p)] for i in range(n)):
        raise ValueError('Coincident adjacent control points')
    if mode=='linear' or len(p)==2:
        def point(t):
            i = min(n-1,int(t*n))
            return p[i].lerp(p[(i+1)%len(p)],t*n-i)
        return _arc_sample(point,n,closed)
    extended = [p[-1],*p,p[0],p[1]] if closed else [2*p[0]-p[1],*p,2*p[-1]-p[-2]]
    spans = []
    for i in range(n):
        a,b,c,d = extended[i:i+4]
        h,k,l = [_math.sqrt(v.length) for v in (b-a,c-b,d-c)]
        m = k*((b-a)/h-(c-a)/(h+k)+(c-b)/k)
        r = k*((c-b)/k-(d-b)/(k+l)+(d-c)/l)
        spans.append((b,c,m,r))
    def point(t):
        i = min(n-1,int(t*n))
        u = t*n-i
        b,c,m,r = spans[i]
        return b.lerp(c,u*u*(3-2*u))+((1-u)*m-u*r)*(u*(1-u))
    return _arc_sample(point,n*samples,closed)


def _path_steps(count, closed):
    # On a loop the last sample connects back to the first.
    _count(count,3 if closed else 2)
    return count if closed else count-1


def pathPoints(path, count):
    """Sample a normalized path evenly in parameter space. spline uses distance. Closed paths omit the duplicate endpoint. Return XYZ Vectors. | pts=pathPoints(spline([(0,0,0),(1,2,0)]),12)"""
    steps = _path_steps(count,getattr(path,'closed',False))
    return [_xyz(path(i/steps)) for i in range(count)]


def _derivative(sample, t, closed):
    _parameter(t)
    step = .0005
    lo,hi = ((t-step)%1,(t+step)%1) if closed else (max(0,t-step),min(1,t+step))
    return _direction(_xyz(sample(hi))-_xyz(sample(lo)))


def tangentAt(sample, u, v=None, axis='u'):
    """Return unit tangent Vector by finite difference on path(u) or surface(u,v) along u or v in [0,1]. | direction=tangentAt(spline([(0,0,0),(1,1,0)]),.5)"""
    if v is None and axis=='u':
        return _derivative(sample,u,getattr(sample,'closed',False))
    if v is not None and axis=='u':
        return _derivative(lambda t: sample(t,v),u,getattr(sample,'wrap',False))
    if v is not None and axis=='v':
        return _derivative(lambda t: sample(u,t),v,False)
    raise ValueError('Expected path tangent or u/v surface tangent')


# Category: surfaces
def loftSurface(sections, mode='smooth'):
    """Return wrapped surface(u,v) through ascending elliptical rings (z,rx,ry) or (x,y,z,rx,ry). u makes one turn from +X, v interpolates height from 0 to 1. | body=loftSurface([(0,.4,.3),(.5,.28,.2),(1,.4,.25)])
torso=grid(32,16,body,wrap:True)"""
    rows = [(0,0,*row) if len(row)==3 else tuple(row) for row in sections]
    if len(rows)<2 or any(len(row)!=5 or min(row[3:])<=0 for row in rows):
        raise ValueError('Expected two or more elliptical sections with positive radii')
    channels = [profile([(row[2],row[i]) for row in rows],mode) for i in (0,1,3,4)]
    z0,z1 = rows[0][2],rows[-1][2]
    def at(u,v):
        angle = _math.tau*_parameter(u)
        z = z0+(z1-z0)*_parameter(v)
        x,y,rx,ry = (f(z) for f in channels)
        return _Vector((x+rx*_math.cos(angle),y+ry*_math.sin(angle),z))
    at.wrap = True
    return at


def normalAt(surface, u, v):
    """Return normalized surface tangent cross product (u cross v) as Vector, matching grid winding. Reject singularities. | n=normalAt(loftSurface([(0,1,1),(1,1,1)]),.25,.5)"""
    return _direction(tangentAt(surface,u,v).cross(tangentAt(surface,u,v,'v')))


def offsetAt(surface, u, v, distance):
    """Return surface point displaced by signed normal distance in local BU. | p=offsetAt(loftSurface([(0,1,1),(1,1,1)]),0,.5,2cm)"""
    if not _math.isfinite(distance):
        raise ValueError('Expected finite offset')
    return _xyz(surface(u,v))+normalAt(surface,u,v)*distance


def offsetSurface(surface, distance):
    """Return a parallel surface for clothing following body contours. Distance in local BU or distance(u,v). No collision correction. | body=loftSurface([(0,.4,.3),(1,.35,.28)])
coat=grid(32,16,offsetSurface(body,2cm),wrap:True)"""
    def at(u,v):
        return offsetAt(surface,u,v,distance(u,v) if callable(distance) else distance)
    at.wrap = getattr(surface,'wrap',False)
    return at


def surfacePatch(surface, u=(0,1), v=(0,1)):
    """Return a sub-surface by mapping normalized coordinates into u and v ranges. Each v bound may be a function of remapped u, e.g. a jacket hem. | body=loftSurface([(0,1,1),(1,1,1)])
panel=grid(16,12,surfacePatch(body,u:(.1,.6),v:(.2,.8)))"""
    left,right = u
    bottom,top = v
    if not 0<=left<right<=1:
        raise ValueError('Need increasing u limits in [0,1]')
    def at(s,t):
        x = left+(right-left)*_parameter(s)
        low,high = (f(x) if callable(f) else f for f in (bottom,top))
        if not 0<=low<high<=1:
            raise ValueError('Need increasing v limits in [0,1]')
        return _xyz(surface(x,low+(high-low)*_parameter(t)))
    at.wrap = getattr(surface,'wrap',False) and (left,right)==(0,1)
    return at

# Category: sections
def _turn(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _area2(loop):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(loop,loop[1:]+loop[:1]))


def _intersects(a,b,c,d):
    if any(max(a[i],b[i])<min(c[i],d[i]) or max(c[i],d[i])<min(a[i],b[i]) for i in (0,1)):
        return False
    return _turn(a,b,c)*_turn(a,b,d)<=0 and _turn(c,d,a)*_turn(c,d,b)<=0


def polygon(points):
    """Return a simple counterclockwise XY section in local BU, preserving the first point as seam. No closing duplicate. | tri=polygon([(0,0),(1,0),(.5,1)])"""
    loop = tuple((x,y) for x,y in points)
    n = len(loop)
    if n<3 or not all(_math.isfinite(x) and _math.isfinite(y) for x,y in loop) or len(set(loop))!=n:
        raise ValueError('Need three or more distinct finite XY points')
    area = _area2(loop)
    edges = list(zip(loop,loop[1:]+loop[:1]))
    if not area or any(_intersects(a,b,c,d) for i,(a,b) in enumerate(edges)
                       for c,d in edges[i+2:n-(i==0)]):
        raise ValueError('Expected a simple polygon of nonzero area')
    return loop if area>0 else (loop[0],*reversed(loop[1:]))


def ellipse(rx, ry, resolution=24):
    """Return counterclockwise XY section with positive radii in BU, starting on +X. | section=ellipse(2cm,5mm,12)"""
    _count(resolution,3)
    if not all(_math.isfinite(r) and r>0 for r in (rx,ry)):
        raise ValueError('Expected positive finite radii')
    return tuple((rx*_math.cos(_math.tau*i/resolution),ry*_math.sin(_math.tau*i/resolution))
                 for i in range(resolution))


def roundedRect(width, height, radius, segments=4):
    """Return centered counterclockwise XY section in BU with segments per quarter-circle. | section=roundedRect(.6,.4,5cm)"""
    _count(segments,1)
    if not all(map(_math.isfinite,(width,height,radius))) or not 0<radius<=min(width,height)/2:
        raise ValueError('Need positive radius fitting both dimensions')
    x,y = width/2-radius,height/2-radius
    points = []
    for i,(cx,cy) in enumerate(((x,y),(-x,y),(-x,-y),(x,-y))):
        # If one dimension is a diameter the neighboring arcs share an endpoint.
        for j in range(segments+int(bool(x if i%2==0 else y))):
            angle = (i+j/segments)*_math.pi/2
            points.append((cx+radius*_math.cos(angle),cy+radius*_math.sin(angle)))
    return tuple(points)


def _inside(point,loop):
    x,y = point
    return sum((a[1]>y)!=(b[1]>y) and x<a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1])
               for a,b in zip(loop,loop[1:]+loop[:1]))%2==1


def extrude(shape, depth, holes=(), name='Extrusion', collection=None):
    """Extrude a simple XY polygon from z=0 to positive depth in BU. Optional disjoint interior hole polygons. Return capped mesh Object. | plate=extrude(roundedRect(1,.5,.05),.1,holes:[ellipse(.1,.1)])"""
    from mathutils.geometry import tessellate_polygon
    if not _math.isfinite(depth) or depth<=0:
        raise ValueError('Need positive finite extrusion depth')
    loops = [polygon(shape)]
    for hole in holes:
        loop = polygon(hole)[::-1]
        if (not _inside(loop[0],loops[0]) or
            any(_inside(loop[0],old) or _inside(old[0],loop) for old in loops[1:]) or
            any(_intersects(a,b,c,d) for old in loops for a,b in zip(old,old[1:]+old[:1])
                for c,d in zip(loop,loop[1:]+loop[:1]))):
            raise ValueError('Holes must be disjoint and strictly inside the outline')
        loops.append(loop)
    flat = [p for loop in loops for p in loop]
    n = len(flat)
    points = [(x,y,z) for z in (0,depth) for x,y in flat]
    faces = []
    start = 0
    for loop in loops:
        for j in range(len(loop)):
            a,b = start+j,start+(j+1)%len(loop)
            faces.append((a,b,b+n,a+n))
        start += len(loop)
    triangles = tessellate_polygon([list(map(_Vector,loop)) for loop in loops])
    if len(triangles)!=n+2*len(loops)-4:
        raise ValueError('Could not triangulate section')
    for a,b,c in triangles:
        area = _turn(flat[a],flat[b],flat[c])
        if not area:
            raise ValueError('Degenerate section triangle')
        if area<0:
            a,c = c,a
        faces.extend(((c,b,a),(a+n,b+n,c+n)))
    return mesh(points,faces,name=name,collection=collection)


def _ring_mesh(rings, caps, name, closed=False, partial=False, collection=None):
    # A singleton ring represents a pole. Share its vertex across the fan.
    points,rows,faces = [],[],[]
    for ring in rings:
        row = list(range(len(points),len(points)+len(ring)))
        points.extend(ring)
        rows.append(row)
    for a,b in zip(rows,rows[1:]+rows[:int(closed)]):
        if len(a)==len(b)==1:
            raise ValueError('Adjacent poles have no surface')
        for i in range(max(len(a),len(b))-int(partial)):
            face = (a[i%len(a)],a[(i+1)%len(a)],b[(i+1)%len(b)],b[i%len(b)])
            faces.append(tuple(dict.fromkeys(face)))
    if caps and partial:
        faces.extend(([row[0] for row in rows],[row[-1] for row in reversed(rows)]))
    elif caps and not closed:
        for row in (rows[0][::-1],rows[-1]):
            if len(row)>1:
                faces.append(row)
    return mesh(points,faces,name=name,collection=collection)


def bridge(loopA, loopB, caps=False, name='Bridge', collection=None):
    """Bridge two equally sized closed XYZ loops in matching order with quads. First seam connects to first seam. Return mesh Object. | part=bridge([(0,0,0),(1,0,0),(0,1,0)],[(0,0,1),(1,0,1),(0,1,1)])"""
    a,b = [[_xyz(p) for p in ring] for ring in (loopA,loopB)]
    if len(a)!=len(b) or len(a)<3:
        raise ValueError('Need equally sized loops with at least three points')
    for row in (a,b):
        if len(set(map(tuple,row)))!=len(row):
            raise ValueError('Omit duplicate points in bridge loops')
    if any(p==q for p,q in zip(a,b)):
        raise ValueError('Bridge cannot join coincident loop vertices')
    return _ring_mesh([a,b],caps,name,collection=collection)


def loftProfiles(sections, resolution=None, caps=True, name='Profiles', collection=None):
    """Join ascending (z,XY section) rings with quads. Match seams at first points. Equal counts keep corners by default, other counts resample by perimeter to resolution or largest count. Return mesh Object. | hull=loftProfiles([(0,ellipse(.4,.3)),(1,roundedRect(.6,.5,.1))],resolution:48)"""
    rows = [(z,polygon(points)) for z,points in sections]
    if len(rows)<2 or not all(_math.isfinite(z) for z,_ in rows) or any(a[0]>=b[0] for a,b in zip(rows,rows[1:])):
        raise ValueError('Expected at least two sections with increasing finite z')
    n = max(len(p) for _,p in rows) if resolution is None else _count(resolution,3)
    rings = []
    for z,loop in rows:
        ring = [(x,y,z) for x,y in loop]
        if len(loop)!=n:
            ring = pathPoints(spline(ring,closed=True,mode='linear'),n)
        rings.append(ring)
    return _ring_mesh(rings,caps,name,collection=collection)


def revolve(profile, angle=_math.tau, resolution=32, caps=True, name='Revolution', collection=None, *, parent=None, at=(0,0,0), rotation=(0,0,0), material=None, bevel=0, segments=3, smooth=False):
    """Lathe (radius,z) pairs about +Z from +X in radians. Use bottom-to-top order. Endpoints may lie on the axis. Full turns weld the seam, partial turns can cap both cuts. Optional local placement, bevel and smooth sides with flat horizontal faces. Return mesh Object. | vase=revolve([(0,0),(.3,0),(.4,.3),(.2,.6)],caps:False)"""
    _count(resolution,3)
    rows = [(r,z) for r,z in profile]
    if not 0<angle<=_math.tau or len(rows)<2 or not all(
            r>=0 and _math.isfinite(r) and _math.isfinite(z) for r,z in rows):
        raise ValueError('Need two or more finite nonnegative radii and a positive angle up to one turn')
    if any(r==0 for r,z in rows[1:-1]) or any(a==b for a,b in zip(rows,rows[1:])):
        raise ValueError('Use poles only at ends and omit repeated points')
    full = angle==_math.tau
    angles = [angle*i/resolution for i in range(resolution+int(not full))]
    rings = [[(r*_math.cos(a),r*_math.sin(a),z) for a in angles] if r else [(0,0,z)] for r,z in rows]
    if not full and caps:
        if rows[0][0]:
            rings.insert(0,[(0,0,rows[0][1])])
        if rows[-1][0]:
            rings.append([(0,0,rows[-1][1])])
    target,place_object = _placement(parent,collection,at,rotation,material,bevel,segments)
    o = _ring_mesh(rings,caps,name,partial=not full,collection=target)
    if smooth:
        sides = (len(rings)-1)*resolution
        for f in o.data.polygons:
            f.use_smooth = f.index<sides and abs(f.normal.z)<.995
    return place_object(o)

# Category: paths
def _frames(path, resolution, axis, twist):
    # Transport one cross-section axis along the path by shortest rotations.
    closed = getattr(path,'closed',False)
    steps = _path_steps(resolution,closed)
    if not _math.isfinite(twist) or (closed and abs(_math.remainder(twist,_math.tau))>1e-6):
        raise ValueError('Need finite twist, in full turns on closed paths')
    tangents = [tangentAt(path,i/steps) for i in range(steps+1)]
    z = tangents[0]
    if axis is None:
        axis = (1,0,0) if abs(z.x)<.95 else (0,1,0)
    x = _direction(_xyz(axis))
    if x.cross(z).length<1e-6:
        raise ValueError('Initial width axis must cross the path tangent')
    axes = [_direction(z.cross(x.cross(z)))]
    for a,b in zip(tangents,tangents[1:]):
        if a.dot(b)<-.99999:
            raise ValueError('Path reverses direction, smooth the bend or raise resolution')
        x = a.rotation_difference(b) @ axes[-1]
        axes.append(_direction(x-b*x.dot(b)))
    if closed:
        # Distribute residual rotation over the whole loop to close the seam.
        twist += _math.atan2(z.dot(axes[-1].cross(axes[0])),axes[-1].dot(axes[0]))
    for i in range(resolution):
        t = i/steps
        x = _Quaternion(tangents[i],twist*t) @ axes[i]
        yield t,_xyz(path(t)),x,tangents[i].cross(x)


def sweep(path, section, scale=1, twist=0, resolution=32, caps=True, axis=None, name='Sweep', collection=None):
    """Sweep a closed XY section along path(t) with transported frames. Scalar or scale(t), zero only at open tips. Total twist in radians. Optional initial X axis projected across path. Return mesh Object with resolution rings. | path=spline([(0,0,1),(.2,0,.5),(.1,0,0)])
lock=sweep(path,ellipse(3cm,8mm),scale:profile([(0,.6),(.3,1),(1,0)]),twist:30deg)"""
    loop = polygon(section)
    closed = getattr(path,'closed',False)
    rings = []
    for t,center,x,y in _frames(path,resolution,axis,twist):
        k = scale(t) if callable(scale) else scale
        if not _math.isfinite(k) or k<0 or (not k and (closed or t not in (0,1))):
            raise ValueError('Expected positive scale or zero at an open endpoint')
        rings.append([center+(x*u+y*v)*k for u,v in loop] if k else [center])
    return _ring_mesh(rings,caps,name,closed,collection=collection)


def tube(path, radius=.01, segments=12, resolution=32, caps=True, name='Tube', collection=None):
    """Sweep a circular section with positive radius in BU or radius(t). Return mesh Object. | pipe=tube(spline([(0,0,0),(.5,0,1)]),radius:6mm)"""
    return sweep(path,ellipse(1,1,segments),radius,resolution=resolution,caps=caps,name=name,collection=collection)


def ribbon(path, width, twist=0, resolution=32, axis=None, name='Ribbon', collection=None):
    """Create an open strip with transported width axis, positive full width in BU or width(t), total twist in radians. Return quad mesh Object. | strap=ribbon(spline([(0,0,0),(0,0,1)]),width:3cm)"""
    points,faces = [],[]
    for t,p,x,_ in _frames(path,resolution,axis,twist):
        w = width(t) if callable(width) else width
        if not _math.isfinite(w) or w<=0:
            raise ValueError('Expected positive finite width')
        points.extend((p-x*(w/2),p+x*(w/2)))
    for i in range(0,len(points)-2,2):
        faces.append((i,i+1,i+3,i+2))
    if getattr(path,'closed',False):
        faces.append((len(points)-2,len(points)-1,1,0))
    return mesh(points,faces,name=name,collection=collection)

# Category: instancing
def duplicate(obj, linked=True, name=None, collection=None):
    """Link a copy of an Object in the specified or current collection. Share object data by default or copy it with linked:False. Materials and actions stay shared. Return Object. | copy=duplicate(lookup("Cube"),linked:False)"""
    target = _collection(collection)
    copy = obj.copy()
    if _owned in copy:
        del copy[_owned]
    if not linked and obj.data:
        copy.data = obj.data.copy()
        if _owned in copy.data:
            del copy.data[_owned]
    if name is not None:
        copy.name = name
    target.objects.link(copy)
    return copy


# Category: assembly
def _independent_roots(objects):
    roots = list(objects)
    if not roots or any(not isinstance(o,_b.types.Object) for o in roots) or len(roots)!=len(set(roots)):
        raise ValueError('Expected distinct object roots')
    for o in roots:
        if o.constraints or o.parent_type!='OBJECT' or not o.is_editable:
            raise ValueError('Use editable, unconstrained objects with ordinary parenting')
        p = o.parent
        while p:
            if p in roots:
                raise ValueError('Nested object roots')
            p = p.parent
    return roots


def assembly(name, parts, pivot=(0,0,0), collection=None):
    """Group independent roots under an editable Empty at a world point or object origin, preserving world transforms. Return the Empty. | base=box(.5,.5,.1)
top=move(cylinder(.15,.2),(0,0,.15))
kit=assembly("Kit",[base,top])"""
    parts = _independent_roots(parts)
    _b.context.view_layer.update()
    point = _xyz(_point(pivot))
    target = _collection(collection)
    root = _b.data.objects.new(name,None)
    target.objects.link(root)
    root.location = point
    parent(parts,root)
    return root


def anchor(obj, name, at=None):
    """Create a named Empty at a local XYZ attachment point, or retrieve it by name among direct children. Return the Empty. | kit=assembly("Case",[box(.2,.2,.1)])
lid=anchor(kit,"hinge",(0,.1,.05))"""
    return _anchor(obj,name,at)


def _anchor(obj,name,at=None):
    if not isinstance(name,str) or not name.strip():
        raise ValueError('Expected a nonempty anchor name')
    found = [c for c in obj.children if c.get('_asdblend_anchor')==name]
    if at is None:
        if len(found)!=1:
            raise ValueError('Missing or ambiguous anchor '+name)
        return found[0]
    if found:
        raise ValueError('Existing anchor '+name)
    point = _xyz(at)
    target = obj.users_collection[0] if obj.users_collection else _collection(None)
    mark = _b.data.objects.new(name,None)
    target.objects.link(mark)
    mark['_asdblend_anchor'] = name
    mark.parent = obj
    mark.location = point
    mark.empty_display_size = .05
    _b.context.view_layer.update()
    return mark


def variant(root, at=None, materials=None, linked=True, name=None, collection=None):
    """Copy a hierarchy to a world point, remapping internal parents and direct modifier or constraint object references. Override slots by original material name or ID. Data stays linked by default. Actions remain shared. Return the new root. | kit=assembly("Kit",[box(.2,.2,.1)])
other=variant(kit,at:(1,0,0))"""
    _b.context.view_layer.update()
    parts = [root,*root.children_recursive]
    overrides = {} if materials is None else dict(materials)
    point = _xyz(at) if at is not None else None
    if root.constraints or root.parent_type!='OBJECT':
        raise ValueError('Expected an unconstrained hierarchy root')
    used = {slot.material for o in parts for slot in o.material_slots if slot.material}
    replacements = {}
    for source,mat in overrides.items():
        src = _b.data.materials[source] if isinstance(source,str) else source
        if src not in used or src in replacements or not isinstance(mat,_b.types.Material):
            raise ValueError('Expected distinct materials used by the source hierarchy and replacement Materials')
        replacements[src] = mat
    copies = {o:duplicate(o,linked=linked,collection=collection) for o in parts}
    for old,new in copies.items():
        if old==root:
            new.parent = None
            new.matrix_world = old.matrix_world.copy()
            if name is not None:
                new.name = name
            if point is not None:
                new.matrix_world.translation = point
        else:
            new.parent = copies[old.parent]
            new.matrix_parent_inverse = old.matrix_parent_inverse.copy()
        for item in [*new.modifiers,*new.constraints]:
            for prop in item.bl_rna.properties:
                if prop.type=='POINTER' and not prop.is_readonly and prop.fixed_type==_b.types.Object.bl_rna:
                    value = getattr(item,prop.identifier)
                    if value in copies:
                        setattr(item,prop.identifier,copies[value])
        for slot in new.material_slots:
            if slot.material in replacements:
                _override_slot(slot,replacements[slot.material])
    _b.context.view_layer.update()
    return copies[root]


def _support_axes(on,face):
    axes = dict(top=(2,1),bottom=(2,-1),front=(1,-1),back=(1,1),left=(0,-1),right=(0,1))
    if face not in axes:
        raise ValueError('Choose a face from '+', '.join(axes))
    _b.context.view_layer.update()
    rotation = on.matrix_world.to_quaternion()
    return rotation,rotation.inverted().to_matrix().to_4x4(),*axes[face]


def place(obj, on, face='top', gap=0, at=None, anchor=None, surface=True):
    """Translate a hierarchy to a support face in the target's rotated axes. Center a ray on the target or world at. Use a named local anchor instead, or surface:False for bounds. Gap in BU. Return obj. | table=box(3,2,.1)
o=place(sphere(.2),table,gap:1mm)"""
    _independent_roots([obj])
    if obj==on or on in obj.children_recursive or at is not None and anchor is not None or not _math.isfinite(gap):
        raise ValueError('Need independent support, finite gap and at most one placement target')
    rotation,inv,k,sign = _support_axes(on,face)
    lo,hi = _measure(obj,True,True,transform=inv)
    contact = (lo+hi)*.5
    contact[k] = lo[k] if sign>0 else hi[k]
    if anchor is not None:
        goal = inv @ _anchor(on,anchor).matrix_world.translation
    else:
        low,high = _measure(on,True,on.type=='EMPTY',transform=inv)
        goal = (low+high)*.5 if at is None else inv @ _xyz(_point(at))
        goal[k] = high[k] if sign>0 else low[k]
        if surface:
            if on.type=='EMPTY':
                raise ValueError('Use an actual support mesh, an anchor or surface:False')
            direction = _Vector((0,0,0))
            direction[k] = -sign
            goal[k] += sign*max((high-low).length*.01,.0001)
            hit = surfaceSampler(on)(rotation @ goal,rotation @ direction)
            if not hit:
                raise ValueError('No surface below the specified point')
            goal = inv @ hit[0]
    goal[k] += gap*sign
    move(obj,rotation @ (goal-contact))
    _b.context.view_layer.update()
    return obj


def arrange(objects, inside, columns=None, gap=0, padding=0, above=False):
    """Pack hierarchy bounds into a centered row-major grid in the container's rotated XY axes. Use its lowest Z as the floor, or above:True for its top. Fit all bounds before moving. Return roots in input order. | tray=box(2,1,.2)
parts=arrange([sphere(.15),box(.3,.4,.1)],tray,gap:.05,above:True)"""
    roots = _independent_roots(objects)
    if columns is not None:
        _count(columns,1)
    if (not all(_math.isfinite(v) and v>=0 for v in (padding,gap)) or
        inside in roots or any(inside in o.children_recursive for o in roots)):
        raise ValueError('Need a separate container and nonnegative gap and padding')
    rotation,inv,_,_ = _support_axes(inside,'top')
    low,high = _measure(inside,True,inside.type=='EMPTY',transform=inv)
    bounds = [_measure(o,True,True,transform=inv) for o in roots]
    sizes = [hi-lo for lo,hi in bounds]
    width,depth,height = high-low
    if not above and max(s.z for s in sizes)>height+1e-6:
        raise ValueError('Objects exceed container height')
    candidates = []
    for n in ([min(columns,len(roots))] if columns else range(1,len(roots)+1)):
        widths = [max(s.x for s in sizes[i::n]) for i in range(n)]
        depths = [max(s.y for s in sizes[i:i+n]) for i in range(0,len(sizes),n)]
        w,d = sum(widths)+gap*(n-1),sum(depths)+gap*(len(depths)-1)
        if w+2*padding<=width+1e-6 and d+2*padding<=depth+1e-6:
            candidates.append((max(w/max(width,1e-9),d/max(depth,1e-9)),n,w,d,widths,depths))
    if not candidates:
        raise ValueError('Grid does not fit container')
    _,n,w,d,widths,depths = min(candidates)
    def centers(start,spans):
        for size in spans:
            yield start+size/2
            start += size+gap
    xs = list(centers((low.x+high.x-w)/2,widths))
    ys = list(centers((low.y+high.y-d)/2,depths))
    for i,(o,(lo,hi)) in enumerate(zip(roots,bounds)):
        target = _Vector((xs[i%n],ys[i//n],high.z if above else low.z))
        base = _Vector(((lo.x+hi.x)/2,(lo.y+hi.y)/2,lo.z))
        move(o,rotation @ (target-base))
    _b.context.view_layer.update()
    return roots


# Category: material
def _surface_inputs(shader,base=(.8,.8,.8,1),rough=.5,sss=0,ior=1.5,metallic=0,coat=0,transmission=0,anisotropy=0,alpha=1):
    tree = shader.id_data
    for name,value in [('Base Color',base),('Roughness',rough),('Subsurface Weight',sss),('IOR',ior),
                       ('Metallic',metallic),('Coat Weight',coat),('Transmission Weight',transmission),
                       ('Anisotropic',anisotropy),('Alpha',alpha)]:
        if isinstance(value,_b.types.Image):
            texnode = tree.nodes.new('ShaderNodeTexImage')
            texnode.image = value
            tree.links.new(texnode.outputs[0],shader.inputs[name])
        elif isinstance(value,_b.types.NodeSocket):
            if value.id_data!=tree or not value.is_output:
                raise ValueError('Expected an output in the same material')
            tree.links.new(value,shader.inputs[name])
        else:
            shader.inputs[name].default_value = value


def layer(mat, overlay=None, mask=.5, **surface):
    """Mix another shader over the active material surface. Supply a shader node in this tree or Principled keywords such as base and rough. Use a scalar mask or output socket. Return the Mix Shader node. | m=material(#826a47,metallic:1)
mixNode=layer(m,mask:.3,rough:.5,transmission:.8)"""
    tree = mat.node_tree
    output = tree.get_output_node('ALL')
    if not output or not output.inputs['Surface'].is_linked:
        raise ValueError('Expected a connected material surface')
    base = output.inputs['Surface'].links[0].from_socket
    if isinstance(mask,_b.types.NodeSocket):
        if mask.id_data!=tree or not mask.is_output or mask.type not in ('VALUE','RGBA','VECTOR'):
            raise ValueError('Expected a mask output in this tree')
    elif not 0<=mask<=1:
        raise ValueError('Expected mask in [0,1]')
    if overlay is not None:
        if surface or overlay.id_data!=tree or not overlay.outputs or overlay.outputs[0].type!='SHADER':
            raise ValueError('Pass a shader from this tree or Principled settings')
    else:
        overlay = node(mat,'ShaderNodeBsdfPrincipled')
        try:
            _surface_inputs(overlay,**surface)
        except Exception:
            tree.nodes.remove(overlay)
            raise
        overlay.location = (output.location.x-320,output.location.y-580)
    blend = node(mat,'ShaderNodeMixShader')
    blend.location = output.location.copy()
    output.location.x += 240
    if isinstance(mask,_b.types.NodeSocket):
        tree.links.new(mask,blend.inputs[0])
    else:
        blend.inputs[0].default_value = mask
    tree.links.new(base,blend.inputs[1])
    tree.links.new(overlay.outputs[0],blend.inputs[2])
    tree.links.new(blend.outputs[0],output.inputs['Surface'])
    return blend


def animateInput(source, name, values, ease='BEZIER', slot=None):
    """Key an unlinked numeric or color input on a node, or a material's unique Principled shader. Return the node. | m=material()
animateInput(m,"Roughness",[(1,.9),(13,.15)],ease:"SINE:IN_OUT")"""
    shader = findNode(source,'ShaderNodeBsdfPrincipled') if isinstance(source,_b.types.Material) else source
    sock = _socket(shader.inputs,name)
    if sock.is_linked or sock.type not in ('VALUE','RGBA','VECTOR','INT'):
        raise ValueError('Expected an unlinked numeric input')
    animate(shader.id_data,sock.path_from_id('default_value'),values,ease,slot)
    return shader


def mapping(texture, coordinates='UV', scale=(1,1,1), offset=(0,0,0), rotation=(0,0,0), uv=None):
    """Connect a Mapping node to a free texture Vector input. Choose a Texture Coordinate output or named UV layer. Return Mapping. | m=material()
n=node(m,"ShaderNodeTexNoise")
mapping(n,"Generated",scale:(2,2,1))"""
    tree = texture.id_data
    if _socket(texture.inputs,'Vector').is_linked:
        raise ValueError('Texture coordinates already linked')
    scale,offset,rotation = map(_xyz,(scale,offset,rotation))
    if uv and coordinates!='UV':
        raise ValueError('Named UV map requires UV coordinates')
    coords = node(tree,'ShaderNodeUVMap' if uv else 'ShaderNodeTexCoord')
    if coordinates not in coords.outputs:
        tree.nodes.remove(coords)
        raise ValueError('Unknown texture coordinates: '+coordinates)
    if uv:
        coords.uv_map = uv
    mapper = node(tree,'ShaderNodeMapping')
    mapper.location = (texture.location.x-240,texture.location.y)
    coords.location = (texture.location.x-480,texture.location.y)
    setInput(mapper,'Scale',scale)
    setInput(mapper,'Location',offset)
    setInput(mapper,'Rotation',rotation)
    link(coords,coordinates,mapper,'Vector')
    link(mapper,'Vector',texture,'Vector')
    return mapper


def microSurface(mat, grain, depth, strength=.25, shader=None):
    """Add object-coordinate noise at local grain scale and bump depth in BU to a free Principled Normal input. Return Bump. | m=material(#e5c5a9)
b=microSurface(m,.6mm,.02mm)"""
    shader = shader if shader is not None else findNode(mat,'ShaderNodeBsdfPrincipled')
    if (shader.id_data!=mat.node_tree or _socket(shader.inputs,'Normal').is_linked or
        not all(map(_math.isfinite,(grain,depth,strength))) or grain<=0 or depth<0 or not 0<=strength<=1):
        raise ValueError('Expected a free Normal, positive grain, nonnegative depth and unit strength')
    noise = setInput(node(mat,'ShaderNodeTexNoise'),'Scale',1/grain)
    bump = setInput(node(mat,'ShaderNodeBump'),'Distance',depth)
    setInput(bump,'Strength',strength)
    bump.location = (shader.location.x-250,shader.location.y-250)
    noise.location = (bump.location.x-240,bump.location.y)
    mapping(noise,'Object')
    link(noise,'Fac',bump,'Height')
    link(bump,'Normal',shader,'Normal')
    return bump


# Category: graphics
def text(body, size=1, font=None, align='CENTER', vertical='CENTER', tracking=0, spacing=1, extrude=0, name='Text', collection=None):
    """Create editable XY text facing +Z. Accept a font path or VectorFont, alignment, extra character spacing and line spacing. Size and extrusion in local BU. Return Object. | label=text("NORTH",size:.04,tracking:.15)"""
    if not isinstance(body,str) or not all(map(_math.isfinite,(size,tracking,spacing,extrude))) or size<=0 or spacing<=0 or extrude<0:
        raise ValueError('Expected text, positive size and spacing, and nonnegative extrusion')
    target = _collection(collection)
    if font is not None and not isinstance(font,_b.types.VectorFont):
        font = _b.data.fonts.load(_asset_path(font),check_existing=True)
    data = _b.data.curves.new(name,'FONT')
    try:
        data.body,data.size = body,size
        if font is not None:
            data.font = font
        data.align_x,data.align_y = align,vertical
        data.space_character,data.space_line = 1+tracking,spacing
        data.extrude = extrude
    except Exception:
        _b.data.curves.remove(data)
        raise
    obj = _b.data.objects.new(name,data)
    target.objects.link(obj)
    return obj


def imagePlane(image, width=1, height=None, alpha=True, name='Artwork', collection=None):
    """Create a centered, UV-mapped XY image facing +Z with a Principled material. Load a file independently or reuse a supplied Image with its color settings. Height defaults to the image aspect. Return Object. | py { import bpy }
panel=imagePlane(bpy.data.images.new("Test",8,4),width:.5)"""
    if not isinstance(image,_b.types.Image):
        image = _b.data.images.load(_asset_path(image),check_existing=False)
    w,h = image.size
    if not w or not h:
        raise ValueError('Image could not be decoded')
    height = width*h/w if height is None else height
    if min(width,height)<=0 or not all(map(_math.isfinite,(width,height))):
        raise ValueError('Expected positive image dimensions')
    obj = plane(width,height,collection)
    obj.name = name
    uv = obj.data.uv_layers.new(name='UVMap')
    for loop,point in zip(obj.data.loops,[(0,0),(1,0),(1,1),(0,1)]):
        uv.uv[loop.index].vector = point
    mat = material(image)
    mat.name = name
    if alpha:
        source = findNode(mat,'ShaderNodeTexImage')
        link(source,'Alpha',findNode(mat,'ShaderNodeBsdfPrincipled'),'Alpha')
    assign(obj,mat)
    return obj


def svg(path, width=None, name='Artwork', collection=None):
    """Import a trusted SVG with Blender's SVG curve importer. Center editable paths under an Empty and optionally fit world width. Return root. | art=svg("examples/seal.svg",width:.4)"""
    if width is not None and (not _math.isfinite(width) or width<=0):
        raise ValueError('Expected a positive width')
    target = _collection(collection)
    path = _asset_path(path)
    if not _os.path.isfile(path) or not path.lower().endswith('.svg'):
        raise ValueError('Expected an SVG file')
    if 'svg' not in dir(_b.ops.import_curve):
        raise ValueError('Enable the Blender SVG curve importer')
    initial = set(_b.data.objects)
    groups = set(_b.data.collections)
    if 'FINISHED' not in _b.ops.import_curve.svg(filepath=path):
        raise ValueError('SVG import failed')
    parts = [o for o in _b.data.objects if o not in initial and o.type=='CURVE']
    if not parts:
        raise ValueError('Expected SVG paths')
    _b.context.view_layer.update()
    for o in parts:
        if target not in o.users_collection:
            target.objects.link(o)
        for coll in o.users_collection:
            if coll not in groups and coll!=target:
                coll.objects.unlink(o)
    for coll in set(_b.data.collections)-groups:
        if not coll.objects and not coll.children:
            _b.data.collections.remove(coll)
    lo,hi = _extents(p for o in parts for p in _vertices(o,True,False))
    root = assembly(name,parts,pivot=(lo+hi)*.5,collection=target)
    root.location = (0,0,0)
    if width is not None:
        if hi.x==lo.x:
            raise ValueError('SVG has no horizontal extent')
        root.scale = (width/(hi.x-lo.x),)*3
    _b.context.view_layer.update()
    return root


def decal(on, artwork, face='front', offset=.0001, wrap=False, at=None, subdivisions=None):
    """Mount free planar XY artwork on a target face and parent it. Optional native projection onto a mesh for curved surfaces. World at sets the lateral center. Return artwork. | body=cylinder(.5,1)
label=decal(body,text("A",size:.2),wrap:True)"""
    _free_transform(artwork)
    if subdivisions is None:
        subdivisions = 4 if artwork.type=='MESH' else 2
    if (artwork==on or on in artwork.children_recursive or not _math.isfinite(offset) or offset<0
        or type(subdivisions)!=int or not 0<=subdivisions<=6):
        raise ValueError('Expected independent artwork, nonnegative offset and 0 to 6 subdivisions')
    if wrap and (on.type!='MESH' or artwork.type not in ('MESH','FONT','CURVE') or artwork.children):
        raise ValueError('Wrap a single mesh, text or curve on a mesh')
    q,inv,k,sign = _support_axes(on,face)
    normal = _Vector((0,0,0))
    normal[k] = sign
    up = _Vector((0,1,0) if k==2 else (0,0,1))
    basis = _Matrix((up.cross(normal),up,normal)).transposed().to_quaternion()
    artwork.rotation_euler = (q @ basis).to_euler(artwork.rotation_mode)
    place(artwork,on,face=face,gap=max(offset,.0001) if wrap else offset,at=at,surface=False)
    if wrap:
        if subdivisions:
            modifier(artwork,'SUBSURF',subdivision_type='SIMPLE',levels=subdivisions,render_levels=subdivisions)
        modifier(artwork,'SHRINKWRAP',target=on,wrap_method='PROJECT',use_project_z=True,
                 use_positive_direction=False,use_negative_direction=True,offset=offset)
    parent(artwork,on)
    return artwork


# Category: instancing
def _instance_batch(obj, placements, name, collection=None):
    if obj.type not in {'MESH','CURVE','FONT','SURFACE'}:
        raise ValueError('Expected a geometry object')
    points,angles,sizes = [],[],[]
    for p,q,k in placements:
        if not _math.isfinite(k) or k<=0:
            raise ValueError('Expected positive instance scale')
        points.append(_xyz(p))
        angles.extend(q.to_euler())
        sizes.extend((k,k,k))
    if not points:
        raise ValueError('Need one or more placements')
    batch = mesh(points,name=name,collection=collection)
    # Keep instances editable and cheap. One point mesh, one node group,
    # and a live reference to the source, without realizing any duplicates.
    group = _b.data.node_groups.new(name,'GeometryNodeTree')
    for direction in ('INPUT','OUTPUT'):
        group.interface.new_socket(name='Geometry',in_out=direction,socket_type='NodeSocketGeometry')
    entry = node(group,'NodeGroupInput')
    entry.location = (-650,260)
    info = node(group,'GeometryNodeObjectInfo')
    info.location = (-650,100)
    info.transform_space = 'ORIGINAL'
    setInput(info,'Object',obj)
    setInput(info,'As Instance',True)
    scatter_node = node(group,'GeometryNodeInstanceOnPoints')
    scatter_node.location = (-100,240)
    link(entry,'Geometry',scatter_node,'Points')
    link(info,'Geometry',scatter_node,'Instance')
    for i,(key,values) in enumerate((('Rotation',angles),('Scale',sizes))):
        attr = batch.data.attributes.new('asdb_'+key,'FLOAT_VECTOR','POINT')
        attr.data.foreach_set('vector',values)
        field = node(group,'GeometryNodeInputNamedAttribute')
        field.data_type = 'FLOAT_VECTOR'
        field.location = (-650,-200-i*200)
        setInput(field,'Name',attr.name)
        if i==0:
            euler = node(group,'FunctionNodeEulerToRotation')
            euler.location = (-380,-120)
            link(field,'Attribute',euler,'Euler')
            link(euler,'Rotation',scatter_node,'Rotation')
        else:
            link(field,'Attribute',scatter_node,'Scale')
    output = node(group,'NodeGroupOutput')
    output.location = (160,240)
    link(scatter_node,'Instances',output,'Geometry')
    modifier(batch,'NODES',node_group=group)
    return batch


def instances(obj, roots, align=None, scale=1, seed=0, name='Instances', collection=None):
    """Instance local source geometry on world XYZ points or scatter roots without moving or hiding the original. align:'normal' aims +Z. Scalar scale or seeded (min,max). Return one Geometry Nodes Object. | batch=instances(lookup("Cube"),scatter(sphere(),100),align:"normal",scale:(.01,.04),seed:7)"""
    from random import Random
    rng = Random(seed)
    lo,hi = (scale,scale) if isinstance(scale,(int,float)) else scale
    if align not in (None,'normal') or not 0<lo<=hi or not _math.isfinite(hi):
        raise ValueError('Expected optional normal alignment and ordered positive scale range')
    def placements():
        for root in roots:
            if len(root)==2:
                p,n = root
            else:
                p,n = root,None
            q = _Quaternion()
            if align:
                if n is None:
                    raise ValueError('Normal alignment requires (position,normal) roots')
                q = _direction(_xyz(n)).to_track_quat('Z','Y')
            yield p,q,rng.uniform(lo,hi)
    return _instance_batch(obj,placements(),name,collection=collection)


def radialArray(obj, count, radius, center=(0,0,0), angle=_math.tau, name='Radial', collection=None):
    """Instance local geometry around world +Z at radius BU, +X outward. Full turn omits duplicate, partial arc includes ends. Return one Geometry Nodes Object. | array=radialArray(box(.2,.1,.6),12,2)"""
    _count(count,2)
    if not 0<angle<=_math.tau or not _math.isfinite(radius) or radius<=0:
        raise ValueError('Need positive radius and angle up to one turn')
    center = _xyz(center)
    rotations = (_Quaternion((0,0,1),angle*i/(count-int(angle<_math.tau))) for i in range(count))
    return _instance_batch(obj,((center+q @ _Vector((radius,0,0)),q,1) for q in rotations),name,collection=collection)


def alongPath(obj, path, count, align=True, name='AlongPath', collection=None):
    """Repeat local source geometry along a world path at count samples. Aim +Z along tangent by default. Return one Geometry Nodes Object. | batch=alongPath(lookup("Cube"),spline([(0,0,0),(0,0,8)]),4)"""
    def placements():
        if not align:
            for p in pathPoints(path,count):
                yield p,_Quaternion(),1
        else:
            for t,p,x,y in _frames(path,count,None,0):
                yield p,_Matrix((x,y,x.cross(y))).transposed().to_quaternion(),1
    return _instance_batch(obj,placements(),name,collection=collection)

# Category: rigging


@_contextmanager
def _active_object(active, *others):
    ctx = _b.context
    layer = ctx.view_layer
    selection = list(ctx.selected_objects)
    previous = layer.objects.active
    if ctx.mode!='OBJECT' or any(o.name not in layer.objects or not o.visible_get() or o.hide_select
                                 for o in (active,*others)):
        raise ValueError('Need visible selectable objects in object mode')
    try:
        for o in selection:
            o.select_set(False)
        for o in (active,*others):
            o.select_set(True)
        layer.objects.active = active
        if set(ctx.selected_objects)!={active,*others}:
            raise ValueError('Could not isolate selection')
        yield
    finally:
        for o in ctx.selected_objects:
            o.select_set(False)
        for o in selection:
            o.select_set(True)
        layer.objects.active = previous


@_contextmanager
def _edit_bones(rig):
    if rig.type!='ARMATURE' or rig.library or rig.data.library or rig.data.users!=1:
        raise ValueError('Need a local single-user armature')
    with _active_object(rig):
        if 'FINISHED' not in _b.ops.object.mode_set(mode='EDIT'):
            raise ValueError('Cannot edit armature')
        try:
            yield rig.data.edit_bones
        finally:
            _b.ops.object.mode_set(mode='OBJECT')


def _fresh_bone(rig,name):
    if not isinstance(name,str) or not name.strip() or len(name.encode())>63 or '\0' in name or name in rig.data.bones:
        raise ValueError('Expected a fresh nonblank bone name up to 63 UTF-8 bytes')


def armature(name='Rig', collection=None):
    """Link an empty editable armature Object at world origin without changing selection. | rig=armature("Pilot")"""
    target = _collection(collection)
    obj = _b.data.objects.new(name,_b.data.armatures.new(name))
    target.objects.link(obj)
    return obj


def bone(rig, name, head, tail, parent=None, connected=False, roll=0, deform=True):
    """Create one rest bone in armature-local BU with XYZ pose rotation, optional parent name, connection and roll in radians. Return stable name for later edits. | rig=armature()
root=bone(rig,"Root",(0,0,0),(0,0,1))
bone(rig,"Tip",(0,0,1),(0,0,2),parent:root,connected:True)"""
    _fresh_bone(rig,name)
    a,b = _xyz(head),_xyz(tail)
    if (a-b).length<1e-5 or not _math.isfinite(roll):
        raise ValueError('Need finite roll and bone length >= 0.00001 BU')
    if parent is not None and parent not in rig.data.bones:
        raise ValueError('Unknown parent bone '+str(parent))
    if connected and (parent is None or (a-rig.data.bones[parent].tail_local).length>1e-6):
        raise ValueError('Connected bone must start at parent tail')
    with _edit_bones(rig) as bones:
        item = bones.new(name)
        item.head,item.tail,item.roll,item.use_deform = a,b,roll,deform
        if parent is not None:
            item.parent = bones[parent]
            item.use_connect = connected
    rig.pose.bones[name].rotation_mode = 'XYZ'
    return name


def mirrorBones(rig, axis='X', source='.L', target='.R'):
    """Mirror rest positions, roll orientation, parent links, connect and deform flags by name suffix across local X, Y or Z. Return new names. | rig=armature()
bone(rig,"Arm.L",(.1,0,1),(.6,0,1))
right=mirrorBones(rig)"""
    if axis not in ('X','Y','Z') or not source or not target:
        raise ValueError('Need X, Y or Z and nonempty suffixes')
    ids = {b.name:b.name[:-len(source)]+target for b in rig.data.bones if b.name.endswith(source)}
    if not ids:
        raise ValueError('No bones with suffix '+source)
    for name in ids.values():
        _fresh_bone(rig,name)
    flip = _Matrix.Identity(3)
    i = 'XYZ'.index(axis)
    flip[i][i] = -1
    with _edit_bones(rig) as bones:
        for name,new in ids.items():
            orig = bones[name]
            dest = bones.new(new)
            dest.head,dest.tail = flip @ orig.head,flip @ orig.tail
            dest.align_roll(flip @ orig.z_axis)
            dest.use_deform = orig.use_deform
        for name,new in ids.items():
            orig,dest = bones[name],bones[new]
            if orig.parent:
                parent_name = orig.parent.name
                dest.parent = bones[ids.get(parent_name,parent_name)]
                dest.use_connect = orig.use_connect and (dest.parent.tail-dest.head).length<1e-6
    for name in ids.values():
        rig.pose.bones[name].rotation_mode = 'XYZ'
    return list(ids.values())


def _check_child(obj,rig):
    if (obj.parent or obj.constraints or obj.library or obj.mode!='OBJECT' or
        rig.type!='ARMATURE' or rig.mode!='OBJECT'):
        raise ValueError('Expected a free local object and an armature')
    cursor = rig
    while cursor:
        if cursor==obj:
            raise ValueError('Parent cycle')
        cursor = cursor.parent


def attach(obj, rig, bone, keepWorld=True):
    """Rigidly parent an unparented Object to an ordinary pose bone, preserving current world transform by default. Return Object. | rig=armature()
bone(rig,"Head",(0,0,1),(0,0,2))
attach(sphere(),rig,"Head")"""
    _check_child(obj,rig)
    _b.context.view_layer.update()
    joint = rig.pose.bones[bone]
    if joint.bone.use_relative_parent:
        raise ValueError('Relative bone parenting is unsupported')
    world = rig.matrix_world @ joint.matrix @ _Matrix.Translation((0,joint.bone.length,0))
    inv = world.inverted() if keepWorld else _Matrix.Identity(4)
    obj.parent = rig
    obj.parent_type = 'BONE'
    obj.parent_bone = bone
    obj.matrix_parent_inverse = inv
    _b.context.view_layer.update()
    return obj


def _weight_mesh(obj):
    if obj.type!='MESH' or obj.mode!='OBJECT' or not obj.data.vertices:
        raise ValueError('Expected a nonempty mesh in object mode')


def bind(obj, rig, weights='automatic'):
    """Parent a free mesh to rig with an Armature modifier. Blender automatic heat weights need a single-user mesh with no matching groups. Use 'existing' for authored bone groups. Return modifier. | rig=armature()
bone(rig,"Root",(0,0,-.8),(0,0,.8))
skin=bind(sphere(),rig)"""
    _weight_mesh(obj)
    _check_child(obj,rig)
    names = {b.name for b in rig.data.bones if b.use_deform}
    if not names or any(m.type=='ARMATURE' for m in obj.modifiers):
        raise ValueError('Need deform bones and an unbound mesh')
    common = names.intersection(obj.vertex_groups.keys())
    if weights=='existing':
        if not common:
            raise ValueError('Missing deform groups')
        parent(obj,rig)
        return modifier(obj,'ARMATURE',object=rig)
    if weights!='automatic' or common or obj.data.users!=1 or obj.data.library or not obj.data.polygons:
        raise ValueError('Automatic weights require a single-user surface and fresh bone groups')
    for name,values in _automatic_weights(obj,rig,names).items():
        region(obj,name,values)
    return bind(obj,rig,'existing')


def _automatic_weights(obj,rig,names):
    _b.context.view_layer.update()
    if not rig.matrix_world.to_3x3().determinant():
        raise ValueError('Cannot bind to a singular armature transform')
    # Run bone heat on a disposable copy. A failed solve can still report
    # FINISHED and leave partial or empty groups on the selected mesh.
    tmp = duplicate(obj,linked=False)
    try:
        with _active_object(rig,tmp):
            if 'FINISHED' not in _b.ops.object.parent_set(type='ARMATURE_AUTO',keep_transform=True):
                raise ValueError('Automatic weights cancelled')
        groups = {g.index:g.name for g in tmp.vertex_groups if g.name in names}
        result = {name:{} for name in groups.values()}
        for v in tmp.data.vertices:
            weights_at_v = [(groups[g.group],g.weight) for g in v.groups if g.group in groups and g.weight>0]
            total = sum(w for name,w in weights_at_v)
            if not total or not _math.isfinite(total):
                raise ValueError(f'Automatic weights left vertex {v.index} unbound')
            for name,w in weights_at_v:
                result[name][v.index] = w/total
    finally:
        data = tmp.data
        _b.data.objects.remove(tmp,do_unlink=True)
        _b.data.meshes.remove(data)
    return result


def transferWeights(source, target, groups=None):
    """Interpolate vertex groups at nearest world-space base mesh triangles onto a single-user mesh. All groups or a list of names. Refuse name collisions. Return created groups. | src=plane(1,1)
region(src,"Root",[0,1,2,3])
transferWeights(src,plane(.8,.8))"""
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform
    _weight_mesh(source)
    _weight_mesh(target)
    names = list(source.vertex_groups.keys() if groups is None else groups)
    if (target.data.users!=1 or target.data.library or not names or len(set(names))!=len(names)
        or any(name in target.vertex_groups or name not in source.vertex_groups for name in names)):
        raise ValueError('Need single-user target and unique source group names absent on target')
    _b.context.view_layer.update()
    data = source.data
    data.calc_loop_triangles()
    faces = [tuple(tri.vertices) for tri in data.loop_triangles if tri.area>0]
    if not faces or not source.matrix_world.to_3x3().determinant():
        raise ValueError('Need a nondegenerate surface')
    coords = [source.matrix_world @ v.co for v in data.vertices]
    tree = BVHTree.FromPolygons(coords,faces,all_triangles=True)
    axes = _Matrix.Identity(3)
    weights = {source.vertex_groups[name].index:{} for name in names}
    for v in target.data.vertices:
        pos,_,index,_ = tree.find_nearest(target.matrix_world @ v.co)
        ids = faces[index]
        coeffs = barycentric_transform(pos,*(coords[i] for i in ids),*axes)
        for i,w in zip(ids,coeffs):
            for g in data.vertices[i].groups:
                if g.group in weights and w>0 and g.weight>0:
                    values = weights[g.group]
                    values[v.index] = min(1,values.get(v.index,0)+w*g.weight)
    return [region(target,source.vertex_groups[i].name,values) for i,values in weights.items()]


def pose(rig, bone, rotation=None, location=None, scale=None):
    """Set optional local pose transforms on a named bone. Rotation uses XYZ Euler radians. Return PoseBone. | rig=armature()
bone(rig,"Root",(0,0,0),(0,0,1))
pose(rig,"Root",rotation:(15deg,0,0))"""
    joint = rig.pose.bones[bone]
    r,p,s = (None if v is None else _xyz(v) for v in (rotation,location,scale))
    if r is not None:
        joint.rotation_mode = 'XYZ'
        joint.rotation_euler = r
    if p is not None:
        joint.location = p
    if s is not None:
        joint.scale = s
    _b.context.view_layer.update()
    return joint


def ik(rig, bone, target, chain=2, pole=None, angle=0):
    """Add an inverse kinematics constraint targeting an Object with optional pole Object and pole angle in radians. Chain 0 includes all ancestors. Return constraint. | rig=armature()
bone(rig,"Tip",(0,0,0),(0,0,1))
ik(rig,"Tip",lookup("Cube"),chain:1)"""
    joint = rig.pose.bones[bone]
    _count(chain,0)
    if chain>len(joint.parent_recursive)+1 or chain>255 or not -_math.pi<=angle<=_math.pi:
        raise ValueError('Invalid IK chain length or pole angle')
    for item in (target,) if pole is None else (target,pole):
        if not isinstance(item,_b.types.Object) or item==rig or item in rig.children_recursive:
            raise ValueError('Expected independent IK target object')
    con = joint.constraints.new('IK')
    con.target,con.chain_count = target,chain
    con.pole_target,con.pole_angle = pole,angle
    return con

# Category: animation
def clip(name, frames, loop=False):
    """Make a reusable native Action spanning frame 1 through frames+1 (duration in frame intervals). Loop tracks close at the last sample. Add tracks before play. | walk=clip("Walk",24,loop:True)"""
    if not name.strip() or _count(frames,1)>=_b.types.Action.bl_rna.properties['frame_end'].hard_max:
        raise ValueError('Need a name and a duration within Blender limits')
    action = _b.data.actions.new(name)
    action.use_frame_range = True
    action.frame_start = 1
    action.frame_end = 1+frames
    action.use_cyclic = loop
    action.layers.new(name).strips.new(type='KEYFRAME')
    return action


def _clip_strip(action):
    if (len(action.layers)!=1 or len(action.layers[0].strips)!=1 or len(action.slots)>1
        or not action.use_frame_range or action.frame_start!=1 or action.frame_end<=1):
        raise ValueError('Expected one clip layer with a manual frame range starting at 1')
    return action.layers[0].strips[0]


def _check_rotation_mode(obj,prop):
    # Blender will evaluate inactive rotation channels without moving the bone.
    if prop in ('rotation_euler','delta_rotation_euler'):
        valid = obj.rotation_mode not in ('QUATERNION','AXIS_ANGLE')
    elif prop in ('rotation_quaternion','delta_rotation_quaternion'):
        valid = obj.rotation_mode=='QUATERNION'
    elif prop=='rotation_axis_angle':
        valid = obj.rotation_mode=='AXIS_ANGLE'
    else:
        return
    if not valid:
        raise ValueError(f'{obj.name}: {prop} incompatible with rotation_mode {obj.rotation_mode}')


def _clip_channel(owner,bone,path):
    obj = owner if bone is None else owner.pose.bones[bone]
    prop,index = _property(obj,path)
    if prop=='rotation_axis_angle' and index!=-1:
        raise ValueError('Supply the full (angle,x,y,z) vector for axis-angle rotation')
    rna = obj.bl_rna.properties.get(prop)
    if not rna or rna.type!='FLOAT' or not rna.is_animatable or obj.is_property_readonly(prop):
        raise ValueError('Expected an animatable float or vector property: '+path)
    _check_rotation_mode(obj,prop)
    indices = [index] if index>=0 else list(range(max(1,rna.array_length)))
    return obj.path_from_id(prop),indices


def track(action, owner, bone, path, values, interpolation='LINEAR'):
    """Add a scalar or vector channel to an unused clip from increasing (frame,value) pairs. Use a bone name or None for the owner. Loop tracks start at 1 and close automatically. Return Action. | a=clip("Bounce",24,loop:True)
track(a,lookup("Cube"),None,"location.z",[(1,0),(13,1)])"""
    strip = _clip_strip(action)
    if action.users-int(action.use_fake_user)>0 or action.library:
        raise ValueError('Finish tracks before assigning or playing a clip')
    if action.slots and action.slots[0].target_id_type!=owner.id_type:
        raise ValueError('Clip targets a different ID type')
    if interpolation not in ('LINEAR','BEZIER','CONSTANT'):
        raise ValueError('Expected LINEAR, BEZIER or CONSTANT')
    prop,indices = _clip_channel(owner,bone,path)
    frames = []
    for f,value in values:
        frame = _frame32(f)
        row = (value,) if len(indices)==1 else tuple(value)
        if (not 1<=frame<=action.frame_end or frames and frame<=frames[-1][0]
            or len(row)!=len(indices) or not all(_math.isfinite(_frame32(x)) for x in row)):
            raise ValueError('Need increasing frames in clip range and matching finite values')
        frames.append((frame,row))
    if not frames:
        raise ValueError('Empty track')
    if action.use_cyclic:
        if frames[0][0]!=1:
            raise ValueError('Loop must start at frame 1')
        if frames[-1][0]<action.frame_end:
            frames.append((action.frame_end,frames[0][1]))
        elif not all(_math.isclose(a,b,abs_tol=1e-6) for a,b in zip(frames[0][1],frames[-1][1])):
            raise ValueError('Loop endpoints must match')
    slot = action.slots[0] if action.slots else action.slots.new(owner.id_type,action.name)
    bag = strip.channelbag(slot,ensure=True)
    if any(fc.data_path==prop and fc.array_index in indices for fc in bag.fcurves):
        raise ValueError('Channel already present in '+action.name)
    for j,index in enumerate(indices):
        fc = bag.fcurves.new(prop,index=index,group_name=bone or owner.name)
        points = fc.keyframe_points
        points.add(len(frames))
        points.foreach_set('co',[x for f,row in frames for x in (f,row[j])])
        for point in points:
            point.interpolation = interpolation
            if interpolation=='BEZIER':
                point.handle_left_type = point.handle_right_type = 'AUTO_CLAMPED'
        fc.update()
    return action


def bakeTrack(action, owner, bone, path, sample, step=1, interpolation='LINEAR'):
    """Sample a function of normalized time every step frames, including the end for non-loops. Use None for object channels. Return Action. | fn lift(t) { return 4*t*(1-t) }
a=bakeTrack(clip("Jump",16),lookup("Cube"),None,"location.z",lift)"""
    _clip_strip(action)
    duration = int(action.frame_end)-1
    times = list(range(0,duration,_count(step,1)))
    if not action.use_cyclic:
        times.append(duration)
    return track(action,owner,bone,path,[(1+i,sample(i/duration)) for i in times],interpolation)


def _playable(owner,action,start,repeat):
    strip = _clip_strip(action)
    if not action.slots or action.slots[0].target_id_type!=owner.id_type:
        raise ValueError('Need a populated clip matching the target ID type')
    bag = strip.channelbag(action.slots[0])
    if not bag or not bag.fcurves:
        raise ValueError('Clip has no channels')
    for fc in bag.fcurves:
        owner.path_resolve(fc.data_path)
        base,_,prop = fc.data_path.rpartition('.')
        _check_rotation_mode(owner.path_resolve(base) if base else owner,prop)
    ad = owner.animation_data
    if ad and (ad.action or ad.use_tweak_mode or not ad.use_nla or any(t.is_solo for t in ad.nla_tracks)):
        raise ValueError('Need active NLA without an active action, solo track or tweak mode')
    if type(start)!=int or _count(repeat,1)>1000:
        raise ValueError('Expected integer start and repeat in [1,1000]')
    limits = _b.context.scene.bl_rna.functions['frame_set'].parameters['frame']
    if not limits.hard_min<=start<start+(action.frame_end-1)*repeat<=limits.hard_max:
        raise ValueError('Playback outside Blender frame range')
    return {(fc.data_path,fc.array_index) for fc in bag.fcurves}


def _schedule(owner,action,start,repeat,blend_in=0):
    tracks = owner.animation_data_create().nla_tracks
    layer = tracks.new()
    try:
        layer.name = action.name
        strip = layer.strips.new(action.name,start,action)
        strip.action_slot = action.slots[0]
        strip.action_frame_start = 1
        strip.action_frame_end = action.frame_end
        strip.repeat = repeat
        strip.extrapolation = 'NOTHING'
        strip.blend_in = blend_in
        return layer,strip
    except Exception:
        tracks.remove(layer)
        raise


def play(owner, action, start=1, repeat=1):
    """Schedule a clip in a new native NLA track at integer start for 1–1000 repetitions, without extrapolation. Return NlaStrip. | cube=lookup("Cube")
a=clip("Slide",12)
track(a,cube,None,"location.x",[(1,0),(13,1)])
strip=play(cube,a)"""
    _playable(owner,action,start,repeat)
    return _schedule(owner,action,start,repeat)[1]


def blendClips(owner, first, second, overlap, start=1):
    """Crossfade matching clip channels over a positive integer overlap in frames. Return two NLA strips. | o=lookup("Cube")
a=track(clip("Up",12),o,None,"location.z",[(1,0),(13,1)])
b=track(clip("Down",12),o,None,"location.z",[(1,1),(13,0)])
strips=blendClips(o,a,b,4)"""
    channels = _playable(owner,first,start,1)
    next_start = start+int(first.frame_end)-1-_count(overlap,1)
    other = _playable(owner,second,next_start,1)
    if overlap>min(first.frame_end,second.frame_end)-1:
        raise ValueError('Overlap longer than clip')
    if channels!=other:
        raise ValueError('Crossfade needs matching channels')
    layer,a = _schedule(owner,first,start,1)
    try:
        _,b = _schedule(owner,second,next_start,1,overlap)
        return a,b
    except Exception:
        owner.animation_data.nla_tracks.remove(layer)
        raise

# Category: material
def _rgba(value):
    color = tuple(value)
    if len(color)!=4 or not all(map(_math.isfinite,color)):
        raise ValueError('Expected finite linear RGBA')
    return color


def colorRamp(source, stops, interpolation='LINEAR'):
    """Add a Color Ramp node in a material, world or tree with 2–32 increasing (position,RGBA) stops in [0,1]. Return Node. | m=material()
ramp=colorRamp(m,[(0,#000000),(1,#ffffff)])"""
    pairs = [(_frame32(t),_rgba(c)) for t,c in stops]
    if (not 2<=len(pairs)<=32 or not all(0<=t<=1 for t,c in pairs) or
        any(a[0]>=b[0] for a,b in zip(pairs,pairs[1:])) or
        interpolation not in _b.types.ColorRamp.bl_rna.properties['interpolation'].enum_items.keys()):
        raise ValueError('Expected 2–32 increasing stops and valid ramp interpolation')
    n = node(source,'ShaderNodeValToRGB')
    ramp = n.color_ramp
    ramp.interpolation = interpolation
    ramp.elements.remove(ramp.elements[1])
    for i,(t,color) in enumerate(pairs):
        element = ramp.elements.new(t) if i else ramp.elements[0]
        element.position,element.color = t,color
    return n


def gradient(source, stops, axis='Z', interpolation='LINEAR'):
    """Return a Color Ramp node driven by generated X, Y or Z in a material. Connect its Color output to a shader. | m=material()
g=gradient(m,[(0,#271957),(1,#ef9640)])
link(g,"Color",findNode(m,"ShaderNodeBsdfPrincipled"),"Base Color")"""
    if axis not in ('X','Y','Z'):
        raise ValueError('Expected gradient axis X, Y or Z')
    ramp = colorRamp(source,stops,interpolation)
    coords = node(source,'ShaderNodeTexCoord')
    components = node(source,'ShaderNodeSeparateXYZ')
    coords.location,components.location,ramp.location = (-960,300),(-760,300),(-540,300)
    link(coords,'Generated',components,'Vector')
    link(components,axis,ramp,'Fac')
    return ramp


def fresnel(source, ior=1.5):
    """Add and return a Fresnel node with scalar IOR. Connect Fac to drive a viewing-angle effect. | m=material()
link(fresnel(m),"Fac",findNode(m,"ShaderNodeBsdfPrincipled"),"Coat Weight")"""
    if not 0<ior<=1000:
        raise ValueError('Expected positive IOR up to 1000')
    return setInput(node(source,'ShaderNodeFresnel'),'IOR',ior)


def _emission_material(name,color):
    mat = material(color)
    mat.name = name
    mat.diffuse_color = color
    mat.cycles.emission_sampling = 'NONE'
    mat.node_tree.nodes.remove(findNode(mat,'ShaderNodeBsdfPrincipled'))
    emission = setInput(node(mat,'ShaderNodeEmission'),'Color',color)
    emission.location = (0,260)
    output = findNode(mat,'ShaderNodeOutputMaterial')
    output.location = (410,260)
    return mat,emission,output


def toon(base, shadow=(.04,.03,.06,1), steps=3, direction=(-.4,-.7,.6), name='Toon'):
    """Create a cel-shaded Material with 2–32 emission bands from world normal dot fixed light direction. Independent of scene lights and shadows. | assign(smooth(sphere()),toon(#f2c8ad,shadow:#c98c80,steps:3))"""
    if _count(steps,2)>32:
        raise ValueError('Expected at most 32 steps')
    aim = _direction(_xyz(direction))
    base,shadow = _rgba(base),_rgba(shadow)
    mat,emission,output = _emission_material(name,base)
    geometry = node(mat,'ShaderNodeNewGeometry')
    dot = node(mat,'ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    setInput(dot,'Vector_001',aim)
    ramp = colorRamp(mat,[(i/steps,mix(shadow,base,i/(steps-1))) for i in range(steps)],'CONSTANT')
    geometry.location,dot.location,ramp.location = (-760,280),(-550,280),(-320,280)
    link(geometry,'Normal',dot,'Vector')
    link(dot,'Value',ramp,'Fac')
    link(ramp,'Color',emission,'Color')
    link(emission,'Emission',output,'Surface')
    return mat


def outline(obj, width=.005, color=(.01,.01,.01,1)):
    """Append an inverted hull outline on a single-user mesh. Width is in local BU. Appends an ink material and creates a base slot if missing. Return Solidify modifier. | ink=outline(smooth(sphere()),width:1cm,color:#171625)"""
    if (obj.type!='MESH' or obj.mode!='OBJECT' or obj.data.users!=1 or obj.data.library or
        not obj.data.polygons or not _math.isfinite(width) or width<=0):
        raise ValueError('Expected a single-user mesh with faces and positive width')
    mat,emission,output = _emission_material('Ink',_rgba(color))
    mat.use_backface_culling = True
    geometry = node(mat,'ShaderNodeNewGeometry')
    transparent = node(mat,'ShaderNodeBsdfTransparent')
    combine = node(mat,'ShaderNodeMixShader')
    geometry.location,transparent.location,combine.location = (-230,530),(0,100),(210,280)
    link(geometry,'Backfacing',combine,'Fac')
    link(emission,'Emission',combine,'Shader')
    link(transparent,'BSDF',combine,'Shader_001')
    link(combine,'Shader',output,'Surface')
    if not obj.data.materials:
        assign(obj,material())
    index = len(obj.data.materials)
    assign(obj,mat)
    return modifier(obj,'SOLIDIFY',thickness=width,offset=1,use_flip_normals=True,
                    use_even_offset=True,use_rim=False,material_offset=index)


# Category: lighting
def rimLight(at, target=(0,0,0), power=500, color=(1,1,1,1), size=1, collection=None):
    """Aim a native area light from a chosen back or side position toward a world XYZ or Object target. Size in BU. Return light Object. | rim=rimLight((1,2,3),target:lookup("Cube"),power:300,color:#bceaff)"""
    if not _math.isfinite(size) or size<=0 or not _math.isfinite(power) or power<0:
        raise ValueError('Need positive size and nonnegative power')
    directionTo(_xyz(at),target)
    obj = light(at,power,'AREA',_rgba(color),size,target,collection)
    obj.name = 'Rim'
    return obj


# Component ownership survives saving, re-opening and checkpoint rollback.
_registry = '_asdblend_components'
_owned = '_asdblend_id'


def _components():
    import json
    return json.loads(_b.context.scene.get(_registry,'{}'))


def _component_ids():
    for kind in ('objects','meshes','curves','materials','cameras','lights','armatures','metaballs','lattices','grease_pencils','hair_curves','pointclouds','node_groups','actions'):
        yield from getattr(_b.data,kind,())


def _component_plan(entries, previous, targets, found, refresh=False, shared=()):
    # Follow prerequisites when a block is requested. Only a rebuild
    # invalidates consumers, including those whose dependencies changed.
    deps = {name:inputs for name,inputs,_,_ in entries}
    consumers = {name:set() for name in deps}
    reasons = {name:[] for name in deps}
    rebuilt = {name:set() for name in deps}
    for name,inputs,digest,_ in entries:
        reasons_for_build = reasons[name]
        old = previous.get(name,{})
        for source in set(inputs).union(old.get('deps',())):
            if source in consumers:
                consumers[source].add(name)
        if name in targets:
            reasons_for_build.append('requested')
        if not old:
            reasons_for_build.append('new')
        elif refresh:
            reasons_for_build.append('refresh local imports')
        elif digest!=old['digest']:
            reasons_for_build.append('source or inputs changed')
        if any(token not in found for token in old.get('ids',{})):
            reasons_for_build.append('missing data')

    # A module can create Blender data once per execution. Rebuild its
    # users together without imposing a dependency order on their bodies.
    for first,*others in shared:
        consumers[first].update(others)
        for other in others:
            consumers[other].add(first)
    pending = set(targets or deps)
    visited,dirty = set(),set()
    while pending:
        name = pending.pop()
        if name not in visited:
            visited.add(name)
            pending.update(deps[name])
        if name not in dirty and (reasons[name] or rebuilt[name]):
            dirty.add(name)
            for consumer in consumers[name]:
                rebuilt[consumer].add(name)
            pending.update(consumers[name])
    for name,old in previous.items():
        if name not in deps and dirty.intersection(old['deps']):
            raise ValueError(f'Include dependent component {name} in this build')
    plan = {}
    for name in deps:
        reasons[name].extend('rebuilt '+source for source in sorted(rebuilt[name]))
        status = 'built' if name in dirty else ('kept' if name in previous else 'skipped')
        plan[name] = dict(status=status,reasons=reasons[name] or ['unchanged'])
    return plan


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


def _rebuild(entries, options, shared=()):
    import json
    from time import perf_counter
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
    plan = _component_plan(entries,previous,targets,found,options.get('refresh'),shared)
    result = dict(built=[],kept=[],skipped=[])
    for name,decision in plan.items():
        result[decision['status']].append(name)
    dirty = set(result['built'])
    remove = _replacement_ids(scene,previous,dirty,found)
    if dirty and 'backup' in options:
        options['backup']()
    if remove:
        _b.data.batch_remove(ids=remove)
    for name,deps,digest,build in entries:
        if name not in dirty:
            continue
        before = {item.session_uid for item in _component_ids()}
        start = perf_counter()
        try:
            build()
            _b.context.view_layer.update()
        except Exception as exc:
            exc.add_note(f'Failed component: {name}')
            raise
        elapsed = perf_counter()-start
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
        if options.get('explain'):
            plan[name].update(ms=round(elapsed*1000,3),created=len(refs))
    if dirty:
        scene[_registry] = json.dumps(previous)
    if options.get('explain'):
        result['diagnostics'] = plan
    return result


def _module_loader(sources):
    # One cache per execution, including live edits. Never install project
    # modules in sys.modules or expose the caller's variables to a library.
    import ast, sys, types
    helpers = {k:v for k,v in vars(sys.modules['asdblend']).items() if not k.startswith('_')}
    loaded = {}
    def use(key):
        if key not in loaded:
            source = sources[key]
            name,lines = source['name'],source['map']
            module = types.ModuleType(name)
            module.__dict__.update(helpers,__file__=name,__asdb_use=use)
            tree = ast.parse(source['code'],name)
            for node in ast.walk(tree):
                for attr in ('lineno','end_lineno'):
                    n = getattr(node,attr,None)
                    if n:
                        setattr(node,attr,lines[n-1])
            exec(compile(tree,name,'exec'),vars(module))
            loaded[key] = module
        return loaded[key]
    return use


def _publish_helpers():
    # Bind the library to its own globals before the script runs. A local
    # assignment like mesh = api.grid(...) must not break the next api.grid.
    import sys, types
    module = types.ModuleType('asdblend','Blender helpers from the current asdblend program.')
    previous = sys.modules.get(module.__name__)
    if previous is not None and not getattr(previous,'_asdblend_runtime',False):
        raise ImportError('Another module already owns the name asdblend')
    module._asdblend_runtime = True
    library = globals().copy()
    for name,value in globals().items():
        if not isinstance(name,str):
            continue
        if isinstance(value,types.FunctionType) and value.__globals__ is globals() and _host_inputs.get(name) is not value:
            fn = types.FunctionType(value.__code__,library,name,value.__defaults__,value.__closure__)
            fn.__kwdefaults__ = value.__kwdefaults__
            library[name] = value = fn
        elif name not in ('srgb','linear','cycles'):
            continue
        if not name.startswith('_'):
            setattr(module,name,value)
    sys.modules[module.__name__] = module


_publish_helpers()
globals().update(_host_inputs)
del _host_inputs
