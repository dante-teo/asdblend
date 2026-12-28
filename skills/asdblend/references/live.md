# Live Blender editing

Use `asdblend --version` and `--help`. These commands require 0.3. Run from the same project directory. Add `--session NAME` consistently to isolate a second session.

```sh
asdblend session start base.blend
asdblend inspect --object Face --fields origin,bounds,materials,keys
asdblend session checkpoint face-v1
asdblend exec adjust.asdb --atomic --preview test.png --object Face --padding 15% --size 96
asdblend compare --before face-v1 --object Face --size 96 --output comparison.png
asdblend inspect --changed --json
asdblend session save candidate.blend
asdblend session stop
```

Use `session rollback face-v1` to restore the scene. You can still compare against that checkpoint after rollback. Checkpoints are temporary and disappear on stop. Failed plain exec can leave partial edits. Atomic mode takes a project copy for error recovery. Python side effects and files cannot be undone. Reacquire objects by name on every exec. For one call use `exec edit.asdb --start --input base.blend --output new.blend --stop`. For one line pipe DSL into `exec -`. A failed combined call leaves the session running if it started successfully.

Omit `--frame` for fast current-frame queries. Explicit frame queries run on a temporary project copy in a separate Blender process to preserve unkeyed edits. Even at the current frame, evaluating a key can yield a different value from the live edit.

`preview --views Front,Side --columns 2` builds a contact sheet. Explicit views override timeline camera markers during review. `compare --reference photo.png` expects matching framing. By default the top row shows the reference and current view, the bottom row the overlay and absolute difference. Use `--mode diff` for a single difference image. Keep camera, frame, crop and samples fixed across revisions. Small pixel differences can remain after rollback. Verify exact values with inspect. Use fresh filenames. Query `inspect --size 96 --at 40,22` in the full image with the same size and camera. Coordinates start at top left. For a crop add its reported X and Y offsets. Use `--landmarks Eye.L,Eye.R` for object origin projection, `--shared` for shared materials, `--region x,y,w,h` for sampled hits in a rectangle and `--dependents Face` for object references.

For procedural projects put constants, imports and functions first, then top-level `component head { ... }` and `component hair(head) { ... }`. Each builds new local data, names are scene-wide. Reacquire dependencies with lookup. Rerun the file to rebuild changed blocks, their declared dependents and blocks sharing the same .asdb modules. `exec file.asdb --component hair` forces that block and refreshes its affected dependencies and consumers. Unrelated edits stay pending. Use `inspect --components` to review ownership. Never delete or reset the scene in the shared setup. Declare external inputs explicitly and force a rebuild after external file changes.

## Watch a trusted file

Watch is available from 0.4.0. Starting in [0.5.0](production.md), local Python dependencies also trigger revisions. An imported source change refreshes the selected graph. Use `--no-imports` to ignore local Python imports. Explicit .asdb dependencies still trigger revisions. `exec --reload` performs a one-off atomic refresh.

`asdblend watch scene.asdb --start --session edit --explain --preview view.png --views Front,Side --size 96x96` runs automatically after stable saves. Use actual camera names. Preview revisions get new numbered filenames. Compile errors preserve the last report. Execution or preview failures restore the pre-edit scene and clear the report. File side effects persist. Component scripts rebuild stale parts. Removing a component restarts from the opening snapshot, as does each plain script revision. After a successful revision, use `asdblend inspect --session edit --changed --json` for all changed names, including objects removed by a reset. Inspect and save copies with `--session edit`. Manual exec, rollback or another watcher invalidates the old watcher. Stop watching with Ctrl-C. Save before `session stop --session edit`. Add `--explain` to ordinary exec for reasons, timings and created data counts.
