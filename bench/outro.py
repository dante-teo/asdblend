"""Single-threaded, in-memory revision of the retained Anna v9 scene."""
import json
from inspect import isfunction, signature, Parameter
from pathlib import Path
from time import perf_counter

import bpy
import numpy as np

root = Path(__file__).resolve().parents[1]
legacy,helpers = {},{}
exec(Path('legacy.py').read_text(),legacy)
exec((root/'runtime.py').read_text(),helpers)
# Only the fixture and motion data are shared. Each script gets its own
# implementation of every public helper. No arm imports the other library.
arms = {'py':('python',{}),'legacy':('asdblend050',legacy),'code':('asdblend',helpers)}
settings = json.loads(Path('jobs.json').read_text())
s = bpy.context.scene
original = s.camera
path = s.objects['Focus path']
assert (s.frame_start,s.frame_end,s.render.fps,s.render.fps_base)==(1,271,60,1)
assert (s.render.resolution_x,s.render.resolution_y,s.render.resolution_percentage)==(2160,3840,100)
assert len(s.sequence_editor.strips)==9
s.render.engine = 'CYCLES'
s.cycles.device = 'CPU'
s.cycles.samples = 1
s.cycles.use_denoising = False
s.cycles.use_animated_seed = False
s.render.resolution_percentage = 100
s.render.resolution_x,s.render.resolution_y = 54,96
s.render.use_sequencer = False
s.render.use_compositing = False
s.render.image_settings.media_type = 'IMAGE'
s.render.image_settings.file_format = 'PNG'
s.render.image_settings.color_depth = '8'
report = dict(blender=bpy.app.version_string,objects=len(s.objects),frames=s.frame_end,
              materials=len(bpy.data.materials),strands=sum(len(o.data.curves) for o in s.objects if o.type=='CURVES'),
              strips=len(s.sequence_editor.strips),pairs=[])


def check_public_api(older,current):
    checked = 0
    for name,fn in older.items():
        if name.startswith('_') or not isfunction(fn):
            continue
        before = list(signature(fn).parameters.values())
        after = list(signature(current[name]).parameters.values())
        assert after[:len(before)]==before, name
        assert all(p.default is not Parameter.empty for p in after[len(before):]), name
        checked += 1
    return checked


report['compatibleSignatures'] = check_public_api(legacy,helpers)


def curves(o):
    ad = o.animation_data
    return ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves


def trajectory(c):
    rows = []
    for i in range(2,543):
        s.frame_set(i//2,subframe=(i%2)*.5)
        rows.append((*c.location,*c.rotation_euler,c.data.lens,c.data.dof.focus_distance))
    return np.array(rows)


def proofs(c):
    if not settings['proofs']:
        return {}
    result = {}
    s.camera = c
    for f in (1,60,93,169,271):
        s.frame_set(f)
        s.render.filepath = str(Path('proof.png').resolve())
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(s.render.filepath,check_existing=False)
        try:
            img.colorspace_settings.name = 'Non-Color'
            pixels = np.empty(96*54*4,dtype=np.float32)
            img.pixels.foreach_get(pixels)
            assert pixels.reshape(-1,4)[:,:3].std()>.01
            result[f] = pixels
        finally:
            bpy.data.images.remove(img)
    s.camera = original
    return result


def shot_checks():
    # Measure in the original delivery coordinates. Never render at this size.
    s.render.resolution_x,s.render.resolution_y = 2160,3840
    times = [160,181,218,271]
    rows = {}
    for name in ('Services','Booking','Phone','Instagram','Facebook','RedNote'):
        vis = helpers['checkVisibility'](name,times,grid=16,raiseOnFail=False)
        hold = helpers['checkHold'](name,range(255,272),maxPixels=.5)
        assert all(not any('sun only' in key for key in sample['blockers']) for sample in vis['coverage'])
        rows[name] = dict(minFraction=vis['minimum']['value'],driftPx=hold['peaks']['displacement']['value'],
                          offscreen=[sample['offscreen'] for sample in vis['coverage']],
                          blocked=[sample['blocked'] for sample in vis['coverage']])
    assert rows['Booking']['minFraction']==rows['Phone']['minFraction']==1
    assert rows['Services']['offscreen'][0]>0 and rows['RedNote']['blocked'][-1]>0
    obstruction = helpers['checkOcclusion']('RedNote','Pampas | down.001',[271],grid=16,raiseOnFail=False)
    assert obstruction['maximum']['value']>0
    focus = helpers['checkFocus'](path,range(1,272),tolerance=1e-5)
    motion = helpers['checkScreenMotion']('Booking',range(160,272))
    assert 6<motion['peaks']['speed']['value']<8
    travel = helpers['checkMotion']('Pull-out upper makeup drawer',range(1,55))
    assert travel['peaks']['speed']['value']>0
    report['checks'] = dict(grid=16,frames=times,rows=rows,focusError=focus['maximum']['value'],
                            bookingMotion=motion['peaks'],drawerSpeed=travel['peaks']['speed']['value'])
    s.render.resolution_x,s.render.resolution_y = 54,96


def sound_strips():
    # Copy the packed input bytes into the private benchmark directory only.
    import hashlib
    test = bpy.data.scenes.new('Sound trial')
    test.render.fps = s.render.fps
    test.frame_end = s.frame_end
    inputs = []
    def snapshot(seq):
        return sorted((a.channel,a.left_handle,a.right_handle,a.content_start,a.content_duration,
                       a.volume,a.pan,a.mute,hashlib.sha256(a.sound.packed_file.data).digest()) for a in seq)
    seq = s.sequence_editor.strips
    original = snapshot(seq)
    for a in seq:
        wav = Path('strip-'+str(a.channel)+'.wav').absolute()
        wav.write_bytes(a.sound.packed_file.data)
        inputs.append((str(wav),a.channel,a.left_handle,a.volume))
    old = set(bpy.data.sounds)
    def verify(env,lang):
        assert original==snapshot(test.sequence_editor.strips)
        assert original==snapshot(seq)
        bpy.data.scenes.remove(test)
        for obj in set(bpy.data.sounds)-old:
            assert not obj.users
            bpy.data.sounds.remove(obj)
        for path,*_ in inputs:
            Path(path).unlink()
        return dict(packed=len(inputs),identicalBytes=True)
    return dict(audio=test,cues=inputs),verify


shot_checks()
keys = next(fc for fc in curves(original) if fc.data_path=='location').keyframe_points
assert len(keys)==11
poses = []
for k in keys:
    frame = int(k.co.x)
    s.frame_set(frame)
    poses.append((frame,original.location.copy(),path.location.copy(),original.data.lens))
reference = trajectory(original)
pixels = proofs(original)
report.update(poses=len(poses),times=len(reference),proofFrames=list(pixels))


def dolly():
    c = original.copy()
    c.animation_data_clear()
    c.data = original.data.copy()
    c.data.animation_data_clear()
    s.collection.objects.link(c)
    c.location = (0,0,0)
    c.rotation_euler = (0,0,0)
    c.data.lens = 50
    c.data.dof.focus_distance = 10
    def verify(env,lang):
        errors = abs(reference-trajectory(c))
        assert errors.max()<1e-5, errors.max(axis=0)
        assert len(next(fc for fc in curves(c) if fc.data_path=='rotation_euler').keyframe_points)==271
        assert len(next(fc for fc in curves(c.data) if fc.data_path=='dof.focus_distance').keyframe_points)==271
        record = dict(maxError=float(errors.max()))
        if lang!='py' and pixels:
            candidate = proofs(c)
            record['changedPixels'] = [int(np.any(abs(pixels[f]-candidate[f]).reshape(-1,4)>.5/255,axis=1).sum()) for f in pixels]
            assert not any(record['changedPixels']),record
        bpy.data.objects.remove(env['aim'],do_unlink=True)
        data = c.data
        bpy.data.objects.remove(c,do_unlink=True)
        bpy.data.cameras.remove(data)
        return record
    return dict(c=c,poses=poses),verify


def drawer():
    root = s.objects['Pull-out upper makeup drawer']
    old = s.objects['Rounded glass bottle'].active_material
    tint = bpy.data.materials.new('Alternate finish')
    originals = [root,*root.children_recursive]
    initial = {o:tuple(m.material for m in o.material_slots) for o in originals}
    assert len(originals)==324 and any(old in slots for slots in initial.values())
    # Mark a private, in-memory copy of the inputs to compare every descendant.
    for i,o in enumerate(originals):
        o['_bench_index'] = i
    def verify(env,lang):
        result = env['result']
        group = [result,*result.children_recursive]
        assert sorted(o['_bench_index'] for o in group)==list(range(len(originals)))
        changed = 0
        for new in group:
            o = originals[new['_bench_index']]
            assert o!=new and new.data==o.data
            if o!=root:
                assert new.parent in group and new.parent['_bench_index']==o.parent['_bench_index']
            assert np.allclose(new.matrix_world,o.matrix_world,atol=1e-6)
            assert initial[o]==tuple(m.material for m in o.material_slots)
            assert tuple(tint if m==old else m for m in initial[o])==tuple(m.material for m in new.material_slots)
            changed += sum(m.material==tint for m in new.material_slots)
        assert changed>0
        for o in originals:
            del o['_bench_index']
        bpy.data.batch_remove(ids=group)
        bpy.data.materials.remove(tint)
        return dict(objects=len(group),overrides=changed)
    return dict(root=root,old=old,tint=tint),verify


def reveal():
    source = s.objects['Booking'].active_material
    original_curve, = curves(source.node_tree)
    stops = [tuple(k.co) for k in original_curve.keyframe_points]
    new = source.copy()
    new.node_tree.animation_data_clear()
    shader = new.node_tree.nodes['Math']
    def verify(env,lang):
        candidate, = curves(new.node_tree)
        assert candidate.data_path==original_curve.data_path
        diff = max(abs(original_curve.evaluate(i*.5)-candidate.evaluate(i*.5)) for i in range(2,543))
        assert diff<1e-6,diff
        bpy.data.materials.remove(new)
        return dict(keys=len(stops),maxError=diff)
    return dict(shader=shader,stops=stops),verify


# A reduced scene built in two clean factory sessions, without client assets.
def from_scratch(job):
    global s,original
    motion = next(c for c in curves(s.objects['Pull-out upper makeup drawer']) if c.data_path=='location' and c.array_index==1)
    fade, = curves(s.objects['Booking'].active_material.node_tree)
    inputs = dict(poses=poses,slide=[tuple(k.co) for k in motion.keyframe_points],
                  stops=[tuple(k.co) for k in fade.keyframe_points])
    result = dict(task=job['name'],tokens=job['tokens'])
    expected = [(motion.evaluate(t),fade.evaluate(t)) for t in range(1,272)]
    for lang,(label,library) in arms.items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        s = bpy.context.scene
        s.frame_end = 271
        s.render.engine = 'CYCLES'
        s.render.fps = 60
        s.render.resolution_percentage = 100
        s.render.resolution_x,s.render.resolution_y = 54,96
        s.cycles.samples = 1
        s.cycles.device = 'CPU'
        s.cycles.use_denoising = False
        env = {**library,'bpy':bpy,'s':s,**inputs}
        start = perf_counter()
        exec(job[lang],env)
        original = s.camera
        record = dict(ms=round((perf_counter()-start)*1000,2),objects=len(s.objects))
        assert len(s.objects)==26 and len(env['tray'].children)==12
        assert abs(reference-trajectory(s.camera)).max()<1e-5
        alpha = env['ink'].node_tree.nodes['Principled BSDF'].inputs['Alpha']
        for f,(slide,value) in enumerate(expected,1):
            s.frame_set(f)
            assert abs(env['tray'].location.y-slide)<1e-6
            assert abs(alpha.default_value-value)<1e-6
        geometry = [(o.type,tuple(tuple(row) for row in o.matrix_world),tuple(o.dimensions)) for o in s.objects]
        if lang=='py':
            initial = geometry
        else:
            for a,b in zip(initial,geometry,strict=True):
                assert a==b,(a,b)
        start = perf_counter()
        frames = proofs(s.camera)
        if frames:
            record['fiveProofsMs'] = round((perf_counter()-start)*1000,2)
            if lang=='py':
                first = frames
            else:
                record['changedPixels'] = [int(np.any(abs(first[f]-frames[f]).reshape(-1,4)>.5/255,axis=1).sum()) for f in frames]
                assert not any(record['changedPixels']),record
        result[label] = record
    return result


fixtures = dict(dolly=dolly,drawer=drawer,reveal=reveal,audio=sound_strips)
for job in settings['jobs']:
    if job['name']=='blockout':
        report['pairs'].append(from_scratch(job))
        continue
    results = dict(task=job['name'],tokens=job['tokens'])
    for lang,(label,library) in arms.items():
        s.frame_set(1)
        inputs,verify = fixtures[job['name']]()
        env = {**library,'bpy':bpy,'s':s,**inputs}
        start = perf_counter()
        exec(job[lang],env)
        ms = (perf_counter()-start)*1000
        results[label] = dict(ms=round(ms,2),**verify(env,lang))
        assert len(s.objects)==report['objects']
    report['pairs'].append(results)
Path('report.json').write_text(json.dumps(report,allow_nan=False))
