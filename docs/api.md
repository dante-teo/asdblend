# Library

Use `asdblend api` for signatures, `asdblend api NAME` for an example, or add `--json` for machine-readable entries. Signatures show Python defaults. In DSL calls use `name:value`, for example `sphere(segments:16)`. BU means Blender units. Relative file paths start in the process working directory.

## Finding a helper

```sh
asdblend api --category animation --examples
asdblend api --search socket --json
asdblend api render
```

Categories are `values`, `scene`, `geometry`, `spatial`, `animation`, `camera`, `material`, `grooming`, `lighting` and `render`. Search matches text in the signature, description and category without regard to case. JSON returns an array with `name`, `category`, `signature`, `details` and `example` for each match. Examples can depend on a particular scene or input file. See the [worked example](workflows.md) for a complete edit.

## Editing a weighted region

This example moves one vertex by 2 mm and another by 1 mm in local coordinates. The Python block creates a normal dictionary that the DSL passes directly to `region`.

```text
o = sphere(1)
py { weights = {0: 1.0, 1: 0.5} }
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

## sphere(radius=1, segments=32)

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

## curve(points, radius=.01, closed=False, fill=False, extrude=0, profile=None)

Link POLY curve Object from XYZ triples with bevel radius in local BU. Fill flattens to XY. Extrude each side in BU. Optional curve profile overrides radius. Return Object.

```text
c=curve([(0,0,0),(1,0,1)])
```

## tex(path, space)

Load separate image with srgb or linear (Non-Color) interpretation. Return Image.

```text
t=tex("base.png",srgb)
```

## material(base=(.8,.8,.8,1), rough=.5, sss=0, ior=1.5, normal=None, disp=None, scale=1, metallic=0, coat=0)

New Principled Material. Linear RGBA base, scalar roughness, subsurface weight, IOR. Images accepted for base/rough, tangent normal and height disp (scale in BU, midpoint .5).

```text
m=material(base:#884422)
```

## assign(obj, mat)

Append Material to data slots. Return None. Existing polygon indices unchanged.

```text
assign(sphere(),material())
```

## camera(at, target=(0,0,0), lens=50)

Add active perspective camera Object aimed from at toward target in world BU, lens in mm. Return Object.

```text
cam=camera((0,-5,2))
```

## light(at, power=500, type="POINT", color=None, size=None, target=None)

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

## find(pattern='*', type=None, collection=None, visible=None)

Return active scene Objects matching case-insensitive glob, optional exact type, collection name (recursive) and view-layer visibility.

```text
lights=find(type:"LIGHT")
```

## children(obj, recursive=False)

Return direct or recursive child Objects as a list.

```text
parts=children(lookup("Cube"),recursive:True)
```

## bbox(obj, space='world', evaluated=True, recursive=False)

Return axis-aligned min/max Vectors in BU from mesh-convertible vertices, optionally including descendants. Local uses root axes. Linear scan, no instances.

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

## keys(owner, path, values, interpolation=None)

Insert (frame,value) pairs on native ID RNA property, optionally .x/.y/.z component. Updates named keys only, leaves last value. Existing actions must be single-user with one layer, one strip and an active slot outside tweak mode. Return None.

```text
keys(lookup("Cube"),"location.y",[(1,0),(20,1m)],interpolation:"LINEAR")
```

## clearKeys(owner, path, start=None, end=None)

Remove only matching active action keys in inclusive frame range. Omitted endpoints unbounded. Keep curves and other properties. Existing actions must be single-user with one layer, one strip and an active slot outside tweak mode. Return count.

```text
n=clearKeys(lookup("Cube"),"location.y",1,20)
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

## mesh(vertices, faces=(), edges=(), name='Mesh')

Link and return native mesh Object from local XYZ BU and zero-based index tuples in current collection. Supply valid topology.

```text
o=mesh([(0,0,0),(1,0,0),(0,1,0)],faces:[(0,1,2)])
```

## box(width, depth, height)

Link centered XYZ box in BU with unit scale. Return Object.

```text
o=box(4m,2m,85cm)
```

## plane(width, depth)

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

## grid(columns, rows, sample, wrap=False, name='Grid')

Link a quad mesh from sample(u,v) on [0,1]². Counts are vertices per row and column. wrap joins the last column back to u=0. Return Object.

```text
fn wave(u,v) { return (u,v,u*v) }
o=grid(16,12,wave)
```

## loft(sections, resolution=32, caps=True, name='Loft')

Join ascending elliptical rings (z,rx,ry) or (x,y,z,rx,ry) in local BU with quads and optional end caps. Return mesh Object.

```text
head=loft([(0,.4,.3),(.6,.6,.5),(1,.2,.2)],resolution:48)
```

## ellipsoid(radii, center=(0,0,0), segments=32, name='Ellipsoid')

Create unit-scale UV mesh Object at center with XYZ radii in BU.

```text
eye=ellipsoid((12mm,11mm,12mm))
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

## strands(paths, radius=.001, taper=0, name='Strands', material=None)

Batch XYZ paths into one 3D POLY curve Object. Optional fourth value per point multiplies radius in BU. Taper 0 is constant, 1 ends at zero.

```text
hair=strands([[(0,0,0),(0,0,.2)]],radius:.1mm,taper:.9)
```

## groom(roots, guides=None, length=.1, radius=.001, taper=.9, variation=0, seed=0, name='Groom', material=None)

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

## Render destinations

For a single image, use a fresh `.png` path. With `frames`, supply a directory and distinct integer frame numbers. For example, `render(out:"review",frames:[1,21],size:(24,16),samples:1)` writes `review/0001.png` and `review/0021.png`. Blender’s supported frame limits apply even when the scene playback range is shorter.

By default, the helper refuses existing files and symlinks, including dangling links, before rendering. It renders into a temporary directory and creates the requested file exclusively, so a collision during rendering also fails safely.

Only pass `overwrite:True` when replacement is intended. This replaces a symlink itself and leaves its target untouched. This option applies only to `render`. Native Python and external modules control their own writes.
