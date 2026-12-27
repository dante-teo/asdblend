import test from "node:test";
import assert from "node:assert/strict";
import { renameSync } from "node:fs";
import { join } from "node:path";
import { workspace } from "./support/scene.mjs";

const prelude = `py {
    import bpy
    from unittest import TestCase
    reject=TestCase().assertRaises
    s=bpy.context.scene
    s.render.engine='CYCLES'
    s.frame_set(7,subframe=.25)
    s.render.resolution_x=s.render.resolution_y=200
    s.render.resolution_percentage=100
}
o=lookup("Cube")
cam=camera((0,-6,0))
cam.data.type="ORTHO"
cam.data.ortho_scale=4
`;

test("visibility reports clipping and blockers, filters shadow casters and respects each camera", (t) => {
  workspace(t).run(
    "eyes",
    prelude +
      `
b=move(box(1,.2,2),(.5,-2,0))
b.name="Block"
shade=move(box(2,.1,2),(0,-3,0))
shade.visible_camera=False
py {
    v=checkVisibility(o,[1,2.5],grid=10,raiseOnFail=False)
    assert v["failures"]==2 and v["minimum"]["value"]==.5,v
    assert v["coverage"][0]["blockers"]=={"Block":50}
    assert checkOcclusion(o,b,[1],grid=10,maximum=.5)["maximum"]["value"]==.5
    with reject(ValueError): checkVisibility(o,[1],minimum=.6)
    with reject(ValueError): checkOcclusion(o,o,[1])
    with reject(ValueError): checkVisibility(o,[1],grid=0)
    assert s.frame_current_final==7.25
    b.hide_render=True
    assert checkVisibility(o,[1])["minimum"]["value"]==1
    assert checkOcclusion(o,b,[1])['maximum']['value']==0
    assert checkOcclusion(o,shade,[1])['maximum']['value']==0
    with reject(ValueError): checkOcclusion(o,cam,[1])
    keys(b,'hide_render',[(1,False),(2,True)])
    report=checkOcclusion(o,b,[1,2],grid=10,maximum=.5)
    assert [sample['blocked'] for sample in report['coverage']]==[50,0]
    clearKeys(b,'hide_render')
    b.hide_render=True
    shade.visible_camera=True
    assert checkOcclusion(o,b,[1])['maximum']['value']==0
    assert checkVisibility(o,[1],raiseOnFail=False)["minimum"]["value"]==0
    shade.hide_render=True
    o.location.x=2
    clipped=checkVisibility(o,[1],grid=10,minimum=.5)
    assert clipped["coverage"][0]["offscreen"]==50
    o.location.x=0
    cam.data.clip_end=4
    assert checkVisibility(o,[1],raiseOnFail=False)["coverage"][0]["offscreen"]==144
    cam.data.clip_end=100
    c=camera((0,-7,1))
    c.data.shift_x=.07
    assert checkVisibility(o,[1],camera=c)["minimum"]["value"]==1
    b.hide_render=False
    assert checkOcclusion(o,b,[1],maximum=1)["maximum"]["value"]>0
    assert checkVisibility(o,[1],camera=cam,minimum=.5)["minimum"]["value"]==.5
    b.hide_render=True
    root=assembly("Pair",[o,b])
    checkVisibility(root,[1],recursive=True)
    with reject(ValueError): checkOcclusion(root,o,[1],recursive=True)
    o.hide_viewport=True
    with reject(ValueError): checkVisibility(o,[1])
    assert s.frame_current_final==7.25 and s.camera==c
}`,
  );
});

test("clearance measures disjoint edges, intersections, evaluated modifiers and animated gaps", (t) => {
  workspace(t).run(
    "gaps",
    prelude +
      `
rail=box(4,.1,.1)
bar=move(box(.1,4,.1),(0,0,.3))
py {
    gap=checkClearance(rail,bar,[1,1.5],minimum=.1)
    assert abs(gap["minimum"]["value"]-.2)<1e-5,gap
    with reject(ValueError): checkClearance(rail,bar,[1],minimum=.21)
    with reject(ValueError): checkClearance(rail,rail,[1])
    with reject(ValueError): checkClearance(rail,bar,[1],minimum=0)
    bar.location.z=.04
    assert checkClearance(rail,bar,[1],raiseOnFail=False)["minimum"]["value"]==0
    ceiling=move(plane(6,6),(0,0,2))
    solidify(ceiling,.25)
    assert abs(checkClearance(o,ceiling,[1])["minimum"]["value"]-.75)<1e-6
    animate(ceiling,'location.z',[(1,2),(4,1.25)],ease="LINEAR")
    part=assembly("Base",[o])
    result=checkClearance(part,ceiling,[1,2,3,4],recursive=True,minimum=.3,raiseOnFail=False)
    assert result["failures"]==2 and result["worst"]["frame"]==4,result
    assert s.frame_current_final==7.25
}`,
  );
});

test("focus uses optical depth, motion handles unequal samples and a hold catches slow drift", (t) => {
  workspace(t).run(
    "hold",
    prelude +
      `
focusOn(cam,o)
py {
    checkFocus((1,0,0),[1,2])
    with reject(ValueError): checkFocus(o,[1],maxBlurPixels=1)
    with reject(ValueError): checkFocus((0,-9,0),[1])
    cam.data.type='PERSP'
    cam.data.dof.focus_object=None
    cam.data.dof.focus_distance=6
    checkFocus((1,0,0),[1],maxBlurPixels=.0001)
    a=checkFocus((1,-2,0),[1],maxBlurPixels=0,raiseOnFail=False)
    assert not a["passed"]
    cam.data.dof.aperture_fstop*=2
    b=checkFocus((1,-2,0),[1],maxBlurPixels=1)
    assert abs(a["maximum"]["value"]-2*b["maximum"]["value"])<1e-6
    cam.data.type='ORTHO'
    def position(s,f): return (f*f,0,0)
    result=checkMotion(position,[1,2,4,8],maxSpeed=10,maxAcceleration=2,maxJerk=0,raiseOnFail=False)
    assert result["exceeded"]==["speed"]
    assert [r["value"] for r in result["peaks"].values()]==[12,2,0]
    cubic=checkMotion(lambda s,f:(f**3,0,0),[0,1,3,9])
    assert cubic["peaks"]["jerk"]["value"]==6
    with reject(ValueError): checkMotion(o,[1,2],maxJerk=1)
    with reject(ValueError): checkMotion(o,[2,1])
    with reject(ValueError): checkHold(o,[1,2],maxPixels=None)
    animate(cam,"location.x",[(1,0),(9,.08)],ease="LINEAR")
    checkMotion("Cube",range(1,10),maxSpeed=0)
    screen=checkScreenMotion(o,range(1,10),maxPixels=.51)
    assert abs(screen["peaks"]["speed"]["value"]-.5)<1e-4
    drift=checkHold(o,range(1,10),maxPixels=1,raiseOnFail=False)
    assert not drift["passed"] and abs(drift["peaks"]["displacement"]["value"]-4)<1e-4
    assert drift["peaks"]["displacement"]["frame"]==9
    with reject(ValueError): checkHold(o,[1,9])
    assert s.frame_current_final==7.25
}`,
  );
});

test("native sound strips keep frame trims, gain curves, overlap policy and packed audio after reopening", (t) => {
  const { run, cwd } = workspace(t);
  run(
    "cues",
    prelude +
      `
py {
    import wave
    with wave.open("tap.wav","wb") as w:
        w.setparams((1,2,48000,0,"NONE",""))
        w.writeframes(bytes(96000))
    s.render.fps=60
}
a=sound("tap.wav",at:5,trim:4,duration:10,fadeIn:2,fadeOut:2,volume:.75,name:"Hit")
b=sound("tap.wav",at:6,duration:9,pack:True)
d=sound("tap.wav",at:15,duration:2)
py {
    assert (a.channel,b.channel,d.channel)==(1,2,1)
    assert (a.content_start,a.left_handle,a.right_handle)==(1,5,15)
    assert s.frame_current_final==7.25
    for opts in [dict(at=6,channel=1),dict(fadeIn=61),dict(duration=61),dict(trim=60),dict(at=2.5),dict(volume=-1)]:
        with reject(ValueError): sound("tap.wav",**opts)
    assert len(s.sequence_editor.strips)==3
    assert b.sound.packed_file
    packed=packAssets()
    assert all(q["bytes"]==96044 for q in packed)
    assert packAssets()==[]
    assert not missingAssets()
}`,
    "--output",
    "packed.blend",
  );
  renameSync(join(cwd, "tap.wav"), join(cwd, "moved.wav"));
  const output = run(
    "reopen",
    `packed=missingAssets()
py {
    import bpy
    s=bpy.context.scene
    assert not packed,packed
    strips=s.sequence_editor.strips
    assert len(strips)==3 and all(q.sound.packed_file for q in strips)
    for i,gain in [(5,0),(6,.375),(7,.75),(13,.75),(14,.375),(15,0)]:
        s.frame_set(i)
        assert abs(strips["Hit"].volume-gain)<.0001
    print("verified gains")
}`,
    "--input",
    "packed.blend",
  );
  assert.match(output, /verified gains/);
});
