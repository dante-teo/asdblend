Check diagnostics at the source line, then inspect generated columns with run --keep debug.py. Read Blender traceback for missing groups, invalid modes or dependencies. Use run to include source siblings on sys.path. For direct Blender set sys.path inside py. Check only validates syntax. Blender and host Python versions may differ.

- For a Python expression, assign inside a standalone block such as `py { x = compute() }`. Never use `x = py { ... }`.
- For empty selections, inspect `(o@tip)[1]`. A missing group raises KeyError. Refresh the selection after changing weights.
- If a path exists, choose a new filename for the script, project or PNG. Even a dangling symlink occupies the path.
- If a key name is invalid, supply a fresh nonblank string. Removing the key argument requests a direct mesh edit.
- If `profile` counts hair without suggesting a benchmark, check the scene camera and look for an editable, render-enabled native `CURVES` object with at least four fibers. Use `--benchmark hair --output density.png --json` with a fresh path. Compare `benchmark.objects` with the full hair list before interpreting savings.
- If a tagged mesh is missing from `staticMeshes`, check effective `mobility`, `hideRender` and `blockedStatic` in the profile JSON. A motion source can be an ancestor. Marking a group STATIC does not opt in its children.
- If an installed CLI lacks `inspect`, check `asdblend --help`. In a source checkout, run `pnpm build` and use `./dist/cli.js` directly.
- If `keys` or `clearKeys` refuses a shared action, inspect `--camera --fields action,dataAction`. The real user count excludes the fake user. The object and optics can use distinct slots. Check `asdblend api keys` before selecting an explicit slot. It must be uniquely bound to the intended owner. See [animation projects](production.md).
- If a watched import stays stale, check `imports` in the JSON event and include the enclosing project with `--import-root DIR`. External packages, file reads and callbacks may require a worker restart.
- If a comparison succeeds but the images look different, inspect each view’s `reference`, `frame`, `changedPixels`, `mae` and `maxError`. The command reports differences without enforcing a tolerance. Match the camera, scene settings, samples, resolution and source time.
- If a camera replacement reports a nearby key outside its range, inspect both endpoints and the named channel. Keep protected keys more than 0.01 frame outside the edit. Expand the interval only when replacing those keys is intended.
- If a verified bundle omits a packed asset’s old source file, compare that file with the embedded asset before sharing. A stale path may now point to unrelated content. Avoid adding it blindly with `--include`.
- If `checkCamera` reports unexpected focus changes, inspect the focus object and bone. A target overrides the manual distance. Movement parallel to the image plane can leave focus depth unchanged.
- For `Unverified frame`, use `--resume --repair` only for damage in place. Older batches and copies without ownership links can still skip intact frames. Preserve any unverified replacement separately before retrying.
- If a batch reports different settings or inputs, choose a fresh output directory. Keep the old frames and their receipts together.
- When capturing `run --stream`, read stdout and stderr concurrently. Wait for exit before checking the saved file or mapped source lines.
- Closing a log reader leaves `run --stream` running. To cancel, send SIGTERM to the CLI and wait for it to exit before checking output files.
