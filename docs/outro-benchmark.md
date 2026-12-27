# Rebuilding a production shot

This opt-in test requires the approved Anna v9 Blender file, Blender 5.3.1 and a checkout containing the Git tag `v0.5.0`. No client files are distributed.

```sh
pnpm bench:outro /path/to/approved.blend --proofs
```

The harness disables automatic script execution, works in a private temporary directory and hashes the inputs before and after. Skip both optional flags to avoid rendering. The scene contains 1,445 objects, 144 materials, 34,500 strands and nine sound strips.

## Authoring effort

The [three implementations](../bench/outro.mjs) use the same fixture and [Blender assertions](../bench/outro.py). The 0.5.0 comparison loads `runtime.py` from that tag. It uses existing operations such as `keys`, `duplicate`, `parent` and `replaceMaterial` where applicable. Both asdblend versions run preloaded code. In a separate check, recompiling each baseline input with the tagged 0.5.0 compiler produced identical edit code. The harness also compares all 118 public helper signatures from 0.5.0, checking that existing parameter order and defaults survive and any appended arguments are optional.

| Task | Direct Python tokens | 0.5.0 tokens | 0.8.0 tokens |
| --- | ---: | ---: | ---: |
| Recreate camera, lens, aim and focus | 198 | 161 | 8 |
| Duplicate a drawer with a new finish | 97 | 92 | 19 |
| Recreate the contact-card mask | 35 | 22 | 11 |
| Rebuild nine packed sound strips | 45 | 50 | 35 |
| Build a reduced set from an empty scene | 1,148 | 755 | 516 |

The four edits together used 325 tokens in 0.5.0 and 73 in 0.8.0, a 77.5% reduction. The independent build used 31.7% fewer tokens than 0.5.0. It includes the camera move, so it is counted separately. These are authored source tokens using o200k_base, including inline Python and comments. Fixture extraction, shared helpers, assertions, review time and agent retries are excluded. See [the paired benchmark](benchmarks.md) for shared runtime cost. These counts measure these specific scripts. They do not measure production time.

The shorter scripts took a little longer to execute in this warm run. The camera edit took 1.01 s on 0.5.0 and 1.13 s on 0.8.0. The reduced build took 30.4 ms and 38.5 ms respectively. The five miniatures from each reduced build took about 64 ms to render. Repeated measurements would be necessary to draw speed conclusions.

## Reconstruct the dolly

All three versions receive the same eleven position, target and lens poses sampled at the original position keys. Each starts from an unanimated camera copy with reset position, orientation, lens and focus. The independent reference is the retained camera, including its 271 rotation and focus samples.

Each implementation matched all three position and three Euler components, lens and manual focus distance at **541 times**, every frame and half-frame from 1 through 271. Maximum absolute error was zero. Frames 1, 60, 93, 169 and 271 had **zero changed pixels** between the original and the asdblend camera rebuilds at 54×96 with one Cycles CPU sample, one thread and denoising off. This checks camera reconstruction against existing geometry and lighting.

## Edit the real hierarchy and reveal

The drawer contains a root and 323 descendants. Each implementation retained object transforms, every parent edge, shared object data and the original materials. Each changed exactly one slot on the copy. The shader trial clears animation on a copy of the contact-card material, reconstructs its three input keys and checks 541 evaluations against the source curve. All matched exactly.

## Build from an empty scene

The [direct Python](../bench/rebuild.py), [0.5.0](../bench/rebuild-0.5.asdb) with [camera code](../bench/dolly-0.5.asdb), and [current](../bench/rebuild.asdb) builds each start in a fresh empty factory scene. Each receives the same poses, drawer slide and reveal values. The new scenes use no client geometry, branding or sound.

Each has 26 objects including a tray with twelve parts, a tabletop, backdrop, card, vase and stems, plus the automated camera and lighting. The test compares object types, transforms and dimensions at the end, checks camera motion at 541 times and verifies tray travel and lettering opacity on all 271 whole frames. The three reduced builds matched one another on all five proof frames. The retained scene is a separate, more elaborate design.

An early trial exposed a one-pixel difference on two frames from different light rotation conversions. The benchmark now compares transforms as well as pixels and uses the same matrix representation in all three versions. Reported timings include edit execution inside one warm Blender process. They exclude startup, CLI source compilation and validation.

For a larger example without private inputs, build the [fictional studio](products.md) with 268 objects, 3,920 hair curves, linked variants, wrapped text and imported paths. Its full composition, lighting and materials are outside the timing comparison.

## Validate and deliver the retained shot

On 0.8.0 the checks run before any camera reconstruction, at the original 2160×3840 projection. They sample all 271 focus distances, four silhouette grids per row at 160, 181, 218 and 271, and all 17 frames of the final hold from 255 through 271. The peak optical-axis focus error was 0.00000113 Blender units. The booking row moved up to 6.98 pixels per frame during the reveal.

| Surface | Minimum sampled visible fraction | Final hold drift in pixels |
| --- | ---: | ---: |
| Services | 94.0% | 0.297 |
| Booking | 100% | 0.192 |
| Phone | 100% | 0.144 |
| Instagram | 87.5% | 0.164 |
| Facebook | 81.0% | 0.283 |
| RedNote | 81.5% | 0.402 |

Each 16×16 ray grid tests a visible contact-card mesh. The hidden template is excluded. Some surfaces crossed the frame edges during the reveal. On the final frame, an initial viewport test reported 59 blocked rays on the lowest surface. Filtering objects disabled for Cycles camera rays removed 32 false hits from leaves used only to cast shadows. The remaining 27 rays hit pampas. The grid tests planar geometry, including its transparent pixels, so these counts alone cannot establish text legibility.

The sound trial rebuilds nine packed strips in a new scene. It uses a temporary directory for their source bytes and compares the original and rebuilt channel, handle interval, content start and duration, volume, pan, mute state and packed bytes. All three implementations passed. The current helper runs in a normal Python loop. No special syntax or dependency on this project is needed.

To include a full-length delivery trial, pass a separate authorized AAC track. This mode requires FFmpeg with libx264 and ffprobe. The trial creates a bundle using a private copy of the packed scene as its base. It moves the bundle and original input directory, verifies the copied files, and renders from the moved project. Temporary media are removed after the run.

```sh
pnpm bench:outro /path/to/approved.blend --proofs --delivery /path/to/approved.m4a
```

A local trial rendered 271 native times at 54×96 on a single Cycles CPU thread, one sample per frame and three on the final frame. An identical resume reused all 271 PNGs. Handoff verified the sequence, copied the audio, and produced a 60 fps H.264 MP4. The entire file decoded. Both streams ran 4.516667 seconds, and all 213 AAC packet payloads, timestamps and durations matched the input. In a separate check the packet digest matched the retained master, and OpenCut 1.18.0 independently read 271 frames at 60 fps. OpenCut is optional. The low-resolution proof tests the workflow. It makes no claim about native-resolution visual quality, full-scene reconstruction or subjective audio sync.
