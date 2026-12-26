# asdblend 0.2

A compact language for agents authoring Blender scenes. Compile .asdb into readable Python. Use native Blender objects everywhere. When a helper is missing, put any Python implementation or import inside `py { ... }` and call it immediately.

```text
o = sphere(1)
py {
    def top(v):
        return v.co.z > .7
}
region(o,"cap",top)
displace(o@cap,2cm,key:"Lift")
assign(o,material(base:#ce6746))
```

## Install with Homebrew

```sh
brew install dante-teo/tap/asdblend
asdblend --version
asdblend doctor
```

Homebrew supplies Node and Python. Install Blender separately for execution. If Blender is outside your PATH, set `BLENDER` to its executable. On macOS the standard app path is `/Applications/Blender.app/Contents/MacOS/Blender`.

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

**New in 0.2.1** — Add `--stream` to follow a running job. By default, `run` prints Blender output after it exits. The [camera walkthrough](docs/workflows.md#follow-a-running-job) shows how to print progress, key a camera and check the result. If `keys` or `clearKeys` refuses an edit, use the [action and slot details](docs/workflows.md#scoped-animation-edits) in the error to identify the affected animation.

For an existing project, write `edit.asdb` using its actual object and group names. The [Cube example](examples/edit.asdb) assumes no prior shape keys or group named `top`. Both [study](examples/study.asdb) and [native](examples/native.asdb) reset the scene, so use them only for new scenes. Native writes `native.png` and `native.blend` in the working directory.

To run without Node after compilation, generate a standalone file and execute it directly. This example writes a 48×48 one-sample preview to `study.png`.

```sh
asdblend compile examples/study.asdb -o study.py
blender -b --factory-startup -t 1 --python-exit-code 1 -P study.py
```

**Output safety.** Use fresh paths for `-o`, `--keep`, `--output` and images. The CLI saves a project copy only when given `--output`. Scripts can also write their own files. See [render behavior](docs/api.md#render-destinations) and [diagnostics](docs/compatibility.md#troubleshooting).

## Agent Skill

Install the optional [Agent Skill](skills/asdblend/SKILL.md) separately from GitHub in the project where you want to use it.

```sh
pnpm dlx skills add dante-teo/asdblend --skill asdblend -a codex
```

Alternatively use `npx skills add dante-teo/asdblend --skill asdblend -a codex`. The skill provides instructions for agents. It does not install Blender or the compiler. See [verification instructions](docs/compatibility.md#reproduce-the-verification) for testing the archive and local skill in isolation.

## Measured authoring cost

Across [20 paired examples](docs/benchmarks.md), the sources used 411 tokens in asdblend and 1,177 in Blender Python. Properties tied, and imports and inline Python cost more in asdblend. The report separates one-time documentation and library costs from source tokens.

[Language](docs/language.md) · [API](docs/api.md) · [Architecture](docs/architecture.md) · [Benchmarks](docs/benchmarks.md) · [Tests and limits](docs/compatibility.md) · [Homebrew releases](docs/releases.md)

## License

[MIT](LICENSE) © 2026 Dante Teo.
