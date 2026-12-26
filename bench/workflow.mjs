import { execFileSync } from "node:child_process";
import {
  mkdirSync,
  chmodSync,
  mkdtempSync,
  readFileSync,
  writeFileSync,
  rmSync,
  copyFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { getEncoding } from "js-tiktoken";
import { summarize } from "./trace.mjs";
import { edits } from "./edits.mjs";

const blender = process.env.BLENDER || "blender";
const cli = resolve("dist/cli.js");
const fixture = resolve("bench/portrait.py");
const encoding = getEncoding("o200k_base");
const tokens = (s) => encoding.encode(s).length;
const read = (f) => readFileSync(f, "utf8");
const bin = (cwd, executable, args) =>
  execFileSync(executable, args, {
    cwd,
    encoding: "utf8",
    stdio: "pipe",
    maxBuffer: 128 * 1024 ** 2,
  });
const flags = ["-b", "--factory-startup", "--disable-autoexec", "-t", "1"];
const tmp = mkdtempSync(join(tmpdir(), "asd-workflow-"));
const name = {
  python: "Blender Python",
  baseline: "asdblend 0.2.1",
  current: "asdblend " + JSON.parse(read("package.json")).version,
};
function baseline() {
  if (process.env.ASDBLEND_BASELINE)
    return resolve(process.env.ASDBLEND_BASELINE);
  const folder = join(tmp, "legacy");
  mkdirSync(join(folder, "dist"), { recursive: true });
  const source = (path) => bin(".", "git", ["show", "v0.2.1:" + path]);
  for (const path of ["package.json", "runtime.py", "inspection.py"])
    writeFileSync(join(folder, path), source(path));
  mkdirSync(join(folder, "src"));
  for (const module of ["native", "compiler", "cli"]) {
    const path = "src/" + module + ".ts";
    writeFileSync(join(folder, path), source(path));
  }
  writeFileSync(join(folder, "tsconfig.json"), source("tsconfig.json"));
  bin(".", "pnpm", [
    "exec",
    "tsc",
    "-p",
    folder,
    "--typeRoots",
    resolve("node_modules/@types"),
  ]);
  chmodSync(join(folder, "dist/cli.js"), 0o755);
  return join(folder, "dist/cli.js");
}

function replay(variant, executable, parent = tmp) {
  const dir = join(parent, variant);
  mkdirSync(dir);
  copyFileSync(join(tmp, "base.blend"), join(dir, "base.blend"));
  const sources = edits(variant);
  const events = [];
  const start = performance.now();
  const elapsed = () => Math.round(performance.now() - start);
  const live = variant === "current";
  const py = variant === "python";
  let inspected;
  try {
    for (const [i, source] of sources.entries()) {
      const script = i + 1 + (py ? ".py" : ".asdb");
      const file = i === 0 ? "base.blend" : i + ".blend";
      const next = i === 4 ? "final.blend" : i + 1 + ".blend";
      writeFileSync(join(dir, script), source);
      const args = py
        ? [...flags, file, "--python-exit-code", "1", "-P", script]
        : live
          ? [
              "exec",
              script,
              "--json",
              ...(i === 0 ? ["--start", "--input", file] : []),
              ...(i === 3 ? ["--object", "Face", "--fields", "keys"] : []),
              ...(i === 4 ? ["--output", next, "--stop"] : []),
            ]
          : [
              "run",
              script,
              "--input",
              file,
              "--output",
              next,
              "--threads",
              "1",
            ];
      const output = bin(dir, executable, args);
      events.push({ args, output, ms: elapsed() });
      if (i === 3) {
        inspected = live
          ? JSON.stringify(JSON.parse(output).object)
          : output.split("\n").find((line) => line.includes("Cheek"));
        if (!inspected?.includes("Cheek")) throw Error("Missing inspected key");
      }
    }
  } catch (e) {
    if (live)
      try {
        bin(dir, executable, ["session", "stop"]);
      } catch {}
    throw e;
  }
  const total = elapsed();
  const previews = events.map((e) => e.ms);
  const authored = sources.reduce((n, s) => n + tokens(s), 0);
  const requests = events.reduce((n, e) => n + tokens(e.args.join(" ")), 0);
  const responses = events.reduce((n, e) => n + tokens(e.output), 0);
  const inspection = tokens(inspected);
  return {
    variant,
    dir,
    authored,
    requests,
    responses,
    inspection,
    calls: events.length,
    previews,
    total,
  };
}

function score(reference, folders) {
  const out = bin(tmp, blender, [
    ...flags,
    "--python-exit-code",
    "1",
    "-P",
    fixture,
    "--",
    reference,
    ...folders,
  ]);
  return JSON.parse(out.split("ASDB_SCORE ")[1].split("\n")[0]);
}
function report(rounds) {
  const rows = Object.entries(name).map(([variant, label]) => {
    const samples = rounds.map((r) => r.find((e) => e.variant === variant));
    const median = (f) => samples.map(f).sort((a, b) => a - b)[1];
    const first = samples[0];
    return [
      label,
      first.authored,
      first.requests,
      median((r) => r.responses),
      first.inspection,
      first.calls,
      median((r) => r.previews[0]),
      median((r) => (r.previews.at(-1) - r.previews[0]) / 4).toFixed(0),
      median((r) => r.total),
      Math.max(...samples.flatMap((r) => r.errors.map((x) => x.mae))).toFixed(
        7,
      ),
    ];
  });
  const version = bin(".", blender, ["--version"]).split("\n")[0];
  const table = `# Five-edit portrait workflow

Three rounds in rotating order on ${version}, Node ${process.version}, one thread, 48 × 48 Cycles CPU, one sample. Each workflow starts from a separate copy of the same fixture. It adds 24 tapered locks, deforms one cheek with a weighted key, constructs a procedural pigment and bump shader, fits two landmarks and revises the hair and cheek after checking the key. Each edit produces a preview. The final project is saved, reopened and rendered again for scoring.

Approach | Source tokens | Command tokens | Stdout tokens | Inspection subset | CLI calls | First preview ms | Mean revision ms | Total ms | Worst frame MAE
---|---:|---:|---:|---:|---:|---:|---:|---:|---:
${rows.map((row) => row.join(" | ")).join("\n")}

Each variant ran first, second and third once. Times and stdout counts are the median of three runs. Mean revision time averages the four intervals after the first preview in each run. Worst frame MAE covers all 15 frames per approach. Every preview and reopened final render passed the pixel gate. The independent verifier checks hair count, taper, radius, weighted vertex deltas, key value, shader nodes and camera fit in the saved files. Mean absolute error (MAE) uses decoded RGBA in [0,1]. The per-frame limit is 0.001, with at most 0.5% of channels differing by more than 0.05. This tests fidelity to the fixture, without judging artistic quality.

These are scripted runs with five prescribed iterations apiece, zero retries and no documentation calls. Source, command arguments and stdout are tokenized separately with o200k_base. Inspection is part of stdout. No model was called, so these counts exclude prompts, model usage, reasoning and image tokens. The [agent trial protocol](agent-benchmark.md) records those separately from a live agent trace.

Python and 0.2.1 reopen the preceding project between edits. The current CLI uses one session, including start, save and stop in the total. Both old workflows use a closed-form fit specific to this fixture. The current version uses the general landmark solver. All three workflows include the key query in edit four. The live CLI starts with edit one and saves and stops with edit five. File writes are timed but are not separate CLI calls. Fixture creation, baseline compilation, tokenization, scoring and human decision time are excluded. Tool outputs include normal Blender stdout, which varies by installation. Local timings include startup and cache effects.

Reproduce with \`pnpm bench:workflow\` in a checkout with the v0.2.1 tag or set ASDBLEND_BASELINE to the 0.2.1 executable. See bench/edits.mjs, bench/workflow.mjs and bench/portrait.py.
`;
  writeFileSync("docs/workflow-benchmark.md", table);
  console.log(table);
}

function init(folder) {
  bin(folder, blender, [
    ...flags,
    "--python-exit-code",
    "1",
    "-P",
    fixture,
    "--",
    "init",
  ]);
}
try {
  const [cmd, path, ...extra] = process.argv.slice(2);
  if (
    extra.length ||
    !["init", "score", undefined].includes(cmd) ||
    (cmd && !path)
  )
    throw Error("Use init NEW_DIR or score DIR");
  if (cmd === "init") {
    const dir = resolve(path);
    mkdirSync(dir);
    init(dir);
    copyFileSync("bench/brief.md", join(dir, "brief.md"));
    console.log(dir);
  } else if (cmd === "score") {
    const dir = resolve(path);
    const metrics = summarize(read(join(dir, "trace.jsonl")));
    init(tmp);
    const reference = replay("python", blender);
    const errors = score(reference.dir, [dir]);
    console.log(JSON.stringify({ accepted: true, metrics, errors }, null, 2));
  } else {
    const legacy = baseline();
    if (bin(tmp, legacy, ["--version"]).trim() !== "0.2.1")
      throw Error("Expected asdblend 0.2.1");
    init(tmp);
    const rounds = [];
    const order = [
      ["python", blender],
      ["baseline", legacy],
      ["current", cli],
    ];
    for (let i = 0; i < 3; i++) {
      const parent = join(tmp, "round-" + i);
      mkdirSync(parent);
      const runs = order.map(([variant, executable]) =>
        replay(variant, executable, parent),
      );
      const results = score(
        join(parent, "python"),
        runs.map((r) => r.dir),
      );
      rounds.push(runs.map((r) => ({ ...r, errors: results[r.variant] })));
      order.push(order.shift());
    }
    report(rounds);
  }
} finally {
  rmSync(tmp, { recursive: true, force: true });
}
