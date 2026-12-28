import { modeling } from "./modeling.mjs";
import { getEncoding } from "js-tiktoken";
import { compile, lex } from "../dist/compiler.js";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
const enc = getEncoding("o200k_base"),
  tokens = (s) => enc.encode(s).length;
const read = (f) => readFileSync(f, "utf8");
const camera = `bpy.ops.object.camera_add(location=p)
c=bpy.context.object
c.rotation_euler=(-c.location).to_track_quat('-Z','Y').to_euler()
s.camera=c`;
const cases = [
  [
    "Scene",
    "light((2,-2,3),800)",
    'bpy.ops.object.light_add(type="POINT",location=(2,-2,3))\nbpy.context.object.data.energy=800',
    '[(tuple(x.location),x.data.energy) for x in s.objects if x.type=="LIGHT"]',
  ],
  [
    "Mesh",
    "a=sphere(2,segments:16)",
    "bpy.ops.mesh.primitive_uv_sphere_add(radius=2,segments=16)\na=bpy.context.object",
    "[tuple(v.co) for v in a.data.vertices]",
  ],
  [
    "Properties",
    'o {\n name:"Test"\n location:(1,2,3)\n scale:(2,2,2)\n}',
    'o.name="Test"\no.location=(1,2,3)\no.scale=(2,2,2)',
    "(o.name,tuple(o.location),tuple(o.scale))",
  ],
  [
    "Texture",
    'm=material(base:tex("tile.png",srgb))\nassign(o,m)',
    `m=bpy.data.materials.new("Surface")
t=m.node_tree
n=t.nodes.new("ShaderNodeTexImage")
n.image=bpy.data.images.load("tile.png")
t.links.new(n.outputs[0],t.nodes["Principled BSDF"].inputs[0])
o.data.materials.append(m)`,
    '[(n.image.colorspace_settings.name,n.outputs[0].is_linked) for n in o.data.materials[-1].node_tree.nodes if n.type=="TEX_IMAGE"]',
  ],
  [
    "Region",
    "displace(o@tip,2mm)",
    `g=o.vertex_groups["tip"]
n=[v.normal.copy() for v in o.data.vertices]
for v in o.data.vertices:
 for a in v.groups:
  if a.group==g.index:v.co+=n[v.index]*(.002*a.weight)
o.data.update()`,
    "[tuple(v.co) for v in o.data.vertices]",
  ],
  [
    "Shape",
    'k=displace(o@tip,2mm,key:"Lift")',
    `o.shape_key_add(name="Basis")
k=o.shape_key_add(name="Lift")
g=o.vertex_groups["tip"]
for v in o.data.vertices:
 for a in v.groups:
  if a.group==g.index:k.data[v.index].co+=v.normal*(.002*a.weight)
k.value=1`,
    "(k.value,[tuple(v.co) for v in k.data])",
  ],
  [
    "Curve",
    "c=curve([(0,0,0),(1,0,1)])",
    `d=bpy.data.curves.new("Path","CURVE")
d.dimensions="3D"
d.bevel_depth=.01
a=d.splines.new("POLY")
a.points.add(1)
a.points[0].co=(0,0,0,1)
a.points[1].co=(1,0,1,1)
c=bpy.data.objects.new("Path",d)
s.collection.objects.link(c)`,
    "(c.data.bevel_depth,[tuple(p.co) for p in c.data.splines[0].points])",
  ],
  [
    "Camera",
    "c=camera(p)",
    camera,
    "(tuple(s.camera.location),tuple(c.rotation_euler),c.data.lens)",
  ],
  [
    "Views",
    `for i in range(2) {
 c=camera(views[i])
 render(out:paths[i],size:24,samples:1)
}`,
    `s.render.engine="CYCLES"
s.cycles.samples=1
s.render.resolution_x=s.render.resolution_y=24
s.render.resolution_percentage=100
for p,path in zip(views,paths):
 ${camera.replaceAll("\n", "\n ")}
 s.render.filepath=path
 bpy.ops.render.render(write_still=True)`,
    "[list(bpy.data.images.load(path).pixels[:]) for path in paths]",
  ],
  [
    "Import",
    "py { from local_ops import move }\nmove(o,1mm)",
    "from local_ops import move\nmove(o,.001)",
    "tuple(o.location)",
  ],
  [
    "Inline",
    "py {\n def move(o,n):\n    o.location.z+=n\n}\nmove(o,1mm)",
    "def move(o,n):\n o.location.z+=n\nmove(o,.001)",
    "tuple(o.location)",
  ],
  [
    "Experiment",
    `for r in [.5,.8,1] {
 k=displace(o@tip,r*2mm,key:str(r))
 k.value=0
}`,
    `o.shape_key_add(name="Basis")
g=o.vertex_groups["tip"]
for r in [.5,.8,1]:
 k=o.shape_key_add(name=str(r),from_mix=False)
 k.value=0
 for v in o.data.vertices:
  for a in v.groups:
   if a.group==g.index:k.data[v.index].co+=v.normal*(r*.002*a.weight)`,
    "[(k.value,tuple(k.data[0].co)) for k in o.data.shape_keys.key_blocks]",
  ],
  [
    "Discovery",
    'matches=find("*mirror*",visible:True)',
    'matches=[x for x in s.objects if "mirror" in x.name.casefold() and x.visible_get()]',
    "[(x.name,x.active_material.name) for x in matches]",
  ],
  [
    "Outline",
    "glass=curve(outline,radius:0,fill:True,extrude:9mm)\nrim=curve(outline,radius:12mm,closed:True)",
    `def part(radius,depth):
 d=bpy.data.curves.new("Outline","CURVE")
 d.dimensions="2D" if depth else "3D"
 if depth:d.fill_mode="BOTH"
 d.bevel_depth=radius
 d.extrude=depth
 spline=d.splines.new("POLY")
 spline.use_cyclic_u=True
 spline.points.add(len(outline)-1)
 for v,p in zip(spline.points,outline):v.co=(*p,1)
 a=bpy.data.objects.new("Outline",d)
 s.collection.objects.link(a)
 return a
glass=part(0,.009)
rim=part(.012,0)`,
    "[(x.data.extrude,x.data.bevel_depth,x.data.splines[0].use_cyclic_u,[tuple(p.co) for p in x.data.splines[0].points]) for x in (glass,rim)]",
  ],
  [
    "Shared material",
    'm=uniqueMaterial(o)\nsetInput(findNode(m,"ShaderNodeBsdfPrincipled"),"Roughness",.08)',
    `m=o.active_material.copy()
o.material_slots[0].link="OBJECT"
o.material_slots[0].material=m
m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value=.08`,
    '[(x.material_slots[0].link,x.active_material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value) for x in (o,other)]',
  ],
  [
    "Drawer",
    'parent(item,o)\nkeys(o,"location.y",[(1,-1m),(21,0)])',
    `item.parent=o
item.matrix_parent_inverse=o.matrix_world.inverted()
for f,y in [(1,-1),(21,0)]:
 o.location.y=y
 o.keyframe_insert(data_path="location",index=1,frame=f)`,
    "[(s.frame_set(f),tuple(item.matrix_world.translation)) for f in (1,11,21)]",
  ],
  [
    "Scoped edit",
    'clearKeys(o,"location.y",10,12)',
    `a=o.animation_data
curves=a.action.layers[0].strips[0].channelbag(a.action_slot).fcurves
c=curves.find("location",index=1)
for i in reversed(range(len(c.keyframe_points))):
 p=c.keyframe_points[i]
 if 10<=p.co.x<=12:c.keyframe_points.remove(p,fast=True)
c.update()`,
    "[(s.frame_set(f),tuple(o.location)) for f in (1,11,21)]",
  ],
  [
    "Camera focus",
    'focusOn(c,o)\nfor f in [1,11,21] {\n s.frame_set(f)\n lookAt(c,o)\n c.keyframe_insert("rotation_euler",frame:f)\n}',
    `c.data.dof.use_dof=True
c.data.dof.focus_object=o
for f in [1,11,21]:
 s.frame_set(f)
 c.rotation_euler=(o.matrix_world.translation-c.location).to_track_quat("-Z","Y").to_euler()
 c.keyframe_insert("rotation_euler",frame=f)`,
    "[(s.frame_set(f),c.data.dof.focus_object.name,tuple(round(x,4) for x in c.rotation_euler)) for f in (1,11,21)]",
  ],
  [
    "Reflection texture",
    'm=material(base:tex("tile.png",srgb))\nreplaceMaterial(o,m)\no {\n visible_camera:False\n visible_diffuse:False\n visible_shadow:False\n visible_transmission:False\n}',
    `m=bpy.data.materials.new("Wall")
t=m.node_tree
n=t.nodes.new("ShaderNodeTexImage")
n.image=bpy.data.images.load("tile.png")
t.links.new(n.outputs[0],t.nodes["Principled BSDF"].inputs[0])
o.material_slots[0].link="OBJECT"
o.material_slots[0].material=m
o.visible_camera=o.visible_diffuse=o.visible_shadow=o.visible_transmission=False`,
    '(o.visible_glossy,o.visible_camera,o.visible_diffuse,o.visible_shadow,o.visible_transmission,o.active_material.node_tree.nodes["Principled BSDF"].inputs[0].is_linked)',
  ],
  [
    "Review frames",
    "render(out:folder,frames:[1,6,11,16,21],samples:1,size:(24,16))",
    `s.render.engine="CYCLES"
s.cycles.samples=1
s.render.resolution_x=24
s.render.resolution_y=16
s.render.resolution_percentage=100
current=s.frame_current
for f in [1,6,11,16,21]:
 s.frame_set(f)
 s.render.filepath=f"{folder}/{f:04d}.png"
 bpy.ops.render.render(write_still=True)
s.frame_set(current)`,
    '[list(bpy.data.images.load(f"{folder}/{f:04d}.png").pixels[:]) for f in [1,6,11,16,21]]',
  ],
  [
    "Profile sweep",
    "p=spline([(0,0,0),(0,0,2)])\nb=tube(p,radius:profile([(0,.2),(1,.1)]),segments:8,resolution:5)",
    `from math import sin,cos,tau
v=[((.2-.025*j)*cos(i*tau/8),(.2-.025*j)*sin(i*tau/8),j*.5) for j in range(5) for i in range(8)]
f=[(a,b,b+8,a+8) for j in range(4) for i in range(8) for a,b in [(j*8+i,j*8+(i+1)%8)]]
d=bpy.data.meshes.new("Tube")
d.from_pydata(v,[],f+[tuple(reversed(range(8))),tuple(range(32,40))])
b=bpy.data.objects.new("Tube",d)
s.collection.objects.link(b)`,
    "([tuple(round(x,5) for x in v.co) for v in b.data.vertices],[tuple(p.vertices) for p in b.data.polygons])",
  ],
  [
    "Bone pose",
    'r=armature()\nbone(r,"Root",(0,0,0),(0,0,1))\npose(r,"Root",rotation:(.5,0,0))',
    `bpy.ops.object.armature_add()
r=bpy.context.object
p=r.pose.bones[0]
p.name="Root"
p.rotation_mode="XYZ"
p.rotation_euler.x=.5
bpy.context.view_layer.update()`,
    "[(b.name,tuple(b.head),tuple(b.tail)) for b in r.pose.bones]",
  ],
  [
    "Repeat motion",
    'a=clip("Bounce",12,loop:True)\ntrack(a,o,None,"location.z",[(1,0),(7,1)])\nplay(o,a,repeat:3)',
    `for f,z in [(1,0),(7,1),(13,0)]:
 o.location.z=z
 o.keyframe_insert("location",index=2,frame=f)
ad=o.animation_data
a=ad.action
for p in a.layers[0].strips[0].channelbag(ad.action_slot).fcurves[0].keyframe_points:p.interpolation="LINEAR"
ad.action=None
n=ad.nla_tracks.new().strips.new("Bounce",1,a)
n.repeat=3
n.extrapolation="NOTHING"`,
    "[(s.frame_set(f),o.location.z) for f in range(1,38)]",
  ],
  [
    "Color gradient",
    'm=material()\ng=gradient(m,[(0,#000000),(1,#ffffff)])\nlink(g,"Color",findNode(m,"ShaderNodeBsdfPrincipled"),"Base Color")',
    `m=bpy.data.materials.new("Gradient")
t=m.node_tree
c=t.nodes.new("ShaderNodeTexCoord")
xyz=t.nodes.new("ShaderNodeSeparateXYZ")
g=t.nodes.new("ShaderNodeValToRGB")
t.links.new(c.outputs["Generated"],xyz.inputs[0])
t.links.new(xyz.outputs["Z"],g.inputs[0])
t.links.new(g.outputs[0],t.nodes["Principled BSDF"].inputs[0])`,
    "([tuple(g.color_ramp.evaluate(x)) for x in (0,.25,.5,1)],sorted((l.from_socket.identifier,l.to_socket.identifier) for l in m.node_tree.links))",
  ],
  [
    "Reversed seam",
    `fn wall(u,v) { return (u,u*u,v) }
a=smooth(grid(4,2,wall,wrap:True,reverse:True,collection:s.collection))`,
    `d=bpy.data.meshes.new('Grid')
d.from_pydata([(u,u*u,v) for v in (0,1) for u in (0,.25,.5,.75)],[],[(4+i,4+(i+1)%4,(i+1)%4,i) for i in range(4)])
d.polygons.foreach_set('use_smooth',[True]*4)
a=bpy.data.objects.new('Grid',d)
s.collection.objects.link(a)`,
    "([tuple(v.co) for v in a.data.vertices],[(tuple(p.vertices),p.use_smooth) for p in a.data.polygons],a.users_collection==(s.collection,))",
  ],
  [
    "Native hair",
    `py { attrs={"Tint":[.2,.8]} }
h=hairCurves([[(0,0,0),(0,0,1)],[(1,0,0),(1,0,2)]],radius:[.01,0,.02,0],curveAttributes:attrs)`,
    `d=bpy.data.hair_curves.new('Hair')
d.add_curves([2,2])
d.set_types(type='CATMULL_ROM')
d.attributes['position'].data.foreach_set('vector',[0.,0.,0.,0.,0.,1.,1.,0.,0.,1.,0.,2.])
d.attributes.new('radius','FLOAT','POINT').data.foreach_set('value',[.01,0.,.02,0.])
d.attributes.new('Tint','FLOAT','CURVE').data.foreach_set('value',[.2,.8])
h=bpy.data.objects.new('Hair',d)
bpy.context.collection.objects.link(h)`,
    "(h.type,[len(c.points) for c in h.data.curves],[(tuple(p.position),p.radius) for p in h.data.points],[v.value for v in h.data.attributes['Tint'].data])",
  ],
  [
    "Half-frame contact",
    `keys(o,"location.x",[(1,0),(2,1)],interpolation:"LINEAR")
fn tip(s,t) { return (t-1,0,0) }
gap=checkContact(o,tip,[1,1.5,2])["maximum"]["value"]`,
    `for f,x in [(1,0),(2,1)]:
 o.location.x=x
 o.keyframe_insert(data_path='location',index=0,frame=f)
ad=o.animation_data
for k in ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves[0].keyframe_points:k.interpolation='LINEAR'
from mathutils import Vector
old=s.frame_current,s.frame_subframe
gap=0
try:
 for t in (1,1.5,2):
  s.frame_set(int(t),subframe=t-int(t))
  gap=max(gap,(o.matrix_world.translation-Vector((t-1,0,0))).length)
finally:s.frame_set(old[0],subframe=old[1])
assert gap<=.001`,
    "(gap,s.frame_current_final,o.location.x)",
  ],
  [
    "Timed bounce",
    'land=beat("Land",9)\nanimate(o,"location.z",[(1,1),(land,0),(17,1)],ease:["QUAD:IN","CUBIC:OUT"])',
    `s.timeline_markers.new('Land',frame=9)
for f,v in [(1,1),(9,0),(17,1)]:
 o.location.z=v
 o.keyframe_insert(data_path='location',index=2,frame=f)
ad=o.animation_data
c=ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves[0]
for k,mode,direction in zip(c.keyframe_points,['QUAD','CUBIC'],['EASE_IN','EASE_OUT']):
 k.interpolation=mode
 k.easing=direction
c.update()`,
    "(s.timeline_markers['Land'].frame,[(s.frame_set(f),o.location.z) for f in (1,5,9,13,17)])",
  ],
  [
    "Linked kit",
    `assign(o,material())
kit=assembly("Kit",[o])
p=anchor(kit,"Seat",(0,0,1))
second=variant(kit,at:(2,0,0))
out=anchor(second,"Seat")`,
    `o.data.materials.append(bpy.data.materials.new('Body'))
def empty(name):
 a=bpy.data.objects.new(name,None)
 s.collection.objects.link(a)
 return a
kit=empty('Kit')
o.parent=kit
p=empty('Seat')
p.parent=kit
p.location.z=1
second=empty('Kit')
second.location.x=2
for obj in kit.children:
 a=obj.copy()
 s.collection.objects.link(a)
 a.parent=second
 if obj==p:out=a
bpy.context.view_layer.update()`,
    "(tuple(out.matrix_world.translation),len(second.children),[v.data==o.data for v in second.children if v.type=='MESH'])",
  ],
  [
    "Frost reveal",
    `m=material(rough:.7,transmission:.6)
assign(o,m)
animateInput(m,"Roughness",[(1,.7),(10,.2)])`,
    `m=bpy.data.materials.new('Frost')
o.data.materials.append(m)
inputs=m.node_tree.nodes['Principled BSDF'].inputs
inputs['Transmission Weight'].default_value=.6
for f,v in [(1,.7),(10,.2)]:
 inputs['Roughness'].default_value=v
 inputs['Roughness'].keyframe_insert(data_path='default_value',frame=f)`,
    "[(s.frame_set(f),m.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value,m.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value) for f in (1,4,7,10)]",
  ],
  [
    "Screen hold",
    `drift=checkHold(o,range(1,12),maxPixels:500)["peaks"]["displacement"]["value"]`,
    `from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
r=s.render
points=[]
for f in range(1,12):
 s.frame_set(f)
 v=world_to_camera_view(s,s.camera,o.matrix_world.translation)
 points.append(Vector((v.x*r.resolution_x,(1-v.y)*r.resolution_y)))
s.frame_set(1)
drift=max((p-points[0]).length for p in points)
assert drift<=500`,
    "(drift,s.frame_current)",
  ],
  [
    "Sound cue",
    `out=sound("tap.wav",at:5,channel:2,volume:.75,trim:1,duration:12,pack:True)`,
    `import os
editor=s.sequence_editor_create()
out=editor.strips.new_sound("tap.wav",os.path.abspath("tap.wav"),2,4)
out.left_handle,out.right_handle=5,17
out.volume=.75
out.sound.pack()`,
    "(out.type,out.channel,out.content_start,out.left_handle,out.right_handle,out.volume,out.sound.packed_file.size)",
  ],
  [
    "Local panels",
    `frame=group("Frame",(2,0,0),rotation:(0,0,90deg))
paint=material()
panels=dict()
for x in [-.4,.4] {
    box(.7,.05,.15,name:"Front",parent:frame,at:(x,0,.6),material:paint,bevel:5mm,cache:panels)
}`,
    `bpy.ops.object.empty_add(location=(2,0,0))
frame=bpy.context.object
frame.name="Frame"
frame.rotation_euler.z=1.57079632679
paint=bpy.data.materials.new("Surface")
bpy.ops.mesh.primitive_cube_add(size=1)
a=bpy.context.object
a.name="Front"
a.parent=frame
a.dimensions=(.7,.05,.15)
bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
a.location=(-.4,0,.6)
a.data.materials.append(paint)
m=a.modifiers.new("BEVEL","BEVEL")
m.width=.005
m.segments=3
b=a.copy()
bpy.context.collection.objects.link(b)
b.location.x=.4`,
    `(frame.name,tuple(frame.location),tuple(frame.rotation_euler),sorted((c.name,tuple(c.location),tuple(c.scale),c.data.users,sorted(tuple(v.co) for v in c.data.vertices),c.active_material.name,c.modifiers[0].type,c.modifiers[0].width,c.modifiers[0].segments) for c in frame.children))`,
  ],
  [
    "Editable handle",
    `pull=curve([(-.1,0,0),(0,-.06,0),(.1,0,0)],parent:o,name:"Pull",radius:6mm,bezier:True,caps:True)`,
    `d=bpy.data.curves.new("Pull","CURVE")
d.dimensions="3D"
d.bevel_depth=.006
d.use_fill_caps=True
path=d.splines.new("BEZIER")
path.bezier_points.add(2)
for p,v in zip(path.bezier_points,[(-.1,0,0),(0,-.06,0),(.1,0,0)]):
 p.co=v
 p.handle_left_type=p.handle_right_type="AUTO"
pull=bpy.data.objects.new("Pull",d)
bpy.context.collection.objects.link(pull)
pull.parent=o`,
    `(pull.name,pull.parent.name,pull.data.dimensions,pull.data.bevel_depth,pull.data.use_fill_caps,[(tuple(p.co),p.handle_left_type,p.handle_right_type) for p in pull.data.splines[0].bezier_points])`,
  ],
];
const data = cases.map(([name, src, py, probe]) => {
  const start = performance.now(),
    { code } = compile(src),
    ms = performance.now() - start;
  return { name, src, py, probe, code, ms };
});
const dir = mkdtempSync(tmpdir() + "/asdb-bench-");
try {
  writeFileSync(
    dir + "/modeling.json",
    JSON.stringify(
      modeling.map(({ name, before, after }) => ({
        name,
        before: compile(before).code,
        after: compile(after).code,
      })),
    ),
  );
  writeFileSync(dir + "/cases.json", JSON.stringify(data));
  writeFileSync(dir + "/local_ops.py", "def move(o,n): o.location.z+=n");
  execFileSync(
    "blender",
    [
      "-b",
      "--factory-startup",
      "-t",
      "1",
      "--python-exit-code",
      "1",
      "-P",
      process.cwd() + "/bench/verify.py",
    ],
    { cwd: dir },
  );
  const times = JSON.parse(read(dir + "/results.json"));
  const rows = data.map(({ name, src, py, code, ms }, i) => [
    name,
    tokens(py),
    tokens(src),
    py.length,
    src.length,
    Buffer.byteLength(code),
    ms.toFixed(1),
    ...times[i].map((t) => t.toFixed(3)),
    lex(src).reduce(
      (n, t) => n + (t.raw ? tokens(t.raw.map(([s]) => s).join("\n")) : 0),
      0,
    ),
  ]);
  const sum = (i) => rows.reduce((n, r) => n + r[i], 0);
  const names = ["preset", "disk", "ring", "ellipsoid"];
  const lookup = (...args) =>
    tokens(execFileSync("dist/cli.js", ["api", ...args], { encoding: "utf8" }));
  const skill = tokens(read("skills/asdblend/SKILL.md")),
    api = tokens(
      execFileSync("dist/cli.js", ["api", "displace"], { encoding: "utf8" }),
    );
  writeFileSync(
    "docs/benchmarks.md",
    `# Local measurements

Blender 5.3.1, one thread, Node ${process.version}, js-tiktoken o200k_base. ${sum(1)} Python vs ${sum(2)} asdblend source tokens (${((1 - sum(2) / sum(1)) * 100).toFixed(1)}% reduction across this mix). Both use the same fixture in bench/verify.py, including bpy, scene s, grouped Cube o, view positions and paths. See bench/run.mjs for paired sources. Each probe matched exactly, including decoded pixels of two 24px views and five 24×16 frames at one sample. Tasks from Discovery through Review frames use synthetic workflows. Discovery searches over 1,000 objects. Fixtures and probes are excluded from both source counts. No agent retries, documentation lookups or end-to-end human timings were measured. Other comparisons sample data properties, not full scene equality.

Task | Py tokens | DSL tokens | Py chars | DSL chars | Generated bytes | Compile ms | Py ms | DSL ms | Inline Python tokens
---|---:|---:|---:|---:|---:|---:|---:|---:|---:
${rows.map((r) => r.join(" | ")).join("\n")}

One pass, warm Blender process. Times include Python script compilation and helper definitions, exclude Blender startup, fixture reset and probes. Order and caches affect timings. No speed inference. ASCII sources. Inline tokens are dedented block bodies already included in DSL totals.

## Local modeling

[Paired .asdb sources](../bench/modeling.mjs) run on the same checkout. The first column uses the earlier helpers and user functions. The second uses presets and the expanded primitives. Both count the entire snippet. The probe compares named descendants, parents, local transforms and coordinates rounded to six decimals, material names, bevels, face coordinates, winding and shading, and curve points, closure and thickness. These are separate from the Python comparison above.

Task | Earlier DSL tokens | New DSL tokens
---|---:|---:
${modeling.map(({ name, before, after }) => [name, tokens(before), tokens(after)].join(" | ")).join("\n")}

Looking up preset, disk, ring and ellipsoid individually prints ${names.reduce((sum, name) => sum + lookup(name), 0)} tokens including examples. One multi-name query prints ${lookup(...names)} tokens of signatures alone. Counts exclude prompts, tool envelopes and retries.

Local library discovery with api file.asdb lists public function signatures. This is a narrower task than reading the implementation. Counts include the full source file or the complete text output of one CLI call.

Example | Source tokens | Signature tokens
---|---:|---:
${["examples/chair.asdb", "examples/office.asdb"].map((path) => [path, tokens(read(path)), lookup(path)].join(" | ")).join("\n")}

Shared implementation cost is ${tokens(read("runtime.py"))} tokens of runtime, bundled in every mixed example, plus ${tokens(["compiler", "native", "cli", "session", "api", "watch"].map((n) => read("src/" + n + ".ts")).join("\n"))} tokens of TypeScript tooling. The optional session, review, delivery and inspection code is excluded from standalone scripts. See the [five-edit workflow](workflow-benchmark.md) for repeated edits. Python uses direct bpy without that library. Local imported module is identical and excluded on both sides. Cold Region authoring with SKILL.md (${skill}) and api displace (${api}) totals ${skill + api + rows[4][2]} tokens vs ${rows[4][1]} Python assuming bpy knowledge. Savings depend on reuse. Reproduce with pnpm bench.
`,
  );
} finally {
  rmSync(dir, { recursive: true, force: true });
}
