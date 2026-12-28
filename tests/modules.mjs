import assert from "node:assert/strict";
import test from "node:test";
import { mkdirSync, renameSync, symlinkSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { workspace } from "./support/scene.mjs";

test("inspect a DSL library without evaluation and reject unsafe or cyclic references", (t) => {
  const { cwd, put, json, call, fails } = workspace(t);
  put(
    "kit.asdb",
    `missing()
fn _internal() { return 3 }
fn rail(w:8cm,at:(0,0,0)) { return box(w,1,1,at:at) }`,
  );
  assert.deepEqual(json("api", "kit.asdb"), [
    { name: "rail", signature: "rail(w:8cm,at:(0,0,0))", line: 3 },
  ]);
  assert.equal(call("api", "kit.asdb").trim(), "rail(w:8cm,at:(0,0,0))");
  put("entry.asdb", 'use "kit.asdb" as k');
  fails(/requires the runtime/, "check", "entry.asdb", "--no-lib");
  const bad = (source, re) => {
    writeFileSync(join(cwd, "kit.asdb"), source);
    fails(re, "check", "entry.asdb");
  };
  bad('use "entry.asdb" as entry', /module cycle/);
  bad('use "kit.asdb" as k', /module cycle/);
  bad('use "../escape.asdb" as k', /inside the entry directory/);
  bad('use "x.py" as x', /relative .asdb/);
  bad('use "other.asdb"', /expected use/);
  bad("component nested { a=box(1,1,1) }", /components in the entry/);
  bad("\nfn broken(a) {", /kit.asdb:2:/);
  symlinkSync(resolve("examples/office.asdb"), join(cwd, "link.asdb"));
  bad('use "link.asdb" as k', /without symlinks/);
});

test("nested DSL libraries execute once per build with isolated scopes, even after relocation", (t) => {
  const { cwd, put, call, json, exec, get } = workspace(t);
  mkdirSync(join(cwd, "parts"));
  put(
    "parts/材质.asdb",
    `paint=material(#987456)
fn width() { return 46cm }`,
  );
  put(
    "parts/unit.asdb",
    `use "材质.asdb" as look
fn build() {
    return box(look.width(),1,1,name:"Desk",material:look.paint)
}`,
  );
  put(
    "entry.asdb",
    `use "parts/unit.asdb" as kit
use "parts/材质.asdb" as direct
width=0
box=1
o=kit.build()
py {
    assert width==0 and box==1 and "look" not in globals()
    assert kit.look is direct and direct.paint==o.active_material
    assert abs(o.dimensions.x-.46)<1e-6
}`,
  );
  call("compile", "entry.asdb", "-o", "standalone.py");
  assert.ok(!get("standalone.py").toString().includes(cwd));
  const report = json("bundle", "entry.asdb", "--output", "pack");
  assert.equal(report.files, 4);
  renameSync(join(cwd, "parts"), join(cwd, "gone"));
  exec(
    "blender",
    "-b",
    "--factory-startup",
    "-t",
    "1",
    "--python-exit-code",
    "1",
    "-P",
    "standalone.py",
  );
  renameSync(join(cwd, "pack"), join(cwd, "moved"));
  assert.ok(json("bundle", "moved", "--verify").verified);
  call("run", "moved/source/entry.asdb", "--threads", "1");
});

test("module failures point back to original lines", (t) => {
  const { put, fails } = workspace(t);
  put(
    "fails.asdb",
    "// header\n\nfn build() {\n    x=1\n    return missing(x)\n}",
  );
  put("entry.asdb", 'use "fails.asdb" as kit\nkit.build()');
  fails(/fails\.asdb", line 5/, "run", "entry.asdb", "--threads", "1");
});

test("a consumer edit preserves module material identity across nested imports", (t) => {
  const { put, run, json, call } = workspace(t);
  put("paint.asdb", "paint=material(#987456)");
  put("kit.asdb", 'use "paint.asdb" as look');
  const scene = (width) => `component owner {
    use "kit.asdb" as kit
    box(1,1,1,name:"A",material:kit.look.paint)
}
component consumer(owner) {
    use "paint.asdb" as look
    box(${width},1,1,name:"B",material:look.paint)
}
component independent {
    box(1,1,1,name:"C")
}`;
  run("first", scene(1), "--output", "first.blend");
  put("edited.asdb", scene(2));
  call("session", "start", "first.blend", "--threads", "1");
  try {
    const edit = json("exec", "edited.asdb", "--output", "edited.blend");
    assert.deepEqual(edit.built, ["owner", "consumer"]);
    assert.deepEqual(edit.kept, ["independent"]);
    const forced = json("exec", "edited.asdb", "--component", "consumer");
    assert.deepEqual(forced.built, ["owner", "consumer"]);
    assert.deepEqual(forced.kept, ["independent"]);
  } finally {
    call("session", "stop");
  }
  run(
    "proof",
    `a=lookup("A")
b=lookup("B")
py {
    assert b.dimensions.x==2
    assert a.active_material and a.active_material==b.active_material
}`,
    "--input",
    "edited.blend",
  );
});

test("symlinked entries use the real entry directory before and after bundling", (t) => {
  const { cwd, put, call } = workspace(t);
  mkdirSync(join(cwd, "src"));
  put("src/main.asdb", 'use "kit.asdb" as kit\npy { assert kit.width==2 }');
  put("src/kit.asdb", "width=2");
  put("kit.asdb", "width=1");
  symlinkSync("src/main.asdb", join(cwd, "alias.asdb"));
  call("run", "alias.asdb", "--threads", "1");
  call("bundle", "alias.asdb", "--output", "pack");
  call("run", "pack/source/main.asdb", "--threads", "1");
});
