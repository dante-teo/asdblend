# Tested environment

macOS arm64, Node 26.14.0, pnpm 11.28.13, Python 3.15.3 and Blender 5.3.1. Use PYTHON and BLENDER environment variables to override paths. Node package targets 22+. Other versions and platforms remain unverified. Target Python syntax shared by the build interpreter and Blender. Host Python is required for check and compile. No third-party runtime packages are needed for the shipped examples.

- pnpm test checks deterministic emission, syntax diagnostics, shared scope and identity, imports, scene scales, selectors, project copies, UVs, shape keys, curves, texture links, failed execution mapping and CLI behavior. The no-library test executes generated Python directly with Blender, then reads render pixels and reopens the saved scene.
- pnpm bench compares 27 paired scripts in a single Blender process. See [measurements](benchmarks.md).
- pnpm bench:character compares five edits to an identical saved scene with the tagged v0.3.0 and current runtimes. See [character benchmark](character-benchmark.md).
- pnpm bench:workflow runs the [five-edit comparison](workflow-benchmark.md) using the v0.2.1 Git tag or ASDBLEND_BASELINE. It writes docs/workflow-benchmark.md only after all checks pass. Use [live agent trials](agent-benchmark.md) to include model usage.
- sh tests/install.sh builds the release archive, extracts it into a temporary directory, runs a sphere script, the portrait with a live preview, the courier with posed rig inspection and the compass with a two-scene preview and resumed render. It rejects packaged Python bytecode and checks local Codex skill discovery and installation using `pnpm dlx skills`. Registry access may be needed. No publication performed.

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
| Progress appears only at the end | Check that `asdblend --help` lists `--stream`, pass it to `run`, use `print(..., flush=True)` and check whether the calling program buffers logs. See the [working example](workflows.md#follow-a-running-job). |
| Key editing reports a shared action | Check whether the object and its data share an action. See [scoped animation edits](workflows.md#scoped-animation-edits). |
| Doctor cannot find an executable | Set `PYTHON` and `BLENDER` to executable paths. For a single run, pass `--blender PATH`. |
| Check passes but Blender fails | Check compiles without running imports or accessing the scene. Run with `--keep debug.py` and compare the traceback with the reported source line. Use a fresh debug path even after a failed run. |
| A sibling module imports only with the CLI | Run adds the source directory to Python's search path. For direct Blender execution, add the trusted module directory in a standalone `py` block. |
| An add-on is missing | Run starts Blender with factory settings. If the script needs your configured add-ons, compile it and invoke Blender directly without `--factory-startup`. |
| A group lookup raises `KeyError` | Inspect `o.vertex_groups.keys()` in Python. Check spelling, including side suffixes, and reacquire objects after `load`. |
| An output already exists | Choose a new path. A dangling symlink also occupies a name. See [render destinations](api.md#render-destinations). |

## Reproduce the verification

Run these commands from the checkout. Install dependencies locally in each checkout so pnpm can verify them against the lockfile. The character comparison requires the `v0.3.0` tag. The workflow comparison uses `v0.2.1` unless you set `ASDBLEND_BASELINE` to a baseline CLI executable.

The integration tests use `python3` and `blender` on PATH. They run sequentially with one Blender render thread. The benchmarks rewrite [benchmarks.md](benchmarks.md), [character-benchmark.md](character-benchmark.md) and [workflow-benchmark.md](workflow-benchmark.md) with local measurements. Run them in a separate checkout if you need to preserve earlier timings. The installer normally builds a versioned archive in the project root. The subshell below removes its temporary archive on exit and leaves existing archives intact.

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

The Blender 5.3.1 run passed all 57 tests and 27 paired benchmark probes. All 30 scripted runs in the [character comparison](character-benchmark.md) completed, and the [portrait workflow](workflow-benchmark.md) passed three rounds with each implementation. The isolated install ran the packaged CLI outside the checkout and installed one Codex skill.

Boundary tests check filled curves with nonzero input Z, fractional key removal, interpolation on nearby replacement keys and frame limits before any images are written. Regression tests cover live stdout and stderr delivery before exit, cancellation and closed pipes, camera action diagnostics and source mapping in both output modes, saved project inspection, scoped key edits, bounds and camera projection, material isolation, selected frames, selector precedence, embedded Python diagnostics, invalid key names without mesh changes, and image collisions including symlinks.
