# Library

Use `asdblend api` for signatures, `asdblend api NAME` for an example, or add `--json` for machine-readable entries. Signatures show Python defaults. In DSL calls use `name:value`, for example `sphere(segments:16)`. BU means Blender units. Relative file paths start in the process working directory.

## Finding a helper

Run `asdblend api path/to/library.asdb` for public top-level DSL function signatures without loading Blender. Add `--json` for names and line numbers. See [local modules](production.md#reuse-asdb-files).

Use `asdblend api preset box curve` for several signatures in request order. Add `--examples` to include details and examples. Single names still show full help. JSON returns complete entries.

In a mixed program a sibling Python module can use `import asdblend as ab` and call `ab.grid(..., collection=group)`. See the [production guide](production.md) for examples and scope.

```sh
asdblend api --category animation --examples
asdblend api --search socket --json
asdblend api render
asdblend api --search "repeat objects along curve" --examples
```

Categories are `values`, `scene`, `geometry`, `spatial`, `animation`, `camera`, `material`, `grooming`, `lighting`, `render`, `paths`, `sections`, `surfaces`, `instancing` and `rigging`. Search ranks exact names and case-insensitive text in the signature, description and category first. It also matches all terms across local modeling keywords and descriptions, including simple plural forms. See the [procedural recipes](procedural.md). JSON returns an array with `name`, `category`, `signature`, `details` and `example` for each match. Examples can depend on a particular scene or input file. See the [worked example](workflows.md) for a complete edit.

## Editing a weighted region

This example moves one vertex by 2 mm and another by 1 mm in local coordinates. Use `dict` with index and weight pairs to pass a sparse selection to `region`.

```text
o = sphere(1)
weights = dict([(0,1.0),(1,0.5)])
region(o,"tip",weights)
lift = displace(o@tip,2mm,key:"Lift")
lift.value = .5
```

The key stores the full offsets. Its final value of 0.5 displays half the effect. Set it to 0 to disable the edit. Use indices from the actual mesh. A selector captures weights when evaluated, so refresh it after changing the group or topology.

## unit(n, suffix)

Number to radians or Blender units at current scene scale (NONE uses 1 m/BU). Pure.

```text
x = unit(2,"mm")
```

## rgb(hexcode)

sRGB #RRGGBB to linear RGBA tuple. Pure.

```text
c = rgb("#ff8040")
```

## preset(fn, /, *args, **defaults)

Return a callable with fixed leading arguments and overridable keyword defaults. Works with helpers and user functions. Values are captured by reference.

```text
shelf=preset(box,90cm,30cm,2cm,parent:group("Rack"),bevel:2mm)
for z in range(4) { shelf(at:(0,0,z*35cm)) }
```

## load(path)

Replace project from disk. Returns None. Reacquire all IDs.

```text
load("base.blend")
```

## save(path)

Write new .blend copy, refuse existing paths. Returns None.

```text
save("copy.blend")
```

## lookup(name)

Return file Object by exact name, raises KeyError if absent. Pure.

```text
o = lookup("Cube")
```

## sphere(radius=1, segments=32, collection=None)

Add active UV sphere at origin in BU, integer segments. Return Object.

```text
o = sphere(1,segments:16)
```

## subdiv(obj, levels=1)

Append subdivision modifier to Object with viewport and render levels. Return modifier.

```text
subdiv(sphere(),2)
```

## region(obj, name, weights)

Create vertex group from local index list, index to weight dict or vertex predicate. Return group.

```text
region(sphere(),"tip",[0])
```

## select(obj, name)

Read group by exact name into (Object, index to positive weight dict). Pure snapshot.

```text
o=sphere()
region(o,"tip",[0])
s=o@tip
```

## displace(selection, amount, falloff=0, key=None)

Move along base normals in local BU by amount times weight. Optional Euclidean smoothstep radius expands nearest mask outside seeds. Use a fresh nonblank key for a relative shape key. Omit key or pass None for direct edit returning None.

```text
o=sphere()
region(o,"tip",[0])
displace(o@tip,1mm,key:"Lift")
```

## curve(points, radius=.01, closed=False, fill=False, extrude=0, profile=None, collection=None, *, name='Path', parent=None, at=(0,0,0), rotation=(0,0,0), material=None, bezier=False, resolution=None, bevelResolution=None, caps=False)

Editable POLY or auto-handle Bezier curve from local XYZ points, radius and extrusion in BU. Fill flattens Z. Optional profile overrides radius. Set path resolution, bevel resolution and end caps. Return Object.

```text
cable=curve([(0,0,0),(.5,0,.2),(1,0,0)],radius:4mm,bezier:True,caps:True)
```

## tex(path, space)

Load separate image with srgb or linear (Non-Color) interpretation. Return Image.

```text
t=tex("base.png",srgb)
```

## material(base=(.8,.8,.8,1), rough=.5, sss=0, ior=1.5, normal=None, disp=None, scale=1, metallic=0, coat=0, transmission=0, anisotropy=0, alpha=1)

New Principled Material. Linear RGBA base, scalar roughness, subsurface weight, IOR, transmission, anisotropy and separate opacity. Images accepted for base/rough, tangent normal and height disp (scale in BU, midpoint .5).

```text
m=material(base:#884422)
```

## assign(obj, mat)

Append Material to data slots. Return None. Existing polygon indices unchanged.

```text
assign(sphere(),material())
```

## camera(at, target=(0,0,0), lens=50, collection=None)

Add active perspective camera Object aimed from at toward target in world BU, lens in mm. Return Object.

```text
cam=camera((0,-5,2))
```

## light(at, power=500, type="POINT", color=None, size=None, target=None, collection=None)

Add active native light at world XYZ BU with Blender energy, optional linear color, area size BU and aim target. Return Object.

```text
light((2,-2,3))
```

## render(out, camera=None, samples=8, size=256, engine=cycles, overwrite=False, frames=None, denoise=None, fps=None)

Set scene camera if supplied, engine, Cycles samples, optional denoise and fps, integer or (width,height) size. None keeps engine, size or samples. Write PNG or numbered PNGs in directory for frames. Explicit overwrite=True replaces the destination entry. Return None.

```text
camera((0,-5,2))
render(out:"view.png")
```

## renderBatch(out, frames, revision, scene=None, camera=None, size=None, samples=None, depth=16, fps=None, resume=False, repair=False, progress=None, overrides=None)

Render numbered PNGs in a dedicated directory with scene settings. Supply a revision string for in-memory edits and untracked assets. Size is (width,height) or native. Optional fps remaps time from scene start including the shutter interval. Set overrides to a mapping of output numbers to Cycles sample counts. Resume verified files. Repair backs up files damaged in place and rejects replacements. Return frame lists.

```text
py { import bpy }
bpy.context.scene.render.engine=cycles
job=renderBatch("proofs",[1,2],"draft",size:(32,18),samples:1)
```

## find(pattern='*', type=None, collection=None, visible=None)

Return active scene Objects matching case-insensitive glob, optional exact type, collection name (recursive) and view-layer visibility.

```text
lights=find(type:"LIGHT")
```

## mobility(obj, role=None)

Set an Object's STATIC, MOVABLE or DYNAMIC tag and return its effective role. Omit role to read. Dynamic or movable ancestors override static. Untagged defaults to UNCLASSIFIED.

```text
mobility(lookup("Notebook"),"MOVABLE")
```

## staticMeshes()

List active scene mesh Objects explicitly tagged STATIC themselves, excluding movable or dynamic branches, hide_render objects and common motion sources. No selection, join or bake.

```text
walls=staticMeshes()
```

## children(obj, recursive=False)

Return direct or recursive child Objects as a list.

```text
parts=children(lookup("Cube"),recursive:True)
```

## bbox(obj, space='world', evaluated=True, recursive=False)

Return axis-aligned min/max Vectors in BU from mesh-convertible vertices and native hair control points (no radius), optionally including descendants. Local uses root axes. Linear scan, no instances.

```text
b=bbox(lookup("Cube"))
```

## centerOf(obj, **options)

Return bounds midpoint Vector in BU using bbox options.

```text
p=centerOf(sphere())
```

## directionTo(a, b)

Return normalized world Vector between object origins or XYZ points.

```text
d=directionTo((0,0,1),(0,0,0))
```

## parent(obj, target, keepWorld=True)

Parent one Object or iterable to Object, preserving world transforms by default. Ordinary object parenting only. Return None.

```text
parent(sphere(),lookup("Cube"))
```

## move(obj, offset, space='world')

Translate unconstrained Object in world or local axes by XYZ BU, ignoring local scale. Return Object.

```text
move(sphere(),(0,0,1))
```

## rotate(obj, angle, axis='Z', pivot=None)

Rotate Object around world axis in radians at own origin or supplied world XYZ/Object origin. Return Object.

```text
rotate(sphere(),20deg,pivot:(1,0,0))
```

## raycast(origin, direction, distance=1e30)

Return Blender scene ray_cast tuple (hit, location, normal, face index, Object, matrix) in world BU on evaluated geometry.

```text
hit=raycast((0,0,4),(0,0,-1))
```

## lookAt(obj, target)

Aim world -Z with Y up at XYZ/Object origin once. Return Object. Use unconstrained transforms without shear.

```text
lookAt(lookup("Camera"),(0,0,0))
```

## focusOn(cam, target)

Enable depth of field on camera data and set focus Object (shared data affected). Return camera.

```text
focusOn(lookup("Camera"),lookup("Cube"))
```

## project(cam, position)

Return normalized camera XYZ Vector for world point or Object origin, bottom left (0,0), signed depth BU. No occlusion.

```text
p=project(lookup("Camera"),(0,0,0))
```

## screenBounds(cam, obj, recursive=False)

Return unclipped project min/max Vectors over evaluated vertices. Reject points behind camera. No visibility test.

```text
b=screenBounds(lookup("Camera"),lookup("Cube"))
```

## fitCamera(cam, objects, margin=.1)

Move unparented unshifted perspective camera along its existing axes to fit evaluated vertices. Margin per edge in normalized frame. Return camera.

```text
fitCamera(lookup("Camera"),[lookup("Cube")])
```

## keys(owner, path, values, interpolation=None, slot=None)

Insert (frame,value) pairs on native ID RNA property, optionally .x/.y/.z component. Updates named keys only, leaves last value. Require a single-user action by default. For shared actions pass the unique active slot or its identifier. One layer and strip, no tweak mode. Return None.

```text
keys(lookup("Cube"),"location.y",[(1,0),(20,1m)],interpolation:"LINEAR")
```

## clearKeys(owner, path, start=None, end=None, slot=None)

Remove matching keys in inclusive frame range. Omitted endpoints unbounded. Keep curves and other properties. Require a single-user action by default. For shared actions pass the unique active slot or its identifier. One layer and strip, no tweak mode. Return count.

```text
n=clearKeys(lookup("Cube"),"location.y",1,20)
```

## sampleTimeline(frames, sample, scenes=None)

Evaluate sample(scene,frame) in each named or native scene at integer or fractional frames. Return scene/frame/value dictionaries in input order. Restore frame and active scene, re-evaluating animation. Return snapshots from the callback.

```text
fn lens(s,f) { return s.camera.data.lens }
rows=sampleTimeline([1,1.5,2],lens)
```

## checkTimeline(frames, measure, minimum=None, maximum=None, scenes=None, name='value', raiseOnFail=True)

Check a finite scalar measure(scene,frame) against inclusive limits. Return sample count, extrema with scenes and frames, failure count and worst violation. Raise on failure unless disabled.

```text
fn lens(s,f) { return s.camera.data.lens }
stats=checkTimeline([1,2],lens,minimum:1)
```

## checkContact(a, b, frames, tolerance=.001, scenes=None, raiseOnFail=True)

Check world distance in BU between two object origins, names, XYZ points or callbacks (scene,frame) returning any of these. Return checkTimeline report.

```text
gap=checkContact("Cube",(0,0,0),[1,1.5])
```

## checkFraming(obj, frames, margin=0, camera=None, scenes=None, recursive=False, raiseOnFail=True)

Check the tightest margin in output pixels over evaluated vertices or hair control points. Use object/camera names or Objects, default scene camera. No occlusion test. Return checkTimeline report.

```text
margins=checkFraming("Cube",[1,2],margin:2)
```

## checkCamera(frames, scenes=None, maxMove=None, maxTurn=None, maxLens=None, maxFocus=None, raiseOnFail=True)

Check active camera continuity at ascending times. Report cuts and peak changes per frame in BU, radians, mm and DOF focus distance BU (evaluated object or bone depth, otherwise manual distance). Cuts and exceeded limits fail.

```text
travel=checkCamera([1,1.5,2],maxTurn:5deg)
```

## beat(name, frame=None, scene=None)

Set or read a unique ordinary timeline marker in a scene. Return its integer frame for relative timing. Refuse camera markers.

```text
end=beat("Landing",24)
keys(lookup("Cube"),"location.z",[(end-6,1),(end,0)])
```

## animate(owner, path, values, ease='BEZIER', slot=None)

Insert ordered (frame,value) pairs using Blender easing names, optionally with :IN, :OUT or :IN_OUT. Accept one name or a list per segment. Preserve unrelated keys and a preexisting final key's outgoing easing. Return owner.

```text
animate(lookup("Cube"),"location.z",[(1,2),(12,0),(20,1)],ease:["CUBIC:IN","BACK:OUT"])
```

## stagger(owners, path, values, delay=1, ease='BEZIER', variation=0, seed=0)

Repeat an animation on distinct IDs with a frame delay and seeded fractional amplitude variation around the first value. Return start times.

```text
starts=stagger([sphere(),sphere()],"scale.z",[(1,1),(9,2)],delay:3,variation:.1)
```

## settle(start, end, value, amplitude, cycles=2, damping=5, step=1)

Return (frame,value) pairs for a damped sine about a scalar, starting and landing exactly at value. Use integer times, positive integer cycles and linear interpolation.

```text
animate(lookup("Cube"),"location.z",settle(1,25,0,.2),ease:"LINEAR")
```

## retime(owners, start, end, offset=0, scale=1, markers=(), scene=None)

Move keys in [start,end] by offset frames and scale time around start. Supply IDs or (ID,path) pairs, optionally named ordinary markers in one scene. Refuse collisions, reordered keys and actions shared outside the group. Return moved key and marker counts.

```text
o=lookup("Cube")
animate(o,"location.z",[(1,0),(9,1)])
result=retime([o],1,9,offset:2,scale:1.5)
```

## bakeCamera(cam, target, frames, focus='target')

Replace aim and manual DOF keys in an increasing sample range on a free Euler perspective camera. Target and focus accept objects, names, XYZ or (scene,frame) callbacks. Focus defaults to aim, None preserves DOF. Reject nearby keys outside the replacement interval. Return camera.

```text
c=lookup("Camera")
bakeCamera(c,lookup("Cube"),range(1,11))
```

## cameraPath(cam, poses, focus='target', ease='BEZIER', step=1, constantSpeed=False, aim=None)

Key (integer frame, world XYZ, aim XYZ or moving subject, lens mm) poses. Bake aim and focus every step including endpoints. Optional arc-length travel ignores interior position times. Reject nearby keys outside the replacement interval. Return the editable aim Empty, reusable for revisions.

```text
c=camera((0,-4,1))
goal=cameraPath(c,[(1,(0,-4,1),(0,0,0),45),(9,(1,-3,1),(0,0,1),50)])
```

## composeCamera(cam, obj, anchor=(.5,.5), width=.8, recursive=False)

Translate a free perspective camera at fixed orientation and lens. Center evaluated projected bounds at normalized bottom-left anchor with given frame width fraction. Reject depth clipping. Return camera.

```text
c=lookup("Camera")
composeCamera(c,lookup("Cube"),anchor:(.5,.6),width:.4)
```

## checkClearance(a, b, frames, minimum=.001, scenes=None, recursive=False, raiseOnFail=True)

Check minimum gap in BU between evaluated triangle surfaces. Intersections give zero. Does not classify containment, hair or instances. Prefer small collision proxies. Return checkTimeline report.

```text
tool=move(box(.5,.5,.5),(2,0,0))
gap=checkClearance("Cube",tool,[1,2],minimum:.1)
```

## checkVisibility(obj, frames, minimum=.95, grid=12, camera=None, scenes=None, recursive=False, raiseOnFail=True)

Estimate visible fraction of a projected surface by grid rays. Count clipping and nearer geometry as hidden. Skip render-disabled objects and Cycles camera exclusions. Return a timeline report with coverage and blocker counts. No opacity or shading.

```text
visible=checkVisibility("Cube",[1],grid:8)
```

## checkOcclusion(obj, blocker, frames, maximum=0, grid=12, camera=None, scenes=None, recursive=False, raiseOnFail=True)

Estimate the fraction of subject silhouette samples blocked by one evaluated surface. Hidden blockers contribute zero. Ignore other geometry and offscreen obstruction. Return a timeline report with coverage.

```text
side=move(box(.2,.2,.2),(3,0,0))
occlusion=checkOcclusion("Cube",side,[1])
```

## checkFocus(subject, frames, tolerance=.01, camera=None, scenes=None, raiseOnFail=True, maxBlurPixels=None)

Check subject depth error in BU with DOF on. If maxBlurPixels is supplied, instead bound the approximate thin-lens blur diameter in output pixels for perspective cameras.

```text
c=focusOn(lookup("Camera"),lookup("Cube"))
focus=checkFocus("Cube",[1])
```

## checkMotion(subject, frames, maxSpeed=None, maxAcceleration=None, maxJerk=None, scenes=None, raiseOnFail=True)

Report peak finite differences of a world point or object origin in BU per frame, per frame squared and cubed at ascending times. Optional upper limits.

```text
report=checkMotion("Cube",[1,2,3,4],maxAcceleration:.1)
```

## checkScreenMotion(subject, frames, maxPixels=None, maxAcceleration=None, maxJerk=None, camera=None, scenes=None, raiseOnFail=True)

Check projected point speed, acceleration and jerk in pixels per frame and higher differences, including lens and camera motion. Return peaks and exceeded limits.

```text
report=checkScreenMotion("Cube",[1,2],maxPixels:1)
```

## checkHold(subject, frames, maxPixels=1, camera=None, scenes=None, raiseOnFail=True)

Bound total projected displacement of a point from its first position in output pixels. Return peak drift per sampled sequence.

```text
report=checkHold("Cube",[1,2,3],maxPixels:1)
```

## uniqueMaterial(obj, slot=0)

Copy material at slot index into an object-linked override, preserving shared mesh and other users. Return new Material.

```text
m=uniqueMaterial(lookup("Cube"))
```

## replaceMaterial(obj, mat, slot=0)

Set existing slot to object-linked Material without changing shared mesh data. Return Material.

```text
m=replaceMaterial(lookup("Cube"),material())
```

## node(source, type)

Add and return native Node by Blender identifier in material, world or tree.

```text
n=node(material(),"ShaderNodeTexNoise")
```

## findNode(source, type)

Return unique Node by Blender identifier. Fail if missing or ambiguous.

```text
shader=findNode(material(),"ShaderNodeBsdfPrincipled")
```

## setInput(n, name, value)

Set unlinked input default by identifier or name. Return Node.

```text
setInput(node(material(),"ShaderNodeTexNoise"),"Scale",18)
```

## link(src, output, dst, input)

Connect sockets by identifier or name in one tree. Refuse occupied inputs. Return NodeLink.

```text
m=material()
link(node(m,"ShaderNodeTexNoise"),"Fac",findNode(m,"ShaderNodeBsdfPrincipled"),"Roughness")
```

## mesh(vertices, faces=(), edges=(), name='Mesh', collection=None)

Link and return native mesh Object from local XYZ BU and zero-based index tuples in the given collection (default current). Supply valid topology.

```text
o=mesh([(0,0,0),(1,0,0),(0,1,0)],faces:[(0,1,2)])
```

## group(name, at=(0,0,0), parent=None, rotation=(0,0,0), collection=None)

Start an editable Empty at local XYZ with XYZ Euler radians. New children inherit the parent's sole collection unless overridden. Return Object.

```text
desk=group("Desk",at:(2m,0,0),rotation:(0,0,30deg))
```

## part(obj, parent, at=(0,0,0), rotation=(0,0,0), name=None, material=None, bevel=0, segments=3, collection=None)

Place a fresh unparented Object in a group. Set local position and XYZ Euler rotation in radians and move its single collection link. Optional first Material and mesh bevel in BU. Return the same Object.

```text
desk=group("Desk")
knob=part(sphere(),desk,at:(0,-30cm,60cm),name:"Pull")
```

## box(width, depth, height, collection=None, *, name='Box', parent=None, at=(0,0,0), rotation=(0,0,0), material=None, bevel=0, segments=3, corner=0, cache=None)

Centered XYZ box in BU. Set local position, Euler radians, Material, XY corner radius and editable edge bevel. Pass a fresh dict per build to share meshes by dimensions, corner and Material, including subsequent UV edits. Return Object.

```text
desk=group("Desk")
top=box(120cm,60cm,4cm,name:"Top",parent:desk,at:(0,0,74cm),material:material(#845835),bevel:4mm)
```

## grainUV(obj, sheet=(1,1), offset=(.5,.5), limit=(1,1), name='Grain')

Map each axis-aligned box face with U along its longer edge in mesh space. Sheet size in BU, offset within unused space and maximum UV span in (0,1]. Return a new UV layer. Refuse shared or already named data.

```text
plank=box(1,.2,.04)
grainUV(plank,sheet:(2m,1m))
```

## rod(start, end, radius, vertices=16, *, name='Rod', parent=None, material=None, bevel=0, segments=3, collection=None)

Capped cylinder between two parent-local XYZ endpoints in BU, smooth sides and editable bevel. Return mesh Object with midpoint origin.

```text
rail=rod((0,0,0),(1,0,.5),2cm,bevel:2mm)
```

## disk(radius, height, vertices=24, *, name='Disk', parent=None, at=(0,0,0), rotation=(0,0,0), material=None, bevel=0, segments=3, collection=None)

Centered solid cylinder along local Z in BU, flat ends, smooth sides and editable edge bevel. Return mesh Object.

```text
hub=disk(10cm,8cm,at:(0,0,12cm),bevel:3mm)
```

## ring(radius, thickness, vertices=32, *, name='Ring', parent=None, at=(0,0,0), rotation=(0,0,0), material=None, collection=None)

Editable closed XY curve. Centerline radius and circular tube radius (thickness) in BU. Return curve Object.

```text
rim=ring(20cm,5mm,rotation:(90deg,0,0))
```

## plane(width, depth, collection=None)

Link centered XY quad in BU without UVs. Return Object.

```text
o=plane(2m,3m)
```

## cylinder(radius, depth, vertices=32)

Add active Z cylinder at origin in BU. Return Object.

```text
o=cylinder(3cm,8cm)
```

## modifier(obj, type, **properties)

Append native modifier by type with explicit properties. Return modifier.

```text
m=modifier(box(1,1,1),"BEVEL",width:2cm)
```

## bevel(obj, width, segments=3)

Append bevel in local BU. Return modifier.

```text
bevel(box(1,1,1),2cm)
```

## solidify(obj, thickness)

Append solidify in local BU. Return modifier.

```text
solidify(plane(1,1),5mm)
```

## boolean(obj, cutter, operation='DIFFERENCE')

Append Boolean modifier without hiding cutter. Return modifier.

```text
boolean(box(1,1,1),sphere(.6))
```

## smooth(obj)

Enable face smoothing on single-user Mesh. Return Object.

```text
smooth(cylinder(1,2))
```

## sound(path, at=1, channel=None, volume=1, trim=0, duration=None, fadeIn=0, fadeOut=0, name=None, pack=False, scene=None)

Create a native sequencer Sound strip at an integer frame with optional source trim, duration and linear volume fades in frames. Pick a free channel unless supplied. Return strip.

```text
cue=sound("tap.wav",at:8,volume:.8,pack:True)
```

## packAssets()

Pack local file-backed single images, fonts and sounds into the current project. Preflight missing paths. Return newly packed type, name and byte counts. Does not save.

```text
packed=packAssets()
```

## missingAssets()

Return missing external paths from Blender file path map, excluding packed files. No sequence or UDIM expansion.

```text
paths=missingAssets()
```

## environment(path, strength=1, rotation=0)

Assign a new HDRI World, leaving previous world data intact. Rotation around Z in radians. Return World.

```text
world=environment("studio.exr",rotation:35deg)
```

## device(backend)

Select CPU or available Cycles GPU backend for current session, enabling matching devices only. No preferences saved. Return None.

```text
device("CPU")
```

## grid(columns, rows, sample, wrap=False, name='Grid', reverse=False, collection=None)

Link a quad mesh from sample(u,v) on [0,1]². Counts are vertices per row and column. wrap joins the seam. reverse reverses each complete quad tuple, including the first corner. Return Object.

```text
fn wave(u,v) { return (u,v,u*v) }
o=grid(16,12,wave)
```

## loft(sections, resolution=32, caps=True, name='Loft', collection=None)

Join ascending elliptical rings (z,rx,ry) or (x,y,z,rx,ry) in local BU with quads and optional end caps. Return mesh Object.

```text
head=loft([(0,.4,.3),(.6,.6,.5),(1,.2,.2)],resolution:48)
```

## ellipsoid(radii, center=(0,0,0), segments=32, name='Ellipsoid', collection=None, *, parent=None, rotation=(0,0,0), material=None, smooth=False)

Create active unit-scale UV mesh with one radius or XYZ radii in BU. Center and Euler rotation are parent-local. Return Object.

```text
wheel=ellipsoid((5cm,3cm,5cm),(0,0,5cm),smooth:True)
```

## near(obj, center, radius, falloff='smooth', space='local')

Return a mask within a scalar or XYZ radius of center on base mesh vertices. Local or world BU. Smooth, linear or constant weights.

```text
patch=near(lookup("Cube"),(1,1,1),.5)
```

## deform(selection, offset, key=None)

Move selected vertices by weighted local XYZ BU or offset(position,normal) deltas. Optional fresh relative shape key. Return key or None.

```text
deform(near(lookup("Cube"),(1,1,1),.5),(0,0,2cm),key:"Lift")
```

## inflate(selection, amount, falloff=0, key=None)

Inflate a weighted mask along base normals by local BU. Optional radius as in displace, or smooth to ease mask weights. Return shape key or None.

```text
o=sphere()
inflate(near(o,(0,0,1),.4),1cm,key:"Cap")
```

## surfaceSampler(obj)

Snapshot evaluated mesh in world BU. Return a reusable ray function (origin,direction,distance) giving (point,normal,face,distance) or None on miss.

```text
hit=surfaceSampler(lookup("Cube"))
p=hit((0,0,3),(0,0,-1))[0]
```

## paint(selection, name, color, base=(0,0,0,1))

Blend linear RGBA color or color(localPosition) into a point FLOAT_COLOR attribute by mask weights. New attributes start at base. Return attribute.

```text
o=sphere()
paint(near(o,(0,0,1),.4),"Blush",#ed877a)
```

## procedural(base=(.8,.8,.8,1), tint=None, scale=20, bump=0, rough=.5, sss=0, attribute=None, name='Procedural')

Principled Material with optional painted color attribute instead of base, noise tint and micro-bump distance in BU. Scale uses generated coordinates.

```text
m=procedural(#c87c64,#edaa89,scale:90,bump:.2mm,sss:.12)
```

## scatter(surface, count, seed=0)

Sample seeded world-space (position,normal) roots by triangle area. Object uses evaluated mesh. Weighted selection uses linearly interpolated density on the base mesh.

```text
roots=scatter(sphere(),100,seed:7)
```

## strands(paths, radius=.001, taper=0, name='Strands', material=None, collection=None)

Batch XYZ paths into one 3D POLY curve Object. Optional fourth value per point multiplies radius in BU. Taper 0 is constant, 1 ends at zero.

```text
hair=strands([[(0,0,0),(0,0,.2)]],radius:.1mm,taper:.9)
```

## hairCurves(paths, radius=.001, name='Hair', material=None, pointAttributes=None, curveAttributes=None, collection=None, sizes=None, splineType='CATMULL_ROM')

Batch local XYZ paths into a native CURVES Object. With sizes, pass flat XYZ rows and strand lengths. Radius is scalar or one BU value per point. Named point/curve mappings take float, XYZ or RGBA rows. CATMULL_ROM or POLY.

```text
hair=hairCurves([[(0,0,0),(0,0,.1)]],radius:[.001,0])
```

## groom(roots, guides=None, length=.1, radius=.001, taper=.9, variation=0, seed=0, name='Groom', material=None, collection=None)

Grow scatter roots along normals by length BU or follow nearest world XYZ guide path at its own length. Seeded fractional length variation. Return one tapered curve Object.

```text
hair=groom(scatter(sphere(),120),length:3cm,variation:.2,seed:5)
```

## landmarks(cam, points, size=None)

Project world XYZ points or Object origins to top-left pixel coordinates at current framing. Optional (width,height) scales coordinates only.

```text
xy=landmarks(lookup("Camera"),[lookup("Cube")])
```

## alignCamera(cam, points, pixels, size=None)

Fit lens or orthographic scale and XY shift by least squares to top-left reference pixels. Fixed pose, single-user camera. Return RMS error in pixels.

```text
error=alignCamera(lookup("Camera"),[(-1,0,0),(1,0,0)],[(80,90),(200,90)],size:(320,180))
```

## mix(a, b, t)

Linear interpolation, including extrapolation. Return a scalar or a tuple for equal-length sequences.

```text
p=mix((0,0,0),(1,2,3),.5)
```

## clamp(x, low=0, high=1)

Limit a finite scalar to the inclusive ordered range.

```text
w=clamp(1.5)
```

## remap(x, a, b, c, d)

Map scalar x from [a,b] to [c,d] without clamping. Reversed ranges allowed.

```text
degrees=remap(.25,0,1,-90,90)
```

## smoothstep(a, b, x)

Cubic transition from 0 at a to 1 at b, clamped outside. Reversed edges allowed.

```text
w=smoothstep(0,1,.3)
```

## profile(points, mode='smooth')

Return a scalar function through increasing (t,value) pairs. Shape-preserving cubic or linear interpolation, constant past endpoints.

```text
width=profile([(0,.2),(.5,1),(1,0)])
w=width(.7)
```

## spline(points, closed=False, mode='smooth', samples=24)

Return path(t) as XYZ Vector by normalized arc length, t in [0,1]. Centripetal Catmull-Rom with samples chords per span, or linear. Read path.length in BU and path.closed. Omit repeated closing point.

```text
path=spline([(0,0,0),(.5,0,1),(1,0,1)])
mid=path(.5)
```

## pathPoints(path, count)

Sample a normalized path evenly in parameter space. spline uses distance. Closed paths omit the duplicate endpoint. Return XYZ Vectors.

```text
pts=pathPoints(spline([(0,0,0),(1,2,0)]),12)
```

## tangentAt(sample, u, v=None, axis='u')

Return unit tangent Vector by finite difference on path(u) or surface(u,v) along u or v in [0,1].

```text
direction=tangentAt(spline([(0,0,0),(1,1,0)]),.5)
```

## loftSurface(sections, mode='smooth')

Return wrapped surface(u,v) through ascending elliptical rings (z,rx,ry) or (x,y,z,rx,ry). u makes one turn from +X, v interpolates height from 0 to 1.

```text
body=loftSurface([(0,.4,.3),(.5,.28,.2),(1,.4,.25)])
torso=grid(32,16,body,wrap:True)
```

## normalAt(surface, u, v)

Return normalized surface tangent cross product (u cross v) as Vector, matching grid winding. Reject singularities.

```text
n=normalAt(loftSurface([(0,1,1),(1,1,1)]),.25,.5)
```

## offsetAt(surface, u, v, distance)

Return surface point displaced by signed normal distance in local BU.

```text
p=offsetAt(loftSurface([(0,1,1),(1,1,1)]),0,.5,2cm)
```

## offsetSurface(surface, distance)

Return a parallel surface for clothing following body contours. Distance in local BU or distance(u,v). No collision correction.

```text
body=loftSurface([(0,.4,.3),(1,.35,.28)])
coat=grid(32,16,offsetSurface(body,2cm),wrap:True)
```

## surfacePatch(surface, u=(0,1), v=(0,1))

Return a sub-surface by mapping normalized coordinates into u and v ranges. Each v bound may be a function of remapped u, e.g. a jacket hem.

```text
body=loftSurface([(0,1,1),(1,1,1)])
panel=grid(16,12,surfacePatch(body,u:(.1,.6),v:(.2,.8)))
```

## polygon(points)

Return a simple counterclockwise XY section in local BU, preserving the first point as seam. No closing duplicate.

```text
tri=polygon([(0,0),(1,0),(.5,1)])
```

## ellipse(rx, ry, resolution=24)

Return counterclockwise XY section with positive radii in BU, starting on +X.

```text
section=ellipse(2cm,5mm,12)
```

## roundedRect(width, height, radius, segments=4)

Return centered counterclockwise XY section in BU with segments per quarter-circle.

```text
section=roundedRect(.6,.4,5cm)
```

## extrude(shape, depth, holes=(), name='Extrusion', collection=None)

Extrude a simple XY polygon from z=0 to positive depth in BU. Optional disjoint interior hole polygons. Return capped mesh Object.

```text
plate=extrude(roundedRect(1,.5,.05),.1,holes:[ellipse(.1,.1)])
```

## bridge(loopA, loopB, caps=False, name='Bridge', collection=None)

Bridge two equally sized closed XYZ loops in matching order with quads. First seam connects to first seam. Return mesh Object.

```text
part=bridge([(0,0,0),(1,0,0),(0,1,0)],[(0,0,1),(1,0,1),(0,1,1)])
```

## loftProfiles(sections, resolution=None, caps=True, name='Profiles', collection=None)

Join ascending (z,XY section) rings with quads. Match seams at first points. Equal counts keep corners by default, other counts resample by perimeter to resolution or largest count. Return mesh Object.

```text
hull=loftProfiles([(0,ellipse(.4,.3)),(1,roundedRect(.6,.5,.1))],resolution:48)
```

## revolve(profile, angle=_math.tau, resolution=32, caps=True, name='Revolution', collection=None, *, parent=None, at=(0,0,0), rotation=(0,0,0), material=None, bevel=0, segments=3, smooth=False)

Lathe (radius,z) pairs about +Z from +X in radians. Use bottom-to-top order. Endpoints may lie on the axis. Full turns weld the seam, partial turns can cap both cuts. Optional local placement, bevel and smooth sides with flat horizontal faces. Return mesh Object.

```text
vase=revolve([(0,0),(.3,0),(.4,.3),(.2,.6)],caps:False)
```

## sweep(path, section, scale=1, twist=0, resolution=32, caps=True, axis=None, name='Sweep', collection=None)

Sweep a closed XY section along path(t) with transported frames. Scalar or scale(t), zero only at open tips. Total twist in radians. Optional initial X axis projected across path. Return mesh Object with resolution rings.

```text
path=spline([(0,0,1),(.2,0,.5),(.1,0,0)])
lock=sweep(path,ellipse(3cm,8mm),scale:profile([(0,.6),(.3,1),(1,0)]),twist:30deg)
```

## tube(path, radius=.01, segments=12, resolution=32, caps=True, name='Tube', collection=None)

Sweep a circular section with positive radius in BU or radius(t). Return mesh Object.

```text
pipe=tube(spline([(0,0,0),(.5,0,1)]),radius:6mm)
```

## ribbon(path, width, twist=0, resolution=32, axis=None, name='Ribbon', collection=None)

Create an open strip with transported width axis, positive full width in BU or width(t), total twist in radians. Return quad mesh Object.

```text
strap=ribbon(spline([(0,0,0),(0,0,1)]),width:3cm)
```

## duplicate(obj, linked=True, name=None, collection=None)

Link a copy of an Object in the specified or current collection. Share object data by default or copy it with linked:False. Materials and actions stay shared. Return Object.

```text
copy=duplicate(lookup("Cube"),linked:False)
```

## assembly(name, parts, pivot=(0,0,0), collection=None)

Group independent roots under an editable Empty at a world point or object origin, preserving world transforms. Return the Empty.

```text
base=box(.5,.5,.1)
top=move(cylinder(.15,.2),(0,0,.15))
kit=assembly("Kit",[base,top])
```

## anchor(obj, name, at=None)

Create a named Empty at a local XYZ attachment point, or retrieve it by name among direct children. Return the Empty.

```text
kit=assembly("Case",[box(.2,.2,.1)])
lid=anchor(kit,"hinge",(0,.1,.05))
```

## variant(root, at=None, materials=None, linked=True, name=None, collection=None)

Copy a hierarchy to a world point, remapping internal parents and direct modifier or constraint object references. Override slots by original material name or ID. Data stays linked by default. Actions remain shared. Return the new root.

```text
kit=assembly("Kit",[box(.2,.2,.1)])
other=variant(kit,at:(1,0,0))
```

## place(obj, on, face='top', gap=0, at=None, anchor=None, surface=True)

Translate a hierarchy to a support face in the target's rotated axes. Center a ray on the target or world at. Use a named local anchor instead, or surface:False for bounds. Gap in BU. Return obj.

```text
table=box(3,2,.1)
o=place(sphere(.2),table,gap:1mm)
```

## arrange(objects, inside, columns=None, gap=0, padding=0, above=False)

Pack hierarchy bounds into a centered row-major grid in the container's rotated XY axes. Use its lowest Z as the floor, or above:True for its top. Fit all bounds before moving. Return roots in input order.

```text
tray=box(2,1,.2)
parts=arrange([sphere(.15),box(.3,.4,.1)],tray,gap:.05,above:True)
```

## layer(mat, overlay=None, mask=.5, **surface)

Mix another shader over the active material surface. Supply a shader node in this tree or Principled keywords such as base and rough. Use a scalar mask or output socket. Return the Mix Shader node.

```text
m=material(#826a47,metallic:1)
mixNode=layer(m,mask:.3,rough:.5,transmission:.8)
```

## animateInput(source, name, values, ease='BEZIER', slot=None)

Key an unlinked numeric or color input on a node, or a material's unique Principled shader. Return the node.

```text
m=material()
animateInput(m,"Roughness",[(1,.9),(13,.15)],ease:"SINE:IN_OUT")
```

## mapping(texture, coordinates='UV', scale=(1,1,1), offset=(0,0,0), rotation=(0,0,0), uv=None)

Connect a Mapping node to a free texture Vector input. Choose a Texture Coordinate output or named UV layer. Return Mapping.

```text
m=material()
n=node(m,"ShaderNodeTexNoise")
mapping(n,"Generated",scale:(2,2,1))
```

## microSurface(mat, grain, depth, strength=.25, shader=None)

Add object-coordinate noise at local grain scale and bump depth in BU to a free Principled Normal input. Return Bump.

```text
m=material(#e5c5a9)
b=microSurface(m,.6mm,.02mm)
```

## text(body, size=1, font=None, align='CENTER', vertical='CENTER', tracking=0, spacing=1, extrude=0, name='Text', collection=None)

Create editable XY text facing +Z. Accept a font path or VectorFont, alignment, extra character spacing and line spacing. Size and extrusion in local BU. Return Object.

```text
label=text("NORTH",size:.04,tracking:.15)
```

## imagePlane(image, width=1, height=None, alpha=True, name='Artwork', collection=None)

Create a centered, UV-mapped XY image facing +Z with a Principled material. Load a file independently or reuse a supplied Image with its color settings. Height defaults to the image aspect. Return Object.

```text
py { import bpy }
panel=imagePlane(bpy.data.images.new("Test",8,4),width:.5)
```

## svg(path, width=None, name='Artwork', collection=None)

Import a trusted SVG with Blender's SVG curve importer. Center editable paths under an Empty and optionally fit world width. Return root.

```text
art=svg("examples/seal.svg",width:.4)
```

## decal(on, artwork, face='front', offset=.0001, wrap=False, at=None, subdivisions=None)

Mount free planar XY artwork on a target face and parent it. Optional native projection onto a mesh for curved surfaces. World at sets the lateral center. Return artwork.

```text
body=cylinder(.5,1)
label=decal(body,text("A",size:.2),wrap:True)
```

## instances(obj, roots, align=None, scale=1, seed=0, name='Instances', collection=None)

Instance local source geometry on world XYZ points or scatter roots without moving or hiding the original. align:'normal' aims +Z. Scalar scale or seeded (min,max). Return one Geometry Nodes Object.

```text
batch=instances(lookup("Cube"),scatter(sphere(),100),align:"normal",scale:(.01,.04),seed:7)
```

## radialArray(obj, count, radius, center=(0,0,0), angle=_math.tau, name='Radial', collection=None)

Instance local geometry around world +Z at radius BU, +X outward. Full turn omits duplicate, partial arc includes ends. Return one Geometry Nodes Object.

```text
array=radialArray(box(.2,.1,.6),12,2)
```

## alongPath(obj, path, count, align=True, name='AlongPath', collection=None)

Repeat local source geometry along a world path at count samples. Aim +Z along tangent by default. Return one Geometry Nodes Object.

```text
batch=alongPath(lookup("Cube"),spline([(0,0,0),(0,0,8)]),4)
```

## armature(name='Rig', collection=None)

Link an empty editable armature Object at world origin without changing selection.

```text
rig=armature("Pilot")
```

## bone(rig, name, head, tail, parent=None, connected=False, roll=0, deform=True)

Create one rest bone in armature-local BU with XYZ pose rotation, optional parent name, connection and roll in radians. Return stable name for later edits.

```text
rig=armature()
root=bone(rig,"Root",(0,0,0),(0,0,1))
bone(rig,"Tip",(0,0,1),(0,0,2),parent:root,connected:True)
```

## mirrorBones(rig, axis='X', source='.L', target='.R')

Mirror rest positions, roll orientation, parent links, connect and deform flags by name suffix across local X, Y or Z. Return new names.

```text
rig=armature()
bone(rig,"Arm.L",(.1,0,1),(.6,0,1))
right=mirrorBones(rig)
```

## attach(obj, rig, bone, keepWorld=True)

Rigidly parent an unparented Object to an ordinary pose bone, preserving current world transform by default. Return Object.

```text
rig=armature()
bone(rig,"Head",(0,0,1),(0,0,2))
attach(sphere(),rig,"Head")
```

## bind(obj, rig, weights='automatic')

Parent a free mesh to rig with an Armature modifier. Blender automatic heat weights need a single-user mesh with no matching groups. Use 'existing' for authored bone groups. Return modifier.

```text
rig=armature()
bone(rig,"Root",(0,0,-.8),(0,0,.8))
skin=bind(sphere(),rig)
```

## transferWeights(source, target, groups=None)

Interpolate vertex groups at nearest world-space base mesh triangles onto a single-user mesh. All groups or a list of names. Refuse name collisions. Return created groups.

```text
src=plane(1,1)
region(src,"Root",[0,1,2,3])
transferWeights(src,plane(.8,.8))
```

## pose(rig, bone, rotation=None, location=None, scale=None)

Set optional local pose transforms on a named bone. Rotation uses XYZ Euler radians. Return PoseBone.

```text
rig=armature()
bone(rig,"Root",(0,0,0),(0,0,1))
pose(rig,"Root",rotation:(15deg,0,0))
```

## ik(rig, bone, target, chain=2, pole=None, angle=0)

Add an inverse kinematics constraint targeting an Object with optional pole Object and pole angle in radians. Chain 0 includes all ancestors. Return constraint.

```text
rig=armature()
bone(rig,"Tip",(0,0,0),(0,0,1))
ik(rig,"Tip",lookup("Cube"),chain:1)
```

## clip(name, frames, loop=False)

Make a reusable native Action spanning frame 1 through frames+1 (duration in frame intervals). Loop tracks close at the last sample. Add tracks before play.

```text
walk=clip("Walk",24,loop:True)
```

## track(action, owner, bone, path, values, interpolation='LINEAR')

Add a scalar or vector channel to an unused clip from increasing (frame,value) pairs. Use a bone name or None for the owner. Loop tracks start at 1 and close automatically. Return Action.

```text
a=clip("Bounce",24,loop:True)
track(a,lookup("Cube"),None,"location.z",[(1,0),(13,1)])
```

## bakeTrack(action, owner, bone, path, sample, step=1, interpolation='LINEAR')

Sample a function of normalized time every step frames, including the end for non-loops. Use None for object channels. Return Action.

```text
fn lift(t) { return 4*t*(1-t) }
a=bakeTrack(clip("Jump",16),lookup("Cube"),None,"location.z",lift)
```

## play(owner, action, start=1, repeat=1)

Schedule a clip in a new native NLA track at integer start for 1–1000 repetitions, without extrapolation. Return NlaStrip.

```text
cube=lookup("Cube")
a=clip("Slide",12)
track(a,cube,None,"location.x",[(1,0),(13,1)])
strip=play(cube,a)
```

## blendClips(owner, first, second, overlap, start=1)

Crossfade matching clip channels over a positive integer overlap in frames. Return two NLA strips.

```text
o=lookup("Cube")
a=track(clip("Up",12),o,None,"location.z",[(1,0),(13,1)])
b=track(clip("Down",12),o,None,"location.z",[(1,1),(13,0)])
strips=blendClips(o,a,b,4)
```

## colorRamp(source, stops, interpolation='LINEAR')

Add a Color Ramp node in a material, world or tree with 2–32 increasing (position,RGBA) stops in [0,1]. Return Node.

```text
m=material()
ramp=colorRamp(m,[(0,#000000),(1,#ffffff)])
```

## gradient(source, stops, axis='Z', interpolation='LINEAR')

Return a Color Ramp node driven by generated X, Y or Z in a material. Connect its Color output to a shader.

```text
m=material()
g=gradient(m,[(0,#271957),(1,#ef9640)])
link(g,"Color",findNode(m,"ShaderNodeBsdfPrincipled"),"Base Color")
```

## fresnel(source, ior=1.5)

Add and return a Fresnel node with scalar IOR. Connect Fac to drive a viewing-angle effect.

```text
m=material()
link(fresnel(m),"Fac",findNode(m,"ShaderNodeBsdfPrincipled"),"Coat Weight")
```

## toon(base, shadow=(.04,.03,.06,1), steps=3, direction=(-.4,-.7,.6), name='Toon')

Create a cel-shaded Material with 2–32 emission bands from world normal dot fixed light direction. Independent of scene lights and shadows.

```text
assign(smooth(sphere()),toon(#f2c8ad,shadow:#c98c80,steps:3))
```

## outline(obj, width=.005, color=(.01,.01,.01,1))

Append an inverted hull outline on a single-user mesh. Width is in local BU. Appends an ink material and creates a base slot if missing. Return Solidify modifier.

```text
ink=outline(smooth(sphere()),width:1cm,color:#171625)
```

## rimLight(at, target=(0,0,0), power=500, color=(1,1,1,1), size=1, collection=None)

Aim a native area light from a chosen back or side position toward a world XYZ or Object target. Size in BU. Return light Object.

```text
rim=rimLight((1,2,3),target:lookup("Cube"),power:300,color:#bceaff)
```

## Render destinations

Use [renderBatch](production.md#resume-a-frame-sequence) for a dedicated, resumable PNG directory. The following rules describe the simpler `render` helper.

For a single image, use a fresh `.png` path. With `frames`, supply a directory and distinct integer frame numbers. For example, `render(out:"review",frames:[1,21],size:(24,16),samples:1)` writes `review/0001.png` and `review/0021.png`. Blender’s supported frame limits apply even when the scene playback range is shorter.

By default, the helper refuses existing files and symlinks, including dangling links, before rendering. It renders into a temporary directory and creates the requested file exclusively, so a collision during rendering also fails safely.

Only pass `overwrite:True` when replacement is intended. This replaces a symlink itself and leaves its target untouched. This option applies only to `render`. Native Python and external modules control their own writes.
