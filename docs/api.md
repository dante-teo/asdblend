# Library

Use `asdblend api` for signatures, `asdblend api NAME` for an example, or add `--json` for machine-readable entries. Signatures show Python defaults. In DSL calls use `name:value`, for example `sphere(segments:16)`. BU means Blender units. Relative file paths start in the process working directory.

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

```
x = unit(2,"mm")
```

## rgb(hexcode)

sRGB #RRGGBB to linear RGBA tuple. Pure.

```
c = rgb("#ff8040")
```

## load(path)

Replace project from disk. Returns None. Reacquire all IDs.

```
load("base.blend")
```

## save(path)

Write new .blend copy, refuse existing paths. Returns None.

```
save("copy.blend")
```

## lookup(name)

Return file Object by exact name, raises KeyError if absent. Pure.

```
o = lookup("Cube")
```

## sphere(radius=1, segments=32)

Add active UV sphere at origin in BU, integer segments. Return Object.

```
o = sphere(1,segments:16)
```

## subdiv(obj, levels=1)

Append subdivision modifier to Object with viewport and render levels. Return modifier.

```
subdiv(sphere(),2)
```

## region(obj, name, weights)

Create vertex group from local index list, index to weight dict or vertex predicate. Return group.

```
region(sphere(),"tip",[0])
```

## select(obj, name)

Read group by exact name into (Object, index to positive weight dict). Pure snapshot.

```
o=sphere()
region(o,"tip",[0])
s=o@tip
```

## displace(selection, amount, falloff=0, key=None)

Move along base normals in local BU by amount times weight. Optional Euclidean smoothstep radius expands nearest mask outside seeds. Use a fresh nonblank key for a relative shape key. Omit key or pass None for direct edit returning None.

Use a single-user mesh in Object Mode with a nonempty selection. A named edit returns a shape key with value 1. Blank or non-string names fail before geometry changes. On meshes with keys, direct edits are rejected and existing keys must be relative. Keep `falloff:0` to affect only selected vertices. A positive radius can reach another surface across a narrow gap.

```
o=sphere()
region(o,"tip",[0])
displace(o@tip,1mm,key:"Lift")
```

## curve(points, radius=.01)

Link POLY curve Object from XYZ triples with circular bevel radius in local BU. Return Object.

```
c=curve([(0,0,0),(1,0,1)])
```

## tex(path, space)

Load separate image with srgb or linear (Non-Color) interpretation. Return Image.

```
t=tex("base.png",srgb)
```

Texture displacement connects a shader node. Visible displacement depends on renderer, mesh density and material settings. Use `scale:` for height amplitude.

## material(base=(.8,.8,.8,1), rough=.5, sss=0, ior=1.5, normal=None, disp=None, scale=1)

New Principled Material. Linear RGBA base, scalar roughness, subsurface weight, IOR. Images accepted for base/rough, tangent normal and height disp (scale in BU, midpoint .5).

```
m=material(base:#884422)
```

## assign(obj, mat)

Append Material to data slots. Return None. Existing polygon indices unchanged.

```
assign(sphere(),material())
```

## camera(at, target=(0,0,0), lens=50)

Add active perspective camera Object aimed from at toward target in world BU, lens in mm. Return Object.

```
cam=camera((0,-5,2))
```

## light(at, power=500)

Add point light at world XYZ in BU with power in watts. Return Object.

```
light((2,-2,3))
```

## render(out, camera=None, samples=8, size=256, engine=cycles, overwrite=False)

Set scene camera Object if supplied, engine, Cycles samples and square pixel size. Write a new PNG. Explicit overwrite=True replaces the destination entry. Return None.

```
camera((0,-5,2))
render(out:"view.png")
```

## Render destinations

Use a fresh `.png` path. The helper refuses existing files and symlinks, including dangling links, before rendering. It renders into a temporary directory and creates the requested file exclusively, so a collision during rendering also fails safely.

Only pass `overwrite:True` when replacement is intended. This replaces a symlink itself and leaves its target untouched. This option applies only to `render`. Native Python and external modules control their own writes.
