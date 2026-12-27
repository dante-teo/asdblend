import test from "node:test";
import assert from "node:assert/strict";
import { movieTools, workspace } from "./support/scene.mjs";

test("aim, lens and focus survive rebaking, independent targets, a pole crossing and reopen", (t) => {
  const { run } = workspace(t);
  run(
    "track",
    `
py {
    import bpy, math
    from mathutils import Vector
    s=bpy.context.scene
    s.frame_set(4,subframe=.25)
    cube=s.objects['Cube']
    poses=[(1,(0,-4,1),(0,0,0),40),(6,(1,-3,1),(1,0,0),50),(11,(2,-3,1),(1,0,1),60)]
}
c=camera((0,-4,1))
a=cameraPath(c,poses)
py {
    def verify():
        assert s.frame_current_final==4.25 and s.camera==c
        for frame in range(1,12):
            s.frame_set(frame)
            v=project(c,a)
            assert abs(v.x-.5)<1e-5 and abs(v.y-.5)<1e-5
            assert abs(v.z-c.data.dof.focus_distance)<2e-6
        for f,p,q,l in poses:
            s.frame_set(f)
            assert tuple(c.location)==p and tuple(a.location)==q and c.data.lens==l
        s.frame_set(4,subframe=.25)
    verify()
    assert cameraPath(c,poses,step=3,aim=a)==a
    def channel(o,path):
        ad=o.animation_data
        return next(fc for fc in ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves if fc.data_path==path)
    assert [p.co.x for p in channel(c,'rotation_euler').keyframe_points]==[1,4,6,7,10,11]
    cameraPath(c,poses,aim=a)
    verify()
    assert c.animation_data.action==c.data.animation_data.action
    assert retime([c,c.data,a],1,11,offset=1)['keys']==65
    retime([c,c.data,a],2,12,offset=-1)
    verify()
    c.name='Dolly'
    a.name='Aim'
    save("scene.blend")
    def offaxis(s,f):
        return a.matrix_world.translation+Vector((1,0,0))
    bakeCamera(c,a,range(1,12),focus=offaxis)
    for f in range(1,12):
        s.frame_set(f)
        assert abs(project(c,offaxis(s,f)).z-c.data.dof.focus_distance)<3e-6
    t=bpy.data.objects.new('Follower',None)
    s.collection.objects.link(t)
    keys(t,'location',[(1,(0,0,0)),(11,(1,0,0))])
    cameraPath(c,[(1,(0,-4,1),t,40),(11,(0,-2,1),cube,45)],aim=a,constantSpeed=True)
    for f in range(1,12):
        s.frame_set(f)
        assert abs(c.location.y-(-4+.2*(f-1)))<1e-5
        assert abs(a.location.x-t.location.x*(1-smoothstep(1,11,f)))<1e-6
    p=camera((0,0,4))
    bakeCamera(p,lambda s,f:(0,(f-6)*.1,0),range(1,12),focus=None)
    assert not p.data.dof.use_dof
    checkCamera(range(1,12),maxTurn=.04)
    for f in range(1,12):
        s.frame_set(f)
        pt=project(p,(0,(f-6)*.1,0))
        assert abs(pt.x-.5)<1e-5 and abs(pt.y-.5)<1e-5
    other=c.copy()
    other.data=c.data.copy()
    s.collection.objects.link(other)
    try: bakeCamera(c,a,[1,2])
    except ValueError as e: assert 'shared action' in str(e)
    else: assert False
}`,
  );
  run(
    "saved",
    `
c=lookup("Dolly")
a=lookup("Aim")
py {
    import bpy
    s=bpy.context.scene
    for f in range(1,12):
        s.frame_set(f)
        v=project(c,a)
        assert abs(v.x-.5)<1e-5 and abs(v.y-.5)<1e-5 and abs(v.z-c.data.dof.focus_distance)<2e-6
}`,
    "--input",
    "scene.blend",
  );
});

test("camera edits reject boundary collisions before modifying any track", (t) => {
  workspace(t).run(
    "boundaries",
    `
loaded=True
py {
    import bpy
    from unittest import TestCase
    reject=TestCase().assertRaisesRegex
    s=bpy.context.scene
    poses=[(1,(0,-8,1),(0,0,0),50),(9,(2,-8,2),(0,0,0),55)]
    for path,t in [('location.x',.995),('lens',9.005),('rotation_euler.z',.995),('dof.focus_distance',9.005)]:
        c=camera((0,-7,2))
        owner=c.data if path in ('lens','dof.focus_distance') else c
        keys(owner,path,[(t,3),(5,4)])
        ad=owner.animation_data
        fc=ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves[0]
        before=[tuple(k.co) for k in fc.keyframe_points]
        count=len(s.objects)
        with reject(ValueError,'outside'): cameraPath(c,poses)
        assert len(s.objects)==count and before==[tuple(k.co) for k in fc.keyframe_points]
        if path=='dof.focus_distance':
            with reject(ValueError,'outside'): bakeCamera(c,(0,0,0),[1,9])
            assert not c.animation_data and not c.data.dof.use_dof
            bakeCamera(c,(0,0,0),[1,9],focus=None)
    c=camera((0,-7,2))
    with reject(ValueError,'easing'): cameraPath(c,poses,ease=iter([]))
    assert not c.animation_data
    keys(c,"location.x",[(.98,7),(1,4),(9,3),(9.02,8)])
    goal=cameraPath(c,poses,ease=iter(['LINEAR']))
    s.frame_set(5)
    assert abs(c.location.x-1)<1e-6 and abs(c.data.lens-52.5)<1e-6
    ad=c.animation_data
    fc=ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves[0]
    assert [k.co.y for k in fc.keyframe_points]==[7,0,2,8]
    clearKeys(goal,"location.z")
    keys(goal,"location.z",[(.995,2)])
    with reject(ValueError,'outside'): cameraPath(c,poses,aim=goal)
}`,
  );
});

test("camera composition fits actual extrema with lens shift, depth and nonsquare pixels", (t) => {
  workspace(t).run(
    "composition",
    `
c=camera((4,-3,2))
o=lookup("Cube")
py {
    import bpy
    s=bpy.context.scene
    inner=move(sphere(.4),(1,-1,1))
    parent(inner,o)
    c.data.shift_x=.08
    c.data.shift_y=-.04
    s.render.pixel_aspect_x=1.2
    for w,h in [(90,160),(160,90)]:
        s.render.resolution_x,s.render.resolution_y=w,h
        composeCamera(c,o,anchor=(.42,.59),width=.5,recursive=True)
        lo,hi=screenBounds(c,o,True)
        assert abs(hi.x-lo.x-.5)<2e-5 and abs(lo.x+hi.x-.84)<2e-5 and abs(lo.y+hi.y-1.18)<2e-5,(lo,hi)
    c.data.clip_end=.1
    old=c.location.copy()
    try: composeCamera(c,o)
    except ValueError as e: assert 'clipping' in str(e)
    else: assert False
    assert c.location==old
}`,
  );
});

test("native interpolation, relative markers, seeded motions and collision-safe retiming", (t) => {
  workspace(t).run(
    "timing",
    `
o=lookup("Cube")
stop=beat("close",11)
animate(o,"location.z",[(1,0),(stop,2),(stop+10,1)],ease:["CUBIC:OUT","SINE:IN_OUT"])
py {
    import bpy
    s=bpy.context.scene
    s.frame_set(6)
    assert abs(o.location.z-1.75)<1e-5
    def invalid(fn):
        try: fn()
        except ValueError: return
        assert False
    invalid(lambda: retime([o],1,11,10,markers=['close']))
    invalid(lambda: retime([o],1,11,.5,markers=['close']))
    invalid(lambda: animate(o,'scale.x',[(1,2),(2,3)],ease='UNKNOWN'))
    assert beat('close')==11
    assert retime([(o,'location.z')],1,21,offset=2,scale=2,markers=['close'])==dict(keys=3,markers=1)
    assert beat('close')==23
    s.frame_set(13)
    assert abs(o.location.z-1.75)<1e-5
    s.frame_set(33)
    assert abs(o.location.z-1.5)<1e-5
    s.timeline_markers.new('cut',frame=3).camera=s.camera
    invalid(lambda: beat('cut',10))
    assert s.timeline_markers['cut'].frame==3
    group=[sphere(),sphere(),sphere()]
    v=[(2,(1,1,1)),(8,(1,2,1))]
    invalid(lambda: stagger(group,'scale',v,ease=iter(['UNKNOWN'])))
    assert all(not x.animation_data for x in group)
    assert stagger(group,'scale',v,delay=2,variation=.2,seed=1)==[2,4,6]
    assert stagger(group,'location.x',[(1,0),(5,4)],ease=iter(['LINEAR']))==[1,2,3]
    s.frame_set(3)
    assert [x.location.x for x in group]==[2,1,0]
    s.frame_set(33)
    first=[x.scale.y for x in group]
    stagger(group,'scale',v,delay=2,variation=.2,seed=1)
    assert first==[x.scale.y for x in group] and len(set(first))==3
    rows=settle(3,23,1,.1)
    assert rows[0]==(3,1) and rows[-1]==(23,1) and rows[2][1]>rows[12][1]>1
}`,
  );
});

test(
  "movie review preserves timeline offsets, plays sound, pads crops and refuses clobbering",
  { skip: !movieTools() },
  (t) => {
    const { run, exec, call, json, fails, get, put } = workspace(t);
    run(
      "video",
      `
c=camera((0,-5,0))
animate(lookup("Cube"),"location.x",[(1,-1),(9,1)])
py {
    import bpy, wave, math, struct, os
    s=bpy.context.scene
    s.render.fps=24
    with wave.open("tone.wav","wb") as w:
        w.setparams((1,2,48000,8000,"NONE",""))
        w.writeframes(b''.join(struct.pack('<h',int(12000*math.sin(.1*i))) for i in range(8000)))
    s.sequence_editor_create().strips.new_sound('test',os.path.abspath('tone.wav'),1,5)
}`,
      "--output",
      "shot.blend",
    );
    const base = [
      "preview",
      "shot.blend",
      "--movie",
      "--frames",
      "3:8",
      "--size",
      "40x32",
    ];
    const before = get("shot.blend");
    const movie = json(
      ...base,
      "--audio",
      "--region",
      "0,0,33,29",
      "--profile",
      "motion",
      "-o",
      "tiny.mp4",
    );
    assert.deepEqual(movie.size, [34, 30]);
    assert.equal(movie.frames, 6);
    const probe = JSON.parse(
      exec(
        "ffprobe",
        "-v",
        "error",
        "-show_streams",
        "-of",
        "json",
        "tiny.mp4",
      ),
    ).streams;
    assert.deepEqual(
      probe.map((x) => x.codec_name),
      ["h264", "aac"],
    );
    assert.equal(Number(probe[0].nb_frames), 6);
    for (const stream of probe)
      assert.ok(Math.abs(Number(stream.duration) - 0.25) < 0.001);
    exec(
      "ffmpeg",
      "-threads",
      "1",
      "-v",
      "error",
      "-i",
      "tiny.mp4",
      "-ac",
      "1",
      "-ar",
      "48000",
      "-f",
      "s16le",
      "sound.raw",
    );
    const raw = get("sound.raw");
    const peak = (a, b) =>
      Math.max(
        ...Array.from({ length: b - a }, (_, i) =>
          Math.abs(raw.readInt16LE((i + a) * 2)),
        ),
      );
    assert.ok(peak(0, 3000) < 100 && peak(4600, 7400) > 1000);
    fails(/existing path/, ...base, "-o", "tiny.mp4");
    fails(
      /consecutive/,
      "preview",
      "shot.blend",
      "--movie",
      "--frames",
      "2,4",
      "-o",
      "gap.mp4",
    );
    fails(/require --movie/, "preview", "shot.blend", "--audio");
    assert.deepEqual(get("shot.blend"), before);
    put("edit.asdb", 'lookup("Cube").location.z=.25');
    const live = json(
      "exec",
      "edit.asdb",
      "--start",
      "--stop",
      "--preview",
      "live.mp4",
      "--movie",
      "--frames",
      "1:2",
      "--size",
      "24",
    );
    assert.equal(live.preview.frames, 2);
    assert.ok(get("live.mp4").length > 0);
  },
);
