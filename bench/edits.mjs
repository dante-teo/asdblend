// The same inputs are charged to each author. No shared library beyond the
// Blender fixture, bpy, and the helpers shipped by the selected CLI.
const paths = `import math
paths=[]
for i in range(24):
 a=i*math.tau/24
 x,y=math.cos(a),math.sin(a)
 paths.append([(.8*x,.8*y,.58),(.72*x,.72*y,1),(.42*x+.22,.42*y,1.22)])`;
const curves = `d=bpy.data.curves.new("Hair","CURVE")
d.dimensions="3D"
d.bevel_depth=.08
d.bevel_resolution=0
for path in paths:
 s=d.splines.new("POLY")
 s.points.add(2)
 for p,co,r in zip(s.points,path,[1,.6,.2]):
  p.co=(*co,1)
  p.radius=r
h=bpy.data.objects.new("Hair",d)
bpy.context.collection.objects.link(h)`;
const mask = `import math
weights={}
for v in o.data.vertices:
 t=max(0,1-math.dist(v.co,(.45,-.85,0))/.65)
 weights[v.index]=t*t*(3-2*t)
o.shape_key_add(name="Basis")
k=o.shape_key_add(name="Cheek")
k.value=1
for i,w in weights.items(): k.data[i].co.y-=.16*w`;
const pigment = `m=bpy.data.materials.new("Skin")
n=m.node_tree.nodes
link=m.node_tree.links.new
s=n["Principled BSDF"]
noise=n.new("ShaderNodeTexNoise")
noise.inputs["Scale"].default_value=8
mix=n.new("ShaderNodeMixRGB")
mix.inputs["Color1"].default_value=(.5,.13,.08,1)
mix.inputs["Color2"].default_value=(.9,.57,.24,1)
bump=n.new("ShaderNodeBump")
bump.inputs["Distance"].default_value=.01
link(noise.outputs["Fac"],mix.inputs["Fac"])
link(mix.outputs["Color"],s.inputs["Base Color"])
link(noise.outputs["Fac"],bump.inputs["Height"])
link(bump.outputs["Normal"],s.inputs["Normal"])
o.data.materials.append(m)`;
// Closed form for the given horizontal sensor, distance and two landmarks.
const camera = `c.lens=16*c.sensor_width*6/48
c.shift_x=1/48
c.shift_y=-3/48`;
const py = (body) =>
  "py {\n" +
  body
    .split("\n")
    .map((x) => " " + x)
    .join("\n") +
  "\n}";
const python = [
  paths + "\n" + curves,
  'o=bpy.data.objects["Face"]\n' + mask,
  'o=bpy.data.objects["Face"]\n' + pigment,
  "c=bpy.context.scene.camera.data\n" + camera,
  'bpy.data.objects["Hair"].data.bevel_depth=.05\nbpy.data.objects["Face"].data.shape_keys.key_blocks["Cheek"].value=.55',
];
const baseline = [
  py("import bpy\n" + paths + "\n" + curves),
  'o=lookup("Face")\n' + py(mask),
  `m=material()
s=findNode(m,"ShaderNodeBsdfPrincipled")
n=node(m,"ShaderNodeTexNoise")
setInput(n,"Scale",8)
mix=node(m,"ShaderNodeMixRGB")
setInput(mix,"Color1",(.5,.13,.08,1))
setInput(mix,"Color2",(.9,.57,.24,1))
b=node(m,"ShaderNodeBump")
setInput(b,"Distance",.01)
link(n,"Fac",mix,"Fac")
link(mix,"Color",s,"Base Color")
link(n,"Fac",b,"Height")
link(b,"Normal",s,"Normal")
assign(lookup("Face"),m)`,
  'c=lookup("Camera").data\n' + camera,
  'lookup("Hair").data.bevel_depth=.05\nlookup("Face").data.shape_keys.key_blocks["Cheek"].value=.55',
];
const current = [
  py(paths) + '\nstrands(paths,radius:.08,taper:.8,name:"Hair")',
  'deform(near(lookup("Face"),(.45,-.85,0),.65),(0,-.16,0),key:"Cheek")',
  'assign(lookup("Face"),procedural((.5,.13,.08,1),(.9,.57,.24,1),scale:8,bump:.01))',
  'alignCamera(lookup("Camera"),[(-.5,0,0),(.5,0,0)],[(15,21),(31,21)])',
  baseline[4],
];
export function edits(variant) {
  const direct = variant === "python";
  return { python, baseline, current }[variant].map((source, i) => {
    const file = i + 1 + ".png";
    const blend = i === 4 ? "final.blend" : i + 1 + ".blend";
    if (i === 3 && variant !== "current") {
      const obj = direct ? 'bpy.data.objects["Face"]' : 'lookup("Face")';
      source += `\nprint([(k.name,k.value) for k in ${obj}.data.shape_keys.key_blocks])`;
    }
    if (direct)
      return `import bpy,os
${source}
bpy.context.scene.render.filepath=os.path.abspath("${file}")
bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath("${blend}"),copy=True)
`;
    return source + `\nrender(out:"${file}",samples:1,size:48)\n`;
  });
}
