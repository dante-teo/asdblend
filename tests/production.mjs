import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import {
  mkdtempSync,
  readFileSync,
  readdirSync,
  realpathSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { inflateSync } from "node:zlib";
import { join, resolve } from "node:path";
import { compile } from "../dist/compiler.js";

const cli = resolve("dist/cli.js");
const cwd = realpathSync(mkdtempSync(join(tmpdir(), "asdb-production-")));
const options = { cwd, encoding: "utf8", stdio: "pipe", timeout: 60000 };
test.after(() => rmSync(cwd, { recursive: true, force: true }));
const put = (name, content) => writeFileSync(join(cwd, name), content);
const get = (name) => readFileSync(join(cwd, name));
// Blender also writes volatile timing metadata. Compare the lossless
// scanlines from the same PNG encoder, ignoring ancillary chunks.
function scanlines(png) {
  const chunks = [];
  for (let i = 8; i < png.length;) {
    const length = png.readUInt32BE(i);
    if (png.toString("ascii", i + 4, i + 8) === "IDAT")
      chunks.push(png.subarray(i + 8, i + 8 + length));
    i += length + 12;
  }
  return inflateSync(Buffer.concat(chunks));
}
const call = (...args) => execFileSync(cli, args, options);
const json = (...args) => JSON.parse(call(...args, "--json"));
const fails = (pattern, ...args) =>
  assert.throws(
    () => call(...args),
    (e) => e.status === 1 && pattern.test(e.stderr + e.stdout),
  );
const run = (name, src, ...args) => {
  put(name + ".asdb", src);
  try {
    return call("run", name + ".asdb", "--threads", "1", ...args);
  } catch (error) {
    throw new Error(error.stdout + error.stderr, { cause: error });
  }
};

test("sibling Python modules use the bundled helpers in standalone and live builds", () => {
  put(
    "model.py",
    `import bpy
from asdblend import grid, mesh, ellipse, box, smooth, revolve, assign, material
from asdblend import sphere, ellipsoid, camera, light, rimLight, armature
def build():
    coll=bpy.data.collections.new('Set')
    bpy.context.scene.collection.children.link(coll)
    panel=grid(3,2,lambda u,v:(u,v,0),wrap=True,reverse=True,collection=coll)
    assert [tuple(p.vertices) for p in panel.data.polygons]==[(3,4,1,0),(4,5,2,1),(5,3,0,2)]
    assert [tuple(p.vertices) for p in grid(2,2,lambda u,v:(u,v,0),reverse=True).data.polygons]==[(2,3,1,0)]
    assert [tuple(p.vertices) for p in grid(2,2,lambda u,v:(u,v,0)).data.polygons]==[(0,1,3,2)]
    smooth(panel)
    assert all(p.use_smooth for p in panel.data.polygons)
    cap=revolve([(1,0),(1,2)],resolution=6,collection='Set')
    assign(cap,material())
    assert len(cap.data.polygons)==8
    assert cap.users_collection==panel.users_collection==(coll,)
    assert len(ellipse(1,1))==24
    assert box(1,1,1,collection=coll).users_collection==(coll,)
    active=bpy.context.view_layer.active_layer_collection
    nested=bpy.data.collections.new('Nested')
    coll.children.link(nested)
    for obj in (sphere(collection=coll),ellipsoid((1,2,3),collection='Set'),armature(collection=coll),
                camera((0,-5,0),collection=coll),light((0,1,0),collection=coll)):
        assert obj.users_collection==(coll,)
    assert rimLight((1,1,1),collection=nested).users_collection==(nested,)
    assert bpy.context.view_layer.active_layer_collection==active
    nested.hide_viewport=True
    bpy.context.view_layer.update()
    try: sphere(collection=nested)
    except ValueError: pass
    else: assert False
    assert bpy.context.view_layer.active_layer_collection==active
    n=len(bpy.data.meshes)
    try: mesh([],collection='Missing')
    except KeyError: pass
    else: assert False
    assert n==len(bpy.data.meshes)
    return panel`,
  );
  const src = `py { import model, asdblend }
mesh = None
panel=model.build()
py { assert asdblend.lookup(panel.name)==panel and not hasattr(asdblend,'_rebuild') }`;
  run("model-test", src);
  call("compile", "model-test.asdb", "-o", "model-test.py");
  execFileSync(
    "blender",
    [
      "-b",
      "--factory-startup",
      "-t",
      "1",
      "--python-exit-code",
      "1",
      "--python-expr",
      "import sys,os;sys.path.insert(0,os.getcwd())",
      "-P",
      "model-test.py",
    ],
    options,
  );
  const edit = json(
    "exec",
    "model-test.asdb",
    "--start",
    "--stop",
    "--threads",
    "1",
  );
  assert.ok(edit.changed.added.includes("Grid"));
  for (const c of [compile("py { x=1 }"), compile("x=1", false)])
    assert.doesNotMatch(c.code, /_publish_helpers|import bpy/);
});

test("manual reload refreshes package imports, avoids stale bytecode and rolls back module errors", () => {
  put("palette.py", "value=2");
  put(
    "dial.asdb",
    `py { from palette import value }
component dial { obj=box(value,1,1) }`,
  );
  const reload = () => json("exec", "dial.asdb", "--reload", "--explain");
  const width = () =>
    json("inspect", "--object", "Box", "--fields", "bounds").object.bounds
      .dimensions[0];
  try {
    json("exec", "dial.asdb", "--start", "--threads", "1");
    assert.equal(width(), 2);
    put("palette.py", "value=3");
    const changed = reload();
    assert.deepEqual(changed.imports, [join(cwd, "palette.py")]);
    assert.deepEqual(changed.diagnostics.dial.reasons, [
      "refresh local imports",
    ]);
    assert.equal(width(), 3);
    put(
      "palette.py",
      'import bpy\nbpy.data.objects["Box"].name="Changed"\nvalue=missing',
    );
    fails(/Restored pre-edit snapshot/, "exec", "dial.asdb", "--reload");
    assert.equal(width(), 3);
    put("palette.py", "value=5");
    assert.deepEqual(reload().built, ["dial"]);
    assert.equal(width(), 5);
  } finally {
    call("session", "stop");
  }
});

test("native hair accepts ragged and packed inputs, rejects broken arrays and survives reopening", () => {
  run(
    "hair",
    `py {
    import bpy, numpy as np
    from unittest import TestCase
    reject=TestCase().assertRaises
    p=np.array([(0,0,0),(.1,.2,.3),(1,0,0),(1,0,2),(2,0,2)],dtype='f')
    attrs={'Regrowth':np.arange(5)/5, 'Offsets':p}
    lanes={'Tint':[.2,.7],'Color':[(1,0,0,1),(0,1,0,1)]}
    coll=bpy.data.collections.new('Groom')
    bpy.context.scene.collection.children.link(coll)
}
fibres=hairCurves(p,sizes:[2,3],radius:[.03,.01,.04,.02,0],pointAttributes:attrs,curveAttributes:lanes,material:material(),collection:coll)
py {
    assert fibres.type=='CURVES' and fibres.users_collection==(coll,)
    assert fibres.active_material and len(fibres.data.curves)==2
    assert tuple(bbox(fibres).max)==(2, .20000000298023224, 2)
    simple=hairCurves([p[:2],p[2:]],splineType='POLY')
    assert len(simple.data.points)==5 and simple.data.points[0].radius>0
    assert screenBounds(bpy.context.scene.camera,fibres).min.z>0
    count=(len(bpy.data.hair_curves),len(bpy.data.objects))
    for opts in [dict(radius=[1]),dict(radius=-1),dict(radius=float('nan')),dict(splineType='BOGUS'),
                 dict(curveAttributes={'Tint':[1]}),dict(pointAttributes={'radius':[1]*5}),
                 dict(pointAttributes={'Bad':[float('inf')]*5}),
                 dict(pointAttributes={'X':[1]*5},curveAttributes={'X':[1]*2})]:
        with reject(ValueError): hairCurves(p,sizes=[2,3],**opts)
    for sizes in [[2],[0,5],[1,4],[2.,3],[]]:
        with reject(ValueError): hairCurves(p,sizes=sizes)
    assert count==(len(bpy.data.hair_curves),len(bpy.data.objects))
}`,
    "--output",
    "hair.blend",
  );
  run(
    "read-hair",
    `d=lookup("Hair").data
py {
    assert [len(c.points) for c in d.curves]==[2,3]
    assert d.attributes['Color'].data_type=='FLOAT_COLOR'
    assert d.attributes['Tint'].domain=='CURVE' and abs(d.attributes['Tint'].data[1].value-.7)<1e-5
    assert d.attributes['Regrowth'].domain=='POINT' and abs(d.attributes['Regrowth'].data[4].value-.8)<1e-5
    assert list(d.attributes['Offsets'].data[3].vector)==[1,0,2]
    assert abs(d.points[2].radius-.04)<1e-6 and d.points[-1].radius==0
}`,
    "--input",
    "hair.blend",
  );
});

test("explicit uniquely bound action slots permit independent edits, inspection and deletion", () => {
  run(
    "slots",
    `cam=lookup("Camera")
keys(cam,"location.x",[(1,1),(10,10)])
keys(cam.data,"lens",[(1,40),(10,60)])
py {
    import bpy
    from unittest import TestCase
    reject=TestCase().assertRaises
    ad=cam.animation_data
    optic=cam.data.animation_data
    assert ad.action==optic.action and ad.action_slot!=optic.action_slot
    ad.action.use_fake_user=True
    with reject(ValueError): keys(cam.data,'lens',[(3,50)])
    with reject(ValueError): keys(cam.data,'lens',[(3,50)],slot=ad.action_slot)
    with reject(ValueError): clearKeys(cam,'location.x',slot='missing')
    with reject(ValueError): keys(lookup('Cube'),'location.x',[(1,1)],slot=ad.action_slot)
    assert cam.data.lens==60
}
keys(cam.data,"dof.focus_distance",[(1,3),(10,6)],slot:optic.action_slot)
keys(cam,"location.x",[(5,5)],interpolation:"LINEAR",slot:ad.action_slot.identifier)
removed=clearKeys(cam,"location.x",1,1,slot:ad.action_slot)
py {
    assert removed==1
    bpy.context.scene.frame_set(1)
    assert cam.location.x==5 and cam.data.lens==40 and cam.data.dof.focus_distance==3
    bpy.context.scene.frame_set(10)
    assert cam.location.x==10 and cam.data.lens==60 and cam.data.dof.focus_distance==6
    copy=cam.copy()
    bpy.context.scene.collection.objects.link(copy)
    with reject(ValueError): clearKeys(cam,'location.x',slot=ad.action_slot)
    with reject(ValueError): keys(cam,'location.x',[(1,-1)],slot=ad.action_slot)
    assert cam.location.x==10
    bpy.data.objects.remove(copy,do_unlink=True)
}`,
    "--output",
    "shared.blend",
  );
  const result = json(
    "inspect",
    "shared.blend",
    "--camera",
    "--fields",
    "action,dataAction",
  );
  assert.equal(result.object.action.name, result.object.dataAction.name);
  assert.notEqual(result.object.action.slot, result.object.dataAction.slot);
  assert.equal(result.object.dataAction.users, 2);
  assert.deepEqual(result.object.dataAction.slotUsers, [
    { type: "CAMERA", name: "Camera" },
  ]);
});

test("fractional timeline checks report worst scene and frame, camera rates, cuts and restoration", () => {
  run(
    "timeline",
    `cam=lookup("Camera")
cube=lookup("Cube")
cam.location=(0,0,10)
cam.rotation_euler=(0,0,0)
cam.data.type="ORTHO"
cam.data.ortho_scale=6
keys(cube,"location.x",[(1,0),(2,2)],interpolation:"LINEAR")
keys(cam,"location.y",[(1,0),(2,.5)],interpolation:"LINEAR")
py {
    import bpy
    from unittest import TestCase
    reject=TestCase().assertRaises
    s=bpy.context.scene
    s.render.resolution_x=s.render.resolution_y=120
    s.render.resolution_percentage=50
    s.frame_set(3,subframe=.25)
    second=s.copy()
    second.name='Wide'
    second.frame_set(5,subframe=.75)
    scenes=[s,second.name]
    times=[1,1.5,2]
    a=sampleTimeline(times,lambda scene,t: (scene.name,scene.frame_current_final,cube.location.x),scenes)
    assert [x['value'][2] for x in a]==[0,1,2]*2
    assert all(row['value'][:2]==(row['scene'],row['frame']) for row in a)
    result=checkContact('Cube',lambda s,f: (2*f-2,0,0),times,scenes=scenes)
    assert result['samples']==6 and result['passed']
    result=checkContact(cube,(0,0,0),times,tolerance=.5,raiseOnFail=False)
    assert result['failures']==2 and result['worst']==dict(frame=2,scene=s.name,value=2,error=1.5)
    result=checkTimeline(times,lambda scene,t: t if scene==s else -t,minimum=-1,maximum=2,scenes=scenes,raiseOnFail=False)
    assert result['worst']['scene']=='Wide' and result['worst']['frame']==2
    result=checkFraming(cube,times,margin=5,raiseOnFail=False)
    assert result['minimum']['frame']==2 and abs(result['maximum']['value']-20)<.001
    result=checkCamera(times,scenes=scenes,maxMove=.3,raiseOnFail=False)
    assert result['exceeded']==['move'] and result['peaks']['move']['value']==.5
    other=cam.copy()
    second.collection.objects.link(other)
    second.timeline_markers.new('Cut A',frame=1).camera=cam
    second.timeline_markers.new('Cut B',frame=2).camera=other
    with reject(ValueError):checkCamera(times,scenes=scenes)
    with reject(ValueError):checkCamera([2,1])
    with reject(ValueError):checkContact(cube,(0,0,0),times)
    with reject(ValueError):checkTimeline(times,lambda s,t: float('nan'),minimum=0)
    with reject(ValueError):sampleTimeline([1,1],lambda s,t: t)
    with reject(ZeroDivisionError):sampleTimeline(times,lambda s,t:1/0,scenes=[second])
    assert bpy.context.scene==s and s.frame_current_final==3.25 and second.frame_current_final==5.75
}`,
  );
});

const dual = `py {
    import bpy
    s=bpy.context.scene
    s.name='Tall'
    s.render.engine='CYCLES'
    s.render.resolution_x,s.render.resolution_y=24,36
    s.render.resolution_percentage=100
    s.render.fps=30
    s.cycles.samples=1
    s.cycles.use_denoising=False
    s.camera.name='Front'
    s.frame_set(2)
    s.render.filepath='//still-safe/'
    side=s.copy()
    side.name='Wide'
    side.use_fake_user=True
    side.render.resolution_x,side.render.resolution_y=36,24
    cam=s.camera.copy()
    cam.data=s.camera.data.copy()
    cam.name='Other'
    side.collection.objects.link(cam)
    side.camera=cam
    cam.data.lens=40
    side.frame_set(3)
}
keys(lookup("Cube"),"location.x",[(1,0),(3,2)],interpolation:"LINEAR")`;

test("scene-specific framing, fractional frame sheets, reference patterns and read-only live comparisons", () => {
  run("dual", dual, "--output", "two.blend");
  const project = get("two.blend");
  assert.equal(
    json(
      "inspect",
      "two.blend",
      "--scene",
      "Wide",
      "--camera",
      "--fields",
      "name",
    ).object.name,
    "Other",
  );
  assert.equal(
    json(
      "inspect",
      "two.blend",
      "--scene",
      "Wide",
      "--frame",
      "1.5",
      "--object",
      "Cube",
      "--fields",
      "origin",
    ).object.origin[0],
    0.5,
  );
  const settings = [
    "--scenes",
    "Tall,Wide",
    "--scene-settings",
    "--size",
    "native",
  ];
  const frames = ["--frames", "1:2:0.5"];
  for (const scene of ["Tall", "Wide"]) {
    for (const f of ["1", "1.5", "2"]) {
      json(
        "preview",
        "two.blend",
        "--scene",
        scene,
        "--frame",
        f,
        "--scene-settings",
        "--size",
        "native",
        "-o",
        scene + "-" + f + ".png",
      );
    }
  }
  const result = json(
    "compare",
    "two.blend",
    ...settings,
    ...frames,
    "--reference",
    "{scene}-{frame}.png",
    "--mode",
    "diff",
    "-o",
    "diff.png",
  );
  assert.equal(result.frameSize, null);
  assert.deepEqual(result.size, [108, 72]);
  assert.deepEqual(
    result.views.map(({ scene, camera, frame, frameSize }) => [
      scene,
      camera,
      frame,
      frameSize,
    ]),
    [
      ...[1, 1.5, 2].map((f) => ["Tall", "Front", f, [24, 36]]),
      ...[1, 1.5, 2].map((f) => ["Wide", "Other", f, [36, 24]]),
    ],
  );
  for (const v of result.views) assert.equal(v.changedPixels, 0);
  const repeated = json(
    "preview",
    "two.blend",
    "--scenes",
    "Wide,Wide,Tall",
    "--views",
    "Front,Other,Front",
    "--size",
    "24",
    "-o",
    "trio.png",
  );
  assert.deepEqual(
    repeated.views.map((v) => v.scene),
    ["Wide", "Wide", "Tall"],
  );
  fails(
    /integer frame/,
    "compare",
    "two.blend",
    "--reference",
    "{frame:04d}.png",
    "--frame",
    "1.5",
    "-o",
    "fraction.png",
  );
  const alternate = json(
    "preview",
    "two.blend",
    "--scenes",
    "Tall,Wide",
    "--views",
    "Front,Other",
    "--sizes",
    "16x32,48x32",
    "-o",
    "multi.png",
  );
  assert.deepEqual(
    alternate.views.map((v) => v.frameSize),
    [
      [16, 32],
      [48, 32],
    ],
  );
  fails(
    /Pair one/,
    "preview",
    "two.blend",
    "--scenes",
    "Wide,Tall",
    "--views",
    "Other,Front,Other",
    "-o",
    "invalid.png",
  );
  fails(
    /distinct frame/,
    "preview",
    "two.blend",
    "--frames",
    "1,1.0",
    "-o",
    "invalid.png",
  );
  fails(
    /positive step/,
    "preview",
    "two.blend",
    "--frames",
    "1:2:0",
    "-o",
    "invalid.png",
  );
  fails(
    /Expected camera/,
    "preview",
    "two.blend",
    "--scene",
    "Tall",
    "--view",
    "Other",
    "-o",
    "invalid.png",
  );
  assert.throws(() => get("invalid.png"));
  json("session", "start", "two.blend", "--threads", "1");
  try {
    json("session", "checkpoint", "both");
    put("unkeyed.asdb", 'lookup("Cube").location.x=7');
    const preview = json(
      "exec",
      "unkeyed.asdb",
      "--atomic",
      "--preview",
      "matrix.png",
      ...settings,
      ...frames,
    );
    assert.equal(preview.preview.views.length, 6);
    const before = json(
      "compare",
      "--before",
      "both",
      ...settings,
      "--frames",
      "1,2",
      "--mode",
      "side",
      "-o",
      "checkpoint.png",
    );
    assert.equal(before.views.length, 4);
    for (const v of before.views) assert.equal(v.changedPixels, 0);
    assert.equal(
      json("inspect", "--object", "Cube", "--fields", "origin").object
        .origin[0],
      7,
    );
    assert.equal(json("session", "status").scene, "Tall");
    fails(
      /Unknown|Missing|not found/,
      "preview",
      "--scenes",
      "Tall,Missing",
      "--size",
      "20",
      "-o",
      "bad.png",
    );
    assert.equal(
      json("inspect", "--object", "Cube", "--fields", "origin").object
        .origin[0],
      7,
    );
  } finally {
    call("session", "stop");
  }
  assert.deepEqual(get("two.blend"), project);
});

test("scene review keeps compositor output and protects secondary File Output destinations", () => {
  run(
    "glow",
    `py {
    import bpy
    s=bpy.context.scene
    s.render.engine='CYCLES'
    s.cycles.samples=1
    s.cycles.use_denoising=False
    group=bpy.data.node_groups.new('Solid','CompositorNodeTree')
    s.compositing_node_group=group
    s.render.compositor_device='CPU'
    group.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor')
    out=group.nodes.new('NodeGroupOutput')
    rgb=group.nodes.new('CompositorNodeRGB')
    rgb.outputs[0].default_value=(1.,0.,0.,1.)
    group.links.new(rgb.outputs[0],out.inputs[0])
    s.view_settings.view_transform='Standard'
}
save('composited.blend')
py { group.nodes.new('CompositorNodeOutputFile') }
save('secondary.blend')`,
  );
  json(
    "preview",
    "composited.blend",
    "--scene-settings",
    "--size",
    "24x24",
    "-o",
    "red.png",
  );
  const fast = json(
    "compare",
    "composited.blend",
    "--size",
    "24x24",
    "--reference",
    "red.png",
    "-o",
    "plain.png",
  );
  assert.ok(fast.views[0].changedPixels > 400);
  run(
    "color",
    `py {
    import bpy, os
    image=bpy.data.images.load(os.path.abspath('red.png'))
    r,g,b,a=image.pixels[0:4]
    assert r>.9 and g<.01 and b<.01 and a>.99,(r,g,b,a)
}`,
  );
  fails(
    /File Output/,
    "preview",
    "secondary.blend",
    "--scene-settings",
    "--size",
    "24",
    "-o",
    "no.png",
  );
  assert.throws(() => get("no.png"));
});

test("resumable batches validate project, settings and pixels, protect foreign files and preserve damaged frames", () => {
  run(
    "batch",
    dual + '\nsave("other.blend")\ns.world.color=(.1,.2,.3)',
    "--output",
    "batch.blend",
  );
  const base = [
    "render",
    "batch.blend",
    "--output",
    "batch",
    "--scene",
    "Wide",
    "--fps",
    "60",
    "--size",
    "36",
    "--samples",
    "1",
  ];
  const batch = (frames, ...args) => json(...base, "--frames", frames, ...args);
  const first = batch("1,3");
  assert.deepEqual(first.rendered, [1, 3]);
  const png = get("batch/0001.png");
  assert.deepEqual(
    [png.readUInt32BE(16), png.readUInt32BE(20), png[24]],
    [36, 24, 16],
  );
  fails(/Batch exists/, ...base, "--frames", "2");
  const resume = batch("1:3", "--resume");
  assert.deepEqual(resume.rendered, [2]);
  assert.deepEqual(resume.skipped, [1, 3]);
  assert.deepEqual(get("batch/0001.png"), png);
  const middle = get("batch/0002.png");
  assert.notDeepEqual(scanlines(middle), scanlines(png));
  assert.notDeepEqual(scanlines(middle), scanlines(get("batch/0003.png")));
  fails(
    /settings changed/,
    ...base,
    "--frames",
    "1",
    "--resume",
    "--revision",
    "other",
  );
  fails(
    /settings changed/,
    ...base,
    "--frames",
    "1",
    "--resume",
    "--depth",
    "8",
  );
  put("batch/PAUSE", "");
  assert.equal(batch("4", "--resume").paused, true);
  assert.throws(() => get("batch/0004.png"));
  rmSync(join(cwd, "batch/PAUSE"));
  const broken = Buffer.from(middle);
  broken[50] ^= 2;
  put("batch/0002.png", broken);
  fails(/Unverified frame/, ...base, "--frames", "4,2", "--resume");
  assert.throws(() => get("batch/0004.png"));
  const repaired = batch("1:3", "--resume", "--repair");
  assert.deepEqual(repaired.rendered, [2]);
  assert.deepEqual(readFileSync(repaired.backups[0]), broken);
  assert.deepEqual(scanlines(get("batch/0002.png")), scanlines(middle));
  put("batch/0004.png", "unrelated");
  fails(/Unverified frame/, ...base, "--frames", "4", "--resume", "--repair");
  assert.equal(get("batch/0004.png").toString(), "unrelated");
  symlinkSync("0001.png", join(cwd, "batch/0005.png"));
  fails(/Unsafe frame/, ...base, "--frames", "5", "--resume", "--repair");
  rmSync(join(cwd, "batch/0003.png"));
  assert.deepEqual(batch("1:3", "--resume").rendered, [3]);
  rmSync(join(cwd, "batch/0003.png"));
  put("batch/0003.png", "unrelated replacement");
  fails(/Unverified frame/, ...base, "--frames", "3", "--resume", "--repair");
  assert.equal(get("batch/0003.png").toString(), "unrelated replacement");
  fails(/requires --resume/, ...base, "--frames", "1", "--repair");
  fails(/integers/, ...base, "--frames", "1.5", "--resume");
  fails(
    /empty batch/,
    "render",
    "batch.blend",
    "--output",
    cwd,
    "--frames",
    "1",
    "--resume",
  );
  fails(
    /settings changed/,
    "render",
    "other.blend",
    "--scene",
    "Wide",
    "--size",
    "36",
    "--samples",
    "1",
    "--fps",
    "60",
    "--frames",
    "1",
    "--output",
    "batch",
    "--resume",
  );
  assert.ok(readdirSync(join(cwd, "batch")).includes("asdblend.json"));
});

test("in-memory batch interruption leaves complete frames resumable and restores scene and time", () => {
  run(
    "interrupted",
    dual +
      `
py {
    from pathlib import Path
    def stop(n,t,file):
        if n==2:
            assert t==1.5 and side.frame_current_final==1.5
            assert side.frame_current==3 and (side.render.frame_map_old,side.render.frame_map_new)==(1,2)
            raise RuntimeError('interrupted')
    def batch(**kwargs):
        return renderBatch('partial',[1,2,3],'rev-A',scene=side,size=(24,16),samples=1,fps=60,**kwargs)
    settings=(side.render.filepath,side.render.resolution_x,side.cycles.samples,side.render.image_settings.color_depth)
    try: batch(progress=stop)
    except RuntimeError as ex: assert str(ex)=='interrupted'
    else: assert False
    assert s==bpy.context.scene and side.frame_current_final==3
    assert (side.render.frame_map_old,side.render.frame_map_new)==(100,100)
    assert settings==(side.render.filepath,side.render.resolution_x,side.cycles.samples,side.render.image_settings.color_depth)
    assert [p.name for p in Path('partial').glob('*.png')]==['0001.png']
    job=batch(resume=True)
    assert job['skipped']==[1] and job['rendered']==[2,3]
    assert batch(resume=True)['rendered']==[]
    original=Path('partial/0002.png')
    original.write_bytes(b'damaged')
    def replace(n,t,file):
        Path(file).write_bytes(b'other writer')
    try: batch(resume=True,repair=True,progress=replace)
    except FileExistsError as e: assert 'changed during repair' in str(e)
    else: assert False
    assert original.read_bytes()==b'other writer'
    def race(**kwargs):
        return renderBatch('race',[1],'rev-A',scene=side,size=(24,16),samples=1,**kwargs)
    try: race(progress=replace)
    except FileExistsError as e: assert 'appeared during rendering' in str(e)
    else: assert False
    try: race(resume=True,repair=True)
    except FileExistsError as e: assert 'Unverified frame' in str(e)
    else: assert False
    assert Path('race/0001.png').read_bytes()==b'other writer'
    side.camera=s.camera
    try: batch(resume=True,repair=True)
    except ValueError as e: assert 'settings changed' in str(e)
    else: assert False
}`,
  );
});

test("delivery fps matches native motion blur and invalidates changed external inputs", () => {
  run(
    "motion",
    dual +
      `
py {
    import os
    s.render.use_motion_blur=True
    s.render.motion_blur_shutter=.85
    s.render.image_settings.file_format="PNG"
    s.render.image_settings.color_depth="8"
    s.cycles.samples=3
    s.render.filepath=os.path.abspath('tile.png')
    s.frame_set(1)
    bpy.ops.render.render(write_still=True)
    tile=bpy.data.images.load(s.render.filepath)
    tile.use_fake_user=True
}
save("motion.blend")
py {
    s.render.frame_map_old=1
    s.render.frame_map_new=2
    s.frame_set(3)
    s.render.filepath=os.path.abspath("target.png")
    bpy.ops.render.render(write_still=True)
}`,
  );
  const command = [
    "render",
    "motion.blend",
    "--output",
    "delivery",
    "--frames",
    "2",
    "--fps",
    "60",
    "--depth",
    "8",
  ];
  assert.deepEqual(json(...command).rendered, [2]);
  assert.deepEqual(
    scanlines(get("delivery/0002.png")),
    scanlines(get("target.png")),
  );
  const cache = JSON.parse(get("delivery/asdblend.json"));
  assert.equal(cache.deliveryRemap.frame_map_new, 2);
  assert.equal(cache.inputs[join(cwd, "tile.png")].length, 64);
  put("tile.png", get("target.png"));
  fails(/settings changed/, ...command, "--resume");
});

test("workshop example builds, reopens, renders both cameras and retains its native curves", () => {
  const src = resolve("examples/workshop.asdb");
  assert.match(
    call("run", src, "--threads", "1", "--output", "workshop.blend"),
    /Minimum margin/,
  );
  const proof = json(
    "preview",
    "workshop.blend",
    "--scenes",
    "Tall,Wide",
    "--frames",
    "1,7,13",
    "--size",
    "native",
    "--scene-settings",
    "-o",
    "compass.png",
  );
  assert.deepEqual(
    proof.views.map((v) => v.camera),
    ["Top", "Top", "Top", "Oblique", "Oblique", "Oblique"],
  );
  assert.deepEqual(
    proof.views.map((v) => v.frameSize),
    [...[1, 2, 3].map(() => [64, 96]), ...[1, 2, 3].map(() => [96, 64])],
  );
  const shots = [
    "workshop.blend",
    "--scene",
    "Wide",
    "--size",
    "48",
    "--frames",
    "1,7",
  ];
  json("render", ...shots, "--depth", "8", "--output", "checks");
  const matches = json(
    "compare",
    ...shots,
    "--scene-settings",
    "--reference",
    "checks/{frame:04d}.png",
    "-o",
    "checks.png",
  );
  assert.deepEqual(
    matches.views.map((v) => v.changedPixels),
    [0, 0],
  );
  assert.equal(matches.views[1].reference, join(cwd, "checks/0007.png"));
  run(
    "verify-compass",
    `t=lookup("Tassel")
rim=lookup("Bezel")
py {
    import bpy
    assert t.type=='CURVES' and len(t.data.curves)==25 and len(t.data.points)==75
    assert 'Root' in t.data.attributes and 'Tint' in t.data.attributes
    assert all(o.users_collection==(bpy.data.collections['Compass'],) for o in (rim,t))
    assert tuple(rim.data.polygons[63].vertices)==(127,64,0,63)
    assert all(p.use_smooth and p.normal.z>0 for p in rim.data.polygons)
    assert set(bpy.data.scenes['Wide'].objects)==set(bpy.data.scenes['Tall'].objects)
}`,
    "--input",
    "workshop.blend",
  );
});

test("camera focus follows evaluated objects and bone heads along the optical axis", () => {
  run(
    "focus",
    `
cam=lookup("Camera")
cam.location=(0,0,10)
cam.rotation_euler=(0,0,0)
cube=lookup("Cube")
cube.location.x=20
keys(cube,"location.z",[(1,0),(2,8)])
rig=armature()
bone(rig,"Target",(0,0,0),(0,1,0))
py {
    dof=cam.data.dof
    dof.use_dof=True
    dof.focus_object=cube
    def focus(rate):
        report=checkCamera([1,2],maxFocus=1,raiseOnFail=False)
        assert report['exceeded']==['focus'] and abs(report['peaks']['focus']['value']-rate)<.0001, report
    focus(8)
    dof.focus_object=rig
    dof.focus_subtarget='Target'
    joint=rig.pose.bones['Target']
    for frame,z in [(1,0),(2,5)]:
        joint.location.z=z
        joint.keyframe_insert(data_path='location',frame=frame)
    focus(5)
    dof.focus_object=None
    dof.focus_distance=3
    assert checkCamera([1,2],maxFocus=0)['passed']
}`,
  );
});

test("PNG renders restore video and multilayer EXR output settings", () => {
  run(
    "media",
    dual +
      `
py {
    from pathlib import Path
    img=s.render.image_settings
    def settings():
        return img.media_type,img.file_format,img.color_mode,img.color_depth
    for medium in ('VIDEO','MULTI_LAYER_IMAGE'):
        img.media_type=medium
        previous=settings()
        renderBatch(medium,[1],'media',size=(24,16),samples=1,depth=16)
        assert settings()==previous,(settings(),previous)
        png=Path(medium,'0001.png').read_bytes()
        assert png[1:4]==b'PNG' and png[24]==16
}`,
    "--output",
    "media.blend",
  );
  const review = json(
    "preview",
    "media.blend",
    "--scene-settings",
    "--size",
    "24",
    "-o",
    "media.png",
  );
  assert.deepEqual(review.size, [16, 24]);
});
