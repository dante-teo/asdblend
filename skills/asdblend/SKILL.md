---
name: asdblend
description: Use asdblend to model editable Blender scenes, build reusable .asdb parts, revise .blend files, or inspect and compare renders and animation from the terminal.
---

Use the project's CLI. In the asdblend checkout run `pnpm install --frozen-lockfile && pnpm build` and substitute `./dist/cli.js` throughout. Otherwise use the installed CLI. On macOS install with `brew install dante-teo/tap/asdblend` if needed. Blender is separate. Check `asdblend doctor` and `asdblend --help` once. Run only trusted code.

## Choose the shortest edit

- **Existing source** — Find the entry and relevant modules. If help lists `api library.asdb`, run `asdblend api parts.asdb --json` for public functions, defaults and line numbers. Read the implementation you need to change. Reuse the rest with `use "parts.asdb" as kit`.
- **New set** — Start in .asdb. Use [local coordinates and reusable parts](references/products.md) for furniture, buildings and props. For larger sets follow the [two-file example](references/modules.md). For a small edit see [single-file examples](references/examples.md).
- **Existing .blend** — Inspect actual names with `asdblend inspect base.blend --find "*name*" --json`. Check [shared data](references/api.md) before changing meshes or materials. Preserve the original.
- **Slow renders** — If available, use `asdblend profile base.blend --json` for base mesh and native hair counts. With a scene camera and editable hair, add `--scene name --frame N --benchmark hair` for a tiny Cycles timing and image comparison. Verify promising changes on matched production frames. Similar names and large images are review hints.
- **Static baking** — Tag individual fixed meshes with `mobility(obj,"STATIC")` and protect prop or animated roots with MOVABLE or DYNAMIC. Review `staticMeshes()` and `blockedStatic` (including Wave and Build modifiers). Bake on copies. Never infer static intent from a lack of keys.
- **Repeated revisions** — Use [watch or a live session](references/live.md). Checkpoint before editing. Save a new file before stopping a session you started.

## Before writing Python

Search by intent with `asdblend api --search "rounded drawer"`. Read one example with `asdblend api box`. On builds supporting multiple names, `asdblend api group box curve` returns just signatures. Use [units, loops and functions](references/syntax.md) for layout, `preset` for repeated defaults and `variant` for copies. Prefer existing project helpers over duplicate wrappers.

Keep working Python integrations. For missing operations or custom checks, isolate the gap in a standalone `py { ... }` block and call it from .asdb. If a command is unavailable, check the installed API and use supported operations.

## Verify in Blender

```sh
asdblend check edit.asdb
asdblend run edit.asdb --threads 1 --output candidate.blend
asdblend inspect candidate.blend --object Cube --fields bounds,keys --json
asdblend preview candidate.blend --size 96 -o proof.png
```

Add `--input base.blend` to run for an existing scene. Use fresh paths and the actual object name. Check validates syntax only. Confirm the requested change in saved data and compare the same camera, frame and lighting. See [diagnostics](references/troubleshooting.md).

## Other tasks

- [Procedural shapes, clothing, hair and rigs](references/procedural.md)
- [Python imports, animation checks and multiple scenes](references/production.md)
- [Camera moves, focus, timing and MP4](references/cinema.md)
- [Visibility, sound, bundles and delivery](references/reliability.md)
