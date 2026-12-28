# Authoring

One statement per line, brace on the header line, // comments. Parentheses and brackets allow continuation. Use ASCII identifiers, decimal numbers, quoted strings, lists, tuples, indexing, attributes, arithmetic, comparisons and Python truth values. Python evaluates operators with its normal precedence. Use py for dictionaries, slices, comprehensions and advanced expressions.

```
fn lift(o,n) {
    if n > 0 {
        return displace(o@tip,n,key:"Lift")
    }
    return None
}
for n in [.5,1] {
    print(n * 2mm)
}
```

Calls accept positional arguments then name:value keywords. A bare attribute target block emits assignments in order, repeating the target expression for each line. Bind complex expressions to a variable first. Assignment with a block or a call followed by a block passes keywords to a callable. render is shorthand for render() before a block. The callable validates the configuration at runtime.

```
o = sphere(1)
o {
    name: "Stone"
    location: (0,0,1)
}
m = material {
    base: #493124
    rough: .41
}
assign(o,m)
```

Colors decode six sRGB digits using the standard piecewise transfer function and add alpha 1. Length suffixes m, cm, mm, um multiply by 1, .01, .001, .000001 then divide by current scene scale_length, or 1 with units disabled. deg converts to radians, rad is identity. These become plain numbers. Object scaling still affects world distances.

Use o@cheek.L for a literal group name or o@group(name) for dynamic names. Both call select. Python can construct the same (object, index-weight dict) tuple directly. Refresh after topology or group changes.

## Functions as shape inputs

Functions pass through the ordinary call syntax. See [procedural recipes](procedural.md) for profiles, paths, surfaces and animation tracks. For example a radius function can taper a pipe.

```text
fn radiusAt(t) { return mix(3cm,1cm,t) }
guide=spline([(0,0,0),(.1,0,.6),(.7,.3,1)])
pipe=tube(guide,radius:radiusAt)
```

## Local libraries

Use `use "chair.asdb" as seats` to give a library a local name. Save this entry beside [chair.asdb](../examples/chair.asdb) and run it with the standard runtime.

```asdb
component seating {
    use "chair.asdb" as seats
    seats.chair(seats.leather,spokes:6)
}
```

The path must be a quoted literal relative to the importing file. Each library has its own scope and runs once on first use per execution. Use `asdblend api chair.asdb` to see public function signatures and `asdblend check entry.asdb` to check the entry and its imports. See [library paths and packaging](production.md#reuse-asdb-files).

## One Python boundary

```
py {
    import bpy
    def retitle(obj, name):
        obj.name = name
        return obj
}
x = retitle(sphere(),name:"Test")
py { assert x is bpy.context.object }
```

A py block must stand alone as a statement. Each block is spliced into its enclosing Python suite. Keep the same leading whitespace on all top-level lines inside it. Literal multiline string contents are preserved. Functions create local scopes. Loops and branches do not. Normal Python shadowing applies, including helper names. Put future imports in a first dedicated py block. Pure py files require only the block delimiters and no library. In a mixed file, Python modules can [import the helper namespace](production.md#share-helpers-with-ordinary-python) with `import asdblend as ab`. Use --no-lib to omit helpers even with mixed syntax. Supply your own unit, rgb and select when using corresponding syntax in that mode.

Run prepends the .asdb directory to Blender sys.path. Direct scripts can add a trusted directory explicitly with sys.path.insert inside py. Install dependencies separately in Blender's Python environment. File helpers resolve relative to process working directory. Use absolute paths to avoid ambiguity.

## Selector expressions and Python statements

A selector binds to the object immediately before `@`. Parentheses, indexing and function calls can form the target. In `return (o)@tip`, the function returns the selection. In `not (o)@tip`, Python applies `not` to the resulting tuple. The tuple always has two elements, so check its weight dictionary to detect an empty group.

```text
fn has_tip(o) {
    return len((o@tip)[1]) > 0
}
```

A missing group still raises `KeyError`. To test existence first, use `o.vertex_groups.get("tip")`.

An assignment like `x = py { sphere() }` fails at the opening `py`. Put the assignment inside the block, then use the name in the next DSL statement.

```text
py {
    import math
    angle = math.radians(15)
}
o = sphere()
o.rotation_euler[2] = angle
```

## Components

Use components when a file builds separate parts of the same scene. Put shared constants and functions above the blocks. Keep each `use` inside the component that needs it. Each block becomes a function with its own local variables. Parentheses list dependency names. Use `lookup` for actual objects.

```text
component head {
    skull=ellipsoid((.8,.75,1),name:"Skull")
}
component hair(head) {
    scalp=near(lookup("Skull"),(0,0,1),.8)
    locks=groom(scatter(scalp,80,seed:4),length:.18)
}
component stage {
    light((-2,-3,4),type:"AREA",size:2)
}
```

Run the file once in a [session](live.md), change only the hair length and exec it again. The report lists hair in `built` and head and stage in `kept`. Changing the skull rebuilds hair too. The same ownership information travels in saved projects, so `run --input previous.blend --output next.blend` also reuses unchanged data. Standalone compilation embeds the builder code. Component files require the runtime.

- Every block creates its own new local objects or data. Use unique object names. Keep the shared setup safe to repeat. It executes on every invocation, even if no block changes. A shared code change invalidates all blocks in the file. Imported Python source changes refresh the selected graph through `watch` or `exec --reload`. Ordinary `exec` caches imports.
- Declare every build dependency, including indirect reads such as sampling another mesh. Forward references work. Cycles, missing inputs, nested blocks and duplicate names fail compilation. Compiled .asdb imports count toward the source fingerprint, including nested imports. Python imports, external assets and manual scene edits are tracked separately or require a forced rebuild.
- Components that use the same library directly or indirectly rebuild together, even if it only defines functions. This keeps a material created on first use shared across all consumers. A top-level `use` links every component this way.
- Use `exec file.asdb --component hair` to force that block, rebuild stale prerequisites and refresh affected consumers. Unrelated blocks keep their current versions even if their source changed. Unrelated blocks never built appear in `skipped`. Run without the flag to synchronize the full graph.
- Prefer one complete graph per scene. Names are scene-wide. Omitting a block does not delete it. Include its declared consumers when rebuilding. Existing unmanaged consumers such as a parented object, shared mesh or Boolean target can prevent replacement. Duplicate ownership labels also prevent removal.
- The runtime tracks newly created local objects, meshes, curves, materials, cameras, lights, armatures, metaballs, lattices, grease pencils, hair curves, point clouds, node groups and actions. It cannot infer arbitrary Python effects or reverse edits to pre-existing objects, world settings, collections, external images and files. Keep destructive resets and file loading out of builders. Use a small separate edit script to change existing properties.
- Live rebuilds make a temporary recovery copy before replacing component data. A failed builder reopens that copy. Use `--atomic` to include shared setup in the recovery boundary. If you need a durable copy, use `session save`.
