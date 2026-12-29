#!/usr/bin/env node
import { compileEdit, session, printReport, type Options } from "./session.js";
import { compile, signatures } from "./compiler.js";
import { api } from "./api.js";
import { watch } from "./watch.js";
import { createHash } from "node:crypto";
import { parseArgs } from "node:util";
import { StringDecoder } from "node:string_decoder";
import { spawn, spawnSync } from "node:child_process";
import {
  readFileSync,
  writeFileSync,
  mkdtempSync,
  rmSync,
  existsSync,
  lstatSync,
  realpathSync,
  statSync,
} from "node:fs";
import { resolve, dirname, join, relative, sep, isAbsolute } from "node:path";
import { constants, tmpdir } from "node:os";
const version = JSON.parse(
  readFileSync(new URL("../package.json", import.meta.url), "utf8"),
).version;
const runtime = new URL("../runtime.py", import.meta.url);
const help = `asdblend ${version}
doctor [--blender path] [--devices] [--json]
session start [base.blend] [--threads N] | status | checkpoint [name] | rollback [name] | save new.blend | stop
exec source.asdb|- [--component name] [--explain] [--atomic] [--no-lib] [--start [--input base.blend]]
  [--reload [--import-root DIR]] (refresh local Python modules with rollback on failure)
  [--preview new.png] [--object name --fields keys,origin] [--output new.blend] [--stop]
watch source.asdb [--start [--input base.blend]] [--component name] [--explain] [--stop]
  [--import-root DIR | --no-imports] (default: track local Python imports next to the entry)
  [--preview new.png --views names --size N|WxH] (atomic edits, numbered previews, Ctrl-C to end)
profile file.blend [--scene name] [--frame N] [--benchmark hair [--output new.png]] [--json]
inspect [file.blend] [--scene name] [--find glob] [--object name | --camera] [--frame N] [--fields a,b]
  [--changed] [--shared] [--at x,y] [--region x,y,w,h] [--dependents name] [--landmarks names] [--components]
preview [file.blend] [--object name | --region x,y,w,h] [--padding 10%] [--views names] [--columns N]
  --movie --frames 1:60 [--profile motion|look|delivery] [--audio] -o new.mp4 (also exec/watch --preview)
compare [file.blend] (--reference image | --before checkpoint) [--mode sheet|side|overlay|diff] [--opacity 0.5]
  preview and compare accept --view camera --frame N --size N|WxH|native --samples N --output new.png
  [--scene name | --scenes a,b] [--frames 1,1.5,3:6] [--sizes WxH,WxH] [--scene-settings]
  Omit file.blend to use a local session. Add --session name or --json to session commands.
render file.blend --output DIR --frames 1:60 [--scene name] [--view camera] [--fps N]
  [--size N|WxH|native] [--samples N] [--depth 8|16] [--revision key] [--resume [--repair]]
  [--sample-overrides 1:3=4,60=12]
bundle source.asdb --output DIR [--input base.blend] [--include asset]... [--import-root DIR]
bundle DIR --verify
handoff DIR --frames 1:60 --output edit.json [--splice 55=DIR] [--movie] [--sound mix.wav | --sound track.m4a --copy-audio]
api library.asdb [--json] (list top-level functions without executing the file)
api [name ...] [--search text] [--category name] [--examples] [--json]
check source.asdb
compile source.asdb [-o file.py] (default stdout)
run source.asdb [--input base.blend] [--output new.blend] [--blender path] [--keep file.py] [--threads N] [--stream]
--no-lib skips library injection. Trusted code only. --help --version`;
function fresh(path: string) {
  if (lstatSync(path, { throwIfNoEntry: false }))
    throw Error("Refusing existing path " + path);
}

function allowed(v: Options, ...flags: string[]) {
  for (const k of Object.keys(v))
    if (k !== "json" && !flags.includes(k)) throw Error("Unexpected --" + k);
}
function project(file: string) {
  if (!file.endsWith(".blend") || !existsSync(file))
    throw Error("Expected existing input .blend");
  return resolve(file);
}
function projectRoot(directory: string, entry: string, message: string) {
  const root = realpathSync(directory);
  const child = relative(root, realpathSync(entry));
  if (
    root === dirname(root) ||
    !statSync(root).isDirectory() ||
    isAbsolute(child) ||
    child.split(sep)[0] === ".."
  )
    throw Error(message);
  return root;
}
function destination(path: string, suffix: string) {
  if (!path.endsWith(suffix))
    throw Error("Expected " + suffix + " destination");
  fresh(path);
  return resolve(path);
}
function positive(n: string | undefined) {
  if (n !== undefined && !/^[1-9]\d*$/.test(n))
    throw Error("Expected a positive integer");
}

function bufferedRun(
  blender: string,
  args: string[],
  py: string,
  map: number[],
) {
  const { error, stdout, stderr, status } = spawnSync(blender, args, {
    encoding: "utf8",
    maxBuffer: 128 * 1024 ** 2,
  });
  if (error) throw error;
  process.stdout.write(stdout);
  process.stderr.write(stderr);
  return { status, locations: sourceLines(stdout + stderr, py, map) };
}

async function streamRun(
  blender: string,
  args: string[],
  py: string,
  map: number[],
) {
  const child = spawn(blender, args, { stdio: ["ignore", "pipe", "pipe"] });
  const signals = ["SIGINT", "SIGTERM", "SIGHUP"] as const;
  let cancelled: number | undefined;
  let timeout: NodeJS.Timeout | undefined;
  function cancel(signal: (typeof signals)[number]) {
    if (cancelled) return;
    cancelled = 128 + constants.signals[signal];
    child.kill(signal);
    timeout = setTimeout(() => child.kill("SIGKILL"), 5000);
  }
  const locations = new Set<number>();
  function scan(text: string) {
    for (const line of sourceLines(text, py, map)) locations.add(line);
  }
  function forward(
    input: NodeJS.ReadableStream,
    output: NodeJS.WritableStream,
  ) {
    const decoder = new StringDecoder();
    let pending = "";
    // A consumer can close either pipe, even during the final diagnostic write.
    output.on("error", (error: NodeJS.ErrnoException) => {
      input.unpipe(output);
      input.resume();
      if (error.code !== "EPIPE") process.exitCode = 1;
    });
    input.pipe(output, { end: false });
    input.on("data", (chunk: Buffer) => {
      const text = pending + decoder.write(chunk);
      const end = text.lastIndexOf("\n") + 1;
      if (end) scan(text.slice(0, end));
      // Keep enough for a split traceback even if a log never ends its line.
      pending = text.slice(end).slice(-(py.length + 128));
    });
    input.on("end", () => scan(pending + decoder.end()));
  }
  for (const signal of signals) process.on(signal, cancel);
  try {
    forward(child.stdout, process.stdout);
    forward(child.stderr, process.stderr);
    let failure: Error | undefined;
    child.on("error", (error) => {
      failure = error;
    });
    await new Promise<void>((resolve) => child.once("close", () => resolve()));
    if (failure) throw failure;
    return { status: cancelled ?? child.exitCode, locations };
  } finally {
    clearTimeout(timeout);
    for (const signal of signals) process.off(signal, cancel);
  }
}

function* sourceLines(text: string, py: string, map: number[]) {
  for (const [, path, line] of text.matchAll(/File "([^"]+)", line (\d+)/g)) {
    if (path !== py) continue;
    const source = map[Number(line) - 1];
    if (source) yield source;
  }
}

async function main() {
  const str = { type: "string" } as const,
    bool = { type: "boolean" } as const;
  const {
    values: { include, ...v },
    positionals: [cmd, file, ...extra],
  } = parseArgs({
    allowPositionals: true,
    options: {
      help: bool,
      include: { type: "string", multiple: true },
      verify: bool,
      "sample-overrides": str,
      splice: str,
      sound: str,
      "copy-audio": bool,
      session: str,
      start: bool,
      stop: bool,
      preview: str,
      movie: bool,
      audio: bool,
      profile: str,
      benchmark: str,
      component: str,
      explain: bool,
      atomic: bool,
      components: bool,
      changed: bool,
      shared: bool,
      fields: str,
      at: str,
      dependents: str,
      landmarks: str,
      view: str,
      views: str,
      scene: str,
      scenes: str,
      "scene-settings": bool,
      sizes: str,
      size: str,
      fps: str,
      depth: str,
      resume: bool,
      repair: bool,
      revision: str,
      samples: str,
      columns: str,
      region: str,
      padding: str,
      reference: str,
      before: str,
      mode: str,
      opacity: str,
      devices: bool,
      camera: bool,
      object: str,
      frame: str,
      frames: str,
      find: str,
      examples: bool,
      search: str,
      category: str,
      version: bool,
      json: bool,
      "no-lib": bool,
      "no-imports": bool,
      "import-root": str,
      reload: bool,
      blender: str,
      threads: str,
      stream: bool,
      input: str,
      output: str,
      keep: str,
      o: str,
    },
  });
  if (v.version) return console.log(version);
  if (include && (cmd !== "bundle" || v.verify))
    throw Error("--include requires a bundle build");
  for (const [key, value] of Object.entries(v))
    if (value === "") throw Error("Empty --" + key);
  if (v.help || !cmd) return console.log(help);
  if (v.stream && cmd !== "run") throw Error("--stream requires run");
  const blender = v.blender || process.env.BLENDER || "blender";
  function startup(input = v.input) {
    positive(v.threads);
    if (input) v.input = project(input);
  }
  if (cmd === "session") {
    if (extra.length > 1) throw Error(help);
    const arg = extra[0];
    switch (file) {
      case "start":
        allowed(v, "session", "blender", "threads", "input");
        if (arg && v.input) throw Error("Choose one input");
        startup(arg);
        break;
      case "rollback":
      case "checkpoint":
        allowed(v, "session");
        if (arg && !/^[\w-]{1,64}$/.test(arg))
          throw Error("Invalid checkpoint name");
        break;
      case "save":
        allowed(v, "session", "output");
        if (!!arg === !!v.output)
          throw Error("Expected one new .blend destination");
        v.output = destination((arg || v.output)!, ".blend");
        break;
      case "stop":
      case "status":
        allowed(v, "session");
        if (arg) throw Error(help);
        break;
      default:
        throw Error(help);
    }
    return session(file, v, blender, { arg });
  }
  const size = /^(?:native|[1-9]\d*(x[1-9]\d*)?)$/;
  if (
    (v.size && !size.test(v.size)) ||
    v.sizes?.split(",").some((s) => !size.test(s))
  )
    throw Error("Expected size N or WxH or native");
  if (v.frame && !/^-?(?:\d+(?:\.\d+)?|\.\d+)$/.test(v.frame))
    throw Error("Expected a frame number");
  if ((cmd === "bundle" || cmd === "handoff") && v.o) {
    if (v.output) throw Error("Choose one output path");
    v.output = v.o;
    delete v.o;
  }
  if (cmd === "bundle") {
    if (!file || extra.length) throw Error(help);
    if (v.verify) {
      allowed(v, "verify", "blender");
      return printReport(blender, undefined, cmd, {
        ...v,
        output: resolve(file),
      });
    }
    allowed(v, "output", "input", "import-root", "blender", "no-lib");
    if (!v.output || !file.endsWith(".asdb")) throw Error(help);
    fresh(v.output);
    const entry = realpathSync(file);
    const root = projectRoot(
      v["import-root"] ?? dirname(entry),
      entry,
      "Expected a project root containing the entry",
    );
    const source = readFileSync(entry);
    const input = v.input && realpathSync(project(v.input));
    return printReport(
      blender,
      input,
      cmd,
      {
        ...v,
        input,
        "import-root": root,
        output: resolve(v.output),
        reload: true,
      },
      {
        ...compileEdit(entry, source.toString("utf8"), v),
        version,
        entryHash: createHash("sha256").update(source).digest("hex"),
        includes: include ?? [],
      },
    );
  }
  if (cmd === "handoff") {
    allowed(
      v,
      "output",
      "frames",
      "movie",
      "splice",
      "sound",
      "copy-audio",
      "blender",
    );
    if (v["copy-audio"] && (!v.sound || !v.movie))
      throw Error("--copy-audio requires --movie and --sound");
    if (!file || extra.length || !v.output || !v.frames) throw Error(help);
    v.output = destination(v.output, ".json");
    if (v.movie) fresh(v.output.slice(0, -5) + ".mp4");
    if (v.sound) {
      if (!statSync(v.sound).isFile()) throw Error("Expected an audio file");
      v.sound = resolve(v.sound);
    }
    return printReport(blender, undefined, cmd, { ...v, batch: resolve(file) });
  }
  if (cmd === "profile") {
    allowed(v, "scene", "frame", "benchmark", "blender", "output");
    if (!file || extra.length) throw Error(help);
    if (v.benchmark && v.benchmark !== "hair")
      throw Error("Expected --benchmark hair");
    if (v.output) {
      if (!v.benchmark) throw Error("--output requires --benchmark hair");
      v.output = destination(v.output, ".png");
    }
    return printReport(blender, project(file), cmd, v);
  }
  if (cmd === "render") {
    allowed(
      v,
      "output",
      "frames",
      "scene",
      "view",
      "size",
      "samples",
      "fps",
      "depth",
      "revision",
      "resume",
      "repair",
      "sample-overrides",
      "blender",
    );
    if (!file || extra.length || !v.frames || !v.output) throw Error(help);
    if (v.repair && !v.resume) throw Error("--repair requires --resume");
    positive(v.samples);
    positive(v.fps);
    if (v.depth && !["8", "16"].includes(v.depth))
      throw Error("Expected --depth 8 or 16");
    v.output = resolve(v.output);
    return printReport(blender, project(file), cmd, v);
  }
  const views = [
    "movie",
    "audio",
    "profile",
    "view",
    "views",
    "scene",
    "scenes",
    "scene-settings",
    "sizes",
    "frame",
    "frames",
    "region",
    "padding",
    "samples",
    "columns",
    "size",
  ];
  const comparison = ["reference", "before", "mode", "opacity"];
  function review(compare: boolean) {
    if (v.movie) {
      if (compare || !v.frames || v.columns || v.scenes || v.sizes || v.views)
        throw Error(
          "Movie preview requires --frames and one view without comparisons or columns",
        );
      if (
        v.profile &&
        (!["motion", "look", "delivery"].includes(v.profile) ||
          v["scene-settings"])
      )
        throw Error(
          "Choose one --profile motion|look|delivery or --scene-settings",
        );
      if (v["scene-settings"]) v.profile = "delivery";
    } else if (v.audio || v.profile)
      throw Error("--audio and --profile require --movie");
    if (
      (v.view && v.views) ||
      (v.object && v.region) ||
      (v.output && v.o) ||
      (v.scene && v.scenes) ||
      (v.size && v.sizes) ||
      (v.frame && v.frames)
    )
      throw Error(help);
    positive(v.samples);
    positive(v.columns);
    if (
      v.padding !== undefined &&
      !/^(?:\d+(?:\.\d+)?|\.\d+)%?$/.test(v.padding)
    )
      throw Error("Invalid padding");
    if (v.padding && !v.object && !v.region)
      throw Error("Padding requires an object or region");
    if (
      v.mode !== undefined &&
      !["sheet", "side", "overlay", "diff"].includes(v.mode)
    )
      throw Error("Invalid comparison mode");
    if (
      v.opacity !== undefined &&
      (!/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(v.opacity.trim()) ||
        !(Number(v.opacity) >= 0 && Number(v.opacity) <= 1))
    )
      throw Error("Expected opacity between 0 and 1");
    if (compare) {
      if (
        !!v.before === !!v.reference ||
        (cmd === "compare" && file && v.before)
      )
        throw Error("Choose --reference IMAGE or a live --before CHECKPOINT");
      if (v.reference) {
        if (
          !/\{(scene|camera|frame|index)(?::0[1-9][0-9]?d)?\}/.test(
            v.reference,
          ) &&
          !existsSync(v.reference)
        )
          throw Error("Missing reference image");
        v.reference = resolve(v.reference);
      }
    }
    return v.movie ? ".mp4" : ".png";
  }
  if (cmd === "exec" || cmd === "watch") {
    allowed(
      v,
      "session",
      "component",
      "explain",
      "atomic",
      "no-lib",
      "start",
      "stop",
      "import-root",
      ...(cmd === "exec" ? ["output", "reload"] : ["no-imports"]),
      "preview",
      "fields",
      "object",
      ...(v.start ? ["input", "blender", "threads"] : []),
      ...(v.preview ? [...views, ...comparison] : []),
    );
    if (v.start) startup();
    if (v.output) v.output = destination(v.output, ".blend");
    if ((v.fields && !v.object) || (v.object && !v.fields && !v.preview))
      throw Error("Use --object with --fields or --preview");
    if (v.preview) {
      const ext = review(comparison.some((k) => k in v));
      v.preview = destination(v.preview, ext);
    }
    if (
      extra.length ||
      !((cmd === "exec" && file === "-") || file?.endsWith(".asdb"))
    )
      throw Error(help);
    if (v["import-root"]) {
      if (v["no-imports"]) throw Error("Choose --import-root or --no-imports");
      v["import-root"] = projectRoot(
        v["import-root"],
        file === "-" ? "." : file,
        "Expected a project import root containing the source file",
      );
      if (cmd === "exec") v.reload = true;
    }
    if (cmd === "watch") {
      if (v.stop && !v.start) throw Error("watch --stop requires --start");
      return watch(file, v, blender);
    }
    if (v.reload) v.atomic = true;
    const source = readFileSync(file === "-" ? 0 : file, "utf8");
    return session(cmd, v, blender, compileEdit(file, source, v));
  }
  if (
    ["inspect", "preview", "compare"].includes(cmd) ||
    (cmd === "doctor" && v.devices)
  ) {
    if (extra.length || (file && v.session)) throw Error(help);
    if (cmd === "doctor") {
      allowed(v, "devices", "blender");
      if (file) throw Error(help);
    } else {
      const common = [
        "session",
        "blender",
        "frame",
        "object",
        "view",
        "size",
        "scene",
      ];
      if (cmd === "inspect") {
        allowed(
          v,
          ...common,
          "find",
          "camera",
          "changed",
          "fields",
          "shared",
          "at",
          "region",
          "dependents",
          "landmarks",
          "components",
        );
        const selectsObject =
          v.object || v.camera || v.at || v.region || (v.find && !v.changed);
        if (
          (v.object && v.camera) ||
          (file && v.changed) ||
          (v.fields && !selectsObject)
        )
          throw Error(help);
      } else {
        allowed(
          v,
          ...common,
          ...views,
          "output",
          "o",
          ...(cmd === "compare" ? comparison : []),
        );
        const ext = review(cmd === "compare");
        v.output = destination(
          v.output || v.o || cmd + "-" + Date.now() + ext,
          ext,
        );
      }
      if (!file) return session(cmd, v, blender);
    }
    return printReport(blender, file && project(file), cmd, v);
  }
  if (cmd === "run")
    allowed(
      v,
      "blender",
      "stream",
      "threads",
      "keep",
      "input",
      "output",
      "no-lib",
    );
  if (cmd === "compile") allowed(v, "o", "no-lib");
  if (cmd === "check") allowed(v, "no-lib");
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
  if (cmd === "api" && file?.endsWith(".asdb")) {
    allowed(v);
    if (extra.length) throw Error("Expected one .asdb library");
    const methods = signatures(readFileSync(file, "utf8"));
    return console.log(
      v.json
        ? JSON.stringify(methods)
        : methods.map((e) => e.signature).join("\n"),
    );
  }
  if (cmd === "api") {
    const source = readFileSync(runtime, "utf8");
    const entries = api(
      source,
      file ? [file, ...extra] : [],
      v.category,
      v.search,
    );
    const details = v.examples || (file && entries.length === 1);
    if (!entries.length)
      throw Error("Unknown API " + (file ?? v.search ?? v.category));
    return console.log(
      v.json
        ? JSON.stringify(entries)
        : entries
            .map(
              (e) =>
                e.signature +
                (details ? "\n" + e.details + "\n" + e.example : ""),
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
  const { code, map } = compile(
    readFileSync(file, "utf8"),
    !v["no-lib"],
    false,
    file,
  );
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
  if (v.input) args.push(project(v.input));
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
    const { status, locations } = v.stream
      ? await streamRun(blender, args, py, map)
      : bufferedRun(blender, args, py, map);
    for (const line of locations) console.error(file + ":" + line);
    process.exitCode = process.exitCode || (status ?? 1);
    if (status === 0 && v.output && !existsSync(v.output))
      throw Error("No project saved");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
try {
  await main();
} catch (e) {
  console.error(
    process.argv.slice(2).find((x) => x.endsWith(".asdb")) ?? "asdblend",
    e instanceof Error ? e.message : e,
  );
  process.exitCode = 1;
}
