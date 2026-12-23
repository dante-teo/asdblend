---
name: asdblend
description: Author, inspect and run .asdb programs for Blender modeling, existing project edits and render comparisons. Use for agent-driven Blender Python workflows.
---

Install from checkout with `pnpm install && pnpm build`, using dist/cli.js as asdblend, or install a packed tarball with pnpm add -g. Run `asdblend doctor` with BLENDER pointing to the executable and PYTHON to python3 if needed.

Check `asdblend api` then `asdblend api NAME`. Never invent helpers. For missing operations implement or import directly in py { ... } and keep calling them in DSL. Only run trusted code.

Read [syntax](references/syntax.md) for units and masks, [API](references/api.md) for conventions and [examples](references/examples.md) for edits. Check with `asdblend check scene.asdb`, compile with `asdblend compile scene.asdb -o scene.py`, execute with `blender -b -t 1 --python-exit-code 1 -P scene.py` or `asdblend run scene.asdb --threads 1 --input base.blend --output new.blend`. Preserve originals. Inspect saved data and compare small renders under matching cameras and lighting. See [errors](references/troubleshooting.md).
