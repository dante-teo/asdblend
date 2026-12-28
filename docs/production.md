# Multi-scene animation and delivery

The [compass example](../examples/workshop.asdb) uses one set of objects in two linked scenes. Its [Python module](../examples/dial.py) builds the dial. Use asdblend 0.5.0 or later. From a checkout, run `pnpm install` and `pnpm build` and substitute `./dist/cli.js` for `asdblend`. With Homebrew, start in a fresh working directory and copy the examples with `cp -R "$(brew --prefix dante-teo/tap/asdblend)/libexec/examples" ./examples`. Install Blender separately. Work with trusted code and fresh output paths.

![Three compass positions in the Tall and Wide scenes](workshop.png)

## Reuse .asdb files

With asdblend 0.9.0 or later, [studio.asdb](../examples/studio.asdb) uses [office.asdb](../examples/office.asdb) and [chair.asdb](../examples/chair.asdb) directly. Each also runs as a standalone design. Inspect public top-level `fn` signatures without executing the library, then run the composition.

```sh
./dist/cli.js api examples/chair.asdb --json
./dist/cli.js check examples/studio.asdb
./dist/cli.js watch examples/studio.asdb --start --stop --threads 1 --explain --json
```

In a copy of the examples, change the wheel radius in `chair.asdb`. On the next successful revision, `seats` should rebuild while `desks` and `stage` stay intact. Stop the example with Ctrl-C.

For a smaller entry beside `chair.asdb`, supply your own fabric and wheel count.

```asdb
use "chair.asdb" as seats
fabric=material(#3e7d72)
guest=seats.chair(fabric,spokes:6,tilt:-6deg)
```

- Paths are literal, relative to the importing file. Use forward slashes. Keep all .asdb modules within the entry directory. A symlinked entry resolves from its real directory. Cycles and symlinks in module paths are rejected. `exec -` uses the current directory. Python's `--import-root` applies separately.
- Each module has its own names and the standard helpers. Pass scene objects and parameters explicitly. Top-level code runs once per execution on first use. Multiple aliases share that instance. Guard demo setup with `if __name__ == "__main__" { ... }`. In a module, `__file__` and `__name__` are its path relative to the entry directory. This is trusted Blender code.
- Define components in the entry. Use a library inside the component that needs it. A module change invalidates its consumers and their dependents. Top-level uses belong to the shared prelude and affect all components. Components importing the same module directly or indirectly rebuild together, even for a targeted edit or a function-only library. This preserves the identity of materials created on first use. Keep independent libraries separate for smaller rebuilds. Declare dependencies and use lookup for data passed between components.
- `check` follows all literal uses, including those inside functions. `compile` embeds the compiled .asdb dependencies in one Python file. Ordinary Python imports and external assets still need their own files. `bundle` includes and verifies module sources. `use` needs the standard runtime. Pure Python-only scripts remain independent.
- `api file.asdb` lists public top-level DSL functions and defaults in source order. JSON adds declaration lines. It skips underscore-prefixed functions, nested functions, Python blocks and imported names. It does not execute the file or validate dependencies. Run `check` for syntax validation.

## Iterate on imported code

```sh
mkdir compass-src
cp examples/workshop.asdb examples/dial.py compass-src/
asdblend watch compass-src/workshop.asdb --start --threads 1 --session dial \
  --preview test.png --scenes Tall,Wide --frames 1,7,13 --size 96 --json
```

Wait for `test.png`, then change `BRASS` in `compass-src/dial.py` and save it. The next revision runs the entry again and writes `test-0002.png`. Inspect the event's `imports` and `changedImports` paths. In a second terminal in the same working directory, run `asdblend session save draft.blend --session dial`. Stop watch with Ctrl-C, then run `asdblend session stop --session dial`. To repeat a manual edit with fresh imports, use `asdblend exec edit.asdb --reload` in a running session. This includes an atomic recovery snapshot.

- Watch reads local Python source on every revision. It recognizes transitive package imports, same-size saves, deleted sources, missing modules and syntax errors. Fixing an imported file alone can recover the build. Ordinary `exec` keeps Python's module cache. Watch and `exec --reload` temporarily set aside conflicting cached project modules and their package children. Avoid naming project modules after Blender or standard library modules.
- The default root is the entry directory. For `shots/main.asdb` importing `shared/look.py`, pass `--import-root .` from the project root. The directory must contain the entry. It follows the entry directory on the import path. This flag implies `--reload` on `exec`. Use `watch --no-imports` to ignore Python imports. Explicit .asdb dependencies still participate in compilation and watching.
- A watcher refreshes selected components on attachment and after imported source changes. Entry-only revisions still reuse clean components. If a build fails or reuses a component, the worker keeps watching its previous imports until a complete rebuild. `--explain` distinguishes import refreshes from source edits.
- The watcher tracks imported local `.py` files. External packages, native extensions, subprocesses, image data, arbitrary file reads and persistent callbacks need separate handling. Restart after changes to those dependencies or code registering global handlers. Rollback restores scene data. Python side effects outside Blender can persist.

## Share helpers with ordinary Python

Inside a mixed program, `import asdblend as ab` exposes the same documented functions and constants as the DSL. No pip package is required. Use ordinary Python keywords inside modules. `run` and live commands add the entry directory to Python's search path. With a compiled script and direct Blender invocation, put sibling modules on that path yourself. A file containing only `py` blocks and a `--no-lib` build both omit helper injection.

```text
py {
    import bpy, asdblend as ab
    case = bpy.data.collections.new("Inlay")
    bpy.context.scene.collection.children.link(case)
    def sample(u, v):
        return (u, v, u*v)
}
face=ab.grid(3,2,sample,reverse:True,collection:case)
smooth(face)
py { assert tuple(face.data.polygons[0].vertices)==(3,4,1,0) }
```

`collection` accepts an editable collection or its exact name. It links directly, without a temporary link to the active collection. Omit it for the current collection. Operator-based primitives, cameras and lights require a visible collection in the current view layer. They restore the previous layer after linking. See `asdblend api --search collection` for supported signatures. `grid` normally emits `(a,b,b+n,a+n)` with row width `n`. `reverse:True` emits `(a+n,b+n,b,a)` even at a wrapped seam. The first corner matters when Blender triangulates a curved quad.

## Write native hair

```text
py {
    tips = {"Regrowth": [1, .5, 0, 1, 0]}
    strands_data = {"Tint": [.3, .8]}
}
locks=hairCurves([[(0,0,0),(0,0,.1),(.02,0,.2)],[(.1,0,0),(.1,0,.12)]],radius:[.005,.003,0,.004,0],pointAttributes:tips,curveAttributes:strands_data)
py { assert locks.type == "CURVES" and len(locks.data.curves)==2 }
```

For a large groom, pass a contiguous N×3 array and `sizes` with one integer length per strand. Lengths must sum to N and each must be at least two. Use one scalar radius or N nonnegative radii in local Blender units. Each attribute holds a float, XYZ or RGBA value per point or curve, in input order. The default spline type is `CATMULL_ROM`. Pass `splineType:"POLY"` for straight segments. Hair bounds measure control points, excluding thickness and interpolation overshoot. Use `strands` for beveled curve objects.

## Check the whole shot

```text
cube=lookup("Cube")
keys(cube,"location.x",[(1,0),(2,1)],interpolation:"LINEAR")
fn tip(s,f) { return (f-1,0,0) }
gap=checkContact(cube,tip,[1,1.5,2],tolerance:.01mm)
framing=checkFraming(cube,[1,1.5,2],margin:2)
travel=checkCamera([1,1.5,2],maxTurn:2deg)
py { assert gap["samples"]==3 and gap["passed"] }
```

Pass `scenes:[s,wide]` or a list of distinct scene names. `sampleTimeline(frames, sample)` runs `sample(scene, frame)` in the correct dependency graph. Return copied values to capture a snapshot. The helpers restore frames, subframes, scene cameras and the active scene even on failure. Evaluating a frame re-applies animation. Save unkeyed overrides first or check a copy.

- `checkTimeline` compares finite scalar measurements to inclusive `minimum` and/or `maximum`. Use `raiseOnFail:False` to see `samples`, `minimum`, `maximum`, `failures` and `worst` including the scene and frame. Invalid inputs still raise errors.
- `checkContact` measures world-space separation in Blender units. Each endpoint may be an object, name, XYZ point or callback returning one of these. Object origins are used.
- `checkFraming` measures the closest screen edge in effective output pixels. A negative margin means clipping. Geometry crossing the camera plane raises an error. Inspect occlusion and outlines in a render.
- `checkCamera` requires increasing times. It reports observed camera cuts and the largest changes per frame in translation, orientation (radians), focal length (mm) and DOF focus distance (Blender units). For a focus object, the check measures depth along the camera axis using its evaluated origin or the selected pose bone’s head. Without a focus object it reads the manual focus distance. Cuts fail the check. Thresholds apply to the sampled intervals. Use a finer step around fast motion.

## Select a shared action slot

```text
cam=lookup("Camera")
keys(cam,"location.x",[(1,0),(13,.1)])
keys(cam.data,"lens",[(1,50),(13,55)])
optics=cam.data.animation_data.action_slot
keys(cam.data,"lens",[(7,52)],slot:optics)
n=clearKeys(cam.data,"lens",7,7,slot:optics.identifier)
py { assert n==1 }
```

Inspect with `asdblend inspect compass.blend --scene Tall --camera --fields action,dataAction --json`. Use the owner of the property, such as `cam.data` for optics. By default, shared actions are refused. Supply the owner's active slot or exact slot identifier for a deliberate edit. It must be uniquely bound to that owner. A second binding to the same action on that owner, extra layers or strips, or NLA tweak mode still blocks the edit. Shared camera data affects every object using it.

## Compare delivery views

```sh
asdblend run examples/workshop.asdb --threads 1 --output compass.blend
asdblend preview compass.blend --scenes Tall,Wide --frames 1,6.5,13 \
  --scene-settings --size native --output both.png --json
asdblend inspect compass.blend --scene Wide --frame 6.5 --object Pointer --fields origin
asdblend preview compass.blend --scene Tall --frame 7 --scene-settings --size native -o Tall-7.png
asdblend preview compass.blend --scene Wide --frame 7 --scene-settings --size native -o Wide-7.png
asdblend compare compass.blend --scenes Tall,Wide --frames 7 --scene-settings \
  --size native --reference '{scene}-{frame}.png' --mode side --output check.png --json
```

`--scenes`, `--views` and `--sizes` pair entries in order. A single value is reused. For example, `--scenes Tall,Wide --views Top,Oblique --sizes 64x96,96x64`. Omit view names for the active camera at each time. Review renders all requested frames of the first view before the next. `--frames 1,3:5:0.5` selects 1, 3, 3.5, 4, 4.5 and 5. Endpoints on the step are inclusive. A single `--frame` also accepts fractions. Use `--columns` to arrange the sheet.

A reference path may contain `{scene}`, `{camera}`, `{frame}` and the one-based tile `{index}`. For a numbered batch use `--reference 'wide/{frame:04d}.png'`. Padded frame placeholders require integer times. Use `--before LABEL` for a live checkpoint. JSON describes each tile's scene, camera, frame, full dimensions and crop, plus mean absolute RGB error, maximum RGBA error and changed pixel count for comparisons. The shared `frameSize` is null when sizes differ. Compare small matched renders before attempting a long sequence. A sheet holds all its tiles in memory.

Fast review defaults to one Cycles CPU sample and a 256-pixel long edge. `--scene-settings` keeps the scene's engine, device, sample count, denoising, motion blur and compositor. `--size native` independently requests the effective scene resolution. Override Cycles samples with `--samples`. Both review and batch render single camera PNGs, temporarily switching video or multilayer EXR output to still images and restoring the output settings afterward. They bypass sequencer, multiview and stamps. Active compositor File Output nodes block scene-settings renders to protect other destinations. For motion blur comparisons, use matching rendered references. The checkpoint camera is a static copy of the evaluated pose.

## Compare a rebuild with a saved project

Use `compass.blend` from the previous section as the reference. Build the candidate from the source copy you edited under watch. For a baseline check, copy the two example files without editing them.

```sh
asdblend run compass-src/workshop.asdb --threads 1 --output candidate.blend
asdblend render compass.blend --scene Wide --frames 1,7,13 --size 96 \
  --samples 2 --depth 8 --output reference-wide
asdblend compare candidate.blend --scene Wide --frames 1,7,13 --size 96 \
  --samples 2 --scene-settings --reference 'reference-wide/{frame:04d}.png' \
  --mode diff --columns 3 --output changes.png --json
```

The reference uses 8-bit PNGs to match review output. Quote the template so the shell passes it through unchanged. Each tile in `changes.png` shows the absolute difference for one frame. In the JSON, check `views[].reference` and `views[].frame` before interpreting `changedPixels`, `mae` and `maxError`. Identical pixels give a black tile and three zeroes. A successful command means the comparison ran. It does not enforce a tolerance.

Repeat for the other scene with fresh paths. Sample camera cuts, contact points and the final hold. A match at these frames only covers the sampled views and resolution.

## Resume a frame sequence

```sh
asdblend render compass.blend --scene Wide --size 96 --samples 2 --depth 16 \
  --frames 1,7 --output wide
asdblend render compass.blend --scene Wide --size 96 --samples 2 --depth 16 \
  --frames 1:13:3 --output wide --resume --json
```

`render` starts from a saved project and an empty or new directory. Each job uses one scene and its active camera, unless you pass `--view`. Select distinct integer output numbers. The first command writes `0001.png` and `0007.png`. The second verifies both and renders 4, 10 and 13. The default is 16-bit PNG at native resolution. Choose `--depth 8` for smaller proofs. Render progress goes to stderr unless `--json` is set.

Use `--fps 60` for a 60 Hz sequence. The CLI takes a positive integer rate. At 30 source fps starting at frame 1, output 128 evaluates source time 64.5. Blender time remapping also changes the shutter interval. Existing scene remapping is composed with the rate change. The ratio must fit Blender's integer time mapping, with numerator and denominator from 1 to 900. The scene fps itself stays unchanged. Select the desired output range yourself. This command writes PNGs. From 0.8.0, use [handoff](reliability.md#reuse-verified-renders) to assemble a movie, combine compatible batches or preserve approved audio. Use `--sample-overrides 1:3=4,60=12` to change Cycles samples for selected output numbers. Repeat the full override plan on resume.

The review commands take **source times**. The batch renderer takes **output frame numbers**. For example, to inspect the pose at output 128 in the 30-to-60 fps example, use `inspect --frame 64.5`. To check motion blur, compare actual renders at the same delivery rate. A fractional preview alone uses the original shutter interval.

### Resume from a script

Use `renderBatch` when the scene exists in memory. This example runs in Blender’s factory scene. The second call checks the first frame and adds the second. Keep the same revision only while the scene and its inputs are unchanged.

```text
py { import bpy }
bpy.context.scene.render.engine=cycles
first=renderBatch("script-proof",[1],"draft-1",size:(32,18),samples:1)
nextJob=renderBatch("script-proof",[1,2],"draft-1",size:(32,18),samples:1,resume:True)
py { assert nextJob["skipped"] == [1] and nextJob["rendered"] == [2] }
```

### Recover a batch

Keep `asdblend.json`, the hidden `.frames-…` directory and the numbered PNGs together. Use one writer per batch on a filesystem that supports hard links. Keep inputs stable throughout rendering.

| What you see | What to do |
| --- | --- |
| Render interrupted or more frames needed | Repeat the command with `--resume`. You can change the frame selection. The job checks all selected destinations before rendering. |
| `paused: true` | Remove the `PAUSE` file and resume. Create that file during a job to stop between frames. |
| `Unverified frame` | Inspect the file. For damage in place, use `--resume --repair`. The original is kept as `.damaged-…`. A replacement file or a frame without an ownership link must be preserved elsewhere before resuming. |
| `Unsafe frame destination` or a file appeared during rendering | Check for a symlink, directory or competing writer. Resolve the collision before retrying. |
| `Render inputs or settings changed` | Start in a new directory. The manifest records Blender build, project and discoverable file hashes, revision, scene, framing and render settings. |

Intact frames from older batches or copies that lost their hard links still resume by checksum. Repair also checks that the hidden ownership link points to the same file. This link shares the frame’s storage and retains it after deletion of the numbered path until regeneration or removal of the batch directory.

For drivers, image sequences, simulation caches or other dependencies Blender cannot enumerate, change `--revision` and use a fresh directory whenever the inputs change. In memory, `renderBatch` requires an explicit revision for each scene state.

Both batch interfaces report `rendered`, `skipped`, `backups`, `paused` and `output`. In Python, the optional `progress(number, sourceFrame, path)` callback runs before each render. An exception stops the job and restores the active scene, frame and temporary render settings.
