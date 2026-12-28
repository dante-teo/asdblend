# Animation projects

Check `asdblend --help` for `--scene-settings` and `asdblend api hairCurves` first. These features require 0.5.0 or later. From a checkout run `pnpm build` and substitute `./dist/cli.js` for `asdblend`. The working example is `examples/workshop.asdb` with `examples/dial.py`.

## Edit and verify

A mixed program exposes `import asdblend as ab` to Python modules. Call `ab.grid(..., collection=group, reverse=True)` with Python syntax. For a reversed quad the last original corner becomes first, including across the seam. `--no-lib` and pure Python builds omit the library.

Watch tracks transitive local Python imports, retaining previous dependencies through failed and partial builds. Use `--import-root DIR` to include an enclosing project directory or `--no-imports` to skip Python imports. Explicit .asdb modules are still watched. Watch and reload isolate same-named project modules across edits. Read `imports` and `changedImports` on watch events. `exec edit.asdb --reload` refreshes local modules and snapshots before editing. Recreate the worker after changing external packages or registered handlers. Prefer a fresh source copy when experimenting.

```text
subject=lookup("Cube")
keys(subject,"location.x",[(1,0),(2,1)],interpolation:"LINEAR")
fn tip(s,f) { return (f-1,0,0) }
gap=checkContact(subject,tip,[1,1.5,2],tolerance:.1mm)
bounds=checkFraming(subject,[1,1.5,2],margin:1)
motion=checkCamera([1,1.5,2],maxTurn:1deg)
```

Pass `scenes` as names or scene objects. `sampleTimeline` returns snapshots supplied by a callback. `checkTimeline` applies scalar bounds. Contact uses world points or origins. Framing uses evaluated vertices or hair control points and output pixels. Camera checks report cuts and peak changes per frame. Focus tracks evaluated object or bone depth when a target is set. Use `raiseOnFail:False` to examine failures. Sampling re-applies animation, so save any unkeyed overrides first.

```text
cam=lookup("Camera")
keys(cam,"location.x",[(1,0),(2,.1)])
keys(cam.data,"lens",[(1,42),(2,45)])
keys(cam.data,"dof.focus_distance",[(1,5)],slot:cam.data.animation_data.action_slot)
```

Inspect `--camera --fields action,dataAction` before editing a shared action. Select the exact active slot for the owner of the property. Refuse ambiguous bindings. For native hair use `hairCurves` with one radius per point and optional `pointAttributes` and `curveAttributes` mappings. Pass `sizes` for flat XYZ rows.

## Compare and deliver

```sh
asdblend run examples/workshop.asdb --threads 1 --output compass.blend
asdblend preview compass.blend --scenes Tall,Wide --frames 1,6.5,13 --size 96 --scene-settings -o proof.png --json
asdblend render compass.blend --scene Wide --frames 1,7 --size 64 --output wide
asdblend render compass.blend --scene Wide --frames 1:13 --size 64 --output wide --resume --json
```

`--scenes`, `--views` and `--sizes` pair by position. Use `--size native` to preserve each scene's dimensions. Choose `--scene-settings` to keep the engine, denoising and compositor. Disable secondary compositor File Output nodes first. The review and render commands temporarily select still image output for video and multilayer EXR scenes and bypass the sequencer. Compare with `--reference 'refs/{scene}-{frame}.png'` or a live `--before LABEL`. For numbered batch files use `--reference 'wide/{frame:04d}.png'`. Read each view's dimensions and differences. Keep sheets small.

Use a separate empty folder per render setup. `--fps 60` retimes from scene start through Blender time remapping. Select integer output frames. Keep the manifest and hidden receipts. `--resume` verifies existing frames. A `PAUSE` file stops the job between frames. Remove it to continue. `--repair` requires `--resume` and keeps damaged managed files as backups. Repair requires an intact ownership hard link and only applies to damage in place. Preserve replaced or unverifiable files elsewhere before resuming. Use only one writer per directory. Change `--revision` and use a new directory for changes outside tracked assets. In-memory `renderBatch` calls require a revision for the current scene state.
