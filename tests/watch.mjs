import test from "node:test";
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { createInterface } from "node:readline";
import {
  mkdirSync,
  mkdtempSync,
  readFileSync,
  realpathSync,
  renameSync,
  symlinkSync,
  rmSync,
  utimesSync,
  writeFileSync,
} from "node:fs";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";

const cli = resolve("dist/cli.js");
const cwd = realpathSync(mkdtempSync(join(tmpdir(), "asdb-watch-")));
const opts = { cwd, encoding: "utf8", stdio: "pipe", timeout: 30000 };
const call = (...args) =>
  JSON.parse(execFileSync(cli, [...args, "--json"], opts));
const put = (file, data) => writeFileSync(join(cwd, file), data);
const read = (file) => readFileSync(join(cwd, file));
const scene = "main.asdb";
function save(data) {
  put("saving", data);
  renameSync(join(cwd, "saving"), join(cwd, scene));
}
test.after(() => rmSync(cwd, { recursive: true, force: true }));

async function watching(args, fn, entry = scene) {
  const child = spawn(cli, ["watch", entry, "--json", ...args], {
    cwd,
    stdio: ["ignore", "pipe", "pipe"],
  });
  const lines = [];
  const closed = new Promise((resolve) => child.once("close", resolve));
  let notify;
  for (const input of [child.stdout, child.stderr])
    createInterface({ input }).on("line", (line) => {
      try {
        lines.push(JSON.parse(line));
      } catch {
        lines.push({ message: line });
      }
      notify?.();
    });
  async function wait(predicate) {
    const found = () => lines.find(predicate);
    if (found()) return found();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(
        () => reject(Error("Missing event " + JSON.stringify(lines))),
        15000,
      );
      notify = () => {
        if (found()) {
          clearTimeout(timer);
          resolve(found());
        }
      };
    });
  }
  try {
    return await fn({
      child,
      closed,
      wait,
      revision: (n) => wait((x) => x.revision === n),
    });
  } finally {
    if (child.exitCode === null) child.kill("SIGINT");
    await closed;
    try {
      call("session", "stop");
    } catch {}
  }
}

test("watch debounces editor renames, reports component reasons, keeps unique previews and recovers from errors", async () => {
  const graph = `component part {
    obj=box(1,1,1)
    obj.name="Unit"
}
component copy(part) {
    dup=duplicate(lookup("Unit"))
    dup.location.x=2
}
component fixture {
    cam=camera((0,-6,1))
    cam.name="Side"
}`;
  save(graph);
  await watching(
    [
      "--start",
      "--stop",
      "--preview",
      "review.png",
      "--size",
      "32x32",
      "--views",
      "Camera,Side",
      "--explain",
    ],
    async ({ child, closed, wait, revision }) => {
      const { pid } = await wait((x) => x.watching);
      const first = await revision(1);
      assert.deepEqual(first.built, ["part", "copy", "fixture"]);
      assert.deepEqual(first.preview.size, [64, 32]);
      assert.equal(first.diagnostics.part.created, 2);
      assert.ok(first.diagnostics.part.ms >= 0);
      const png = read("review.png");
      save(graph);
      const revised = graph.replace("box(1", "box(2");
      save(revised);
      const second = await revision(2);
      assert.deepEqual(second.built, ["part", "copy"]);
      assert.deepEqual(second.kept, ["fixture"]);
      assert.deepEqual(second.diagnostics.copy.reasons, ["rebuilt part"]);
      assert.deepEqual(read("review.png"), png);
      assert.notDeepEqual(read("review-0002.png"), png);
      save(revised + "\ncomponent broken {");
      assert.match((await revision(3)).error, /missing }/);
      save(revised.replace("box(2", "missing(2"));
      const failed = await revision(4);
      assert.match(failed.error, /Failed component: part/);
      assert.match(failed.error, /Restored pre-edit snapshot/);
      assert.equal(
        call("inspect", "--object", "Unit", "--fields", "bounds").object.bounds
          .max[0],
        1,
      );
      put("review-0005.png", "existing");
      save(graph);
      assert.match((await revision(5)).error, /review-0005/);
      assert.equal(read("review-0005.png").toString(), "existing");
      save(graph.replace("box(1", "box(3"));
      assert.deepEqual((await revision(6)).built, ["part", "copy"]);
      assert.equal(call("session", "status").pid, pid);
      assert.equal(call("inspect", "--find", "Unit*").matches.length, 2);
      save(
        graph.slice(0, graph.indexOf("component copy")) +
          graph.slice(graph.indexOf("component fixture")),
      );
      const reset = await revision(7);
      assert.deepEqual(reset.built, ["part", "fixture"]);
      assert.deepEqual(reset.changed.removed, ["Unit.001"]);
      assert.deepEqual(call("inspect", "--changed").changed, reset.changed);
      assert.equal(call("inspect", "--find", "Unit*").matches.length, 1);
      child.kill("SIGINT");
      assert.equal(await closed, 0);
      assert.throws(() => call("session", "status"), /No running session/);
    },
  );
});

test("watch discovers a parent import root and respects opt-out", async () => {
  mkdirSync(join(cwd, "shared"));
  mkdirSync(join(cwd, "shots"));
  const entry = "shots/show.asdb";
  put("shared/look.py", "size=2");
  put(entry, "py { from shared.look import size }\nobj=box(size,1,1)");
  assert.throws(
    () => call("watch", entry, "--import-root", "shared"),
    /containing the source/,
  );
  assert.throws(
    () => call("watch", entry, "--import-root", ".", "--no-imports"),
    /Choose/,
  );
  await watching(
    ["--start", "--import-root", "."],
    async ({ revision }) => {
      const first = await revision(1);
      assert.ok(first.imports.includes(join(cwd, "shared/look.py")));
      put("shared/look.py", "size=4");
      assert.deepEqual((await revision(2)).changedImports, [
        join(cwd, "shared/look.py"),
      ]);
      assert.equal(
        call("inspect", "--object", "Box", "--fields", "bounds").object.bounds
          .dimensions[0],
        4,
      );
      mkdirSync(join(cwd, "shared/config"));
      put("shared/look.py", "from .config import size");
      assert.match((await revision(3)).error, /cannot import name/);
      put("shared/config/__init__.py", "size=9");
      const fixed = await revision(4);
      assert.deepEqual(fixed.changedImports, [
        join(cwd, "shared/config/__init__.py"),
      ]);
      assert.equal(
        call("inspect", "--object", "Box", "--fields", "bounds").object.bounds
          .dimensions[0],
        9,
      );
    },
    entry,
  );
  put("shots/local_size.py", "size=7");
  put(entry, "py { from local_size import size }\nobj=box(size,1,1)");
  await watching(
    ["--start", "--no-imports"],
    async ({ revision }) => {
      const first = await revision(1);
      assert.equal(first.imports, undefined);
      assert.deepEqual(first.changed.added, ["Box"]);
    },
    entry,
  );
});

test("plain watch resets its own baseline and never clobbers a later manual edit", async () => {
  save("x=box(1,1,1)");
  await watching(["--start"], async ({ closed, revision, wait }) => {
    assert.deepEqual((await revision(1)).changed.added, ["Box"]);
    save("x=box(3,1,1)");
    const resized = await revision(2);
    assert.deepEqual(resized.changed, {
      added: [],
      removed: [],
      modified: ["Box"],
    });
    assert.equal(call("inspect", "--find", "Box*").matches.length, 1);
    assert.equal(
      call("inspect", "--object", "Box", "--fields", "bounds").object.bounds
        .max[0],
      1.5,
    );
    save('py { print("Session exited") }\nx=box(4,1,1)\nmissing()');
    const failure = await revision(3);
    assert.match(failure.error, /^Session exited/);
    assert.match(failure.error, /Restored pre-edit/);
    assert.equal(
      call("inspect", "--object", "Box", "--fields", "bounds").object.bounds
        .max[0],
      1.5,
    );
    save("sphere()");
    const replacement = await revision(4);
    assert.deepEqual(replacement.changed, {
      added: ["Sphere"],
      removed: ["Box"],
      modified: [],
    });
    assert.deepEqual(call("inspect", "--changed").changed, replacement.changed);
    put("manual.asdb", 'lookup("Sphere").name="Manual"');
    call("exec", "manual.asdb");
    save("x=box(6,1,1)");
    await wait((x) => x.message?.includes("Watch superseded"));
    assert.equal(await closed, 1);
    assert.equal(call("inspect", "--find", "Manual").matches.length, 1);
  });
});

test("watch follows local packages through syntax errors, deletion and missing transitive imports", async () => {
  mkdirSync(join(cwd, "parts"));
  put("parts/__init__.py", "from .shape import build");
  put(
    "parts/shape.py",
    "from .size import width\nfrom asdblend import box\ndef build(): return box(width,1,1)",
  );
  const path = join(cwd, "parts/size.py");
  const edit = (text) => {
    put("parts/size.py", text);
    utimesSync(path, 1, 1);
  };
  const width = () =>
    call("inspect", "--object", "Box", "--fields", "bounds").object.bounds
      .dimensions[0];
  edit("width=1");
  save("py { from parts import build }\ncomponent body { obj=build() }");
  await watching(["--start", "--explain"], async ({ revision }) => {
    const first = await revision(1);
    assert.ok(first.imports.includes(path));
    assert.equal(width(), 1);
    edit("width=2");
    const second = await revision(2);
    assert.deepEqual(second.changedImports, [path]);
    assert.deepEqual(second.built, ["body"]);
    assert.equal(width(), 2);
    edit("width=");
    assert.match((await revision(3)).error, /SyntaxError.*|invalid syntax/);
    assert.equal(width(), 2);
    edit("from .extra import width");
    assert.match((await revision(4)).error, /parts.extra/);
    put("parts/extra.py", "width=3");
    assert.deepEqual((await revision(5)).built, ["body"]);
    assert.equal(width(), 3);
    rmSync(path);
    assert.match((await revision(6)).error, /parts.size/);
    assert.equal(width(), 3);
    edit("width=4");
    assert.deepEqual((await revision(7)).built, ["body"]);
    assert.equal(width(), 4);
    put("parts/extra.py", "width=5");
    save("component base { obj=box(6,1,1) }");
    assert.deepEqual((await revision(8)).imports, []);
    assert.equal(width(), 6);
  });
});

test("a kept component retains its imports until the next complete build", async () => {
  put("dimensions.py", "size=1");
  const graph = (height) => `component base {
    py { from dimensions import size }
    part=box(size,1,1)
}
component cap { obj=box(1,1,${height}) }`;
  save(graph(1));
  await watching(["--start"], async ({ revision }) => {
    const path = join(cwd, "dimensions.py");
    assert.ok((await revision(1)).imports.includes(path));
    save(graph(2));
    const partial = await revision(2);
    assert.deepEqual(partial.kept, ["base"]);
    assert.ok(partial.imports.includes(path));
    put("dimensions.py", "size=4");
    const third = await revision(3);
    assert.deepEqual(third.changedImports, [path]);
    assert.ok(third.built.includes("base"));
    assert.equal(
      call("inspect", "--object", "Box", "--fields", "bounds").object.bounds
        .dimensions[0],
      4,
    );
  });
});

test("reload and watch isolate same-named modules and cached package children", async () => {
  for (const [dir, value] of [
    ["old", 1],
    ["new", 2],
  ]) {
    mkdirSync(join(cwd, dir, "palette"), { recursive: true });
    put(dir + "/palette/__init__.py", "from .tone import tone");
    put(dir + "/palette/tone.py", "tone=" + value);
    put(dir + "/look.py", "width=" + value);
    put(
      dir + "/main.asdb",
      "py { import look, palette; print(look.width, palette.tone) }",
    );
  }
  const old = "old/main.asdb",
    file = "new/main.asdb";
  assert.equal(
    call("exec", old, "--start", "--threads", "1").stdout.trim(),
    "1 1",
  );
  try {
    assert.equal(call("exec", file, "--reload").stdout.trim(), "2 2");
    put("new/look.py", "raise ValueError('broken look')");
    assert.throws(() => call("exec", file, "--reload"), /broken look/);
    put("old/look.py", "width=7");
    assert.equal(call("exec", old).stdout.trim(), "1 1");
    put("new/look.py", "width=3");
    await watching(
      [],
      async ({ revision }) => {
        const first = await revision(1);
        assert.equal(first.stdout.trim(), "3 2");
        const leaf = join(cwd, "new/palette/tone.py");
        assert.ok(first.imports.includes(leaf));
        put("new/palette/tone.py", "tone=4");
        assert.equal((await revision(2)).stdout.trim(), "3 4");
      },
      file,
    );
  } finally {
    try {
      call("session", "stop");
    } catch {}
  }
});

test("nested DSL edits rebuild only their consumers and recover missing files", async () => {
  put(
    "panels.asdb",
    'use "size.asdb" as spec\nfn panel() { return box(spec.w,1,1,name:"Panel") }',
  );
  save(`component table {
    use "panels.asdb" as parts
    parts.panel()
}
component lightRig { light((0,1,2)) }`);
  await watching(["--start", "--stop"], async ({ revision }) => {
    assert.match((await revision(1)).error, /size.asdb/);
    put("size.asdb", "w=1");
    assert.deepEqual((await revision(2)).built, ["table", "lightRig"]);
    put("size.asdb", "w=4");
    const update = await revision(3);
    assert.deepEqual(update.built, ["table"]);
    assert.deepEqual(update.kept, ["lightRig"]);
    put("size.asdb", "w=");
    assert.match((await revision(4)).error, /size.asdb/);
    put("size.asdb", "w=7");
    assert.deepEqual((await revision(5)).built, ["table"]);
    assert.equal(
      call("inspect", "--object", "Panel", "--fields", "bounds").object.bounds
        .dimensions[0],
      7,
    );
    renameSync(join(cwd, "size.asdb"), join(cwd, "original.asdb"));
    symlinkSync("original.asdb", join(cwd, "size.asdb"));
    assert.match((await revision(6)).error, /size.asdb/);
    renameSync(join(cwd, "original.asdb"), join(cwd, "size.asdb"));
    assert.deepEqual((await revision(7)).kept, ["table", "lightRig"]);
  });
});
