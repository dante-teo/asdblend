import { getEncoding } from "js-tiktoken";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { compile, lex } from "../dist/compiler.js";

// Both sides receive the same completed model and empty script namespace
// apart from their version's runtime helpers. Each revision stands alone.
const tasks = [
  {
    name: "Cuff on posed shin",
    frame: 11,
    focus: [0.12, 0.13, 0.24],
    extent: 0.78,
    shared: `r=lookup("Finch")
o=loft([(.232,.107,.107),(.259,.107,.107)],caps:False)
o.location.x=.12
assign(o,lookup("Lens").active_material)`,
    old: `p=r.pose.bones["Shin.L"]
o.parent=r
o.parent_type="BONE"
o.parent_bone=p.name
py {
    from mathutils import Matrix
    o.matrix_parent_inverse=(r.matrix_world @ p.matrix @ Matrix.Translation((0,p.bone.length,0))).inverted()
}`,
    current: `attach(o,r,"Shin.L")`,
  },
  {
    name: "Tapered aerial",
    frame: 1,
    focus: [-0.34, 0, 1.99],
    extent: 0.54,
    old: `py { from math import cos,sin,tau }
fn at(u,v) {
    radius=.026-.022*v
    return (-.4+radius*cos(tau*u),.04+radius*sin(tau*u),1.93+.23*v)
}
o=grid(12,13,at,wrap:True)`,
    current: `p=spline([(-.4,.04,1.93),(-.4,.04,2.16)])
o=tube(p,profile([(0,.026),(1,.004)]),resolution:13,caps:False)`,
    finish: 'assign(o,lookup("Rim").active_material)',
  },
  {
    name: "Curved belt inlay",
    frame: 1,
    focus: [0, -0.1, 1.05],
    extent: 0.6,
    old: `py { from math import cos,sin,tau }
fn at(u,v) {
    a=tau*(.6+.3*u)
    return (.235*cos(a),.179*sin(a),1.03+.025*v)
}
o=grid(24,4,at)`,
    current: `band=loftSurface([(1.03,.235,.179),(1.055,.235,.179)])
o=grid(24,4,surfacePatch(band,u:(.6,.9)))`,
    finish: 'assign(o,lookup("Lens").active_material)',
  },
  {
    name: "Deck lights",
    frame: 1,
    focus: [0.75, 0, 0.06],
    extent: 1.8,
    shared: `lamp=box(.18,.1,.09)
assign(lamp,lookup("Lens").active_material)
lamp.hide_render=True`,
    old: `py { import bpy }
for i in range(9) {
    o=bpy.data.objects.new("Guide",lamp.data)
    bpy.context.collection.objects.link(o)
    o.location=(.75,-2+.5*i,.045)
}`,
    current: `o=alongPath(lamp,spline([(.75,-2,.045),(.75,2,.045)]),9,align:False)`,
    probe: "lamps",
  },
  {
    name: "Looping head nod",
    frame: 8,
    focus: [0, 0, 1.78],
    extent: 1.06,
    shared: `r=lookup("Finch")
values=[(1,0),(7,14deg),(13,0),(19,-8deg),(25,0)]`,
    old: `keys(r,'pose.bones["Head"].rotation_euler.x',values,interpolation:"LINEAR")
ad=r.animation_data
a=ad.action
ad.action=None
s=ad.nla_tracks.new().strips.new("Nod",2,a)
s.repeat=4
s.extrapolation="NOTHING"`,
    current: `a=clip("Nod",24,loop:True)
track(a,r,"Head","rotation_euler.x",values)
play(r,a,start:2,repeat:4)`,
    probe: "pose",
  },
];

const tmp = mkdtempSync(join(tmpdir(), "asdb-courier-"));
const read = (f) => readFileSync(f, "utf8");
const enc = getEncoding("o200k_base");
const tokens = (s) => enc.encode(s).length;
const inline = (s) =>
  lex(s).reduce(
    (n, t) => n + (t.raw ? tokens(t.raw.map(([line]) => line).join("\n")) : 0),
    0,
  );
const character = resolve("examples/courier.asdb");
const version = JSON.parse(read("package.json")).version;
const versions = ["old", "current"];
try {
  const legacy = execFileSync("git", ["show", "v0.3.0:runtime.py"], {
    encoding: "utf8",
  });
  const input = {
    runtime: { old: legacy, current: read("runtime.py") },
    tasks: tasks.map((task) => {
      const edits = {};
      for (const v of versions) {
        const source = [task.shared, task[v], task.finish]
          .filter(Boolean)
          .join("\n");
        edits[v] = {
          source,
          code: compile(source, true, true).code,
          tokens: tokens(source),
          inline: inline(source),
        };
      }
      return { ...task, edits };
    }),
  };
  writeFileSync(join(tmp, "tasks.json"), JSON.stringify(input));
  const run = (cmd, args) =>
    execFileSync(cmd, args, {
      cwd: tmp,
      stdio: "pipe",
      maxBuffer: 128 * 1024 ** 2,
    });
  run(resolve("dist/cli.js"), [
    "run",
    character,
    "--threads",
    "1",
    "--output",
    "courier.blend",
  ]);
  run(process.env.BLENDER || "blender", [
    "-b",
    "--factory-startup",
    "--disable-autoexec",
    "-t",
    "1",
    "--python-exit-code",
    "1",
    "-P",
    resolve("bench/character.py"),
  ]);
  const report = JSON.parse(read(join(tmp, "results.json")));
  const rows = input.tasks.map(({ name, edits }, i) => {
    const r = report.results[i];
    return [
      name,
      edits.old.tokens,
      edits.current.tokens,
      edits.old.inline,
      edits.current.inline,
      r.old.toFixed(2),
      r.current.toFixed(2),
      r.changed,
      r.mae.toFixed(6),
    ];
  });
  const total = (i) => rows.reduce((sum, row) => sum + row[i], 0);
  const summary = `${total(1)} source tokens on 0.3.0 and ${total(2)} on ${version} (${((1 - total(2) / total(1)) * 100).toFixed(1)}% reduction). Inline Python accounts for ${total(3)} and ${total(4)} of those tokens respectively.`;
  const md = `# Character revision benchmark

The [Finch scene](../examples/courier.asdb) uses ${tokens(read(character))} source tokens including ${inline(read(character))} inline Python tokens. It is built once with asdblend ${version}. Both runtimes start each edit from an identical copy of that file. This compares the cost of **revisions**. It excludes creating the original model, helper implementation, docs lookup, and agent retries.

![Finch in the station](courier.png)

${summary}

Revision | Old tokens | New tokens | Old inline | New inline | Old ms | New ms | Changed pixels | Mean RGB difference
---|---:|---:|---:|---:|---:|---:|---:|---:
${rows.map((r) => r.join(" | ")).join("\n")}

All ${rows.length * 6} scripted edit runs completed without execution errors. Blender ${report.blender} checked evaluated geometry, instance positions or bone poses according to the task. Changed pixels compare the current edit with the untouched fixture. Mean RGB difference compares old and new edits under the same camera, light, pose and seed in decoded linear color at 96×96, two Cycles samples, one thread. Small differences can result from stochastic sampling and object ordering. The checks cover these specific views and properties.

Reproduce with \`pnpm bench:character\` from a checkout with the v0.3.0 tag. The paired scripts in bench/character.mjs use the current compiler for both sources and the tagged or working tree runtime. Blender probes in bench/character.py take the median of three warm executions per side, alternating order, including Python execution and view layer update. Timings exclude file loading, runtime preload, DSL compilation, rendering and verification. Token counts use o200k_base. The ordinary test suite checks the walk at every frame, hair topology and jacket weight coverage.
`;
  writeFileSync("docs/character-benchmark.md", md);
  console.log(summary);
} finally {
  rmSync(tmp, { recursive: true, force: true });
}
