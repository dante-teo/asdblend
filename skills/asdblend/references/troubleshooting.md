Check diagnostics at the source line, then inspect generated columns with run --keep debug.py. Read Blender traceback for missing groups, invalid modes or dependencies. Use run to include source siblings on sys.path. For direct Blender set sys.path inside py. Check only validates syntax. Blender and host Python versions may differ.

- For a Python expression, assign inside a standalone block such as `py { x = compute() }`. Never use `x = py { ... }`.
- For empty selections, inspect `(o@tip)[1]`. A missing group raises KeyError. Refresh the selection after changing weights.
- If a path exists, choose a new filename for the script, project or PNG. Even a dangling symlink occupies the path.
- If a key name is invalid, supply a fresh nonblank string. Removing the key argument requests a direct mesh edit.
- If an installed CLI lacks `inspect`, check `asdblend --help`. In a source checkout, run `pnpm build` and use `./dist/cli.js` directly.
- If `keys` or `clearKeys` refuses a shared action, inspect the action users and slots. A camera and its data can share an action. Finish transform edits before adding lens animation in new scenes. Preserve existing slots when editing with native Python.
