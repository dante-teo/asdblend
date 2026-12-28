# Writing .asdb

One statement per line. Use `//` comments outside Python. Names refer to real Python values. Assignments, indexing and attributes work across the two languages.

| Intent | .asdb | Inside a Python block |
| --- | --- | --- |
| Named argument | `bevel(o,2cm,segments:4)` | `bevel(o,0.02,segments=4)` at unit scale |
| Angles | `90deg` | `math.radians(90)` after importing math |
| Define a function | `fn twice(x) { return x*2 }` | `def twice(x): return x*2` |
| Repeat | `for i in range(3) { print(i) }` | `for i in range(3): print(i)` |

A bare object block sets attributes, one per line. Assignment with a block builds a keyword call. Use `if x { print(x) } else { print(0) }` for branching.

## Parameterize repeated parts

Use default arguments and named overrides. Keep reusable design choices in a function. A list of pairs passed to `dict` works for material substitutions or sparse weights.

```text
fn shelf(root,z,width:90cm,depth:30cm) {
    return box(width,depth,2cm,parent:root,at:(0,0,z),name:"Shelf",bevel:2mm)
}
rack=group("Rack")
for level in range(4) { shelf(rack,level*35cm) }
shelf(rack,140cm,width:1m)
```

## Local libraries

See [reusable files and component ownership](modules.md) for a runnable example.

## Mix in Python

```text
o=lookup("Cube")
py {
    import bpy
    def report(obj):
        print(obj.name, len(obj.data.vertices), flush=True)
}
report(o)
```

Use a standalone block. Assign results inside it. For a sibling module, use `from tools_local import adjust` inside the block and call `adjust(o,amount:1mm)` outside. Run via `asdblend run` for sibling imports. A program containing only Python blocks skips the helper library. See [import tracking](production.md).

## Units and masks

Lengths `mm`, `cm`, `m` and `um` follow scene scale. NONE assumes meters. Angles in `deg` and `rad` yield radians. A color like `#e89857` yields linear RGBA.

```text
o=lookup("Cube")
region(o,"tip",[0])
mask=o@tip
py {
    obj,weights=mask
    assert obj == o and weights[0] == 1
}
```

Use `o@group("tip")` for a group named by a string. Reacquire the mask after changing group weights.
