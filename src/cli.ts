#!/usr/bin/env node
import { compile } from "./compiler.js";
import { parseArgs } from "node:util";
import { spawnSync } from "node:child_process";
import {
  readFileSync,
  writeFileSync,
  mkdtempSync,
  rmSync,
  existsSync,
  lstatSync,
} from "node:fs";
import { resolve, dirname, join } from "node:path";
import { tmpdir } from "node:os";
const version = JSON.parse(
  readFileSync(new URL("../package.json", import.meta.url), "utf8"),
).version;
const runtime = new URL("../runtime.py", import.meta.url);
const help = `asdblend ${version}
doctor [--blender path] [--devices] [--json]
inspect file.blend [--find glob] [--object name | --camera] [--frame N] [--json]
api [name] [--search text] [--category name] [--examples] [--json]
check source.asdb
compile source.asdb [-o file.py] (default stdout)
run source.asdb [--input base.blend] [--output new.blend] [--blender path] [--keep file.py] [--threads N]
--no-lib skips library injection. Trusted code only. --help --version`;
function fresh(path: string) {
  if (lstatSync(path, { throwIfNoEntry: false }))
    throw Error("Refusing existing path " + path);
}
function printReport(
  blender: string,
  file: string | undefined,
  options: Record<string, string | boolean | undefined>,
) {
  const dir = mkdtempSync(join(tmpdir(), "asdblend-report-"));
  try {
    const py = join(dir, "report.py"),
      output = join(dir, "report.json");
    writeFileSync(
      py,
      readFileSync(runtime, "utf8") +
        "\n" +
        readFileSync(new URL("../inspection.py", import.meta.url), "utf8"),
    );
    const r = spawnSync(
      blender,
      [
        "-b",
        "--factory-startup",
        "--disable-autoexec",
        "-t",
        "1",
        ...(file ? [resolve(file)] : []),
        "--python-exit-code",
        "1",
        "-P",
        py,
        "--",
        output,
        JSON.stringify(options),
      ],
      { encoding: "utf8" },
    );
    if (r.error) throw r.error;
    if (r.status || !existsSync(output)) throw Error(r.stdout + r.stderr);
    const data = JSON.parse(readFileSync(output, "utf8"));
    return console.log(
      options.json
        ? JSON.stringify(data)
        : Object.entries(data)
            .map(([k, value]) => k + " " + JSON.stringify(value))
            .join("\n"),
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

function main() {
  const str = { type: "string" } as const,
    bool = { type: "boolean" } as const;
  const {
    values: v,
    positionals: [cmd, file, ...extra],
  } = parseArgs({
    allowPositionals: true,
    options: {
      help: bool,
      devices: bool,
      camera: bool,
      object: str,
      frame: str,
      find: str,
      examples: bool,
      search: str,
      category: str,
      version: bool,
      json: bool,
      "no-lib": bool,
      blender: str,
      threads: str,
      input: str,
      output: str,
      keep: str,
      o: str,
    },
  });
  if (v.version) return console.log(version);
  if (v.help || !cmd) return console.log(help);
  const blender = v.blender || process.env.BLENDER || "blender";
  if (cmd === "inspect" || (cmd === "doctor" && v.devices)) {
    const inspect = cmd === "inspect";
    if (
      extra.length ||
      (inspect
        ? !file?.endsWith(".blend") || !existsSync(file) || v.devices
        : file) ||
      (v.object && v.camera) ||
      (v.frame !== undefined && !/^-?\d+$/.test(v.frame))
    )
      throw Error(help);
    return printReport(blender, file, v);
  }
  if (cmd === "doctor") {
    console.log(
      "asdblend",
      version,
      "Node",
      process.version,
      "runtime",
      existsSync(runtime),
      "Blender 5.3 tested",
    );
    for (const [bin, arg] of [
      [process.env.PYTHON || "python3", "--version"],
      [blender, "--version"],
    ]) {
      const r = spawnSync(bin, [arg], { encoding: "utf8" });
      console.log(bin, r.error || r.stdout.split("\n")[0]);
      if (r.status !== 0) process.exitCode = 1;
    }
    return;
  }
  if (cmd === "api") {
    const source = readFileSync(runtime, "utf8");
    const marker = "# Category: ";
    const search = v.search?.toLowerCase();
    const entries = [
      ...source.matchAll(
        /^def ((\w+)\([^\n]*\)):\n    """(.*?) \| (.*?)"""/gms,
      ),
    ]
      .map((match) => {
        const [, signature, name, details, example] = match;
        const header = source.lastIndexOf(marker, match.index);
        const start = header < 0 ? 0 : header + marker.length;
        const category = source.slice(start, source.indexOf("\n", start));
        return { category, name, signature, details, example };
      })
      .filter(
        (e) =>
          (!file || file === e.name) &&
          (!v.category || e.category === v.category) &&
          (!search ||
            [e.signature, e.details, e.category]
              .join(" ")
              .toLowerCase()
              .includes(search)),
      );
    if (!entries.length) throw Error("Unknown API " + file);
    return console.log(
      v.json
        ? JSON.stringify(entries)
        : entries
            .map(
              (e) =>
                e.signature +
                (file || v.examples ? "\n" + e.details + "\n" + e.example : ""),
            )
            .join("\n"),
    );
  }
  if (
    extra.length ||
    !file?.endsWith(".asdb") ||
    !["run", "check", "compile"].includes(cmd)
  )
    throw Error(help);
  const { code, map } = compile(readFileSync(file, "utf8"), !v["no-lib"]);
  if (cmd === "check") return console.log("Syntax OK");
  const dest = cmd === "compile" ? v.o : v.keep;
  if (dest) {
    if (!dest.endsWith(".py")) throw Error("Expected .py destination");
    writeFileSync(dest, code, { flag: "wx" });
  }
  if (cmd === "compile") {
    if (!dest) process.stdout.write(code);
    return;
  }
  const args = ["-b", "--factory-startup"];
  if (v.threads) {
    if (!/^[1-9]\d*$/.test(v.threads)) throw Error("Expected positive threads");
    args.push("-t", v.threads);
  }
  if (v.input) {
    if (!v.input.endsWith(".blend") || !existsSync(v.input))
      throw Error("Expected existing input .blend");
    args.push(resolve(v.input));
  }
  const q = JSON.stringify;
  args.push(
    "--python-exit-code",
    "1",
    "--python-expr",
    "import sys; sys.path.insert(0," + q(dirname(resolve(file))) + ")",
  );
  const dir = mkdtempSync(join(tmpdir(), "asdblend-"));
  try {
    const py = dest ? resolve(dest) : join(dir, "main.py");
    if (!dest) writeFileSync(py, code);
    args.push("-P", py);
    if (v.output) {
      if (!v.output.endsWith(".blend")) throw Error("Expected .blend output");
      fresh(v.output);
      args.push(
        "--python-expr",
        "import bpy,os; p=" +
          q(resolve(v.output)) +
          ';\nif os.path.lexists(p): raise FileExistsError(p)\nif "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=p,copy=True): raise RuntimeError(p)',
      );
    }
    const r = spawnSync(blender, args, {
      encoding: "utf8",
      maxBuffer: 128 * 1024 ** 2,
    });
    if (r.error) throw r.error;
    process.stdout.write(r.stdout);
    process.stderr.write(r.stderr);
    for (const m of (r.stdout + r.stderr).matchAll(
      /File "([^"]+)", line (\d+)/g,
    )) {
      if (m[1] === py && map[+m[2] - 1])
        console.error(file + ":" + map[+m[2] - 1]);
    }
    process.exitCode = r.status ?? 1;
    if (!r.status && v.output && !existsSync(v.output))
      throw Error("No project saved");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
try {
  main();
} catch (e) {
  console.error(
    process.argv.slice(2).find((x) => x.endsWith(".asdb")) ?? "asdblend",
    e instanceof Error ? e.message : e,
  );
  process.exitCode = 1;
}
