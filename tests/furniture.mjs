import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { workspace } from "./support/scene.mjs";

test("local furniture survives save, linked variants and independent edits", (t) => {
  const { run } = workspace(t);
  const source = readFileSync("examples/office.asdb", "utf8");
  assert.doesNotMatch(source, /\bpy\s*\{/);
  run("office", source, "--output", "office.blend");
  run(
    "inspect",
    `
desk=lookup("Workstation")
other=lookup("Workstation B")
py {
    import bpy
    from mathutils import Vector
    assert len(desk.children_recursive)==len(other.children_recursive)==33, len(desk.children_recursive)
    assert abs(other.location.x-.95)<1e-5
    keys=[o for o in desk.children_recursive if o.name.startswith("Key")]
    assert len(keys)==16 and len({o.data for o in keys})==2
    assert sorted({o.data.users for o in keys})==[8,24]
    assert all(len(o.data.materials)==1 and o.modifiers[0].segments==2 for o in keys)
    keys[0].modifiers[0].width=.001
    assert abs(keys[1].modifiers[0].width-.004)<1e-6
    top=lookup("Top")
    assert len(top.data.vertices)>8 and abs(min(v.co.z for v in top.data.vertices)+.03)<1e-6
    assert abs(max(v.co.z for v in top.data.vertices)-.03)<1e-6
    handle=lookup("Pull")
    path=handle.data.splines[0]
    assert handle.parent==lookup("Drawer") and handle.data.use_fill_caps
    assert path.type=="BEZIER" and all(p.handle_left_type=="AUTO" for p in path.bezier_points)
    assert lookup("Foot").parent==lookup("Monitor")
    leg=lookup("Leg")
    h=leg.dimensions.z/2
    for sign,x,z in [(-1,-.74,0),(1,-.66,.7)]:
        assert (leg.matrix_local @ Vector((0,0,sign*h))-Vector((x,-.31,z))).length<1e-5
}`,
    "--input",
    "office.blend",
  );
});

test("local transforms, collection inheritance, face grain and invalid inputs", (t) => {
  const { run } = workspace(t);
  run(
    "local",
    `
py {
    import bpy
    from mathutils import Vector
    c=bpy.data.collections.new('Props')
    bpy.context.scene.collection.children.link(c)
}
g=group("Root",(2,0,0),rotation:(0,0,90deg),collection:c)
sub=group("Sub",(1,0,0),parent:g)
b=box(.2,.4,1,parent:sub,at:(0,1,0))
uv=grainUV(b,sheet:(2,1),offset:(0,1))
p=part(sphere(.1),sub,at:(0,0,1),material:material())
rail=rod((0,0,0),(0,0,-1),.05,parent:g)
wire=curve([(0,0,0),(1,0,0)],parent:g,bezier:True,resolution:4,bevelResolution:1)
py {
    bpy.context.view_layer.update()
    assert all(o.users_collection==(c,) for o in (g,sub,b,p,rail,wire))
    assert (b.matrix_world.translation-Vector((1,1,0))).length<1e-5
    assert wire.data.resolution_u==4 and wire.data.bevel_resolution==1
    assert abs(rail.matrix_world.to_3x3()[2][2]+1)<1e-5
    for face in b.data.polygons:
        us=[uv.data[i].uv.x for i in face.loop_indices]
        assert min(us)==0 and abs(max(us)-(.2 if abs(face.normal.z)>.5 else .5))<1e-5
    other=box(.2,.4,1,c)
    assert other.data!=b.data
    shared=duplicate(other)
    bpy.context.scene.collection.objects.link(g)
    before=len(bpy.data.objects)
    for op in (lambda:box(1,1,1,parent=g),lambda:part(other,sub,material=material()),
               lambda:grainUV(other),lambda:grainUV(b),lambda:part(sub,b),
               lambda:box(1,1,1,corner=1),lambda:rod((0,0,0),(0,0,0),.1),
               lambda:box(1,1,1,bevel=-1),lambda:curve([],bezier=True)):
        try: op()
        except ValueError: pass
        else: assert False
    assert len(bpy.data.objects)==before and not other.parent and not shared.data.materials
    assert box(1,1,1,parent=g,collection=c).users_collection==(c,)
}`,
  );
});

test("batch API lookups return only requested signatures in order", (t) => {
  const { call, json, fails } = workspace(t);
  const names = ["preset", "disk", "ellipsoid", "ring"];
  const entries = json("api", ...names);
  assert.deepEqual(
    entries.map((e) => e.name),
    names,
  );
  assert.deepEqual(
    call("api", ...names)
      .trim()
      .split("\n"),
    entries.map((e) => e.signature),
  );
  assert.deepEqual(
    json("api", "ring", "disk", "ring", "--category", "geometry").map(
      (e) => e.name,
    ),
    ["ring", "disk"],
  );
  fails(
    /Unknown API preset/,
    "api",
    "disk",
    "preset",
    "--category",
    "geometry",
  );
  assert.ok(call("api", ...names, "--examples").includes(entries[2].example));
  fails(/Unknown API badShape/, "api", "disk", "badShape");
});

test("chair presets keep local overrides, selection and editable geometry", (t) => {
  const { run } = workspace(t);
  const source = readFileSync("examples/chair.asdb", "utf8");
  assert.doesNotMatch(source, /\bpy\s*\{/);
  run(
    "chair",
    source + "\nthird=chair(rubber,spokes:6,tilt:0deg)\n",
    "--output",
    "chair.blend",
  );
  run(
    "saved",
    `
a=lookup("Swivel")
b=lookup("Swivel.001")
c=lookup("Swivel.002")
py {
    import bpy
    def children(root,name):
        return [o for o in root.children_recursive if o.name.split('.')[0]==name]
    assert [len(children(o,"Caster")) for o in (a,b,c)]==[5,5,6]
    assert children(c,"Back")[0].rotation_euler.x==0
    assert children(a,"Back")[0].rotation_euler.x<0
    assert children(a,"Backrest")[0].parent==children(a,"Back")[0]
    assert children(a,"Arm")[0].parent==a
    assert children(a,"Cushion")[0].active_material!=children(b,"Cushion")[0].active_material
    assert children(a,"Hub")[0].data==children(b,"Hub")[0].data
    rim=children(a,"Ring")[0]
    assert rim.data.splines[0].use_cyclic_u
    assert len(rim.data.splines[0].points)==32
    wheel=children(a,"Caster")[0]
    assert tuple(wheel.scale)==(1,1,1)
    assert all(abs(v-w)<1e-5 for v,w in zip(wheel.dimensions,(.1,.08,.09)))
    assert all(f.use_smooth for f in wheel.data.polygons)
}`,
    "--input",
    "chair.blend",
  );
});

test("presets also accept user functions, composition and explicit overrides", (t) => {
  const { run } = workspace(t);
  run(
    "custom",
    `
fn cap(r,h,finish,edge:1mm) { return disk(r,h,material:finish,bevel:edge) }
paint=material()
trim=preset(cap,2cm,finish:paint)
small=preset(trim,edge:2mm)
a=small(1cm)
b=trim(1cm,finish:None)
c=small(2cm,edge:0)
d=revolve([(0,0),(.3,0),(.4,1),(0,1)],smooth:True,parent:a,at:(0,0,1))
py {
    import bpy
    assert a.active_material==paint and b.active_material is None
    assert abs(a.modifiers[0].width-.002)<1e-6 and abs(b.modifiers[0].width-.001)<1e-6
    assert not c.modifiers and d.parent==a and d.location.z==1
    assert all(p.use_smooth==(abs(p.normal.z)<.995) for p in d.data.polygons)
    assert bpy.context.object.name=="Cube"
    n=len(bpy.data.objects)
    for op in (lambda:disk(1,0),lambda:ring(0,1),lambda:ellipsoid((1,0,1)),lambda:ellipsoid(1,segments=2)):
        try: op()
        except ValueError: pass
        else: assert False
    assert n==len(bpy.data.objects)
}`,
  );
});

test("part applies local XYZ angles regardless of the object's rotation mode", (t) => {
  workspace(t).run(
    "rotate",
    `root=group("Assembly")
py {
    import bpy
    from mathutils import Euler
    angles=(0.4,0.7,-0.2)
    expected=Euler(angles,"XYZ").to_matrix()
    for mode in ("QUATERNION","AXIS_ANGLE","ZYX"):
        obj=box(1,1,1)
        obj.rotation_mode=mode
        part(obj,root,rotation=angles)
        bpy.context.view_layer.update()
        assert obj.rotation_mode=="XYZ"
        assert all((a-b).length<1e-5 for a,b in zip(obj.matrix_local.to_3x3(),expected))
}`,
  );
});
