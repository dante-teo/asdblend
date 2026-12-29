# Tested environment

macOS arm64, Node 26.14.0, pnpm 11.28.13, Python 3.15.3 and Blender 5.3.1. Use PYTHON and BLENDER environment variables to override paths. Node package targets 22+. Other versions and platforms remain unverified. Target Python syntax shared by the build interpreter and Blender. Host Python is required for check and compile. No third-party runtime packages are needed for the shipped examples.

## Choose a version

Run `asdblend --version` and `asdblend doctor`. When working from source, run `pnpm build` and use `./dist/cli.js` for every command in the same session. A global installation can point to an older build.

| Starting with | What you can do | What you need |
| --- | --- | --- |
| 0.5 | [Review multiple scenes and resume PNG renders](production.md) | Keep the batch manifest and hidden receipts alongside the frames. |
| 0.6 | [Direct cameras and preview motion](cinema.md) | MP4 needs FFmpeg with libx264. A sequencer mix also needs an AAC encoder. |
| 0.7 | [Build product sets and editable artwork](products.md) | The vanity example uses Blender’s SVG curve importer. |
| 0.8 | [Check a shot, bundle a project and hand off frames](reliability.md) | JSON handoff works without FFmpeg. Copying approved AAC into an MP4 also requires ffprobe. |
| 0.9 | [Build in local coordinates](products.md#build-in-local-coordinates) and [reuse .asdb libraries](production.md#reuse-asdb-files) | Check `asdblend api group` and keep imported libraries inside the entry directory. |

The [scene profiler](profile.md) is available in this checkout. Check for `profile file.blend` in `asdblend --help` before using it with an installed release.

## Verification results

Local checks for 0.9.0 used the environment above. [Reproduce the verification](#reproduce-the-verification) from the repository root.

| Check | Observed result |
| --- | --- |
| `pnpm test` | 91 passed, zero skipped. Includes the README and skill recipes in fresh Blender scenes. |
| [Paired scripts](benchmarks.md) | 34 Python and DSL comparisons plus 3 [local modeling comparisons](benchmarks.md#local-modeling) matched. |
| `sh tests/install.sh` | Verified the packaged CLI and installed Codex skill, ran the two-file shelf example, checked board dimensions and rendered a preview. |

The checkout with profiling passed **95 tests with zero skipped**. The four [profiler tests](../tests/profile.mjs) cover source preservation and shared hair, static mesh exclusions, benchmark eligibility and restoration of view-layer sample settings. The paired benchmarks and isolated installation checks also passed. To rerun just the profiler checks from the repository root, use `pnpm build && node --test --test-concurrency=1 tests/profile.mjs`.

Earlier benchmark runs have separate reports and fixtures.

| Benchmark | Recorded result |
| --- | --- |
| [Character revisions](character-benchmark.md) | 30 scripted edits completed across the current and 0.3.0 runtimes. |
| [Portrait workflow](workflow-benchmark.md) | Three rounds per implementation. The worst mean absolute frame error for 0.8.0 was 0.0000017 against a limit of 0.001. |
| [Production outro](outro-benchmark.md) · optional local fixture | 118 existing helper signatures preserved. Camera values matched at 541 times and five 54×96 renders matched pixel for pixel. All 271 frames were reused on resume and 213 AAC packets matched. |

The production fixture stays private. The [studio walkthrough](reliability.md#reproduce-the-studio-example) exercises packaging, shot checks and delivery using only files in the checkout. For model usage and retries, see [live agent trials](agent-benchmark.md).

## Reliability coverage

The [animation checks](../tests/reliability.mjs) cover evaluated triangle clearance, shadow-only blockers, camera clipping, optical depth, sampled motion, holds and packed sequencer strips. The [delivery checks](../tests/delivery.mjs) observe Cycles samples during rendering, move and rebuild a bundle, check changed files, reject damaged frames and verify joins. Audio tests with FFmpeg and ffprobe check subrange timing, padding and exact AAC packet preservation. See [delivery limits](reliability.md) and the optional [retained-scene benchmark](outro-benchmark.md).

## Set construction coverage

The [library tests](../tests/modules.mjs) check that a consumer edit preserves shared material identity and that a symlinked entry finds the same library before and after bundling. The [furniture tests](../tests/furniture.mjs) check local XYZ placement from quaternion, axis-angle and ZYX rotation modes.

The [product tests](../tests/products.mjs) check rotated grids and placement rays, remapped Shrinkwrap targets, independent material overrides, native text and SVG curves, animated shader inputs and wrapped UVs. The [example](products.md) is built and reopened with its native components and rendered at three points on the timeline at low resolution. The bundled Blender SVG importer is needed to run this example. The real asset benchmark is optional and kept separate from package installation.

## Shot direction coverage

The [shot recipes](cinema.md) and their skill counterparts run in Blender. Tests cover native easing, relative markers, a pole crossing, off-axis focus, retiming conflicts, independent moving targets and camera recovery after reopening a saved project. With FFmpeg (libx264) and ffprobe available, the suite decodes a movie, checks the onset of a synthetic sound in a subrange and verifies the picture rate and duration. The archive smoke test always builds the dolly and optionally encodes three frames. Movie review was exercised with FFmpeg 9.1 on macOS. See the opt-in [production benchmark](outro-benchmark.md).

## Boundaries

- Use object mode. Creation operators affect selection and active object. Work on single-user mesh data and relative keys. The `strands` and `groom` helpers create editable curve splines. `hairCurves` writes native Blender hair curves. Use py for dynamic hair simulation, corrective rig drivers, retopology, anatomical inference or custom texture algorithms. No visual quality guarantee.
- A mixed file embeds the full library. Tokenization starts a Python process per py block and sends the remaining source, so large numbers of blocks can be slow. Factory startup can omit user add-ons. Direct execution honors your Blender settings.
- Helper names can be shadowed. Configuration schemas are Python signatures. Invalid properties, missing files, API version differences and unknown names may only fail in Blender. Use --keep and inspect tracebacks.
- CLI project outputs and `session save` require new paths. The `render` helper requires a fresh PNG path unless called with `overwrite:True`. The `render` command and `renderBatch` use [dedicated batch directories](production.md#resume-a-frame-sequence). Trusted Python can modify files or scene state without these checks. Keep backups.

## Procedural coverage

The suite executes the new helper examples and [recipes](procedural.md) with Blender, checks shape topology, swept frames, surface offsets, holes, instancing, skin weights, IK, clip reuse, crossfades and Cycles pixels. The courier test reopens a saved project, checks every frame of a stride, verifies weights and hair topology and forces a dependent rebuild. After reopening a saved scene, the suite checks direct counts for nested Geometry Nodes batches and collection instances. Watch tests cover editor renames, collision refusal, recovery and supersession by another edit. They compare revision reports with `inspect --changed` after a plain script replaces an object and after a component is removed. The same simple toon and outline sphere was also rendered manually in Eevee on a Mac with Metal. Headless environments without a graphics device should use the Cycles CPU checks.

## Multi-scene production coverage

The suite executes the `.asdb` snippets in the [production guide](production.md) and skill recipes in fresh factory scenes. It also builds and reopens the two-scene compass, checks native hair attributes and quad winding, and compares a moving subject with a direct Blender time-remapped render.

| Area | Regression checks |
| --- | --- |
| Python imports | Watch and reload select the correct same-named module and package child across projects. A failed import restores the earlier cache. |
| Animation | Fractional samples, camera cuts, off-axis focus objects, animated bone targets, manual distance, shared action slots and frame restoration. |
| Review | Per-view pixel reports, matched scene sizes, compositor output protection and PNG rendering from video and multilayer EXR projects. |
| Recovery | Pause and resume, missing frames, input changes, in-place damage, unrelated replacements and writes during repair. |

These tests use tiny CPU renders. Check full-resolution output, other engines and third-party extensions separately.

## Live workflow coverage

See [sessions and review](live.md) for lifetime and output limits. Tests use real background Blender processes to check the session PID, serialized writes, isolated script variables, error mapping, explicit checkpoints and automatic rollback, read-only input files, fresh outputs, component ownership and dependencies, camera fits, point and region picking, settings restoration, matching camera comparisons and image pixels. The [animation example](live.md#check-an-animated-property) demonstrates the unkeyed edit regression check. Tests also cover failed frame queries, camera markers that conflict with a requested view, restoration of camera bindings and comparisons against a checkpoint after rollback.

The script runner retains standalone Python support. Live commands additionally require the packaged worker and local temporary storage. Geometry batching and review use NumPy bundled with Blender.

## Output and cancellation

| Command | When logs arrive | Output limit |
| --- | --- | --- |
| `run` | After Blender exits | 128 MiB each for stdout and stderr |
| `run --stream` | As Blender flushes each channel | No fixed total size limit in the CLI |

Both modes preserve Blender’s exit code on normal completion. On a Python failure, look for the mapped `.asdb` locations on stderr after Blender exits. With `--stream`, each mapped source line appears once even if several traceback frames refer to it.

Closing a pipe such as `head` discards the remaining logs on that channel. Blender can still save the project. To stop a streaming job, send a signal to the CLI process and wait for it to exit.

| Signal sent to the CLI | CLI exit code |
| --- | --- |
| SIGHUP | 129 |
| SIGINT | 130 |
| SIGTERM | 143 |

The CLI forwards the signal to Blender and sends SIGKILL if Blender is still running after five seconds. It waits for Blender to close before removing the temporary script. A script saved with `--keep` remains available. Cancellation cannot undo file writes. Check for partial outputs before retrying with fresh paths.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `inspect` or `api --search` prints older usage | Check `command -v asdblend` and compare `asdblend --help` with `./dist/cli.js --help` after `pnpm build`. |
| Camera edit reports a key outside the replacement range | Check both endpoints for keys within 0.01 frame. Narrow the edit to protect them, or deliberately include them in the replacement. See [camera paths](cinema.md#pose-a-camera). |
| Artwork looks different after loading a texture | Pass a path to `imagePlane` for an independent load. Passing an Image shares its existing color settings. See [product artwork](products.md). |
| A blocker disappears but the subject is still hidden | `checkOcclusion` measures only the named blocker. Inspect `checkVisibility` and its per-frame `coverage` for other blockers and clipping. |
| Progress appears only at the end | Check that `asdblend --help` lists `--stream`, pass it to `run`, use `print(..., flush=True)` and check whether the calling program buffers logs. See the [working example](workflows.md#follow-a-running-job). |
| Key editing reports a shared action | Check whether the object and its data share an action. See [scoped animation edits](workflows.md#scoped-animation-edits). |
| Doctor cannot find an executable | Set `PYTHON` and `BLENDER` to executable paths. For a single run, pass `--blender PATH`. |
| Check passes but Blender fails | Check compiles without running imports or accessing the scene. Run with `--keep debug.py` and compare the traceback with the reported source line. Use a fresh debug path even after a failed run. |
| A targeted edit rebuilds more components than expected | Run `exec entry.asdb --component seats --explain --json` in the active session. Check for shared or nested `use` statements and imports above the component blocks. See [component rebuilds](language.md#components). |
| A sibling Python module imports only with the CLI | Run adds the source directory to Python's search path. For direct Blender execution, add the trusted module directory in a standalone `py` block. |
| An add-on is missing | Run starts Blender with factory settings. If the script needs your configured add-ons, compile it and invoke Blender directly without `--factory-startup`. |
| A group lookup raises `KeyError` | Inspect `o.vertex_groups.keys()` in Python. Check spelling, including side suffixes, and reacquire objects after `load`. |
| An output already exists | Choose a new path. A dangling symlink also occupies a name. See [render destinations](api.md#render-destinations). |

## Reproduce the verification

Run from a source checkout with Git tags available. The character comparison requires the `v0.3.0` tag. The workflow comparison uses `v0.2.1` unless you set `ASDBLEND_BASELINE` to a baseline CLI executable.

If testing pending work in a separate copy, include both modified and new files and install dependencies there. The integration tests use `python3` and `blender` on PATH. They run sequentially with one Blender render thread. The benchmarks rewrite [benchmarks.md](benchmarks.md), [character-benchmark.md](character-benchmark.md) and [workflow-benchmark.md](workflow-benchmark.md) with local measurements. Run them in a separate checkout if you need to preserve earlier timings. The skill installer may need registry access. The installer normally builds a versioned archive in the project root. The subshell below removes its temporary archive on exit and leaves existing archives intact.

```sh
pnpm install --frozen-lockfile
pnpm test
pnpm bench
pnpm bench:character
pnpm bench:workflow
(
  archive_dir=$(mktemp -d) || exit 1
  trap 'rm -rf "$archive_dir"' EXIT
  ASDBLEND_ARCHIVE_DIR="$archive_dir" sh tests/install.sh
)
```

Check the test summary for skipped cases. The movie tests require FFmpeg with libx264 and AAC encoding plus ffprobe. A successful run with those tests skipped leaves movie and audio behavior unverified.

The private [outro comparison](outro-benchmark.md) is separate from the commands above. It needs the `v0.5.0` tag and the retained Blender project. Use `--proofs` for camera pixel comparisons and `--delivery` with the approved AAC file for the full resume and packet checks.

To check that the API reference matches the runtime docstrings, run `node scripts/api.mjs` after building in a disposable copy and compare the generated `docs/api.md` with the original. The generator rewrites that file.

Boundary tests check filled curves with nonzero input Z, fractional key removal, interpolation on nearby replacement keys and frame limits before any images are written. Regression tests cover live stdout and stderr delivery before exit, cancellation and closed pipes, camera action diagnostics and source mapping in both output modes, saved project inspection, scoped key edits, bounds and camera projection, material isolation, selected frames, selector precedence, embedded Python diagnostics, invalid key names without mesh changes, and image collisions including symlinks.
