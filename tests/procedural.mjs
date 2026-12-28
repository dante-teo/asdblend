import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import {
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { compile } from "../dist/compiler.js";

const cli = resolve("dist/cli.js");
const cwd = mkdtempSync(join(tmpdir(), "asdb-procedural-"));
const call = (...args) =>
  execFileSync(cli, args, {
    cwd,
    encoding: "utf8",
    stdio: "pipe",
    timeout: 60000,
  });
const json = (...args) => JSON.parse(call(...args, "--json"));
test.after(() => rmSync(cwd, { recursive: true, force: true }));

function run(name, source, ...args) {
  const file = name + ".asdb";
  writeFileSync(join(cwd, file), source);
  call("run", file, "--threads", "1", ...args);
}

const prelude = `py {
    import bpy, math, bmesh
    from mathutils import Vector
    from unittest import TestCase
    reject = TestCase().assertRaises
    def near_point(a,b,tol=1e-5):
        assert (Vector(a)-Vector(b)).length<tol,(a,b)
    def solid(obj):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        try:
            assert all(e.is_manifold and e.is_contiguous for e in bm.edges),obj.name
            assert all(f.calc_area()>0 for f in bm.faces),obj.name
            volume = bm.calc_volume(signed=True)
            assert volume>0,obj.name
            return volume
        finally:
            bm.free()
}
`;

test("standalone execution keeps host inputs with new helper names and pure Python stays independent", () => {
  const source = compile(`result=curve(outline,radius:0,fill:True)
saved=clip
clip="local"
py { assert len(result.data.splines[0].points)==3 and saved==42 and clip=="local" }`).code;
  const pure = `py {
    from pathlib import Path
    env=dict(outline=[(0,0,0),(1,0,0),(0,1,0)],clip=42)
    exec(Path("embedded.py").read_text(),env)
    assert callable(env["loftSurface"]) and "spline" not in globals()
}`;
  assert.doesNotMatch(compile(pure).code, /import bpy|def loftSurface/);
  writeFileSync(join(cwd, "embedded.py"), source);
  run("host", pure);
});

test("search by modeling intent and execute every new API example in Blender", () => {
  for (const [q, expected] of [
    ["reuse defaults", "preset"],
    ["cylinder hub", "disk"],
    ["ball", "ellipsoid"],
    ["circular rim", "ring"],
    ["wood grain", "grainUV"],
    ["editable cable", "curve"],
    ["cylinder between points", "rod"],
    ["rounded drawer", "box"],
    ["local hierarchy", "group"],
    ["attach local child", "part"],
    ["tapered hair locks", "sweep"],
    ["clothing following body", "offsetSurface"],
    ["repeat objects along curve", "alongPath"],
    ["walk cycle", "clip"],
    ["body skin weights clothing", "transferWeights"],
    ["CATMULL ROM", "spline"],
    ["camera framing", "fitCamera"],
    ["native hair curves", "hairCurves"],
    ["contact gap", "checkContact"],
    ["resume interrupted rendering", "renderBatch"],
    ["shared action slot", "keys"],
    ["camera dolly", "cameraPath"],
    ["cylindrical label", "decal"],
    ["shader keyframes", "animateInput"],
    ["linked hierarchy", "variant"],
    ["uv mapping", "mapping"],
    ["glass transmission", "material"],
    ["rack focus", "bakeCamera"],
    ["named marker", "beat"],
    ["camera blockers", "checkVisibility"],
    ["specific blocker", "checkOcclusion"],
    ["collision clearance", "checkClearance"],
    ["hold drift", "checkHold"],
    ["world velocity", "checkMotion"],
    ["pixel velocity", "checkScreenMotion"],
    ["focus blur", "checkFocus"],
    ["audio cue", "sound"],
    ["pack assets", "packAssets"],
    ["sample overrides", "renderBatch"],
  ])
    assert.equal(json("api", "--search", q)[0].name, expected);
  mkdirSync(join(cwd, "examples"), { recursive: true });
  writeFileSync(
    join(cwd, "examples/seal.svg"),
    readFileSync("examples/seal.svg"),
  );
  const names =
    "preset disk ellipsoid ring group part box grainUV rod curve mix clamp remap smoothstep profile spline pathPoints tangentAt loftSurface normalAt offsetAt offsetSurface surfacePatch polygon ellipse roundedRect extrude bridge loftProfiles revolve sweep tube ribbon duplicate instances radialArray alongPath armature bone mirrorBones attach bind transferWeights pose ik clip track bakeTrack play blendClips colorRamp gradient fresnel toon outline rimLight grid keys clearKeys sampleTimeline checkTimeline checkContact checkFraming checkCamera hairCurves renderBatch cameraPath bakeCamera composeCamera animate beat retime stagger settle assembly anchor variant place arrange material microSurface mapping layer animateInput text imagePlane decal svg checkClearance checkVisibility checkOcclusion checkHold checkMotion checkScreenMotion checkFocus sound packAssets".split(
      " ",
    );
  const api = json("api");
  const publicHelpers = [
    ...readFileSync("runtime.py", "utf8").matchAll(/^def ([A-Za-z]\w*)\(/gm),
  ].map((m) => m[1]);
  assert.deepEqual(
    api.map((e) => e.name),
    publicHelpers,
  );
  const examples = names.map((name) => {
    const e = api.find((e) => e.name === name);
    assert.ok(e?.details && e.category && e.example, name);
    return [name, compile(e.example, true, true).code];
  });
  run(
    "examples",
    `loaded=True
py {
    import bpy, wave
    with wave.open("tap.wav","wb") as audio:
        audio.setparams((1,2,48000,0,"NONE",""))
        audio.writeframes(bytes(96000))
    for helper,source in ${JSON.stringify(examples)}:
        bpy.ops.wm.read_factory_settings(use_empty=False)
        exec(compile(source,helper,'exec'),globals().copy())
}`,
  );
});

test("all procedural guide and skill recipes run in fresh factory scenes", () => {
  for (const file of [
    "README.md",
    "skills/asdblend/references/examples.md",
    "skills/asdblend/references/syntax.md",
    "docs/procedural.md",
    "skills/asdblend/references/procedural.md",
    "docs/products.md",
    "skills/asdblend/references/products.md",
    "docs/cinema.md",
    "skills/asdblend/references/cinema.md",
    "docs/reliability.md",
    "skills/asdblend/references/reliability.md",
    "docs/production.md",
    "skills/asdblend/references/production.md",
  ]) {
    const blocks = [
      ...readFileSync(file, "utf8").matchAll(/^```text\n(.*?)^```/gms),
    ];
    assert.ok(blocks.length >= 2);
    const code = blocks.map((m) => compile(m[1], true, true).code);
    run(
      "recipes",
      `loaded=True
py {
    import bpy
    for i,source in enumerate(${JSON.stringify(code)}):
        bpy.ops.wm.read_factory_settings(use_empty=False)
        exec(compile(source,"${file}#"+str(i+1),'exec'),globals().copy())
}`,
    );
  }
});

test("profiles, arc length, analytic surfaces, callable patch and edge normals", () => {
  run(
    "surface",
    prelude +
      `
p=profile([(0,0),(.1,1),(.81,.3),(1,.3)])
line=profile([(0,3),(100,-2)],mode:"linear")
path=spline([(0,0,0),(1,0,0),(1,3,0)],mode:"linear")
arc=spline([(1,0,0),(0,1,.2),(-1,0,0),(0,-1,-.2)],closed:True)
surface=loftSurface([(0,1,1),(2,1,1)])
fn hem(u) { return .1+.25*u }
fn gap(u,v) { return 5cm+v*1cm }
panel=surfacePatch(offsetSurface(surface,gap),u:(.25,.75),v:(hem,.9))
jacket=grid(15,7,panel)
py {
    assert p(-1)==0 and p(.1)==1 and p(1.2)==.3 and line(20)==2
    assert all(0<=p(i/1000)<=1 for i in range(1001))
    assert mix(2,5,2)==8 and mix((0,3),(1,1),.5)==(.5,2)
    assert smoothstep(1,0,.5)==.5 and smoothstep(0,1,3)==1
    assert clamp(7,1,3)==3 and remap(.25,1,0,0,4)==3
    assert path.length==4
    for a,b in zip(pathPoints(path,5),[(0,0,0),(1,0,0),(1,1,0),(1,2,0),(1,3,0)]):
        near_point(a,b)
    near_point(arc(0),arc(1))
    near_point(tangentAt(arc,0),tangentAt(arc,1))
    assert len(pathPoints(arc,20))==20
    assert (arc(0)-arc(.25)).length>1
    for u,v in [(0,0),(.25,.25),(.5,1),(1,1)]:
        near_point(normalAt(surface,u,v),(math.cos(u*math.tau),math.sin(u*math.tau),0),1e-4)
        near_point(tangentAt(surface,u,v,'v'),(0,0,1))
    near_point(jacket.data.vertices[0].co,(0,1+gap(.25,hem(.25)),2*hem(.25)))
    near_point(jacket.data.vertices[-1].co,(0,-1.059,1.8))
    assert len(jacket.data.polygons)==84
    near_point(offsetAt(surface,0,.5,-.2),(.8,0,1))
    with reject(ValueError): profile([(0,0),(0,2)])
    with reject(ValueError): spline([(1,0,1),(1,0,1)])
    with reject(ValueError): path(-.1)
    with reject(ValueError): normalAt(lambda u,v:(0,u+v,0),.5,.5)
    with reject(ValueError): loftSurface([(1,1,1),(0,1,1)])
    with reject(ValueError): surfacePatch(surface,v=(.8,.1))(.5,.5)
    with reject(ValueError): remap(0,1,1,2,3)
}`,
  );
});

test("sweep transport, tips, annular caps, profile lofts and partial lathe topology", () => {
  run(
    "shapes",
    prelude +
      `
path=spline([(0,0,0),(0,0,2)])
cross=ellipse(2cm,1cm,12)
twisted=sweep(path,cross,twist:90deg,resolution:9)
tapered=sweep(path,cross,scale:profile([(0,0),(.4,1),(1,0)]),resolution:12)
strap=ribbon(path,4cm,resolution:5)
loop=spline([(0,0,0),(1,0,.4),(1,1,-.1),(0,1,0)],closed:True)
pipe=tube(loop,radius:3cm,segments:8,resolution:48)
ring=ribbon(loop,.05,resolution:30)
rect=polygon([(-1,-1),(-1,1),(1,1),(1,-1)])
hole=polygon([(-.5,-.5),(-.5,.5),(.5,.5),(.5,-.5)])
plate=extrude(rect,.2,holes:[hole])
py {
    near_point(twisted.data.vertices[0].co,(.02,0,0))
    near_point(twisted.data.vertices[-12].co,(0,.02,2))
    solid(twisted)
    solid(tapered)
    assert len(tapered.data.vertices)==122
    assert len(strap.data.polygons)==4 and len(ring.data.polygons)==30
    assert len(pipe.data.polygons)==384
    solid(pipe)
    assert abs(solid(plate)-.6)<1e-5
    solid(extrude(roundedRect(2,1,.5),.1,holes=[ellipse(.2,.2)]))
    solid(loftProfiles([(0,ellipse(.6,.4)),(1,roundedRect(1,.7,.2))],resolution=40))
    a=[(0,0,0),(1,0,0),(0,1,0)]
    b=[(0,0,2),(1,0,2),(0,1,2)]
    assert abs(solid(bridge(a,b,caps=True))-1)<1e-5
    for angle in (math.pi/2,math.pi*2):
        solid(revolve([(0,0),(1,.2),(.5,1),(0,1.2)],angle))
        v=solid(revolve([(1,0),(1,1)],angle,resolution=64))
        assert abs(v-angle/2)<.006
    count=len(bpy.data.objects)
    with reject(ValueError): extrude(rect,.1,holes=[rect])
    with reject(ValueError): extrude(rect,.1,holes=[hole,hole])
    with reject(ValueError): polygon([(0,0),(2,1),(1,0),(0,2)])
    with reject(ValueError): sweep(path,cross,axis=(0,0,1))
    with reject(ValueError): sweep(loop,cross,twist=.5)
    with reject(ValueError): revolve([(0,0),(0,1)])
    with reject(ValueError): bridge(a,b[:2])
    with reject(ValueError): bridge(a,a)
    assert len(bpy.data.objects)==count
}`,
  );
});

test("Geometry Nodes instances use local sources and remain inspectable after reopen", () => {
  run(
    "batch",
    prelude +
      `
src=lookup("Cube")
src.location=(6,7,8)
src.scale=(3,2,1)
shared=duplicate(src)
unique=duplicate(src,linked:False)
roots=scatter(sphere(),12,seed:4)
a=instances(src,roots,align:"normal",scale:(.1,.4),seed:5)
b=instances(src,roots,align:"normal",scale:(.1,.4),seed:5)
c=radialArray(src,8,2)
d=alongPath(src,spline([(0,0,0),(2,0,0)]),5)
inner=instances(src,[(1,0,0),(2,0,0)])
outer=instances(inner,[(0,1,0),(0,2,0),(0,3,0)],name:"Outer")
py {
    def collection_instance(name,source):
        group=bpy.data.collections.new(name)
        group.objects.link(source)
        obj=bpy.data.objects.new(name,None)
        obj.instance_type='COLLECTION'
        obj.instance_collection=group
        bpy.context.scene.collection.objects.link(obj)
        return obj
    collection_instance('Nested',collection_instance('Single',src))
    assert shared.data==src.data and unique.data!=src.data
    graph=bpy.context.evaluated_depsgraph_get()
    def matrices(batch):
        return [i.matrix_world.copy() for i in graph.object_instances
                if i.is_instance and i.parent.original==batch]
    ma=matrices(a)
    assert ma==matrices(b) and len(ma)==len(roots)
    for m,(p,n) in zip(ma,roots):
        near_point(m.translation,p)
        near_point(m.to_quaternion() @ Vector((0,0,1)),n)
        assert .1<=m.to_scale().x<=.4
    near_point(matrices(c)[2].translation,(0,2,0))
    near_point(matrices(d)[2].translation,(1,0,0))
    near_point(matrices(d)[2].to_quaternion() @ Vector((0,0,1)),(1,0,0))
    assert len(a.data.vertices)==12 and not a.data.polygons
    with reject(ValueError): instances(src,[(0,0,0)],align="normal")
    with reject(ValueError): radialArray(src,2,-3)
}`,
    "--output",
    "batch.blend",
  );
  const { object } = json(
    "inspect",
    "batch.blend",
    "--object",
    "Instances",
    "--fields",
    "instanceCount,dependencies,parameters",
  );
  assert.equal(object.instanceCount, 12);
  const count = (name) =>
    json(
      "inspect",
      "batch.blend",
      "--object",
      name,
      "--fields",
      "instanceCount",
    ).object.instanceCount;
  assert.equal(count("Outer"), 3);
  assert.equal(count("Nested"), 1);
  assert.equal(count("Cube"), 0);
  assert.equal(count("Camera"), 0);
  assert.equal(object.dependencies[0].object, "Cube");
  assert.ok(object.parameters.modifiers.NODES);
});

test("armature editing restores selection, heat binding, skin transfer, attachment, posing and IK", () => {
  run(
    "rig",
    prelude +
      `
body=ellipsoid((.35,.35,1),(0,0,1))
rig=armature()
root=bone(rig,"Root",(0,0,.01),(0,0,1))
tip=bone(rig,"Tip",(0,0,1),(0,0,1.99),parent:root,connected:True)
skin=bind(body,rig)
coat=ellipsoid((.36,.36,1),(0,0,1))
transferWeights(body,coat)
bind(coat,rig,weights:"existing")
hat=box(.2,.3,.1)
hat.location=(0,0,2)
attach(hat,rig,tip)
py {
    assert bpy.context.mode=='OBJECT'
    assert bpy.context.object==coat and bpy.context.selected_objects==[coat]
    assert skin.object==rig and body.parent==rig
    for obj in (body,coat):
        assert obj.vertex_groups.keys()==['Root','Tip']
        for v in obj.data.vertices:
            assert abs(sum(g.weight for g in v.groups)-1)<1e-4
    near_point(hat.matrix_world.translation,(0,0,2))
    pose(rig,tip,rotation=(0,0,.5))
    near_point(hat.matrix_world.translation,(-math.sin(.5),0,1+math.cos(.5)))
    assert bbox(body).min.x<-.5 and bbox(coat).min.x<-.5
    with reject(ValueError): bind(coat,rig)
    with reject(ValueError): bind(mesh([(0,0,0)]),rig)
    with reject(ValueError): bone(rig,'Root',(0,0,0),(1,0,0))
    with reject(ValueError): bone(rig,'Broken',(0,0,0),(1,0,0),parent=root,connected=True)
    with reject(ValueError): transferWeights(body,coat)
    assert bpy.context.mode=='OBJECT' and len(rig.data.bones)==2
}
a=bone(rig,"Arm.L",(.1,0,.5),(.6,0,.5),parent:root,roll:35deg)
bone(rig,"Hand.L",(.6,0,.5),(.9,.2,.5),parent:a,connected:True)
mirrored=mirrorBones(rig)
goal=lookup("Cube")
goal.location=(.4,0,1.71)
constraint=ik(rig,tip,goal,chain:2)
py {
    assert mirrored==['Arm.R','Hand.R']
    assert rig.data.bones["Hand.R"].use_connect
    assert rig.data.bones["Hand.R"].parent.name=="Arm.R"
    near_point(rig.data.bones["Hand.R"].tail_local,(-.9,.2,.5))
    with reject(ValueError): mirrorBones(rig)
    with reject(ValueError): ik(rig,tip,hat,chain=2)
    bpy.context.view_layer.update()
    assert constraint.target==goal
    near_point(rig.pose.bones[tip].tail,goal.location,.01)
}
src=plane(2,2)
src.location=(1,1,0)
region(src,"Gradient",[1,2])
dest=plane(1,1)
dest.location=(1,1,.4)
transferWeights(src,dest)
py {
    w=select(dest,"Gradient")[1]
    assert abs(w[0]-.25)<1e-5 and abs(w[1]-.75)<1e-5
}`,
  );
});

test("vector, scalar, looped and crossfaded NLA clips retain frame values and survive saving", () => {
  run(
    "motions",
    prelude +
      `
cube=lookup("Cube")
bounce=clip("Bounce",24,loop:True)
track(bounce,cube,None,"location.z",[(1,0),(13,1)])
py {
    with reject(ValueError): track(bounce,cube,None,"location.z",[(1,2)])
    with reject(ValueError): track(bounce,cube,None,"location.y",[(1,2),(25,1)])
    with reject(ValueError): track(bounce,cube,None,"location.y",[(1,0),(26,0)])
}
strip=play(cube,bounce,start:2,repeat:3)
other=box(1,1,1)
play(other,bounce,start:1)
block=box(1,1,1)
first=track(clip("First",20),block,None,"location",[(1,(2,0,0)),(21,(2,0,0))])
last=track(clip("Last",20),block,None,"location",[(1,(10,0,0)),(21,(10,0,0))])
py {
    limit=bpy.context.scene.bl_rna.functions['frame_set'].parameters['frame'].hard_max
    with reject(ValueError): blendClips(block,first,last,10,start=limit-20)
    assert block.animation_data is None
}
pair=blendClips(block,first,last,10)
rig=armature()
arm=bone(rig,"Arm.L",(0,0,0),(0,0,1))
fn swing(t) { return math.sin(t*2*math.pi) }
gait=bakeTrack(clip("Gait",20,loop:True),rig,arm,"rotation_euler.z",swing,step:5)
play(rig,gait)
py {
    other_rig=armature()
    bone(other_rig,arm,(0,0,0),(0,0,1))
    other_rig.pose.bones[arm].rotation_mode='QUATERNION'
    with reject(ValueError): play(other_rig,gait)
    assert other_rig.animation_data is None
    assert strip.action_slot==bounce.slots[0] and strip.frame_end==74
    assert not cube.animation_data.action and len(cube.animation_data.nla_tracks)==1
    with reject(ValueError): track(bounce,cube,None,'scale.x',[(1,1)])
    for f,z in [(1,0),(8,.5),(14,1),(26,0),(38,1),(74,0)]:
        bpy.context.scene.frame_set(f)
        assert abs(cube.location.z-z)<1e-5
    for f,x in [(1,2),(11,2),(16,6),(21,10),(31,10),(32,0)]:
        bpy.context.scene.frame_set(f)
        assert abs(block.location.x-x)<1e-5
    bpy.context.scene.frame_set(6)
    assert abs(rig.pose.bones[arm].rotation_euler.z-1)<1e-6
    bpy.context.scene.frame_set(13)
    assert abs(other.location.z-1)<1e-6
    with reject(ValueError): blendClips(block,first,gait,5)
    assert len(block.animation_data.nla_tracks)==2
}`,
    "--output",
    "motion.blend",
  );
  const { object } = json(
    "inspect",
    "motion.blend",
    "--frame",
    "6",
    "--object",
    "Rig",
    "--fields",
    "clips,bones",
  );
  assert.equal(object.clips[0].action, "Gait");
  assert.equal(object.bones[0].name, "Arm.L");
  assert.ok(Math.abs(object.bones[0].tail[0] + Math.sin(1)) < 1e-5);
});

test("toon bands, outline coverage, gradient and Fresnel links in a tiny Cycles render", () => {
  run(
    "shade",
    prelude +
      `
lookup("Cube").hide_render=True
s=smooth(sphere())
m=toon(#f4c820,shadow:#8f2021,steps:3)
assign(s,m)
ink=outline(s,.09,color:#111210)
t=material()
g=gradient(t,[(0,#ee3300),(.25,#bbbbbb),(1,#007755)])
link(g,"Color",findNode(t,"ShaderNodeBsdfPrincipled"),"Base Color")
link(fresnel(t),"Fac",findNode(t,"ShaderNodeBsdfPrincipled"),"Coat Weight")
rim=rimLight((1,2,3),s)
camera((0,-4,0))
bpy.context.scene.render.film_transparent=True
render(out:"ink.png",size:64,samples:1,denoise:False)
py {
    import numpy as np
    assert rim.data.type=='AREA'
    assert g.inputs[0].is_linked and g.outputs[0].is_linked
    assert len(g.color_ramp.elements)==3 and g.color_ramp.elements[1].position==.25
    assert findNode(t,'ShaderNodeFresnel').outputs[0].is_linked
    assert ink.use_flip_normals and ink.material_offset==1 and len(s.data.materials)==2
    ramp=findNode(m,'ShaderNodeValToRGB').color_ramp
    assert len(ramp.elements)==3 and ramp.interpolation=='CONSTANT'
    pixels=np.array(bpy.data.images.load('ink.png').pixels[:]).reshape(64,64,4)
    colored=pixels[:,:,0]>.1
    assert colored.sum()>1000
    assert ((pixels[:,:,3]>.9) & ~colored).sum()>100
    assert len(np.unique(pixels[:,:,:3][colored].round(1),axis=0))>=3
    with reject(ValueError): colorRamp(t,[(0,(1,0,0,1)),(0,(1,1,1,1))])
    with reject(ValueError): toon((1,1,1,1),steps=1)
    with reject(ValueError): outline(duplicate(s))
}`,
  );
});

test("courier component dependencies, posed legs, geometry quality and no-op save roundtrip", () => {
  const file = resolve("examples/courier.asdb");
  const first = json(
    "exec",
    file,
    "--start",
    "--stop",
    "--output",
    "courier.blend",
    "--explain",
  );
  assert.deepEqual(first.built, [
    "skeleton",
    "suit",
    "face",
    "hair",
    "studio",
    "station",
  ]);
  const noOp = json(
    "exec",
    file,
    "--start",
    "--input",
    "courier.blend",
    "--stop",
  );
  assert.deepEqual(noOp.built, []);
  run(
    "checkCourier",
    prelude +
      `
scene=bpy.context.scene
rig=lookup("Finch")
jacket=lookup("Flight jacket")
py {
    assert len(rig.data.bones)==13
    assert len(jacket.data.vertices)==42*32 and jacket.modifiers[0].object==rig
    assert all(abs(sum(g.weight for g in v.groups)-1)<1e-4 for v in jacket.data.vertices)
    locks=find('Lock*')
    assert len(locks)==20
    for obj in locks:
        solid(obj)
    for frame in range(2,27):
        scene.frame_set(frame)
        t=(frame-2)/24
        for suffix,sign in [('.L',1),('.R',-1)]:
            foot=lookup('Sole'+suffix).matrix_world
            near_point(foot.translation,(.12*sign,-.068-.245*sign*math.cos(math.tau*t),
                       .004+.105*max(0,-sign*math.sin(math.tau*t))**2))
            near_point(foot.to_3x3() @ Vector((0,0,1)),(0,0,1))
    scene.frame_set(1)
}`,
    "--input",
    "courier.blend",
  );
  const update = json(
    "exec",
    file,
    "--start",
    "--input",
    "courier.blend",
    "--component",
    "skeleton",
    "--explain",
    "--stop",
  );
  assert.deepEqual(update.built, ["skeleton", "suit", "face", "hair"]);
  assert.deepEqual(update.kept, ["studio", "station"]);
  assert.deepEqual(update.diagnostics.skeleton.reasons, ["requested"]);
});
