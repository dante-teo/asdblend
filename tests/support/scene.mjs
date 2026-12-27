import { execFileSync, spawnSync } from "node:child_process";
import {
  mkdtempSync,
  readFileSync,
  realpathSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import assert from "node:assert/strict";

export function movieTools() {
  const list = spawnSync("ffmpeg", ["-hide_banner", "-encoders"], {
    encoding: "utf8",
  });
  return (
    list.status === 0 &&
    /\blibx264\s/.test(list.stdout) &&
    /\baac\s/.test(list.stdout) &&
    spawnSync("ffprobe", ["-version"]).status === 0
  );
}

export function workspace(t) {
  const cwd = realpathSync(mkdtempSync(join(tmpdir(), "asdb-test-")));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const put = (name, content) =>
    writeFileSync(join(cwd, name), content, { flag: "wx" });
  const get = (name) => readFileSync(join(cwd, name));
  const exec = (bin, ...args) =>
    execFileSync(bin, args, {
      cwd,
      stdio: "pipe",
      timeout: 90_000,
      encoding: "utf8",
    });
  const call = (...args) => exec(resolve("dist/cli.js"), ...args);
  const json = (...args) => JSON.parse(call(...args, "--json"));
  const fails = (pattern, ...args) =>
    assert.throws(
      () => call(...args),
      (e) => e.status === 1 && pattern.test(e.stderr + e.stdout),
    );
  function run(name, source, ...args) {
    put(name + ".asdb", source);
    try {
      return call("run", name + ".asdb", "--threads", "1", ...args);
    } catch (e) {
      throw new Error(e.stderr + e.stdout, { cause: e });
    }
  }
  return { cwd, put, get, exec, call, json, fails, run };
}
