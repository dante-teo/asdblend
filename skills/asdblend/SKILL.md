---
name: asdblend
description: Author, inspect and run .asdb programs for Blender modeling, existing project edits and render comparisons. Use for agent-driven Blender Python workflows.
---

Install with `brew install dante-teo/tap/asdblend`. Install Blender separately. Run `asdblend doctor` with BLENDER pointing to the executable and PYTHON to python3 if needed.

For repeated edits use [live sessions](references/live.md) with checkpoints, local previews, comparisons and component builds. For a short query request `--fields origin,bounds,keys` with `--object`.

For multi-file builds, native hair, shared actions, animation checks, multi-scene review and resumable PNG output, follow [animation projects](references/production.md). Check `asdblend --help` for `--scene-settings`. These features require a newer checkout than the 0.4.0 tag.

For 0.4.0 use [procedural recipes](references/procedural.md) for profiles, surfaces, garment fitting, sweeps, instancing, rigs, animation clips and toon shading. Search by intent with `asdblend api --search "clothing following body"`. Use `watch` on trusted files for automatic previews and `exec --explain` for component rebuild reasons.

Start with `asdblend inspect base.blend`, narrow with `--find "*name*"` or `--object NAME --frame N --json`. Check `asdblend api --search TERM` then `asdblend api NAME`. Never invent helpers. For missing operations implement or import directly in py { ... } and keep calling them in DSL. Only run trusted code.

Read [syntax](references/syntax.md) for units and masks, [API](references/api.md) for conventions and [examples](references/examples.md) for edits. Check with `asdblend check scene.asdb`, compile with `asdblend compile scene.asdb -o scene.py`, execute with `blender -b -t 1 --python-exit-code 1 -P scene.py` or `asdblend run scene.asdb --threads 1 --input base.blend --output new.blend`. For long runs add `--stream` and use `print(..., flush=True)` inside py for live progress. Preserve originals. Inspect saved data and compare small renders under matching cameras and lighting. See [errors](references/troubleshooting.md).
