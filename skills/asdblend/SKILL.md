---
name: asdblend
description: Use asdblend to build or revise editable Blender scenes, write .asdb scripts, inspect .blend files, or compare rendered views and animation from the terminal.
---

Run `asdblend --version` and `asdblend doctor`. In an asdblend checkout use `pnpm install --frozen-lockfile && pnpm build` and substitute `./dist/cli.js` throughout. A global CLI can be older. Otherwise install with `brew install dante-teo/tap/asdblend` and install Blender separately. Set BLENDER and PYTHON to executable paths if needed.

## Choose a starting point

- **Existing project** — Run `asdblend inspect base.blend --find "*name*" --json` with a relevant pattern. Narrow with `--object NAME --fields origin,bounds,keys`. Use actual names, check shared data and preserve the original.
- **New scene** — Omit `--input`. Blender starts with Cube, Light and Camera. Start with a [working script](references/examples.md).
- **Repeated revisions** — Use a [live session](references/live.md). Checkpoint before editing, compare the same view and save a new file before stopping. Only stop sessions you started.

## Make and verify the edit

Find operations with `asdblend api --search "camera path"`, then read `asdblend api NAME`. Use `name:value` in .asdb calls. Define missing operations or import sibling modules inside a standalone `py { ... }` block using ordinary Python. Run only trusted inputs.

```sh
asdblend check edit.asdb
asdblend run edit.asdb --input base.blend --threads 1 --output candidate.blend
asdblend inspect candidate.blend --object Cube --fields bounds,keys --json
asdblend preview candidate.blend --size 96 -o proof.png
```

Replace Cube with the edited object. Use fresh paths. Check validates syntax only. Reopen the saved data and review the proof at matching camera, frame and lighting. For failures see [diagnostics](references/troubleshooting.md).

## Read by task

- [Syntax, units and masks](references/syntax.md) · [API conventions and shared data](references/api.md)
- [Modeling, clothing, hair and rigs](references/procedural.md) (0.4+)
- [Imports, animation checks, multiple scenes and render recovery](references/production.md) (0.5+)
- [Camera moves, focus, timing and MP4 previews](references/cinema.md) (0.6+)
- [Assemblies, finishes, labels and SVG](references/products.md) (0.7+)
- [Visibility, sound, project bundles and frame handoff](references/reliability.md) (0.8+)
