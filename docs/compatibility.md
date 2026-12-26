# Tested environment

macOS arm64, Node 26.14.0, pnpm 11.28.13, Python 3.15.3 and Blender 5.3.1. Use PYTHON and BLENDER environment variables to override paths. Node package targets 22+. Other versions and platforms remain unverified. Target Python syntax shared by the build interpreter and Blender. Host Python is required for check and compile. No third-party runtime packages are needed for the shipped examples.

- pnpm test checks deterministic emission, syntax diagnostics, shared scope and identity, imports, scene scales, selectors, project copies, UVs, shape keys, curves, texture links, failed execution mapping and CLI behavior. The no-library test executes generated Python directly with Blender, then reads render pixels and reopens the saved scene.
- pnpm bench compares twenty paired scripts in a single Blender process. See [measurements](benchmarks.md).
- pnpm bench:workflow runs the [five-edit comparison](workflow-benchmark.md) using the v0.2.1 Git tag or ASDBLEND_BASELINE. It writes docs/workflow-benchmark.md only after all checks pass. Use [live agent trials](agent-benchmark.md) to include model usage.
- sh tests/install.sh builds the release archive, extracts it into a temporary directory, runs a sphere script and the component portrait with a live preview outside the checkout and checks local Codex skill discovery and installation using `pnpm dlx skills`. Registry access may be needed. No publication performed.

## Boundaries

- Use object mode. Creation operators affect selection and active object. Work on single-user mesh data and relative keys. The strand helpers create editable curve splines. Use py for dynamic hair simulation, rig-aware correction, topology transfer, anatomical inference or custom texture algorithms. No visual quality guarantee.
- A mixed file embeds the full library. Tokenization starts a Python process per py block and sends the remaining source, so large numbers of blocks can be slow. Factory startup can omit user add-ons. Direct execution honors your Blender settings.
- Helper names can be shadowed. Configuration schemas are Python signatures. Invalid properties, missing files, API version differences and unknown names may only fail in Blender. Use --keep and inspect tracebacks.
- CLI project outputs and save require new paths. Render requires a fresh PNG path unless explicitly called with overwrite:True. Trusted Python can modify files or scene state without these checks. Keep backups.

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

Run these commands in order from the checkout after installing dependencies. The integration tests use `python3` and `blender` on PATH. They run sequentially with one Blender render thread. The two benchmarks rewrite [benchmarks.md](benchmarks.md) and [workflow-benchmark.md](workflow-benchmark.md) with local measurements. Run them in a separate checkout if you need to preserve earlier timings. The installer normally builds a versioned archive in the project root. Use a fresh directory as shown to preserve an existing archive.

```sh
pnpm test
pnpm bench
pnpm bench:workflow
ASDBLEND_ARCHIVE_DIR="$(mktemp -d)" sh tests/install.sh
```

The Blender 5.3.1 run passed all 28 tests and 20 paired benchmark probes. Boundary tests check filled curves with nonzero input Z, fractional key removal, interpolation on nearby replacement keys and frame limits before any images are written. Regression tests cover live stdout and stderr delivery before exit, cancellation and closed pipes, camera action diagnostics and source mapping in both output modes, saved project inspection, scoped key edits, bounds and camera projection, material isolation, selected frames, selector precedence, embedded Python diagnostics, invalid key names without mesh changes, and image collisions including symlinks. The packaging check found and installed one Codex skill and ran the packed CLI outside the checkout.
