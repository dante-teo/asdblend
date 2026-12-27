import assert from "node:assert/strict";
import { resolve } from "node:path";
import test from "node:test";
import { workspace } from "./support/scene.mjs";

test("linked assemblies keep pivots, parent inverses, anchors, modifier targets and independent finishes", (t) => {
  const { run } = workspace(t);
  run(
    "kit",
    `
o=cylinder(.5,1,vertices:96)
mat=material(#b8432c)
assign(o,mat)
mark=decal(o,text("ABC",size:.15),wrap:True)
base=assembly("Bottle",[o],pivot:(0,0,-.5))
neck=anchor(base,"neck",(0,0,1))
lid=place(cylinder(.45,.2),base,anchor:"neck",gap:.01)
parent(lid,base)
rotate(base,30deg)
py {
    import bpy
    from mathutils import Vector
    assert abs(bbox(lid).min.z-.51)<1e-6
    tint=material(rgb("#0c7454"))
    copy=variant(base,at=(2,0,-.5),materials={mat.name:tint},name='Green')
    assert (copy.matrix_world.translation-Vector((2,0,-.5))).length<1e-6
    assert anchor(copy,'neck')!=neck
    for item in (base,copy):
        body=next(c for c in item.children if c.data==o.data)
        assert body.active_material==(mat if item==base else tint)
        label=body.children[0]
        assert label.modifiers[-1].target==body
        assert label.type=='FONT'
        assert body.data==o.data
        assert abs(body.matrix_world.translation.x-item.location.x)<1e-5
    assert o.material_slots[0].link=='DATA'
    unique=variant(copy,linked=False)
    assert not any(x.data==o.data for x in unique.children)
    assert len(unique.children_recursive)==4
    count=len(bpy.data.objects)
    for fn in (lambda: variant(base,materials={tint:mat}),lambda: assembly("x",[o,base]),lambda: anchor(base,'neck',(0,0,2))):
        try: fn()
        except ValueError: pass
        else: assert False
    assert count==len(bpy.data.objects)
}`,
    "--output",
    "kit.blend",
  );
  run(
    "roundtrip",
    `
kit=lookup("Green")
neck=anchor(kit,"neck")
py {
    assert abs(neck.matrix_world.translation.z-.5)<1e-6
    mark=next(o for o in kit.children_recursive if o.type=='FONT')
    assert mark.modifiers[-1].target==mark.parent
    assert mark.parent.parent==kit
}`,
    "--input",
    "kit.blend",
  );
});

test("rotated placement uses actual surface hits and grid planning fails without moving parts", (t) => {
  workspace(t).run(
    "layout",
    `
tray=box(2,1,.4)
tray.location=(4,3,1)
rotate(tray,30deg,axis:"X")
rotate(tray,15deg)
one=box(.4,.3,.1)
two=box(.5,.2,.1)
three=box(.35,.3,.1)
py {
    import bpy
    from mathutils import Vector
    for o in (one,two,three):
        o.rotation_euler=tray.rotation_euler
    parts=arrange([one,two,three],tray,columns=2,gap=.05,padding=.05)
    inv=tray.matrix_world.inverted()
    points=[inv @ o.matrix_world.translation for o in parts]
    assert max(abs(p.z+.15) for p in points)<1e-5
    assert abs(points[1].x-points[0].x-.5)<1e-5
    assert abs(points[2].y-points[0].y-.35)<1e-5
    prev=[o.location.copy() for o in parts]
    for call in (lambda: arrange(parts,tray,columns=3,gap=1),lambda: arrange(parts,tray,padding=10),lambda: place(one,tray,at=(20,20,20))):
        try: call()
        except ValueError: pass
        else: assert False
    assert prev==[o.location for o in parts]
    place(one,tray,face='front',gap=.02)
    assert ((inv @ one.matrix_world.translation)-Vector((0,-.67,0))).length<1e-5
    ramp=mesh([(-1,-1,0),(1,-1,2),(1,1,2),(-1,1,0)],[(0,1,2,3)])
    obj=place(box(.1,.1,.2),ramp,at=(-.5,0,0))
    assert abs(bbox(obj).min.z-.5)<1e-5
    arrange(parts,tray,above=True)
    assert all(abs((inv @ o.matrix_world.translation).z-.25)<1e-5 for o in parts)
}`,
  );
});

test("physical finishes, texture mapping, same-tree masks and animated material inputs", (t) => {
  const { run } = workspace(t);
  run(
    "finish",
    `
m=material(#fefcf2,transmission:.75,anisotropy:.2,rough:.18)
m.name="Finish"
shader=findNode(m,"ShaderNodeBsdfPrincipled")
b=microSurface(m,.01,.002,strength:.15)
chip=box(1,1,1)
chip.name="Chip"
assign(chip,m)
animateInput(m,"Roughness",[(1,.3),(9,.7)],ease:"LINEAR")
coatMix=layer(m,mask:.2,base:#a37055,metallic:.95,rough:.45)
animateInput(coatMix,"Fac",[(1,1),(9,0)],ease:"SINE:IN_OUT")
py {
    import bpy
    bpy.context.scene.frame_set(5)
    assert abs(shader.inputs['Transmission Weight'].default_value-.75)<1e-6
    assert abs(shader.inputs['Anisotropic'].default_value-.2)<1e-6
    assert abs(shader.inputs["Roughness"].default_value-.5)<1e-6
    assert abs(coatMix.inputs[0].default_value-.5)<1e-6
    noise=findNode(m,'ShaderNodeTexNoise')
    assert abs(noise.inputs['Scale'].default_value-100)<1e-6
    assert shader.inputs['Normal'].links[0].from_node==b
    matte=material()
    n=node(matte,"ShaderNodeTexNoise")
    x=mapping(n,uv="Art",offset=(1,0,0))
    assert x.inputs["Location"].default_value.x==1 and findNode(matte,'ShaderNodeUVMap').uv_map=="Art"
    blend=layer(matte,node(matte,'ShaderNodeBsdfTransparent'),mask=n.outputs['Fac'])
    assert blend.inputs[0].links[0].from_node==n
    for fn in (lambda: mapping(n),lambda: layer(matte,mask=noise.outputs['Fac']),lambda: animateInput(blend,'Fac',[(1,0),(2,1)])):
        try: fn()
        except ValueError: pass
        else: assert False
    save("finish.blend")
}`,
  );
  run(
    "animated",
    `
o=lookup("Chip")
n=findNode(o.active_material,"ShaderNodeMixShader")
py {
    import bpy
    for f,v in [(1,1),(5,.5),(9,0)]:
        bpy.context.scene.frame_set(f)
        assert abs(n.inputs[0].default_value-v)<1e-6
}`,
    "--input",
    "finish.blend",
  );
});

test("editable typography, SVG paths, alpha UVs and wrapped artwork conform to a cylinder", (t) => {
  const { run, put } = workspace(t);
  put(
    "mark.svg",
    '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20"><path fill="#ce6021" d="M0 0H40V20H0Z"/></svg>',
  );
  run(
    "art",
    `
py { import bpy, math }
logo=svg("mark.svg",width:.4)
body=cylinder(.55,1,vertices:128)
word=decal(body,text("ABC",size:.14,tracking:.1),wrap:True)
card=imagePlane(bpy.data.images.new("Image",20,10),width:.4)
py {
    image=bpy.data.images.new('Swatch',8,8)
    image.filepath_raw=bpy.path.abspath('swatch.png')
    image.save()
    data=tex("swatch.png",linear)
    def source(panel):
        return findNode(panel.active_material,'ShaderNodeTexImage').image
    art=source(imagePlane("swatch.png"))
    assert art!=data and art.colorspace_settings.name=='sRGB'
    assert source(imagePlane(data))==data and data.colorspace_settings.name=='Non-Color'
    assert abs(bbox(logo,recursive=True).max.x-.2)<1e-5
    assert logo.children[0].type=='CURVE'
    assert word.data.body=='ABC' and abs(word.data.space_character-1.1)<1e-5
    assert abs(bbox(card).max.y-.1)<1e-5
    assert [tuple(x.vector) for x in card.data.uv_layers[0].uv]==[(0,0),(1,0),(1,1),(0,1)]
    assert findNode(card.active_material,'ShaderNodeBsdfPrincipled').inputs['Alpha'].links[0].from_socket.name=='Alpha'
    decal(body,card,offset=.001,wrap=True)
    for o in (word,card):
        dep=bpy.context.evaluated_depsgraph_get()
        evaluated=o.evaluated_get(dep)
        data=evaluated.to_mesh()
        try:
            radii=[math.hypot(*(evaluated.matrix_world @ v.co)[:2]) for v in data.vertices]
            assert min(radii)>.549 and max(radii)<.552
        finally: evaluated.to_mesh_clear()
    front=box(2,1,1)
    decal(front,logo,offset=.02)
    image=bpy.data.images.new('Swatch',8,8)
    image.filepath_raw=bpy.path.abspath('swatch.png')
    image.save()
    data=tex("swatch.png",linear)
    def source(panel):
        return findNode(panel.active_material,'ShaderNodeTexImage').image
    art=source(imagePlane("swatch.png"))
    assert art!=data and art.colorspace_settings.name=='sRGB'
    assert source(imagePlane(data))==data and data.colorspace_settings.name=='Non-Color'
    assert abs(bbox(logo,recursive=True).max.y+.52)<1e-6
}`,
  );
});

test("the example rebuilds a complete portrait shot from source and retains editable components", (t) => {
  const { run, call, json } = workspace(t);
  call(
    "run",
    resolve("examples/vanity.asdb"),
    "--threads",
    "1",
    "--output",
    "set.blend",
  );
  run(
    "check",
    `
tray=lookup("Tray")
card=lookup("LUMA")
cam=lookup("Camera")
py {
    import bpy
    s=bpy.context.scene
    assert (s.frame_end,s.render.fps)==(271,60)
    assert len(tray.children_recursive)>60 and len(s.objects)>240
    assert sum(len(o.data.curves) for o in s.objects if o.type=="CURVES")==3920
    assert len([o for o in tray.children_recursive if o.type=='FONT'])>=6
    assert card.type=='FONT' and card.data.body=='LUMA'
    for f,alpha in [(1,0),(160,1),(271,1)]:
        s.frame_set(f)
        assert abs(findNode(card.active_material,'ShaderNodeBsdfPrincipled').inputs['Alpha'].default_value-alpha)<1e-6
        assert abs(tray.location.y-(-1.08 if f==1 else 0))<1e-6
    assert not missingAssets()
}`,
    "--input",
    "set.blend",
  );
  const sheet = json(
    "preview",
    "set.blend",
    "--frames",
    "1,94,271",
    "--columns",
    "3",
    "--size",
    "36x64",
    "-o",
    "review.png",
  );
  assert.deepEqual(sheet.size, [108, 64]);
});
