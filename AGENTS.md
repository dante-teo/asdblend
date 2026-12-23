Use pnpm. Run pnpm test sequentially with Blender installed. Run pnpm bench for paired comparisons and sh tests/install.sh for isolated package and skill checks. Keep renders tiny and single-threaded. Never publish or overwrite originals without authorization.

Keep syntax thin. Use py blocks for new operations first, then extract ordinary reusable functions into runtime.py. Include signature, behavior and example in the same docstring format as existing helpers. Update docs and skills/asdblend, add real Blender assertions, and keep pure Python independent of runtime.py.
