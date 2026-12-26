"""Render and compare independent edits against the same saved fixture."""
import json
import statistics
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


def pixels(scene, task, label):
    focus = Vector(task['focus'])
    cam = scene.camera
    direction = Vector((0, -1, .23 if task.get('probe') == 'lamps' else .04))
    cam.location = focus + direction * (task['extent'] * 2)
    cam.rotation_euler = (-direction).to_track_quat('-Z','Y').to_euler()
    cam.data.lens = 72
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 2
    scene.cycles.seed = 6
    scene.cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = 96
    path = Path(label+'.png').resolve()
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    image = bpy.data.images.load(str(path),check_existing=False)
    try:
        return np.asarray(image.pixels[:]).reshape(96,96,4)[:,:,:3]
    finally:
        bpy.data.images.remove(image)


def probe(task, env):
    scene = bpy.context.scene
    if task.get('probe')=='pose':
        samples = []
        for frame in (2,8,14,20,26,32,44):
            scene.frame_set(frame)
            samples.append(list(env['r'].pose.bones['Head'].tail))
        assert np.linalg.norm(np.subtract(samples[1],samples[3]))>.1
        return samples
    graph = bpy.context.evaluated_depsgraph_get()
    if task.get('probe')=='lamps':
        points = [tuple(i.matrix_world.translation) for i in graph.object_instances
                  if i.object.data and i.object.data.original==env['lamp'].data
                  and (i.is_instance or i.object.original!=env['lamp'])]
        assert len(points)==9
        return sorted(points,key=lambda p:p[1])
    obj = env['o'].evaluated_get(graph)
    assert obj.data.polygons and all(p.area>0 for p in obj.data.polygons)
    return [list(obj.matrix_world @ v.co) for v in obj.data.vertices]


def run(task, helpers, name, images):
    bpy.ops.wm.open_mainfile(filepath=str(Path('courier.blend').resolve()))
    scene = bpy.context.scene
    env = helpers.copy()
    code = task['edits'][name]['code']
    start = time.perf_counter()
    exec(code,env)
    bpy.context.view_layer.update()
    ms = (time.perf_counter()-start)*1000
    scene.frame_set(task['frame'])
    if name not in images:
        images[name] = pixels(scene,task,task['name']+name)
    return ms,probe(task,env)


data = json.loads(Path('tasks.json').read_text())
runtimes = {}
for label,source in data['runtime'].items():
    runtimes[label] = {}
    exec(source,runtimes[label])
results = []
for task in data['tasks']:
    bpy.ops.wm.open_mainfile(filepath=str(Path('courier.blend').resolve()))
    bpy.context.scene.frame_set(task['frame'])
    baseline = pixels(bpy.context.scene,task,task['name']+'base')
    images = {}
    times = {label:[] for label in runtimes}
    for i in range(3):
        probes = {}
        for label in (list(runtimes) if i%2==0 else list(reversed(runtimes))):
            ms,probes[label] = run(task,runtimes[label],label,images)
            times[label].append(ms)
        np.testing.assert_allclose(probes['old'],probes['current'],atol=1e-5,rtol=0,err_msg=task['name'])
    mae = float(abs(images['old']-images['current']).mean())
    changed = int(np.any(abs(images['current']-baseline)>.025,axis=2).sum())
    assert changed>10 and mae<.01,(task['name'],changed,mae)
    results.append(dict(old=statistics.median(times['old']),current=statistics.median(times['current']),
                        changed=changed,mae=mae))
Path('results.json').write_text(json.dumps(dict(blender=bpy.app.version_string,results=results)))
