# Assemblies, artwork and finishes (0.7.0+)

## Local modeling (check availability with `asdblend api group`)

In newer checkouts run `asdblend api preset disk ring ellipsoid revolve` for signatures or add `--examples`. See `examples/chair.asdb`. Use `disk` for a local Z cylinder, `ring` for editable trim, `ellipsoid` for round objects and `revolve` for profiles. Reuse any function with fixed leading arguments and overridable keywords.

```text
rack=group("Rack")
oak=material(#935626)
shelf=preset(box,80cm,34cm,25mm,parent:rack,material:oak,bevel:2mm)
for i in range(4) { shelf(at:(0,0,i*33cm)) }
shelf(at:(0,0,132cm),material:material(#253344))
```

Start with a named pivot and model in its coordinates. In a checkout see `examples/office.asdb` for two complete workstations.

```text
oak=material(#956337)
metal=material(#bd904f,metallic:.8)
fn bench(width) {
    root=group("Bench")
    top=box(width,40cm,4cm,parent:root,name:"Seat",at:(0,0,44cm),material:oak,bevel:4mm)
    grainUV(top,sheet:(2m,1m))
    for side in [-1,1] {
        x=side*(width/2-8cm)
        rod((x,0,0),(x,0,42cm),3cm,parent:root,material:metal)
    }
    return root
}
first=bench(1.4m)
second=variant(first,at:(0,1m,0),materials:dict([(oak,metal)]))
```

- Use `box` with `corner` for rounded XY outlines. Apply `grainUV` only to plain single-user boxes. Pass `cache:parts` with a fresh `parts=dict()` for repeated boxes sharing geometry, material and UVs. Omit the cache to edit meshes independently.
- Use `curve(...,bezier:True,caps:True)` for editable cables and handles, `tube` for mesh sweeps. Use `part(cylinder(.1,.02),root,at:(0,0,.01),material:metal)` for other fresh objects. Pass local XYZ Euler angles in radians to `rotation`. This replaces the previous rotation mode.
- Use `group` before creating children. Use `assembly` to group existing world-space parts. Supply `collection` when the parent has multiple collection links.

## Existing assemblies

For a new modular set see [the shelf example](modules.md). In the checkout, `examples/studio.asdb` combines two .asdb designs. For existing mixed projects, `examples/vanity.asdb` shows how to keep a Python-built set and direct the shot in .asdb.

```text
case=cylinder(.1,.2)
decal(case,text("N",.04),wrap:True)
kit=assembly("Canister",[case])
mark=anchor(kit,"top",(0,0,.1))
other=variant(kit)
arrange([kit,other],box(.7,.5,.08),gap:.04,above:True)
```

Group independent roots. Supply a world pivot, then local coordinates for named anchors. Use place with a face, world ray position or anchor. Parent parts separately. Arrange fits rotated bounds in an inner guide box. Check actual contact on sloped or hollow surfaces. Variants share data and actions. For individual finishes pass a material mapping such as `materials:dict([(oak,metal)])`. Use linked:False for independent type or mesh edits. Inspect drivers and external references.

```text
m=material(#dcc9a4,metallic:.92,anisotropy:.4)
assign(box(1,1,.1),m)
b=microSurface(m,1mm,.02mm)
mixNode=layer(m,mask:.1,transmission:.6)
animateInput(mixNode,"Fac",[(1,0),(14,.6)])
```

Use mapping for free texture Vector inputs. Animate a specific node when there are multiple Principled shaders. Pass a path to imagePlane for independent color settings or an Image to share them. Use svg for trusted paths. A flat decal accepts grouped art. Wrap a single mesh, curve or editable text only. Confirm projection coverage on the evaluated mesh.
