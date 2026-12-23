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

A py block must stand alone as a statement. Each block is spliced into its enclosing Python suite. Keep the same leading whitespace on all top-level lines inside it. Literal multiline string contents are preserved. Functions create local scopes. Loops and branches do not. Normal Python shadowing applies, including helper names. Put future imports in a first dedicated py block. Pure py files require only the block delimiters and no library. Use --no-lib to omit helpers even with mixed syntax. Supply your own unit, rgb and select when using corresponding syntax in that mode.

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
