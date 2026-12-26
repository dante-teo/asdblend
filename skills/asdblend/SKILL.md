---
name: asdblend
description: Author, inspect and run .asdb programs for Blender modeling, existing project edits and render comparisons. Use for agent-driven Blender Python workflows.
---

Install with `brew install dante-teo/tap/asdblend`. Install Blender separately. Run `asdblend doctor` with BLENDER pointing to the executable and PYTHON to python3 if needed.

For repeated edits use [live sessions](references/live.md) with checkpoints, local previews, comparisons and component builds. For a short query request `--fields origin,bounds,keys` with `--object`.

Start with `asdblend inspect base.blend`, narrow with `--find "*name*"` or `--object NAME --frame N --json`. Check `asdblend api --search TERM` then `asdblend api NAME`. Never invent helpers. For missing operations implement or import directly in py { ... } and keep calling them in DSL. Only run trusted code.

Read [syntax](references/syntax.md) for units and masks, [API](references/api.md) for conventions and [examples](references/examples.md) for edits. Check with `asdblend check scene.asdb`, compile with `asdblend compile scene.asdb -o scene.py`, execute with `blender -b -t 1 --python-exit-code 1 -P scene.py` or `asdblend run scene.asdb --threads 1 --input base.blend --output new.blend`. For long runs add `--stream` and use `print(..., flush=True)` inside py for live progress. Preserve originals. Inspect saved data and compare small renders under matching cameras and lighting. See [errors](references/troubleshooting.md).
