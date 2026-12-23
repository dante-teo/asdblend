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
        start = time.perf_counter()
        exec(case[lang], env)
        row.append((time.perf_counter()-start)*1000)
        outputs.append(eval(case['probe'],env))
    if outputs[0] != outputs[1]:
        raise ValueError(case['name'],str(outputs[0])[:150],str(outputs[1])[:150])
    if case['name']=='Views':
        assert outputs[0][0]!=outputs[0][1] and len(set(outputs[0][0]))>10
    times.append(row)
json.dump(times,open('results.json','w'))
