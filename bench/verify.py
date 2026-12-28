import bpy, os, sys, json, time
sys.path.insert(0, os.getcwd())
times = []
for case in json.load(open('cases.json')):
    row, outputs = [], []
    for lang in ('py', 'code'):
        bpy.ops.wm.read_factory_settings(use_empty=False)
        s = bpy.context.scene
        s.cycles.use_denoising = False
        o = bpy.data.objects['Cube']
        o.vertex_groups.new(name='tip').add([0,1], .5, 'REPLACE')
        img = bpy.data.images.new('tile', 4, 4)
        img.filepath_raw = os.path.abspath('tile.png')
        img.save()
        views = [(0,-6,2),(4,-5,2)]
        paths = [os.path.abspath(lang+str(i)+'.png') for i in range(2)]
        env = dict(bpy=bpy,s=s,o=o,views=views,p=views[0],paths=paths)
        name = case['name']
        if name=='Discovery':
            for i in range(1000):
                s.collection.objects.link(bpy.data.objects.new(str(i),None))
            o.name='Mirror'
            old=o.copy()
            s.collection.objects.link(old)
            old.hide_viewport=True
        if name=='Outline':
            env['outline']=[(-1,0,0),(-.5,-1,0),(1,-.7,0),(.8,.6,0),(0,1,0)]
        if name=='Shared material':
            env['other']=o.copy()
            s.collection.objects.link(env['other'])
        if name=='Drawer':
            item=env['item']=bpy.data.objects.new('Item',None)
            s.collection.objects.link(item)
            o.location.x=2
            item.location=(2,0,.3)
        if name=='Sound cue':
            import wave
            with wave.open('tap.wav','wb') as tone:
                tone.setparams((1,2,48000,0,'NONE',''))
                tone.writeframes(bytes(96000))
        if name in ('Scoped edit','Camera focus','Review frames','Screen hold'):
            env['c']=s.camera
            for f in (1,11,21):
                o.location=(f/20,int(f==11),0)
                o.keyframe_insert(data_path="location",frame=f)
            s.frame_set(1)
            env['folder']=os.path.abspath(lang)
        bpy.context.view_layer.update()
        start = time.perf_counter()
        exec(case[lang], env)
        row.append((time.perf_counter()-start)*1000)
        outputs.append(eval(case['probe'],env))
    if outputs[0] != outputs[1]:
        raise ValueError(case['name'],str(outputs[0])[:150],str(outputs[1])[:150])
    if name=='Discovery':
        assert len(outputs[0])==1
    if name=='Review frames':
        assert len(set(map(tuple,outputs[0])))>1
    if case['name']=='Views':
        assert outputs[0][0]!=outputs[0][1] and len(set(outputs[0][0]))>10
    times.append(row)
json.dump(times,open('results.json','w'))

def model_probe(root):
    def xyz(point):
        return tuple(round(x, 6) for x in point)
    def geometry(obj):
        if obj.type == 'MESH':
            # Blender's UV sphere operator can reorder polygons and rotate their
            # first loop. Preserve coordinates, connectivity and winding.
            coords = [xyz(v.co) for v in obj.data.vertices]
            def polygon(face):
                points = tuple(coords[i] for i in face.vertices)
                return min(points[i:]+points[:i] for i in range(len(points))), face.use_smooth
            return sorted(coords), sorted(map(polygon,obj.data.polygons))
        path = obj.data.splines[0]
        return (path.use_cyclic_u, obj.data.bevel_depth, [xyz(p.co) for p in path.points])
    assert root.children
    return {o.name: (o.type, o.parent.name, xyz(o.location), xyz(o.rotation_euler), xyz(o.scale),
                     o.active_material.name, [(m.type, m.width, m.segments) for m in o.modifiers],
                     geometry(o)) for o in root.children_recursive}


if os.path.exists('modeling.json'):
    for case in json.load(open('modeling.json')):
        results = []
        for style in ('before', 'after'):
            bpy.ops.wm.read_factory_settings(use_empty=False)
            env = {}
            exec(case[style], env)
            results.append(model_probe(env['g']))
        assert results[0] == results[1], case['name']
