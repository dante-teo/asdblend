# Build a set from reusable .asdb files

Use this workflow when `asdblend --help` lists `api library.asdb`. Keep a small one-off design in one file. Split parts that will be reused or edited independently.

## Define a part

Save as `parts.asdb`. Model around a local pivot. Let the caller choose the finish. Return the root so the caller can place, rotate or duplicate the whole design.

```asdb
fn shelf(finish,width:90cm,levels:3) {
    root=group("Shelf")
    board=preset(box,width,32cm,2cm,parent:root,material:finish,bevel:2mm)
    for i in range(levels) {
        board(name:"Board",at:(0,0,1cm+i*35cm))
    }
    for side in [-1,1] {
        h=(levels-1)*35cm+2cm
        box(2cm,32cm,h,parent:root,name:"Side",at:(side*(width/2+1cm),0,h/2),material:finish)
    }
    return root
}
```

## Compose the set

Save beside it as `set.asdb`. Run from Blender's factory defaults. The floor uses the default cube.

```asdb
floorTile=lookup("Cube")
floorTile.scale=(4,4,1cm)
floorTile.location=(0,0,-1cm)
component storage {
    use "parts.asdb" as kit
    oak=material(#995c38)
    first=kit.shelf(oak,levels:4)
    first.location.x=-55cm
    variant(first,at:(55cm,0,0),name:"Second")
}
component lighting {
    light((-2,-2,4),350,type:"AREA",size:3,target:(0,0,50cm))
    camera((2,-4,2),target:(0,0,50cm),lens:55)
}
```

```sh
asdblend api parts.asdb
asdblend check set.asdb
asdblend run set.asdb --threads 1 --output shelves.blend
asdblend inspect shelves.blend --object Board --fields bounds --json
asdblend preview shelves.blend --size 96 -o shelves.png
```

The first board should be 0.90 × 0.32 × 0.02 m. To test a revision, run `asdblend watch set.asdb --start --stop --threads 1 --explain --json` in a fresh session. After the first build, change the width default in `parts.asdb` to 80cm. Confirm that `storage` rebuilds and `lighting` stays unchanged. Stop this watcher with Ctrl-C.

## Decide what to share

- Call the function again for different dimensions. Use `variant` for matching geometry. Pass `linked:False` if a copy needs independent mesh edits.
- Each module has its own names and runs once on first use per build. Put object creation in functions. Pass shared materials explicitly. For data owned by another component, declare the [component dependency](live.md) and reacquire it by name.
- Keep component declarations in the entry. Place `use` inside the consuming component to limit rebuilds. Shared imports, including nested and function-only libraries, cause joint rebuilds. A top-level `use` links all components. Check `--explain --json` on the next edit. Guard a library's standalone demo with `if __name__ == "__main__" { ... }`.
- Resolve paths from the importing file within the entry directory. A symlinked entry uses its real directory. Avoid cycles and symlinks in module paths. Check the entry. Compiled Python embeds .asdb modules and `bundle` includes their sources. External assets and Python imports have [separate requirements](production.md).
