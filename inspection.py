"""Read-only scene queries used by live sessions and one-shot inspection."""
from collections import Counter, defaultdict


def _animation(owner):
    return [dict(path=c.data_path, index=c.array_index, frames=list(c.range()))
            for c in _channels(owner)] if owner else []


def _action_info(owner):
    ad = getattr(owner,'animation_data',None)
    if not ad or not ad.action:
        return None
    a,slot = ad.action,ad.action_slot
    return dict(name=a.name,users=a.users-int(a.use_fake_user),
                slot=slot.identifier if slot else None,
                slotUsers=[dict(type=u.id_type,name=u.name) for u in slot.users()] if slot else [])


def _clips(owner):
    ad = owner.animation_data
    if not ad:
        return []
    return [dict(track=t.name,action=s.action.name,start=s.frame_start,end=s.frame_end,
                 repeat=s.repeat,blendIn=s.blend_in,blendOut=s.blend_out,
                 muted=t.mute or s.mute or not ad.use_nla)
            for t in ad.nla_tracks for s in t.strips if s.action]


def _bones(obj):
    return [dict(name=b.name,parent=b.parent.name if b.parent else None,
                 head=list(obj.matrix_world @ b.head),tail=list(obj.matrix_world @ b.tail),
                 deform=b.bone.use_deform,constraints=[c.type for c in b.constraints])
            for b in obj.pose.bones] if obj.pose else []


def _bounds(o):
    try:
        b = bbox(o)
    except ValueError:
        return None
    return dict(min=list(b.min),max=list(b.max),center=list((b.min+b.max)/2),dimensions=list(b.max-b.min))


def _keys(o):
    keys = getattr(o.data,'shape_keys',None)
    return [dict(name=k.name,value=k.value,min=k.slider_min,max=k.slider_max)
            for k in keys.key_blocks] if keys else []


def _custom(owner):
    items = _node_inputs(owner) if isinstance(owner,_b.types.NodesModifier) else owner.items()
    return {k:v for k,v in items if not k.startswith('_') and isinstance(v,(int,float,bool,str))}


def _node_inputs(mod):
    if not hasattr(mod,'properties'):
        yield from mod.items()
    elif mod.node_group:
        inputs = mod.properties.inputs
        for socket in mod.node_group.interface.items_tree:
            if socket.item_type=='SOCKET' and socket.in_out=='INPUT':
                item = getattr(inputs,socket.identifier,None)
                if hasattr(item,'value'):
                    yield socket.identifier,item.value


def _parameters(o):
    mods = {}
    for m in o.modifiers:
        values = _custom(m) if m.type=='NODES' else {}
        for p in m.bl_rna.properties:
            if p.is_readonly or p.is_hidden or p.type not in ('FLOAT','INT','BOOLEAN','ENUM'):
                continue
            value = getattr(m,p.identifier)
            values[p.identifier] = list(value) if getattr(p,'is_array',False) or isinstance(value,set) else value
        mods[m.name] = values
    shaders = {}
    for slot in o.material_slots:
        if not slot.material or not slot.material.node_tree:
            continue
        shaders[slot.name] = {
            n.name:{s.identifier:s.default_value if s.type in ('VALUE','INT','BOOLEAN') else list(s.default_value)
                    for s in n.inputs if s.enabled and not s.is_linked and s.type in ('VALUE','INT','BOOLEAN','RGBA','VECTOR')}
            for n in slot.material.node_tree.nodes if n.inputs}
    return dict(location=list(o.location),rotation=list(o.rotation_euler),scale=list(o.scale),
                custom=_custom(o),keys=_keys(o),modifiers=mods,shaders=shaders)


def _relations(o):
    if o.parent:
        yield dict(object=o.parent.name,via='parent')
    for prop,items in (('modifier',o.modifiers),('constraint',o.constraints)):
        for item in items:
            for p in item.bl_rna.properties:
                if p.type=='POINTER' and p.fixed_type.identifier=='Object':
                    target = getattr(item,p.identifier)
                    if target:
                        yield dict(object=target.name,via=prop,name=item.name,property=p.identifier)
            if prop=='modifier' and item.type=='NODES':
                for key,value in _node_inputs(item):
                    if isinstance(value,_b.types.Object):
                        yield dict(object=value.name,via=prop,name=item.name,property=key)
                if item.node_group:
                    for n in item.node_group.nodes:
                        if n.type=='OBJECT_INFO' and not n.inputs['Object'].is_linked:
                            target = n.inputs['Object'].default_value
                            if target:
                                yield dict(object=target.name,via=prop,name=item.name,property=n.name)
    if o.type=='CAMERA' and o.data.dof.focus_object:
        yield dict(object=o.data.dof.focus_object.name,via='focus')


def _instance_count(o,evaluated):
    # Geometry Nodes stores one point per direct placement. The dependency
    # graph flattens nested batches under the same parent.
    nodes = any(m.type=='NODES' for m in o.modifiers)
    if nodes and hasattr(evaluated,'evaluated_geometry'):
        geometry = evaluated.evaluated_geometry()
        points = geometry.instances_pointcloud()
        if points is not None:
            return len(points.points)
    # Blender pads unused persistent ID slots with INT_MAX. Collection
    # instances use one slot per level, Geometry Nodes placements use two.
    depth = 2 if nodes else 1
    return sum(1 for i in _b.context.evaluated_depsgraph_get().object_instances
               if i.is_instance and i.parent and i.parent.original==o
               and i.persistent_id[depth]==0x7fffffff)


def _details(o,fields=None):
    evaluated = o.evaluated_get(_b.context.evaluated_depsgraph_get())
    m = evaluated.matrix_world
    # Delay geometry conversion and data-user scans until explicitly needed.
    values = dict(name=lambda:o.name, type=lambda:o.type, collections=lambda:[c.name for c in o.users_collection],
                  parent=lambda:o.parent.name if o.parent else None, children=lambda:[c.name for c in children(o)],
                  local=lambda:list(evaluated.matrix_local.translation), origin=lambda:list(m.translation),
                  matrixWorld=lambda:[list(row) for row in m],bounds=lambda:_bounds(o),
                  viewport=lambda:o.visible_get(),hideRender=lambda:evaluated.hide_render,
                  materials=lambda:[dict(name=s.name,users=s.material.users if s.material else 0,link=s.link)
                                    for s in o.material_slots],
                  modifiers=lambda:[dict(name=x.name,type=x.type,viewport=x.show_viewport,render=x.show_render)
                                    for x in evaluated.modifiers],
                  constraints=lambda:[dict(name=x.name,type=x.type,target=getattr(getattr(x,'target',None),'name',None))
                                      for x in evaluated.constraints],
                  data=lambda:o.data.name if o.data else None,
                  dataObjects=lambda:[x.name for x in _b.data.objects if x.data==o.data] if o.data else [],
                  animation=lambda:_animation(o),dataAnimation=lambda:_animation(o.data),keys=lambda:_keys(o))
    if o.type=='CAMERA':
        values['lens'] = lambda:evaluated.data.lens
    if fields is not None:
        values.update(action=lambda:_action_info(o),dataAction=lambda:_action_info(o.data))
        values.update(parameters=lambda:_parameters(o),dependencies=lambda:list(_relations(o)),custom=lambda:_custom(o))
        values.update(bones=lambda:_bones(evaluated),clips=lambda:_clips(o),
                      instanceCount=lambda:_instance_count(o,evaluated))
        invalid = set(fields)-values.keys()
        if invalid:
            raise ValueError('Unknown field for '+o.name+': '+', '.join(sorted(invalid)))
    return {k:values[k]() for k in (fields or values)}


def _picker(cam,size):
    w,h = size
    scene = _b.context.scene
    graph = _b.context.evaluated_depsgraph_get()
    lo,hi = _extents(cam.data.view_frame(scene=scene))
    mat = cam.matrix_world.normalized()
    if cam.data.type not in ('PERSP','ORTHO'):
        raise ValueError('Need a perspective or orthographic camera')
    def query(x,y):
        if not (0<=x<w and 0<=y<h):
            raise ValueError('Pixel outside frame')
        p = _Vector((lo.x+(hi.x-lo.x)*(x+.5)/w,hi.y-(hi.y-lo.y)*(y+.5)/h,lo.z))
        if cam.data.type=='PERSP':
            direction = p.normalized()
            origin = _Vector((0,0,0))
        else:
            origin,direction = _Vector((p.x,p.y,0)),_Vector((0,0,-1))
        scale = -1/direction.z
        start = mat @ (origin+direction*(cam.data.clip_start*scale))
        ray = mat.to_3x3() @ direction
        remaining = (cam.data.clip_end-cam.data.clip_start)*scale
        while remaining>0:
            hit,point,normal,face,obj,_ = scene.ray_cast(graph,start,ray,distance=remaining)
            if not hit:
                return None
            if not obj.hide_render and obj.visible_camera:
                return dict(name=obj.name,point=list(point),normal=list(normal),face=face)
            step = (point-start).length+max(1e-6,point.length*1e-6)
            remaining -= step
            start += ray*step
    return query


def _region_hits(cam,size,region,fields):
    left,top,width,height = map(int,region.split(','))
    if min(left,top)<0 or min(width,height)<1 or left+width>size[0] or top+height>size[1]:
        raise ValueError('Region outside frame')
    pick = _picker(cam,size)
    hits = Counter()
    cols,rows = min(32,width),min(32,height)
    for j in range(rows):
        for i in range(cols):
            hit = pick(left+int((i+.5)*width/cols),top+int((j+.5)*height/rows))
            if hit:
                hits[hit['name']] += 1
    objects = []
    for name,count in hits.most_common():
        item = dict(name=name,hits=count)
        if fields:
            item.update(_details(lookup(name),fields))
        objects.append(item)
    return dict(samples=rows*cols,objects=objects)


def _report(options,changed):
    if options.get('devices'):
        prefs, types = _devices()
        return dict(backends=['CPU']+types, configured=prefs.compute_device_type,
                    devices=[dict(name=d.name,type=d.type,enabled=d.use) for d in prefs.devices])
    scene = _b.context.scene
    r = scene.render
    cam = scene.objects[options['view']] if 'view' in options else scene.camera
    fields = options['fields'].split(',') if 'fields' in options else None
    compact = fields or any(k in options for k in ('at','region','landmarks','changed','shared','dependents','components'))
    report = {} if compact else dict(scene=scene.name, frame=_current_frame(scene), objects=len(scene.objects),
                  types=Counter(o.type for o in scene.objects),collections=len(scene.collection.children_recursive),
                  camera=cam.name if cam else None,
                  render=dict(engine=r.engine,width=r.resolution_x,height=r.resolution_y,
                              percent=r.resolution_percentage,fps=r.fps/r.fps_base,
                              start=scene.frame_start,end=scene.frame_end))
    if 'find' in options and not options.get('changed'):
        report['matches'] = [_details(o,['name',*fields] if fields else ['name','type','viewport','hideRender'])
                             for o in find(options['find'])]
    if 'object' in options or options.get('camera'):
        o = scene.objects[options['object']] if 'object' in options else cam
        if not o:
            raise ValueError('No active camera')
        report['object'] = _details(o,fields)
    if 'at' in options or 'region' in options or 'landmarks' in options:
        if not cam or cam.type!='CAMERA':
            raise ValueError('Expected camera')
        with _resolution(scene,options.get('size')) as size:
            cam = cam.evaluated_get(_b.context.evaluated_depsgraph_get())
            report['size'] = size
            if 'at' in options:
                hit = report['hit'] = _picker(cam,size)(*map(int,options['at'].split(',')))
                if fields and hit:
                    hit.update(_details(scene.objects[hit['name']],fields))
            if 'region' in options:
                report['region'] = _region_hits(cam,size,options['region'],fields)
            if 'landmarks' in options:
                names = options['landmarks'].split(',')
                report['landmarks'] = dict(zip(names,landmarks(cam,[scene.objects[n] for n in names],size)))
    if options.get('changed'):
        from fnmatch import fnmatchcase
        pattern = options.get('find','*').casefold()
        report['changed'] = {k:[name for name in names if fnmatchcase(name.casefold(),pattern)]
                             for k,names in changed.items()}
    if options.get('shared'):
        users = defaultdict(set)
        for o in scene.objects:
            for slot in o.material_slots:
                if slot.material:
                    users[slot.name].add(o.name)
        report['shared'] = {m:sorted(objects) for m,objects in users.items() if len(objects)>1}
    if 'dependents' in options:
        target = scene.objects[options['dependents']]
        report['dependents'] = [dict(rel,object=o.name) for o in scene.objects for rel in _relations(o)
                                if rel['object']==target.name]
    if options.get('components'):
        report['components'] = {n:dict(deps=c['deps'],ids=list(c['ids'].values())) for n,c in _components().items()}
    return report


def _profile_materials(materials):
    import re
    families = defaultdict(list)
    images, visited = set(), set()
    def visit(tree):
        if not tree or tree in visited:
            return
        visited.add(tree)
        for node in tree.nodes:
            if node.type=='GROUP':
                visit(node.node_tree)
            elif node.type in ('TEX_IMAGE','TEX_ENVIRONMENT') and node.image:
                images.add(node.image)
    for mat in materials:
        families[re.sub(r'\.\d{3,}$','',mat.name)].append(mat.name)
        visit(mat.node_tree)
    large = []
    for img in images:
        w,h = img.size
        if max(w,h)>4096:
            large.append(dict(name=img.name,width=w,height=h))
    similar = sorted(sorted(names) for names in families.values() if len(names)>1)
    return similar, sorted(large,key=lambda row:row['name'])


def _scene_profile(options):
    scene = _b.context.scene
    geometry = dict(meshes=0,vertices=0,triangles=0,hairFibers=0,hairPoints=0)
    roles, materials = defaultdict(list), set()
    hidden, blocked, candidates = [], [], []
    hair, meshes, hair_targets = [], [], []
    for o in scene.objects:
        role = mobility(o)
        roles[role].append(o.name)
        if o.hide_render:
            hidden.append(o.name)
            continue
        if o.type=='MESH':
            data = o.data
            # Blender polygons have n-2 triangles. Avoid allocating loop triangles.
            triangles = len(data.loops)-2*len(data.polygons)
            geometry['meshes'] += 1
            geometry['vertices'] += len(data.vertices)
            geometry['triangles'] += triangles
            meshes.append(dict(name=o.name,triangles=triangles))
            if role=='STATIC':
                source = _motion_source(o)
                if source is None:
                    candidates.append(o.name)
                elif source:
                    blocked.append(dict(name=o.name,source=source))
        elif o.type=='CURVES':
            fibers,points = len(o.data.curves),len(o.data.points)
            geometry['hairFibers'] += fibers
            geometry['hairPoints'] += points
            hair.append(dict(name=o.name,fibers=fibers,points=points))
            if fibers>=4 and o.is_editable:
                hair_targets.append((o,o.data))
        materials.update(slot.material for slot in o.material_slots if slot.material)

    similar, large = _profile_materials(materials)
    hair.sort(key=lambda row:(-row['points'],row['name']))
    meshes.sort(key=lambda row:(-row['triangles'],row['name']))
    candidates.sort()
    suggestions = []
    if hair_targets and scene.camera:
        suggestions.append('Compare hair density at 100%, 50% and 25% (--benchmark hair)')
    if candidates:
        suggestions.append('Compare indirect lighting on static mesh copies with the original')
    data = dict(scene=scene.name,frame=_current_frame(scene),geometry=geometry,
                hair=hair,meshes=meshes,mobility=roles,staticMeshes=candidates,
                blockedStatic=blocked,hideRender=hidden,
                similarMaterialNames=similar,largeTextures=large,suggestions=suggestions)
    if options.get('benchmark'):
        data['benchmark'] = _hair_benchmark(scene,hair_targets,options.get('output'))
    return data


def _profile_text(data):
    lines = [f"{data['scene']}  frame {data['frame']}",'Geometry (base data per object, excluding hide_render)']
    for key,label in (('meshes','Meshes'),('vertices','Vertices'),('triangles','Triangles'),
                      ('hairFibers','Hair fibers'),('hairPoints','Hair points')):
        lines.append(f"  {label:<18}{data['geometry'][key]:>12,}")
    for item in data['hair'][:5]:
        lines.append(f"  {item['name']}  {item['fibers']:,} fibers / {item['points']:,} points")
    for item in data['meshes'][:5]:
        lines.append(f"  {item['name']}  {item['triangles']:,} triangles")
    lines.append('Mobility')
    for role,names in sorted(data['mobility'].items()):
        lines.append(f'  {role}  {len(names):,}')
    lines.append(f"  Static mesh candidates  {len(data['staticMeshes']):,}")
    for key,label,describe in (
        ('blockedStatic','Static tags with motion risks',lambda x:x['name']+' via '+x['source']),
        ('hideRender','Render-disabled objects',str),
        ('similarMaterialNames','Similar material names',lambda x:', '.join(x[:5])),
        ('largeTextures','Material images over 4096 px',lambda x:f"{x['name']}  {x['width']}x{x['height']}"),
        ('suggestions','Suggested benchmarks',str)):
        if data[key]:
            lines.append(f"{label} ({len(data[key])})")
            lines.extend('  '+describe(item) for item in data[key][:5])
    if 'benchmark' in data:
        bench = data['benchmark']
        lines.append(f"Hair benchmark (Cycles CPU, {bench['size']}, 1 sample, two runs per setting)")
        for row in bench['results']:
            lines.append(f"  {row['density']}%  {row['fibers']:,} fibers  {row['seconds']:.4f}s  "
                         f"{row['savedPercent']:+.1f}% time saved  RGBA mean absolute error {row['mae']:.5f}")
        if bench['output']:
            lines.append("  Sheet (100%, 50%, 25%)  "+bench['output'])
    return '\n'.join(lines)
