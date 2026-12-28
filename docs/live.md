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

## Watch a source file

From the checkout, try the [courier](../examples/courier.asdb). Use a fresh PNG prefix and a trusted file. Run the first command in one terminal and the others in a second terminal in the same working directory.

```sh
asdblend watch examples/courier.asdb --session finch --start --explain \
  --preview view.png --views Front,Quarter --size 96x96 --samples 2

asdblend inspect --session finch --changed --json
asdblend inspect --session finch --object Finch --fields clips,bones --frame 8
asdblend session save candidate.blend --session finch
```

The first build writes `view.png`. Try changing the hair taper in the hair component. A successful second build writes `view-0002.png`. Press Ctrl-C to end the watcher. The session stays available until you run `asdblend session stop --session finch`. Use `--stop` with `--start` for a disposable session. Omit both to attach to an existing worker.

- The watcher reads the entry, its .asdb dependencies and tracked Python source every 120 ms and waits for two identical reads. It coalesces intermediate saves and handles editor replacements. Watch events list Python files in `imports` and `changedImports`. DSL dependencies contribute directly to component digests. Components that import the same module directly or indirectly rebuild together. The default scope is the entry directory. Use `--import-root DIR` for an enclosing project or `--no-imports` to skip Python imports. Explicit .asdb modules are still watched. See [DSL modules](production.md#reuse-asdb-files) and [local module refresh](production.md#iterate-on-imported-code).
- Each stable change counts as a revision, including errors. `--json` writes one JSON object per event. Failed revisions go to stderr. A compile error leaves the scene alone. An execution or preview error restores the pre-edit scene. Fix the file and save again. Existing images and symlinks are never overwritten.
- Plain scripts restart from the scene captured at watch startup. This prevents accumulating another copy of every object on each save. Component builds refresh the selected graph on attachment or Python import changes, then reuse clean blocks on entry-only edits. Removing or renaming a block resets to the starting scene before applying the remaining file. Data already in that starting scene remains subject to ordinary component ownership rules.
- A manual `exec`, rollback or another watcher invalidates this watcher's ability to restore a snapshot. It exits on its next write or cleanup. Inspection, checkpoints, comparison and saving a copy can run alongside it. Atomic recovery covers Blender scene data. Effects of trusted Python outside the scene persist.
- Add `--explain` to `watch` or `exec` for per-component status and reasons, including requested blocks, missing data, changed inputs and rebuilt prerequisites. Built components also report the number of newly owned IDs and milliseconds spent in the builder and view layer update. Snapshot creation, inspection and rendering are excluded. With `--component`, a kept or skipped block can still have pending edits.

### Read a watch change report

The first revision compares against the opening scene. Each successful save after that compares against the scene visible just before the revision. Both the revision’s `changed` field and `inspect --changed` include objects removed when the watcher resets to the opening scene.

For example, save each version of a plain script in a fresh session and wait for the revision to finish before saving again.

| Script | Added | Removed | Modified |
| --- | --- | --- | --- |
| `box(1,1,1)` | `Box` | — | — |
| `box(3,1,1)` | — | — | `Box` |
| `sphere()` | `Sphere` | `Box` | — |

A compile error leaves the previous report available. When execution or preview fails and the worker restores the pre-edit snapshot, the scene returns to its previous state and the report clears. Keep the successful revision events if you need a history.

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

A session preserves the Blender scene and Python import cache. Each exec gets fresh script variables and puts its source directory first on the import path. Reacquire objects by name. Use `exec --reload` to refresh local Python sources with automatic recovery. Restart to change the runtime or external packages. Plain exec leaves any partial changes on error. Use `--atomic` for a temporary pre-edit snapshot restored on Python errors. Component replacement has its own safety snapshot. Reopening a copy invalidates existing Python references and can change Blender's project path. External writes, add-ons, Python module state, changes to files referenced from a .blend and crashes are outside this recovery mechanism. Keep originals and durable copies.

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
| Where are the posed joints? | `inspect --object Finch --frame 8 --fields bones` |
| Which slots animate a camera and its optics? | `inspect --camera --fields action,dataAction` |
| Which NLA clips are scheduled? | `inspect --object Finch --fields clips` |
| How many direct placements does this batch have? | `inspect --object Pylons --fields instanceCount,dependencies` |
| Which components exist? | `inspect --components` |

Use comma-separated field names. Object fields include `name`, `type`, `collections`, `parent`, `children`, `local`, `origin`, `matrixWorld`, `bounds`, `viewport`, `hideRender`, `materials`, `modifiers`, `constraints`, `data`, `dataObjects`, `animation`, `dataAnimation`, `action`, `dataAction`, `keys`, `custom`, `parameters`, `dependencies`, `bones`, `clips`, `instanceCount` and camera `lens`. Bones include evaluated head and tail positions in world space. Clips list top-level NLA Action strips. Instance counts include only direct placements. For example, three placements of a two-object batch count as three, excluding the six nested objects. The CLI skips costly geometry scans when bounds are omitted. Parameters include transform, simple public custom properties, shape keys, modifier controls and editable shader input values. Dependencies cover direct parenting, object pointers on modifiers and constraints, Geometry Nodes object inputs and camera focus.

Change reports combine snapshots of common object fields with Blender update notifications. They describe added, removed and modified names since the start of the last exec. See [watch change reports](#read-a-watch-change-report) for resets and recovery. Both `exec` and `watch` return at most 20 names per category and sets `truncated` and `changeCounts` for larger edits. Use `inspect --changed` for the full list or add `--find "Eye*"` to filter changed names. Rollback clears the report. Dependency updates can include related objects, and Python changes that do not notify Blender may be missed.

Pixel coordinates start at the top left of the full frame. A point query casts through the pixel center. Region queries test a regular grid of up to 32 by 32 pixel centers and report sample counts by first hit. A very thin object may fall between samples. Rays use evaluated viewport surfaces and skip objects marked hidden from rendering or camera rays. Shader transparency, reflections, render-only modifiers and collection overrides can change what appears in the image. Use the same camera, size and frame for inspection and review. Add crop offsets to coordinates measured within a crop.

## Check an animated property

Omit `--frame` to inspect an unkeyed edit. Use `--frame N` to evaluate animation at an integer or fractional time. `--scene NAME` selects a specific scene. Even the current frame number can give a different result if the animation sets the property.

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

Live requests with an explicit scene or frame selection, including `--scenes` and `--frames`, save a temporary project and start a separate single-threaded Blender process. The same applies to `--scene-settings` and to these options on a preview attached to an edit. Budget extra disk space and startup time for large scenes. The process can use saved project data and external assets. Python variables and handlers installed only in the live process stay there.

## Preview and comparison

```sh
asdblend preview thinner.blend --view Front --object Face --size 96x96 --padding 12% -o face.png
asdblend compare thinner.blend --view Front --reference views-front.png --size 96x96 --mode overlay -o overlay.png
```

Supply your own reference for the second command. In a session, omit thinner.blend and use `--before first` for a named checkpoint or `--reference FILE` for an image. A session comparison appends the checkpoint scene temporarily and renders it with a copy of the current evaluated camera. Scene lighting and geometry come from each version. External assets are read from their current paths. For predictable camera matching, use static optics and disable motion blur.

- `--size N` sets the longest edge while preserving scene aspect. Default 256. `--size WxH` sets explicit dimensions. `--size native` uses the effective scene resolution. For [multi-scene sheets](production.md#compare-delivery-views), pair `--scenes` with `--sizes` and use `--frames 1,2:3:0.5` for multiple times. Inspection without a size uses the current render dimensions including percentage.
- `--view NAME` selects a camera. `--views Front,ThreeQuarter --columns 2` creates a contact sheet in row order. Tile sizes can differ after cropping. Smaller tiles are centered.
- `--object NAME` or `--region NAME` crops to projected evaluated geometry and descendants. `--region x,y,w,h` requests a pixel rectangle. `--padding 10%` adds a fraction of the rectangle per edge. A bare number adds pixels. Crops are clipped to the frame and use Blender's render border. Object bounds require all vertices in front of a perspective or orthographic camera. They do not account for occlusion.
- Explicit views take precedence over timeline camera markers. Review restores the bindings after each view.
- Use the same [frame selection](#check-an-animated-property) for pixel queries and renders. Omit scene, frame and scene-settings options on both to work directly in the live scene.
- Quick review defaults to one Cycles CPU sample with denoising and compositing disabled. `--scene-settings` preserves the saved engine, device, samples, denoising and compositor. `--samples N` overrides Cycles samples. Both paths bypass the sequencer, multiview and stamps. The original settings are restored.
- `--mode sheet` combines reference, current, overlay and absolute difference. `side`, `overlay` and `diff` produce individual views. `--opacity` controls the current image fraction, default 0.5. Use an ordinary display-space PNG or JPEG matching the frame aspect or the exact crop size. Full images are sampled at pixel centers using nearest neighbors. A crop and a full render can differ at filtered boundaries.
- For PNGs, JSON includes the PNG path, dimensions, full frame size and each view's scene, time, camera, frame size and crop. The shared `frameSize` is null for mixed sizes. Reference paths may contain `{scene}`, `{camera}`, `{frame}` and `{index}`. Comparisons include mean absolute RGB error, maximum RGBA error and the count of pixels with any channel differing by more than half an 8-bit step. These are display-space differences. A low error alone cannot establish likeness.
- Choose a fresh `-o name.png` for stills or `-o name.mp4` for movies. Standalone commands default to a timestamped filename in the working directory. With `exec` or `watch`, put the path after `--preview`.

### Review a live edit in motion

Use `asdblend preview --movie --frames 1:24 --profile motion --size 96 -o movement.mp4` in an active session. Select one view and consecutive integer frames. Movie requests use a temporary project copy because they evaluate multiple times. A fixed pixel region keeps the crop size constant while the subject moves.

For automatic reviews, add `--preview movement.mp4 --movie --frames 1:24` to `watch`. Revision 2 writes `movement-0002.mp4`. Use PNG comparisons for exact pixel differences. See [movie profiles and audio](cinema.md#review-in-motion).
