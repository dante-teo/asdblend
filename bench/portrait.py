"""Common fixture and independent scorer for the five-edit workflow."""
import bpy as b
from pathlib import Path
import sys
import json
import math
import numpy as np


def setup():
    b.ops.wm.read_factory_settings(use_empty=True)
    s = b.context.scene
    b.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16)
    obj = b.context.object
    obj.name = 'Face'
    for p in obj.data.polygons:
        p.use_smooth = True
    b.ops.object.camera_add(location=(0,-6,0), rotation=(math.pi/2,0,0))
    s.camera = b.context.object
    s.camera.data.sensor_fit = 'HORIZONTAL'
    s.camera.data.sensor_width = 36
    s.camera.data.lens = 50
    b.ops.object.light_add(type='AREA',location=(-2,-3,3))
    lamp = b.context.object
    lamp.rotation_euler = (-lamp.location).to_track_quat('-Z','Y').to_euler()
    lamp.data.energy = 420
    lamp.data.shape = 'DISK'
    lamp.data.size = 3
    s.render.engine = 'CYCLES'
    s.render.resolution_percentage = 100
    s.render.resolution_x = s.render.resolution_y = 48
    s.cycles.samples = 1
    s.cycles.use_denoising = False
    s.render.image_settings.file_format = 'PNG'
    dest = Path.cwd()/'base.blend'
    if dest.exists():
        raise FileExistsError(dest)
    assert 'FINISHED' in b.ops.wm.save_as_mainfile(filepath=str(dest),copy=True)


def image(path):
    data = b.data.images.load(str(path),check_existing=False)
    assert tuple(data.size)==(48,48), path
    data.colorspace_settings.name='Non-Color'
    return np.array(data.pixels[:]).reshape(48,48,4)


def verify(folder, reference):
    # Grade the saved artifact as well as the supplied review PNGs.
    b.ops.wm.open_mainfile(filepath=str(folder/'final.blend'),use_scripts=False)
    face,hair = (b.data.objects[n] for n in ('Face','Hair'))
    cam = b.context.scene.camera.data
    assert len(hair.data.splines)==24 and abs(hair.data.bevel_depth-.05)<1e-6
    assert all(len(s.points)==3 and abs(s.points[-1].radius-.2)<1e-5 for s in hair.data.splines)
    keys = face.data.shape_keys.key_blocks
    assert abs(keys['Cheek'].value-.55)<1e-5
    for a,c in zip(keys['Basis'].data,keys['Cheek'].data):
        t = max(0,1-math.dist(a.co,(.45,-.85,0))/.65)
        assert abs(c.co.y-a.co.y+.16*t*t*(3-2*t))<1e-5
    tree = face.active_material.node_tree
    assert {'TEX_NOISE','BUMP','BSDF_PRINCIPLED'} <= {n.type for n in tree.nodes}
    assert abs(cam.lens-72)<.001 and abs(cam.shift_x-1/48)<1e-5 and abs(cam.shift_y+3/48)<1e-5
    errors = []
    last = None
    for i in range(1,6):
        name = f'{i}.png'
        expected = image(reference/name)
        actual = image(folder/name)
        assert actual[:,:,:3].std()>.04, name
        assert last is None or not np.array_equal(last,actual), name
        last = actual
        delta = np.abs(actual-expected)
        # CPU floating point and camera fitting can perturb individual samples.
        assert delta.mean()<=.001 and (delta>.05).mean()<=.005,(name,delta.mean(),delta.max())
        errors.append(dict(mae=float(delta.mean()),max=float(delta.max())))
    s = b.context.scene
    assert (s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage)==(48,48,100)
    assert s.render.engine=='CYCLES' and s.cycles.samples==1
    s.render.use_compositing = s.render.use_sequencer = False
    s.render.use_multiview = False
    s.cycles.device = 'CPU'
    s.render.image_settings.file_format = 'PNG'
    s.render.filepath = str(Path.cwd()/'reopened.png')
    assert 'FINISHED' in b.ops.render.render(write_still=True)
    delta = np.abs(image(s.render.filepath)-last)
    assert delta.mean()<=.001 and (delta>.05).mean()<=.005, ('saved render mismatch',delta.mean(),delta.max())
    return errors


if sys.argv[-1]=='init':
    setup()
else:
    reference, *folders = [Path(p) for p in sys.argv[sys.argv.index('--')+1:]]
    results = {folder.name:verify(folder,reference) for folder in folders}
    print('ASDB_SCORE '+json.dumps(results))
