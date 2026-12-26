# Live editing and visual review

Use the checkout's `./dist/cli.js` in place of `asdblend` after `pnpm build`. Use trusted scripts. Start from a working directory where the output names below are free.

## A complete edit

The [portrait](../examples/portrait.asdb) uses a weighted cheek mask, a painted point attribute, a noise shader, seeded hair roots and a lofted pedestal. The example assumes Blender's factory scene. It hides the factory Cube and Light in renders.

![Two cameras on the same clay portrait](portrait.png)

```sh
asdblend exec examples/portrait.asdb --start --preview views.png \
  --views Front,ThreeQuarter --size 128x128 --samples 24
asdblend session checkpoint first
asdblend inspect --object Face --fields bounds,keys,materials --json
asdblend inspect --view Front --size 128x128 --at 64,64
asdblend inspect --view Front --size 128x128 --region 40,40,48,32
printf '%s\n' 'lookup("Hair").data.bevel_depth=2cm' | \
  asdblend exec - --atomic --preview thinner.png --before first \
    --view Front --region 18,2,92,62 --size 128x128 --samples 4
asdblend inspect --changed --json
asdblend session save thinner.blend
asdblend session rollback first
asdblend compare --before first --view Front --region 18,2,92,62 \
  --size 128x128 --samples 4 --mode diff -o restored.png --json
asdblend session stop
```

Look at the top row of thinner.png to compare the original and revised hair. The second row shows an overlay and an absolute difference image. Both use the current camera, frame and crop. This example saves the edited copy before rolling back in memory. A rollback leaves the saved file untouched. The last comparison checks the restored scene against the same checkpoint. Both commands use a fixed rectangle around the hair so a change in hair thickness cannot shift the crop.

Compare `changedPixels` and `mae` in the first preview’s view report with `views[0]` in the final JSON. Expect a much smaller difference after rollback. In one Blender 5.3.1 run, 1,927 pixels changed after the edit and 23 after rollback. Treat these counts as an example. Separate renders can differ even when the scene is restored. If an exact property matters, inspect it directly. To try another edit against `first`, insert it before `session stop`.

For an existing project start with `asdblend session start scene.blend`. To run an entire trusted edit and finish in one call use the following command.

```sh
asdblend exec edit.asdb --start --input scene.blend --atomic \
  --preview review.png --size 96 --output candidate.blend --stop
```

## Session commands

| Command | Effect |
| --- | --- |
| `session start [base.blend]` | Start one background Blender with automatic scripts disabled. Default thread count is one. Use `--threads N` or `--blender PATH` at startup. |
| `session status` | Show session name, worker PID, initial input, active scene and checkpoint names. |
| `exec edit.asdb` or `exec -` | Compile a file or stdin and run it on Blender's main thread. Return changed object names plus component status when applicable. |
| `session checkpoint [name]` | Save a temporary project copy under a new label. Omit the name for a numbered label. |
| `session rollback [name]` | Reopen a checkpoint. Omit the name for the latest one. Discard current unsaved scene changes. The checkpoint remains available to `compare --before` after rollback. |
| `session save new.blend` | Save a new project copy. The current project and previous outputs remain in place. |
| `session stop` | End the worker and discard all unsaved changes and session checkpoints. |

Sessions belong to the current working directory, local user and temporary directory. The default name is `default`. Add `--session study` to **each** command to choose another. Names and checkpoint labels accept 1–64 ASCII letters, digits, underscores or hyphens. Keep the same working directory and TMPDIR between calls. Use `--json` for a single machine-readable result. A new start refuses a live session of the same name. Save and stop before upgrading the CLI.

A session preserves the Blender scene and Python import cache. Each exec gets fresh script variables and puts its source directory first on the import path. Reacquire objects by name. Restart to pick up changes to cached imports or the runtime. Plain exec leaves any partial changes on error. Use `--atomic` for a temporary pre-edit snapshot restored on Python errors. Component replacement has its own safety snapshot. Reopening a copy invalidates existing Python references and can change Blender's project path. External writes, add-ons, Python module state, changes to files referenced from a .blend and crashes are outside this recovery mechanism. Keep originals and durable copies.

Combine `exec` with `--start [--input base.blend]`, `--object NAME --fields keys,origin`, `--preview new.png`, `--output new.blend` or `--stop`. They run in that order around the edit. A failed combined command leaves a successfully started session running for inspection. `--object` also crops the preview when used with `--preview`. An existing destination, including a dangling symlink, is refused.

The worker processes requests one at a time. Wait for pending jobs before stopping. Closing a client does not cancel an edit. Session exec returns captured Python stdout and stderr after completion, with up to 32,768 characters per stream. Use `run --stream` for live process logs. Session state and Blender logs live in a private temporary directory. After an unexpected worker exit, check the diagnostic path. A new start preserves a detected stale directory under a unique name. Temporary storage is unsuitable for durable backups.

## Short queries

Omit the file to inspect the live session. Supply a .blend for one-shot inspection. Only `--changed` requires live state.

| Question | Command |
| --- | --- |
| Which objects did the last edit touch? | `inspect --changed` |
| Which materials belong to multiple objects? | `inspect --shared` |
| Which objects reference Face? | `inspect --dependents Face` |
| Which objects does Hair reference? | `inspect --object Hair --fields dependencies` |
| What can I adjust? | `inspect --object Face --fields parameters` |
| Which shapes and materials are assigned? | `inspect --find "Eye*" --fields keys,materials` |
| What lies under a pixel? | `inspect --view Front --size 128x128 --at 64,64` |
| Which objects occupy a rectangle? | `inspect --size 128x128 --region 40,40,48,32` |
| Where are the two eye origins? | `inspect --size 128x128 --landmarks Eye,Eye.001` |
| Which components exist? | `inspect --components` |

Use comma-separated field names. Object fields include `name`, `type`, `collections`, `parent`, `children`, `local`, `origin`, `matrixWorld`, `bounds`, `viewport`, `hideRender`, `materials`, `modifiers`, `constraints`, `data`, `dataObjects`, `animation`, `dataAnimation`, `keys`, `custom`, `parameters`, `dependencies` and camera `lens`. The CLI skips costly geometry scans when bounds are omitted. Parameters include transform, simple public custom properties, shape keys, modifier controls and editable shader input values. Dependencies cover direct parenting, object pointers on modifiers and constraints, Geometry Nodes object inputs and camera focus.

Change reports combine snapshots of common object fields with Blender update notifications. They describe added, removed and modified names since the start of the last exec. Exec returns at most 20 names per category and sets `truncated` and `changeCounts` for larger edits. Use `inspect --changed` for the full list or add `--find "Eye*"` to filter changed names. Rollback clears the report. Dependency updates can include related objects, and Python changes that do not notify Blender may be missed.

Pixel coordinates start at the top left of the full frame. A point query casts through the pixel center. Region queries test a regular grid of up to 32 by 32 pixel centers and report sample counts by first hit. A very thin object may fall between samples. Rays use evaluated viewport surfaces and skip objects marked hidden from rendering or camera rays. Shader transparency, reflections, render-only modifiers and collection overrides can change what appears in the image. Use the same camera, size and frame for inspection and review. Add crop offsets to coordinates measured within a crop.

## Check an animated property

Omit `--frame` to inspect an unkeyed edit. Use `--frame N` to evaluate the animation at a particular frame. Even the current frame number can give a different result if the animation sets the property.

Use a working directory with no active default session. This example keys the Cube’s X position at 0 and 3, then sets it to 7 without adding a key.

```sh
asdblend session start
asdblend exec - <<'ASDB'
o=lookup("Cube")
keys(o,"location.x",[(1,0),(10,3)])
o.location.x=7
ASDB
asdblend inspect --object Cube --fields origin --json
asdblend inspect --object Cube --fields origin --frame 10 --json
asdblend inspect --object Cube --fields origin --json
asdblend session stop
```

Read `object.origin` in each response. The X values should be **7, 3, 7**. The middle query evaluates the keyed pose in a temporary copy. The final query confirms that the live edit survived.

Live `inspect`, `preview` and `compare` requests with `--frame` save a temporary project and start a separate single-threaded Blender process. Budget extra disk space and startup time for large scenes. The process can use saved project data and external assets. Python variables and handlers installed only in the live process stay there.

## Preview and comparison

```sh
asdblend preview thinner.blend --view Front --object Face --size 96x96 --padding 12% -o face.png
asdblend compare thinner.blend --view Front --reference views-front.png --size 96x96 --mode overlay -o overlay.png
```

Supply your own reference for the second command. In a session, omit thinner.blend and use `--before first` for a named checkpoint or `--reference FILE` for an image. A session comparison appends the checkpoint scene temporarily and renders it with a copy of the current evaluated camera. Scene lighting and geometry come from each version. External assets are read from their current paths. For predictable camera matching, use static optics and disable motion blur.

- `--size N` sets the longest edge while preserving scene aspect. Default 256. `--size WxH` sets explicit dimensions. Inspection without a size uses the current render dimensions including percentage.
- `--view NAME` selects a camera. `--views Front,ThreeQuarter --columns 2` creates a contact sheet in row order. Tile sizes can differ after cropping. Smaller tiles are centered.
- `--object NAME` or `--region NAME` crops to projected evaluated geometry and descendants. `--region x,y,w,h` requests a pixel rectangle. `--padding 10%` adds a fraction of the rectangle per edge. A bare number adds pixels. Crops are clipped to the frame and use Blender's render border. Object bounds require all vertices in front of a perspective or orthographic camera. They do not account for occlusion.
- Explicit views take precedence over timeline camera markers. Review restores the bindings after each view.
- Use the same [frame selection](#check-an-animated-property) for pixel queries and renders. Omit `--frame` on both to work in the live scene.
- `--samples N` sets Cycles CPU samples, default one. Review temporarily disables denoising, compositing, sequencer, multiview and stamps. It restores scene settings afterwards. Use regular render for final-quality output.
- `--mode sheet` combines reference, current, overlay and absolute difference. `side`, `overlay` and `diff` produce individual views. `--opacity` controls the current image fraction, default 0.5. Use an ordinary display-space PNG or JPEG matching the frame aspect or the exact crop size. Full images are sampled at pixel centers using nearest neighbors. A crop and a full render can differ at filtered boundaries.
- JSON includes the PNG path, dimensions, full frame size and each view's camera and crop. Comparisons include mean absolute RGB error, maximum RGBA error and the count of pixels with any channel differing by more than half an 8-bit step. These are display-space differences. A low error alone cannot establish likeness.
- Choose a fresh `--output name.png` or `-o name.png`. If omitted, the standalone commands use a timestamped PNG in the working directory. Exec takes the path directly after `--preview`.
