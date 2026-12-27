# Check, package and deliver a shot

Use 0.8.0 or later with Blender 5.3.1. In a checkout run `pnpm build` and replace `asdblend` with `./dist/cli.js`. Work with trusted code and fresh destinations. The commands below keep the original files intact.

## Reproduce the studio example

```sh
asdblend bundle examples/vanity.asdb --include vanity-review.asdb --output studio
asdblend bundle studio --verify
asdblend run studio/source/vanity-review.asdb --input studio/scene.blend --threads 1
```

The [set](../examples/vanity.py) is built from source. The [review](../examples/vanity-review.asdb) checks drawer travel and clearance, lens focus, visibility and the last 17 frames of the hold. Bundle verification checks file contents. The review runs the scene-specific assertions against the saved project.

## Try resume on eight frames

Start with `studio/scene.blend` from the [README](../README.md#rebuild-the-shot) or the steps above. Render four frames, then extend the same batch to eight. Keep the frame 8 override in **both** commands because the sample plan is part of the batch identity.

```sh
asdblend render studio/scene.blend --size 72 --samples 1 --depth 8 \
  --sample-overrides 8=3 --frames 1:4 --output draft --json
asdblend render studio/scene.blend --size 72 --samples 1 --depth 8 \
  --sample-overrides 8=3 --frames 1:8 --output draft --resume --json
asdblend handoff draft --frames 1:8 --output edit.json --movie --json
```

The second command should report `"skipped":[1,2,3,4]` and `"rendered":[5,6,7,8]`. Frame 8 receives three samples. The handoff writes `edit.json` and a silent 40×72 H.264 movie named `edit.mp4`. Omit `--movie` to verify the frames and write only the timing file without FFmpeg. The final `--json` controls the terminal report.

### Read the timing file

| Field in `edit.json` | Meaning in this example |
| --- | --- |
| `frames[0].number` | Output frame 1, stored as `draft/0001.png`. Paths are relative to `edit.json`. |
| `frames[0].sourceFrame` | Blender frame 1. A render at a different frame rate can sample fractional source times. |
| `frames[7].pts` | The last frame starts at tick 7. Each selection starts at tick 0, even for an excerpt. |
| `timeBase` | `[1,60]` means one tick lasts 1/60 second. The eight-frame clip lasts 8/60 second. |
| `sources` | Each batch’s first selected frame, manifest path, checksum and revision. A splice adds a second entry. |

Keep the PNGs, `asdblend.json` and hidden receipt directory together. If a frame fails verification, follow [batch recovery](production.md#recover-a-batch) before retrying.

### Render the full shot

Use a fresh directory when changing resolution, sample count or overrides. These commands produce the 60 fps batch used in the [splice example](#reuse-verified-renders).

```sh
asdblend render studio/scene.blend --size 144x256 --samples 8 --depth 8 \
  --sample-overrides 271=16 --frames 1:271 --output frames
asdblend handoff frames --frames 1:271 --output timeline.json --movie
```

## Check geometry before rendering

```text
subject=lookup("Cube")
cam=camera((0,-6,0))
cam.data.type="ORTHO"
cam.data.ortho_scale=6
screen=move(box(1,.2,2),(.5,-2,0))
clearance=checkClearance(subject,screen,[1,2],minimum:5cm)
view=checkVisibility(subject,[1],grid:10,minimum:.95,raiseOnFail:False)
blocked=checkOcclusion(subject,screen,[1],grid:10,maximum:.5)
py {
    assert view["coverage"][0]["blocked"]==50
    print(view["coverage"][0]["blockers"])
}
```

- `checkClearance` measures the shortest unsigned distance between evaluated triangle surfaces. It handles intersections, vertex-to-face and edge-to-edge distances. A closed shape fully inside another can have positive clearance. Prefer simple collision proxies over a large assembly. For two point contacts use `checkContact`.
- `checkVisibility` samples a grid on projected bounds. The denominator counts rays that touch the subject silhouette, including samples outside the camera crop. The report separates clipped and blocked samples. `checkOcclusion` tests one specified blocker independently. Its fraction counts only on-screen obstruction. A hidden blocker contributes zero even when a different object blocks the view. Visible blockers still need nondegenerate surface triangles. `recursive:True` includes descendants of each selected surface.
- Use visible view-layer geometry in a perspective or orthographic camera. The checks skip render-disabled geometry and Cycles objects hidden from camera rays. The camera test uses viewport evaluation, so viewport-only differences matter. Hidden subjects and empty silhouettes fail. Clipping through the camera plane is unsupported. A ray through an alpha-masked label still hits its underlying surface. Check the rendered pixels for transparency, lighting, legibility, instancing, hair and final modifier settings. A finer grid or dedicated proxy helps with narrow features.

## Check motion at the intended resolution

```text
o=lookup("Cube")
c=camera((0,-6,0))
focusOn(c,o)
animate(o,"location.x",[(1,-.1),(8,.1),(16,.1)],ease:"LINEAR")
focus=checkFocus(o,range(1,17),maxBlurPixels:1)
travel=checkMotion(o,range(1,17),maxSpeed:.04)
projected=checkScreenMotion(o,range(1,17))
still=checkHold(o,range(8,17),maxPixels:.25)
py { print(projected["peaks"],still["passed"]) }
```

`checkFocus` measures distance along the optical axis with depth of field enabled. Use `tolerance` in Blender units or `maxBlurPixels` for a thin-lens approximation using lens, aperture, focus plane and scene framing. Pixel blur requires a perspective camera. Check real bokeh on a render.

For world or projected positions, use an object, name, XYZ point or callback taking scene and time. Limits apply to speed, acceleration and jerk in units or pixels per frame, per frame squared and per frame cubed. Use increasing times. The checks use divided differences so unequal intervals work. Supply at least two, three or four samples respectively. A hold measures displacement from the first projected position, catching slow drift that stays below a per-frame limit. Sample points on the edges to catch rotation or scaling around a stationary origin.

Use `raiseOnFail:False` to inspect a report before choosing a threshold. A measurement describes the sampled times only. These checks share the [timeline helpers](production.md#check-the-whole-shot) and restore the active scene and frame. Use the scene's effective output dimensions for pixel limits. A later CLI size override can change their scale.

## Sound and portability

For a local one-second file at 24 fps, `cue=sound("tap.wav",at:beat("Hit",12),trim:2,duration:16,volume:.8,fadeIn:2,fadeOut:3,pack:True)` inserts an editable sequencer strip. Trim, duration and fades are frame counts. Playback covers frames 12 through 27. The right handle is exclusive. Fades are linear keys on the scene. Omit `channel` to choose the first free track, or request a channel to reject overlaps. Use [movie review with audio](cinema.md#review-in-motion) for the sequencer mix.

`packAssets()` embeds supported local stills, sounds and fonts in the open project. Save a new copy to keep them. `bundle` runs a trusted entry in its project root, packs the scene, and writes the following files.

| File | Contents |
| --- | --- |
| `scene.blend` | Editable Blender project with supported media packed |
| `source/` | Entry, project Python imports, local input assets, optional base project and explicit additions |
| `bundle.json` | Relative paths, roles, SHA-256 checksums, entry and base, tool versions, render settings and frame range |

The default root is the entry directory. Use `--import-root` for a broader project tree. Use `--input` for an existing base project. A bundle refreshes the entry’s declared components, including imports inside previously saved components. Keep source files and dependencies inside the chosen root. Imported helper assets such as SVGs are captured even when the resulting curves have no external reference. For opaque Python reads, dynamic imports on other code paths or reference material, repeat `--include relative/path`. For an already packed asset, the bundle includes a source inferred from its stored path only when the bytes match the embedded copy. Explicit includes and files actually read by the build are separate inputs. The bundle copies selected files only. Review them before sharing.

After moving a bundle, verify its files and rebuild in a new directory. The root is now `source`. Preserve the original `--no-lib`, base and additional inputs if any.

```sh
asdblend bundle studio --verify --json
asdblend bundle studio/source/vanity.asdb --import-root studio/source \
  --include vanity-review.asdb --output rebuilt
```

Verification checks listed files and required roles. It cannot authenticate a manifest or prove that arbitrary Python will run on another system. File symlinks, external libraries and unsupported Blender dependencies can prevent packaging. Localize dependencies first. Keep project-relative paths in the source. Absolute paths inside arbitrary Python, installed packages, add-ons, simulation caches and an entire toolchain are outside this bundle.

## Reuse verified renders

Pass `--sample-overrides 1:3=4,45=12` to a Cycles batch to spend extra samples on chosen output numbers. The same plan in Python is `overrides={1:4,2:4,3:4,45:12}`. Keep the full plan on every [resume](production.md#resume-a-frame-sequence), including frames outside the current selection. An incompatible plan requires a fresh directory.

To reuse the first 240 frames of a draft after changing the end of a shot, render only 241 through 271 to a second batch, then select the join explicitly.

```sh
asdblend render revised.blend --size 144x256 --depth 8 --samples 12 \
  --frames 241:271 --output tail
asdblend handoff frames --splice 241=tail --frames 1:271 --output revision.json --movie
```

Both sources keep their PNGs, `asdblend.json` and hidden receipts. The first batch supplies frames before 241. The second supplies frame 241 onward. Timing, size, pixel aspect, depth, color mode, transparency and view transform must agree. Each frame needs a matching receipt and intact PNG. Review the last frame before the cut and the first frame after it. The compatibility check does not compare exposure, look, lighting or scene contents. Two batches can pass it and still show a visible jump.

Keep the referenced directories with the [timing file](#read-the-timing-file). The MP4 plays independently. Odd dimensions are padded to even sizes. Preserve the PNGs for lossless picture work.

## Preserve approved audio

```sh
asdblend handoff frames --frames 21:90 --sound mix.wav --movie --output excerpt.json
asdblend handoff frames --frames 1:271 --sound approved.m4a --copy-audio --movie --output approved-picture.json
```

A normal `--sound` file begins at scene start. The movie encoder trims it to the selection, resamples to 48 kHz, pads short audio with silence and encodes AAC. Without a movie the JSON records only the source, hash and time offset.

Use `--copy-audio` with an existing AAC track starting at zero, the full matching duration and a frame range beginning at scene start. This path refuses to trim or re-encode. It verifies packet hashes, timestamps and stream timing before publishing. Movie encoding requires FFmpeg with libx264. Verified audio copying also requires ffprobe. Always review the join, color and audio sync before publishing. See the [production benchmark](outro-benchmark.md).
