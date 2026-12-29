# Profile a saved scene

Use `profile` to find dense geometry, check static bake candidates and decide what to measure. Run `asdblend --help` to check for `profile file.blend`. If your installed version lacks it, run `pnpm build` in this checkout and use the absolute path to `dist/cli.js` in place of `asdblend`.

```sh
asdblend profile office.blend
asdblend profile office.blend --scene Scene --frame 12 --json
asdblend profile office.blend --scene Scene --frame 12 --benchmark hair --output density.png
```

The default scan opens the file in a one-shot Blender process. It needs no camera and renders nothing. Text shows the five largest native hair objects by control points and five largest meshes by triangles. JSON includes all rows, names by mobility, static candidates and exclusions. Replace `Scene` with the exact scene name for a multi-scene project.

## Try it in a fresh directory

Save this as `fixture.asdb`. It uses Blender’s startup cube as a desk and places a small brush beside a notebook. The brush uses native curves so you can test the density comparison without external assets.

```asdb
desk=lookup("Cube")
desk.name="Desk"
desk.scale=(1,.6,.1)
book=group("Notebook",(-.4,0,.1))
box(.6,.4,.03,parent:book,name:"Pages",at:(0,0,.015))
box(.8,.05,1.6,name:"Door",at:(2,1,.8))
camera((0,-3,1.6),target:(0,0,.2))
py {
    paths=[[(.22+i*.012,0,.1),(.22+i*.012,0,.45)] for i in range(32)]
    hairCurves(paths,radius=.005,name="Brush")
}
```

```sh
asdblend run fixture.asdb --threads 1 --output office.blend
asdblend profile office.blend
asdblend profile office.blend --benchmark hair --output density.png --json
```

Look for 32 fibers and 64 points under `Brush`. The three tiles in `density.png` should correspond to 32, 16 and 8 fibers. This fixture checks the counts and the comparison workflow. Its render times are too short to predict production savings.

## Read the counts

- Geometry counts authored data once per scene object, including shared data once per user. It skips objects with their own `hide_render` flag. Mesh counts precede modifiers. Hair means native `CURVES`, including non-hair uses of that type. Legacy splines, particle hair, generated strands and collection instances aren't expanded.
- A render-disabled object may still be needed as a dependency. The scan doesn't resolve collection visibility, camera occlusion, strand overlap or lighting contributions.
- Material names with numeric suffixes are leads for inspection. Compare shaders before sharing data. Images over 4096 pixels on either side are reported from material nodes, including nested groups and disconnected nodes. A close-up may need that resolution.

## Measure a density change

`--benchmark hair` needs a scene camera and editable native curve objects with at least four fibers each. The profiler suggests this comparison only when a camera and eligible curves are present. All eligible objects are tested together. The worker keeps every second or fourth curve in stored order on temporary data copies. Counts round up per object. Shared data stays shared among targets. Ordered grooms can show banding. Review the intended shot before changing source assets.

The worker warms up once, then renders 100%, 50%, 25%, 25%, 50%, 100% at the same frame and camera with Cycles CPU, one thread, one sample (ignoring view-layer sample overrides), denoising off and a 128 px long edge. The preview bypasses the compositor and sequencer. Optionally pass `--output` with a new PNG path to keep a contact sheet. Left to right, it shows the first measured render at 100%, 50% and 25%. Temporary PNGs are discarded. The input is never saved.

Check `benchmark.objects` before interpreting results. The geometry totals include non-editable linked grooms and short grooms that the benchmark leaves unchanged. Each row of `benchmark.results` describes only the targets.

| Field | Meaning |
| --- | --- |
| `density`, `fibers` | Requested percentage and actual number of retained fibers across targets. |
| `runs`, `seconds` | Two wall times and their mean in seconds. Timing includes rendering and PNG writing, and excludes curve copying. |
| `savedPercent` | Percentage reduction in mean time against the 100% run. Negative values mean slower renders. |
| `mae` | Mean absolute difference across display RGBA channels on a 0–1 scale, comparing the first image at this density with the first full-density image. |

If the difference between the two runs is as large as the claimed saving, repeat the comparison. Inspect the sheet for missing detail even when `mae` is small. To verify a promising result, make the change in a separate project copy and [compare matched delivery views](production.md#compare-delivery-views). The benchmark discards the reduced curves.

## Keep movable props out of a static bake

Save this as `classify.asdb`. For another scene, use `asdblend inspect office.blend --find '*' --json` to check object names first.

```asdb
mobility(lookup("Desk"),"STATIC")
mobility(lookup("Notebook"),"MOVABLE")
mobility(lookup("Door"),"DYNAMIC")
targets=staticMeshes()
py {
    print([o.name for o in targets])
}
```

```sh
asdblend run classify.asdb --threads 1 --input office.blend --output tagged.blend
asdblend profile tagged.blend --json
```

For the fixture, `staticMeshes` contains only `Desk`. Look for both `Notebook` and `Pages` under `mobility.MOVABLE`, and `Door` under `mobility.DYNAMIC`. The report groups objects by effective role. A static tag alone does not guarantee inclusion in `staticMeshes`.

The tag lives on the Object as `asdblend_mobility`. Read the effective role with `mobility(obj)`. DYNAMIC takes precedence over MOVABLE, and both protect all descendants. STATIC applies only to that object. Untagged props under a static desk stay unclassified.

Pass the returned mesh list to your bake script. It excludes objects disabled with `hide_render` and checks the object and ancestors for animation on objects, data or shape keys, constraints, rigid bodies and common deformation, simulation or node modifiers. Wave and Build modifiers block a mesh even without keyframes. See `blockedStatic` for motion sources. This conservative filter can miss external dependencies and shader animation. Inspect candidates and bake on independent mesh and material copies. The helper leaves selection, object identity and parenting intact. It doesn't change what a separate script chooses to merge or bake.
