import test from "node:test";
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { createInterface } from "node:readline";
import {
  mkdtempSync,
  readFileSync,
  realpathSync,
  renameSync,
  rmSync,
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

async function watching(args, fn) {
  const child = spawn(cli, ["watch", scene, "--json", ...args], {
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
