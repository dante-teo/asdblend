# asdblend 0.1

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

## First run

From the checkout, use Node 22+, pnpm and Python 3 to build and check a script. Blender is required to run it. See [tested versions](docs/compatibility.md). Only execute trusted sources and imports. They have the same access as Blender Python.

```sh
pnpm install
pnpm build
export PATH="$PWD/dist:$PATH"
asdblend doctor
asdblend api displace
asdblend check examples/edit.asdb
asdblend run examples/edit.asdb --threads 1 --output edited.blend
```

Open `edited.blend`, select **Cube** and switch the **Lift** shape key between 0 and 1. The top vertices should move along their normals. This example starts from Blender’s default Cube and needs no render. Use a new output name on each run.

## Choose a workflow

| Goal | Command |
| --- | --- |
| Find a helper | `asdblend api` or `asdblend api render --json` |
| Inspect generated Python on stdout | `asdblend compile examples/study.asdb` |
| Edit a project and retain the generated script | `asdblend run edit.asdb --input base.blend --output candidate.blend --keep debug.py --threads 1` |
| Run the Python-only example | `asdblend run examples/native.asdb --no-lib --threads 1` |

For an existing project, write `edit.asdb` using its actual object and group names. The [Cube example](examples/edit.asdb) assumes no prior shape keys or group named `top`. Both [study](examples/study.asdb) and [native](examples/native.asdb) reset the scene, so use them only for new scenes. Native writes `native.png` and `native.blend` in the working directory.

To run without Node after compilation, generate a standalone file and execute it directly. This example writes a 48×48 one-sample preview to `study.png`.

```sh
asdblend compile examples/study.asdb -o study.py
blender -b --factory-startup -t 1 --python-exit-code 1 -P study.py
```

**Output safety.** Use fresh paths for `-o`, `--keep`, `--output` and images. The CLI saves a project copy only when given `--output`. Scripts can also write their own files. See [render behavior](docs/api.md#render-destinations) and [diagnostics](docs/compatibility.md#troubleshooting).

## Installation

```sh
pnpm pack
# In a separate project
pnpm add /absolute/path/to/asdblend-0.1.0.tgz
pnpm exec asdblend --help
pnpm dlx skills add /absolute/path/to/asdblend --skill asdblend -a codex -y
```

The compiler and Agent Skill install separately. The skill command uses the repository directory. Run `sh tests/install.sh` to verify both installations in a temporary project. The package is unpublished and this checkout has no remote configured. See the [Skills CLI](https://github.com/vercel-labs/skills) and [skill specification](https://agentskills.io/specification).

After publication, intended compiler commands are `npm install -g asdblend`, `pnpm add -g asdblend`, `npx asdblend --help` and `pnpm dlx asdblend --help`. For a future public repository, substitute its actual owner in `npx skills add OWNER/asdblend` or `pnpm dlx skills add OWNER/asdblend`. These remote paths are unverified.

## Measured authoring cost

Across [12 paired examples](docs/benchmarks.md), the sources used 201 tokens in asdblend and 591 in Blender Python. Properties tied, and imports and inline Python cost more in asdblend. The report separates one-time documentation and library costs from source tokens.

[Language](docs/language.md) · [API](docs/api.md) · [Architecture](docs/architecture.md) · [Benchmarks](docs/benchmarks.md) · [Tests and limits](docs/compatibility.md)
