# Modeling with profiles, paths and surfaces

Start with a function when several objects need the same shape. A **profile** maps one number to a number, a **path** maps a fraction to a position, and a **surface** maps two fractions to a position. These are ordinary Python callables. You can pass them to another helper, supply a DSL `fn`, or bring your own function through `py`. Coordinates are in local Blender units unless marked world. Length and angle suffixes use the [ordinary unit rules](language.md).

Each example below stands alone. Save a block as a new `.asdb` file and run `asdblend run scene.asdb --threads 1 --output new.blend` with a fresh destination. Hide the factory Cube when it obstructs your view. For a complete scene see [Finch](../examples/courier.asdb).

## Fit a garment to a body

```text
body=loftSurface([(0,.34,.24),(.32,.4,.27),(.62,.29,.2),(1,.42,.24)])
torso=grid(48,32,body,wrap:True)
fn hem(u) { return .08+.12*smoothstep(.3,.7,u) }
shell=offsetSurface(body,2cm)
panel=surfacePatch(shell,u:(.06,.94),v:(hem,.98))
jacket=grid(42,30,panel,name:"Jacket")
solidify(jacket,4mm)
assign(smooth(jacket),toon(#f98436,shadow:#a33727,steps:4))
```

- `loftSurface` interpolates the center and radii of each ring over its actual height. Use `(x,y,z,rx,ry)` for asymmetric centers. The seam starts at +X. Increasing u moves toward +Y around Z, v increases from the bottom to the top. A wrapped grid joins the seam. Keep a cut panel open.
- `normalAt` takes the cross product of the two tangent directions. Reversing the surface orientation reverses the signed offset. `offsetSurface` accepts a scalar or a function of u and v. `surfacePatch` maps u first so the hem and collar can vary across a panel.
- These functions sample the authored shape. Changing a generated mesh in Blender does not change the function. Rebuild dependent meshes together or use `surfaceSampler` for rays against an evaluated mesh. Check close folds for intersections and singular normals. Offsets do not simulate cloth.

## Build tapered locks, straps and cables

```text
guide=spline([(0,0,1),(.12,.08,.9),(.23,.12,.46),(.1,.04,0)])
taper=profile([(0,.35),(.25,1),(.8,.65),(1,0)])
lock=sweep(guide,ellipse(4cm,12mm,12),scale:taper,twist:35deg,resolution:32)
assign(smooth(lock),toon(#914232,shadow:#301526))
strap=ribbon(guide,width:4cm,axis:(1,0,0))
move(strap,(.2,0,0))
wire=tube(guide,radius:7mm,segments:8)
move(wire,(.3,0,0))
```

A smooth profile uses a shape-preserving cubic with a flat derivative at each reversal. `mode:"linear"` keeps straight segments. Outside the knot range, the first or last value holds. For a single interval, use `mix`, `clamp`, `remap` or `smoothstep`.

A smooth spline goes through the controls with centripetal Catmull-Rom interpolation. The `samples` count per span controls the arc-length estimate. `guide(.5)` is about halfway by distance. `pathPoints(guide,12)` returns points and `tangentAt(guide,.5)` returns a direction. A linear spline uses exact segment lengths. Arbitrary callables receive uniform parameter steps.

Sweeps carry a cross-section along the tangent with minimal rotation between samples. The optional `axis` sets the initial width direction. Avoid parallel starting axes, sharp reversals, and sections wider than a tight bend. A zero endpoint scale converges to one pole. A closed path omits a repeated endpoint and accepts whole turns of twist. Keep scale and width periodic on closed loops.

## Cut holes and join sections

```text
plate=extrude(roundedRect(.5,.3,4cm),2cm,holes:[ellipse(8cm,6cm)])
body=loftProfiles([(0,ellipse(.15,.1)),(.5,roundedRect(.22,.18,.04))],resolution:40)
move(body,(.5,0,0))
shade=revolve([(0,0),(.2,0),(.15,.3),(.06,.4)],angle:270deg)
move(shade,(-.5,0,0))
```

Sections are counterclockwise XY point sequences without a duplicate final point. `polygon` normalizes winding while preserving the seam. Use simple outlines with separated interior holes. A loft matches the first point of each ring and resamples a ring when its count differs from the requested count. To preserve corners, supply matching vertex counts and order. Use `bridge` for two ordered XYZ loops. A lathe uses (radius, z) pairs and shares a vertex at each pole. Keep end caps planar and avoid overlapping cuts.

## Repeat geometry

```text
blade=box(1cm,2mm,8cm)
ground=plane(2,2)
roots=scatter(ground,1200,seed:3)
grass=instances(blade,roots,align:"normal",scale:(.6,1.3),seed:7)
blade.hide_render=True
blade.hide_set(True)
```

A batch is one point mesh Object with one editable Geometry Nodes modifier. It references the source's local geometry directly. Object transforms on the source are ignored. Author its dimensions and pivot in mesh coordinates. For example a centered blade crosses the ground halfway up its height. Hide the source yourself when appropriate. `radialArray` aims local +X outwards. `alongPath` aims local +Z along the tangent unless `align:False`. Use `duplicate` for individually selectable copies. A linked copy shares data, including later mesh edits.

After saving the grass example, run `asdblend inspect new.blend --object Instances --fields instanceCount,dependencies --json`. The batch reports 1,200 placements. The dependencies identify the blade used as the source. Mesh bounds exclude unrealized copies.

For nested batches, inspect each level separately. If you place a pair of cubes at three points, the outer batch reports three placements and the inner batch reports two. The six resulting cubes are descendants of the outer batch.

## Rig a joint and animate a loop

```text
rig=armature("Bend")
a=bone(rig,"Lower",(0,0,-.9),(0,0,0))
b=bone(rig,"Upper",(0,0,0),(0,0,.9),parent:a,connected:True)
body=ellipsoid((.32,.32,1))
bind(body,rig)
coat=ellipsoid((.34,.34,1.02))
transferWeights(body,coat)
bind(coat,rig,weights:"existing")
badge=move(box(.12,.05,.12),(0,-.26,.6))
attach(badge,rig,b)
wave=clip("Wave",24,loop:True)
track(wave,rig,b,"rotation_euler.z",[(1,0),(7,25deg),(19,-25deg)])
play(rig,wave,start:1,repeat:3)
```

- Create rest bones on a local, visible single-user armature in object mode. A bone helper returns its name because Blender edit-bone handles expire on mode switches. `mirrorBones` creates the opposite rest chain. Apply constraints and poses after mirroring. `pose` changes a local bone transform. `ik` aims a chain at an independent target.
- Bind at rest. Automatic weights use Blender bone heat on a temporary copy. The helper checks coverage and normalizes the result. Closed meshes work best. For open garments or disconnected pieces, transfer groups from a nearby base mesh or author groups matching the bones with `region`. Transfer uses nearest triangles in world space on undeformed base meshes. Check adjacent limbs for unwanted influences. `attach` rigidly parents accessories at the current pose.
- Each clip is a native Action. A 24-frame duration spans samples 1 through 25. Loop tracks start at 1. Omit the duplicate endpoint to close automatically. `bakeTrack` samples a function at normalized time, with a frame step. Use a bone name or `None` for the owner itself. Euler angles are in radians and must match the rotation mode.
- Finish channels before playback. `play` creates an NLA strip, which schedules an Action on the timeline. Playback requires enabled NLA with no active Action, solo track or tweak mode. `repeat` controls the number of cycles. `blendClips` crossfades matching channels. Use `keys` for edits to an active Action. Save Actions by scheduling them or giving them a Blender fake user. Use `inspect --object Bend --fields clips,bones --frame 7` to check the evaluated pose.

## Stylized materials

```text
o=smooth(sphere())
assign(o,toon(#f4c820,shadow:#8f2021,steps:3))
outline(o,width:2cm,color:#21172c)
wall=move(box(4,.1,3),(0,1.6,0))
m=material()
g=gradient(m,[(0,#284e76),(1,#e17e73)])
shader=findNode(m,"ShaderNodeBsdfPrincipled")
link(g,"Color",shader,"Base Color")
link(fresnel(m),"Fac",shader,"Coat Weight")
assign(wall,m)
rimLight((1,1,3),o,color:#cfeeff)
```

The toon material uses the world-space shading normal and a constant direction to select emission bands. Changing real lights affects the Principled wall. Pass a different `direction` to change the cel shading. The outline adds an outward Solidify shell with inverted faces and a backface-transparent material. Its width scales with the mesh and camera distance. Thin concave features and open edges need a visual check. `colorRamp` returns a native node you can wire to any compatible factor source. Cycles and Eevee were checked on a simple sphere.
