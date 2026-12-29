# asdblend

**Script a Blender shot. Open the result and keep editing.**

Build a set, direct a camera or revise an existing `.blend` from your terminal or coding agent. asdblend turns short `.asdb` scripts into Blender Python. The meshes, materials, shape keys and animation curves stay editable in Blender.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/vanity.png">
  <img src="docs/vanity.webp" width="100%" alt="Five moments from one camera move, from an open makeup drawer past dried flowers to the Luma Atelier mirror reveal">
</picture>

*One camera move, shown in five looping excerpts.* [Direct the shot](examples/vanity.asdb) · [Explore the set](examples/vanity.py) · [Check the reveal](examples/vanity-review.asdb)

[Get started](#get-started) · [Use with Codex](#use-with-codex) · [Rebuild the shot](#rebuild-the-shot) · [Examples](#examples) · [API](docs/api.md) · [Tested versions](docs/compatibility.md#choose-a-version)

## Get started

Install [Blender](https://www.blender.org/download/) separately. On macOS, Homebrew supplies Node and Python.

```sh
brew install dante-teo/tap/asdblend
asdblend --version
asdblend doctor
```

<details>
<summary>Run the latest checkout with Node 22+, pnpm and Python 3</summary>

Clone the repository or skip the first two lines if you’re already at its root. Use `./dist/cli.js` in place of `asdblend` below. Check the version if the tap trails this checkout.

```sh
git clone https://github.com/dante-teo/asdblend.git
cd asdblend
pnpm install --frozen-lockfile
pnpm build
./dist/cli.js doctor
```

Set `BLENDER` or `PYTHON` to the executable path if discovery fails. See [tested versions and diagnostics](docs/compatibility.md).

</details>

### Turn the default cube into a copper study

Save this as `copper.asdb`. The script rounds the edges, replaces the factory material and adds a soft light.

```text
cube = lookup("Cube")
bevel(cube,12cm)
replaceMaterial(cube,material(#e89857,metallic:.7,rough:.25))
light((-3,-4,5),600,type:"AREA",size:4,target:(0,0,0))
```

```sh
asdblend run copper.asdb --threads 1 --output copper.blend
asdblend preview copper.blend --size 192x192 --samples 32 -o copper.png
```

Open `copper.png` to see the highlights. Open `copper.blend` to adjust the bevel modifier or change the material. To see the Python behind it, run `asdblend compile copper.asdb -o copper.py`. The generated script can run directly in Blender without Node or asdblend.

### Give the camera a move

Append these lines to the script with asdblend 0.6+. Each pose gives a frame, camera position, target and lens in millimeters.

```text
cam = lookup("Camera")
aim = cameraPath(cam,[
    (1,(-4,-6,3),(0,0,0),48),
    (25,(0,-6,2),(0,0,0),44),
    (49,(4,-6,3),(0,0,0),48)
])
```

```sh
asdblend run copper.asdb --threads 1 --output move.blend
asdblend preview move.blend --frames 1,25,49 --columns 3 --size 144x112 --samples 32 -o move.png
```

![Copper cube at frames 1, 25 and 49](docs/copper.png)

For custom operations, put ordinary Python or imports inside `py { ... }` and call your functions alongside built-in helpers. See [the language guide](docs/language.md) and [a complete focus pull](examples/dolly.asdb).

## Use with Codex

Install the [agent skill](skills/asdblend/SKILL.md) in your working project, separately from the CLI. Use the checkout path instead of `dante-teo/asdblend` to install a local revision.

```sh
pnpm dlx skills add dante-teo/asdblend --skill asdblend -a codex
```

Try this after the copper example.

> Use $asdblend to inspect copper.blend. Make a brushed silver version, keep the camera and lighting fixed, and show me both renders side by side. Save the new scene as silver.blend and keep the original intact.

[Profile a saved scene](docs/profile.md) with `asdblend profile office.blend`. Add `--benchmark hair` to measure native hair density changes against a full-density render.

For repeated edits, [keep Blender running](docs/live.md), checkpoint the scene and compare revisions before saving. Discover helpers with `asdblend api --search "camera path"` and inspect the exact signature with `asdblend api cameraPath`.

**Work on trusted files.** Scripts and imports have Blender Python’s access to your machine. Use fresh output paths and save a copy before stopping a session. Temporary checkpoints disappear on stop.

## Rebuild the shot

From this checkout, [the vanity project](docs/products.md) builds the drawer, linked bottles, flowers and editable lettering from source. The camera travels through the set over 271 frames at 60 fps. Run the [0.8 project checks](docs/reliability.md) against the saved scene, then render five actual frames.

```sh
./dist/cli.js bundle examples/vanity.asdb --include vanity-review.asdb --output studio
./dist/cli.js bundle studio --verify
./dist/cli.js run studio/source/vanity-review.asdb --input studio/scene.blend --threads 1
./dist/cli.js preview studio/scene.blend --frames 1,37,92,140,271 --columns 5 --size 128 --scene-settings -o studio.png
```

Open `studio/scene.blend` to explore the set. For a playable review, use [MP4 preview](docs/cinema.md) with FFmpeg and libx264. [Try the eight-frame delivery walkthrough](docs/reliability.md#try-resume-on-eight-frames) to resume a render and inspect the timing file.

## Examples

### Build a set in plain .asdb

The [studio](examples/studio.asdb) imports desks and chairs in separate [components](docs/language.md#components). Changing a chair rebuilds the seating while keeping the desks and lighting. In this checkout, list a library's functions without running it, then [build and revise the set](docs/production.md#reuse-asdb-files).

```sh
./dist/cli.js api examples/chair.asdb
./dist/cli.js run examples/studio.asdb --threads 1 --output set.blend
```

[Swivel chairs](examples/chair.asdb) show how to reuse settings with `preset`, change the number of spokes and swap upholstery. Get several signatures in one call with `./dist/cli.js api preset disk ring ellipsoid`.

[Two workstations](examples/office.asdb) use local coordinates, rounded tops, linked keycaps, editable handles and a complete second desk. [Learn how to build parts](docs/products.md#build-in-local-coordinates). Use asdblend 0.9.0 or later for these helpers and local libraries. Check installed builds with `asdblend api group`.

```text
desk=group("Desk",at:(2m,0,0),rotation:(0,0,30deg))
oak=material(#976644)
box(160cm,80cm,6cm,parent:desk,name:"Top",at:(0,0,73cm),corner:6cm,bevel:8mm,material:oak)
```

### Rig a character and check the silhouette

![Finch, a station courier rendered from four cameras](docs/courier.png)

[Finch](examples/courier.asdb) has a fitted jacket, swept hair and a repeating walk. [Build the geometry](docs/procedural.md) or [compare five revisions](docs/character-benchmark.md).

### Frame one animation for two screens

![A compass with a moving needle at three times in portrait and landscape](docs/workshop.png)

[The compass](examples/workshop.asdb) checks the needle against the dial and tests both cameras at half-frames. [Review multiple scenes](docs/production.md) or [edit an existing camera key](docs/workflows.md).

### Compare a local change

![Two camera views of the procedural portrait](docs/portrait.png)

[The portrait](examples/portrait.asdb) separates the face and hair into components. [Watch edits](docs/live.md#watch-a-source-file), rebuild affected parts and [compare the workflow](docs/workflow-benchmark.md).

## How much code does it save?

Across [34 paired examples](docs/benchmarks.md), asdblend used **1,026 source tokens** against **2,739** for direct Blender Python. The shared runtime and skill instructions cost extra. Small edits can be cheaper in Python.

On [a production outro](docs/outro-benchmark.md), four edits dropped from 325 source tokens in 0.5 to 73 in 0.8. The rebuilt camera matched all 541 frame and half-frame samples. Five 54×96 test renders matched pixel for pixel with the original geometry and lighting. These measurements cover script length and output accuracy. [Agent time and retries](docs/agent-benchmark.md) need separate trials.

[Architecture](docs/architecture.md) · [Testing](docs/compatibility.md) · [Releases](docs/releases.md) · [MIT license](LICENSE) © 2026 Dante Teo
