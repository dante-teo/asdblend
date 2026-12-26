# Tested environment

macOS arm64, Node 26.14.0, pnpm 11.28.13, Python 3.15.3 and Blender 5.3.1. Use PYTHON and BLENDER environment variables to override paths. Node package targets 22+. Other versions and platforms remain unverified. Target Python syntax shared by the build interpreter and Blender. Host Python is required for check and compile. No third-party runtime packages are needed for the shipped examples.

- pnpm test checks deterministic emission, syntax diagnostics, shared scope and identity, imports, scene scales, selectors, project copies, UVs, shape keys, curves, texture links, failed execution mapping and CLI behavior. The no-library test executes generated Python directly with Blender, then reads render pixels and reopens the saved scene.
- pnpm bench compares twenty paired scripts in a single Blender process. See [measurements](benchmarks.md).
- sh tests/install.sh builds the release archive, extracts it into a temporary directory, runs a sphere script outside the checkout and checks local Codex skill discovery and installation using `pnpm dlx skills`. Registry access may be needed. No publication performed.

## Boundaries

- Use object mode. Creation operators affect selection and active object. Work on single-user mesh data and relative keys. No rig-aware correction, topology transfer, anatomical inference, grooming system or automatic texture arithmetic. Use py for these operations. No visual quality guarantee.
- A mixed file embeds the full library. Tokenization starts a Python process per py block and sends the remaining source, so large numbers of blocks can be slow. CLI run buffers output up to 128 MiB per stream. Factory startup can omit user add-ons. Direct execution honors your Blender settings.
- Helper names can be shadowed. Configuration schemas are Python signatures. Invalid properties, missing files, API version differences and unknown names may only fail in Blender. Use --keep and inspect tracebacks.
- CLI project outputs and save require new paths. Render requires a fresh PNG path unless explicitly called with overwrite:True. Trusted Python can modify files or scene state without these checks. Keep backups.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `inspect` or `api --search` prints older usage | Check `command -v asdblend` and compare `asdblend --help` with `./dist/cli.js --help` after `pnpm build`. |
| Key editing raises a single-user action error | Check whether the object and its data share an action. See [scoped animation edits](workflows.md#scoped-animation-edits). |
| Doctor cannot find an executable | Set `PYTHON` and `BLENDER` to executable paths. For a single run, pass `--blender PATH`. |
| Check passes but Blender fails | Check compiles without running imports or accessing the scene. Run with `--keep debug.py` and compare the traceback with the reported source line. Use a fresh debug path even after a failed run. |
| A sibling module imports only with the CLI | Run adds the source directory to Python's search path. For direct Blender execution, add the trusted module directory in a standalone `py` block. |
| An add-on is missing | Run starts Blender with factory settings. If the script needs your configured add-ons, compile it and invoke Blender directly without `--factory-startup`. |
| A group lookup raises `KeyError` | Inspect `o.vertex_groups.keys()` in Python. Check spelling, including side suffixes, and reacquire objects after `load`. |
| An output already exists | Choose a new path. A dangling symlink also occupies a name. See [render destinations](api.md#render-destinations). |

## Reproduce the verification

Run these commands in order from the checkout after installing dependencies. The integration tests use `python3` and `blender` on PATH. They run sequentially with one Blender render thread. The benchmark rewrites [benchmarks.md](benchmarks.md) with local measurements. The installer normally builds a versioned archive in the project root. Use a fresh directory as shown to preserve an existing archive.

```sh
pnpm test
pnpm bench
ASDBLEND_ARCHIVE_DIR="$(mktemp -d)" sh tests/install.sh
```

The Blender 5.3.1 run passed all eleven tests and all twenty paired benchmark probes. Boundary tests check filled curves with nonzero input Z, fractional key removal, interpolation on nearby replacement keys and frame limits before any images are written. Regression tests cover saved project inspection, scoped key edits, bounds and camera projection, material isolation, selected frames, selector precedence, embedded Python diagnostics, invalid key names without mesh changes, and image collisions including symlinks. The packaging check found and installed one Codex skill and ran the packed CLI outside the checkout.
