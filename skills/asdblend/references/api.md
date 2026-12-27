# Choosing helpers

Use `asdblend api --search "tapered hair locks"` to find candidates. Read the signature, behavior and example with `asdblend api NAME`. Add `--json` for structured results.

## Mesh edits

- Use object mode and single-user mesh data for local changes. Reacquire objects with `lookup` after loading a file.
- `displace` moves vertices along local normals. Nonzero falloff can reach nearby surfaces through space. Use a fresh `key:"Lift"` to keep the change reversible.
- Start surfaces with `grid`, `loft` or `ellipsoid`. Select with `near`, then `deform` or `inflate`. Reuse one `surfaceSampler` per evaluated shape for many rays.
- For hair, use seeded `scatter` on a mesh or mask, then `groom` with optional guides. Use `strands` for hand-authored paths. Keep `fill:False` on 3D curves. Filled curves discard Z.

## Materials

| Goal | Operation |
| --- | --- |
| Give a new mesh its first material | `assign(o,m)` appends a data slot. Existing face indices stay unchanged. |
| Replace an existing slot on one object | `replaceMaterial(o,m,slot:0)` preserves shared mesh data. |
| Edit a copy of an existing finish | `m=uniqueMaterial(o)`, then `setInput` on an unlinked shader input. |
| Load a texture | Use `tex(path,srgb)` for color and `tex(path,linear)` for data. Set displacement and scale separately. |

Paint a mask into a point color attribute and pass its name to `procedural`. Review reflections in a render.

## Animation and review

- Browse `asdblend api --category animation --examples`. Key lens on `cam.data`. Blender can reuse keys within 0.01 frame. `clearKeys` includes endpoints at Blender precision. Check bindings before passing `slot:owner.animation_data.action_slot` for a [shared action](production.md).
- `bbox` returns evaluated vertex bounds in world Blender units by default. `centerOf` returns the bounds midpoint. Test occlusion separately from `project` and `screenBounds`.
- For a fixed pose, fit reference pixels with landmarks and `alignCamera`. Verify residual error and a matching render.
- For a small sequence use `render(out:"fresh/",frames:[1,11],size:(24,16),samples:1)` within Blender’s frame limits. Use new destinations unless overwrite is authorized. Check `asdblend doctor --devices --json` before selecting a GPU.
