# asdblend 0.3.0

Build, inspect and revise Blender scenes from an agent or the terminal. Keep Blender open across edits, or compile .asdb into standalone Python. Use native Blender objects throughout. When a helper is missing, put any Python implementation or import inside `py { ... }` and call it immediately.

```text
head = ellipsoid((.8,.75,1),name:"Head")
patch = near(head,(.34,-.66,0),.32)
deform(patch,(0,-2cm,0),key:"Cheek")
assign(head,procedural(#c87c64,#edaa89,scale:90,bump:.2mm))
```

## Try the live workflow

![Two views from the included portrait example](docs/portrait.png)

From a checkout with Blender, Python 3 and Node 22+ available, run the following in order. Use new output names.

```sh
pnpm install
pnpm build
./dist/cli.js exec examples/portrait.asdb --start --preview views.png --views Front,ThreeQuarter --size 96x96
./dist/cli.js session checkpoint original
./dist/cli.js inspect --object Face --fields bounds,keys
printf '%s\n' 'lookup("Hair").data.bevel_depth=2cm' | ./dist/cli.js exec - --atomic
./dist/cli.js compare --before original --view Front --object Hair --size 96x96 --output comparison.png
./dist/cli.js session save revised.blend
./dist/cli.js session stop
```

The comparison uses the Front camera for both renders, even if a timeline marker selects another camera. To try another edit from the same starting point, run `./dist/cli.js session rollback original` before stopping. You can reuse `--before original` with a fresh output path.

The [live guide](docs/live.md) covers regional renders, reference overlays and image queries. For animation, see [how to inspect a keyed frame while preserving a live edit](docs/live.md#check-an-animated-property). The [portrait example](examples/portrait.asdb) uses [components](docs/language.md#components) to rebuild changed parts and their declared dependents. New helpers include `loft`, `near`, `deform`, `paint`, `procedural`, `scatter`, `groom` and `alignCamera`. Run `./dist/cli.js api NAME` for signatures and examples.

## Install with Homebrew

```sh
brew install dante-teo/tap/asdblend
asdblend --version
asdblend doctor
```

Check the installed version. The live workflow requires 0.3.0 or later. Use the checkout commands above if the tap still ships an older build. Homebrew supplies Node and Python. Install Blender separately for execution. If Blender is outside your PATH, set `BLENDER` to its executable. On macOS the standard app path is `/Applications/Blender.app/Contents/MacOS/Blender`.

```sh
brew update
brew upgrade dante-teo/tap/asdblend
```

## First run from source

Clone the repository with `git clone https://github.com/dante-teo/asdblend.git` and run `cd asdblend`. Use Node 22+, pnpm and Python 3 to build and check a script. Blender is required to run it. See [tested versions](docs/compatibility.md). Only execute trusted sources and imports. They have the same access as Blender Python.

```sh
pnpm install
pnpm build
./dist/cli.js doctor
./dist/cli.js api displace
./dist/cli.js check examples/edit.asdb
./dist/cli.js run examples/edit.asdb --threads 1 --output edited.blend
```

Open `edited.blend`, select **Cube** and switch the **Lift** shape key between 0 and 1. The top vertices should move along their normals. This example starts from Blender’s default Cube and needs no render. Use a new output name on each run.

## Choose a workflow

Follow the [drawer walkthrough](docs/workflows.md) to inspect a saved scene, edit a camera key and verify both files. It starts with [examples/drawer.asdb](examples/drawer.asdb).

The table uses the installed `asdblend` command. When working from source, substitute `./dist/cli.js` for `asdblend`. The build creates `cli.js`, so adding `dist` to your PATH can still leave an older installation in use. Check available commands with `--help`.

| Goal | Command |
| --- | --- |
| Explore a project | `asdblend inspect base.blend --find "*mirror*" --json` |
| Check camera state | `asdblend inspect base.blend --camera --frame 150` |
| Browse animation | `asdblend api --category animation --examples` |
| Find a helper | `asdblend api` or `asdblend api render --json` |
| Inspect generated Python on stdout | `asdblend compile examples/study.asdb` |
| Edit a project and retain the generated script | `asdblend run edit.asdb --input base.blend --output candidate.blend --keep debug.py --threads 1` |
| Follow Blender output during a long run | `asdblend run scene.asdb --stream --threads 1` |
| Run the Python-only example | `asdblend run examples/native.asdb --no-lib --threads 1` |

Add `--stream` to follow a running job. By default, `run` prints Blender output after it exits. The [camera walkthrough](docs/workflows.md#follow-a-running-job) shows how to print progress, key a camera and check the result. If `keys` or `clearKeys` refuses an edit, use the [action and slot details](docs/workflows.md#scoped-animation-edits) in the error to identify the affected animation.

For an existing project, write `edit.asdb` using its actual object and group names. The [Cube example](examples/edit.asdb) assumes no prior shape keys or group named `top`. Both [study](examples/study.asdb) and [native](examples/native.asdb) reset the scene, so use them only for new scenes. Native writes `native.png` and `native.blend` in the working directory.

To run without Node after compilation, generate a standalone file and execute it directly. This example writes a 48×48 one-sample preview to `study.png`.

```sh
asdblend compile examples/study.asdb -o study.py
blender -b --factory-startup -t 1 --python-exit-code 1 -P study.py
```

**Output safety.** Use fresh paths for `-o`, `--keep`, `--output` and images. Use `--output` or `session save` for a durable project copy. Stopping a session discards its temporary checkpoints. Scripts can also write their own files. See [render behavior](docs/api.md#render-destinations) and [diagnostics](docs/compatibility.md#troubleshooting).

## Agent Skill

Install the optional [Agent Skill](skills/asdblend/SKILL.md) separately from GitHub in the project where you want to use it.

```sh
pnpm dlx skills add dante-teo/asdblend --skill asdblend -a codex
```

Alternatively use `npx skills add dante-teo/asdblend --skill asdblend -a codex`. The skill provides instructions for agents. It does not install Blender or the compiler. See [verification instructions](docs/compatibility.md#reproduce-the-verification) for testing the archive and local skill in isolation.

## Measured authoring cost

The [five-edit replay](docs/workflow-benchmark.md) checks the same portrait revisions with direct Blender Python, 0.2.1 and the live CLI. On the tested Mac, the median time for five edits fell from 4.54 seconds with 0.2.1 to 1.32 seconds with 0.3.0. Both used five CLI calls. The first preview took about 0.9 seconds in both versions. Subsequent revisions averaged 901 ms with 0.2.1 and 100 ms in the live session. These scripted runs used 48 × 48 previews and omitted `--frame`. See the [agent trial protocol](docs/agent-benchmark.md) for recording actual model usage and retries.

Across [20 paired examples](docs/benchmarks.md), the sources used 411 tokens in asdblend and 1,177 in Blender Python. Properties tied, and imports and inline Python cost more in asdblend. The report separates one-time documentation and library costs from source tokens.

[Language](docs/language.md) · [API](docs/api.md) · [Architecture](docs/architecture.md) · [Benchmarks](docs/benchmarks.md) · [Tests and limits](docs/compatibility.md) · [Homebrew releases](docs/releases.md)

## License

[MIT](LICENSE) © 2026 Dante Teo.
