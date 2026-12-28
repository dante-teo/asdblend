// A private inbox per working directory and session. Blender consumes one
// request at a time on its main thread. No network listener or shell.
import { createHash, randomUUID } from "node:crypto";
import { spawn, spawnSync } from "node:child_process";
import {
  closeSync,
  existsSync,
  lstatSync,
  mkdirSync,
  mkdtempSync,
  openSync,
  readFileSync,
  realpathSync,
  renameSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as delay } from "node:timers/promises";

import { compile, type Dependencies } from "./compiler.js";

const worker = fileURLToPath(new URL("../worker.py", import.meta.url));
type Reply = {
  stopped?: boolean;
  superseded?: boolean;
  imports?: Record<string, string | null>;
  data?: Record<string, unknown>;
  error?: string;
  stdout?: string;
  stderr?: string;
};
export type Options = Record<string, string | boolean | undefined>;
function folder(name: string) {
  if (!/^[\w-]{1,64}$/.test(name)) throw Error("Invalid session name");
  const key = createHash("sha256")
    .update(realpathSync("."))
    .digest("hex")
    .slice(0, 20);
  // Use the physical path for Blender relative remapping, including macOS /var.
  return join(
    realpathSync(tmpdir()),
    `asdblend-${process.getuid?.() ?? ""}-${key}-${name}`,
  );
}
function privateDir(path: string) {
  const st = lstatSync(path, { throwIfNoEntry: false });
  if (!st) return false;
  if (
    !st.isDirectory() ||
    (process.getuid && (st.uid !== process.getuid() || st.mode & 0o077))
  )
    throw Error("Unsafe session directory " + path);
  return true;
}
function alive(pid: number) {
  try {
    process.kill(pid, 0);
    return true;
  } catch (e) {
    return (e as NodeJS.ErrnoException).code !== "ESRCH";
  }
}

export function display(
  reply: Reply,
  json?: boolean,
  report?: (message: string) => void,
) {
  if (reply.error && json && report)
    return report((reply.stdout ?? "") + (reply.stderr ?? "") + reply.error);
  if (reply.error || !json) {
    if (reply.stdout) process.stdout.write(reply.stdout);
    if (reply.stderr) process.stderr.write(reply.stderr);
  }
  if (reply.error) {
    if (report) return report(reply.error);
    throw Error(reply.error);
  }
  const data = reply.data ?? {};
  if (json)
    console.log(
      JSON.stringify({
        ...data,
        ...(reply.stdout ? { stdout: reply.stdout } : {}),
        ...(reply.stderr ? { stderr: reply.stderr } : {}),
      }),
    );
  else
    for (const [key, value] of Object.entries(data))
      console.log(key, JSON.stringify(value));
}

function workerArgs(
  input: string | undefined,
  threads: string | number,
  mode: "serve" | "report",
  first: string,
  second: string,
) {
  return [
    "-b",
    "--factory-startup",
    "--disable-autoexec",
    "-t",
    String(threads),
    ...(input ? [input] : []),
    "--python-exit-code",
    "1",
    "-P",
    worker,
    "--",
    mode,
    first,
    second,
  ];
}

export function printReport(
  blender: string,
  file: string | undefined,
  command: string,
  options: Options,
  payload: object = {},
) {
  const dir = mkdtempSync(join(tmpdir(), "asdblend-report-"));
  try {
    const request = join(dir, "request.json"),
      output = join(dir, "result.json");
    writeFileSync(request, JSON.stringify({ command, options, ...payload }));
    const r = spawnSync(
      blender,
      workerArgs(file, 1, "report", request, output),
      {
        encoding: "utf8",
        maxBuffer: 128 * 1024 ** 2,
        // A long frame sequence must not accumulate Blender's render log
        // in memory. The final structured result still travels via output.
        stdio:
          command === "render"
            ? ["ignore", "ignore", options.json ? "pipe" : "inherit"]
            : "pipe",
      },
    );
    if (r.error) throw r.error;
    if (r.status !== 0 || !existsSync(output))
      throw Error(
        (r.stdout ?? "") + (r.stderr ?? "") ||
          "Blender exited without a report",
      );
    display(JSON.parse(readFileSync(output, "utf8")), !!options.json);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

export function compileEdit(
  file: string,
  source: string,
  options: Options,
  dependencies?: Dependencies,
) {
  const compiled = compile(
    source,
    !options["no-lib"],
    true,
    file,
    dependencies,
  );
  if (
    options.component &&
    !compiled.components.includes(String(options.component))
  )
    throw Error("Unknown component " + options.component);
  return { ...compiled, file: resolve(file === "-" ? "stdin.asdb" : file) };
}

export async function session(
  command: string,
  options: Options,
  blender: string,
  payload: object = {},
) {
  display(await request(command, options, blender, payload), !!options.json);
}

export async function request(
  command: string,
  options: Options,
  blender: string,
  payload: object = {},
): Promise<Reply> {
  const name = String(options.session ?? "default");
  const dir = folder(name),
    ready = join(dir, "ready.json"),
    log = join(dir, "blender.log");
  const readReady = () => JSON.parse(readFileSync(ready, "utf8"));
  if (command === "start" || (command === "exec" && options.start)) {
    if (privateDir(dir)) {
      if (!existsSync(ready) || alive(readReady().pid))
        throw Error(
          "Session already active or starting: " + name + " (" + dir + ")",
        );
      const stale = dir + "-stale-" + randomUUID();
      renameSync(dir, stale);
      console.error("Preserved stale session at " + stale);
    }
    mkdirSync(dir, { mode: 0o700 });
    const input = options.input as string | undefined;
    const args = workerArgs(
      input,
      String(options.threads ?? 1),
      "serve",
      dir,
      name,
    );
    const fd = openSync(log, "wx");
    let child;
    try {
      child = spawn(blender, args, {
        detached: true,
        stdio: ["ignore", fd, fd],
      });
    } finally {
      closeSync(fd);
    }
    let failure: Error | undefined;
    child.on("error", (e) => {
      failure = e;
    });
    while (!existsSync(ready)) {
      if (failure || child.exitCode !== null || child.signalCode !== null) {
        const message =
          failure?.message || readFileSync(log, "utf8").slice(-4096);
        rmSync(dir, { recursive: true, force: true });
        throw Error("Blender session failed to start: " + message);
      }
      await delay(20);
    }
    child.unref();
    if (command === "start") return { data: readReady() };
  }
  if (!privateDir(dir) || !existsSync(ready)) {
    throw Error("No running session " + name + " here. Use session start.");
  }
  const { pid } = readReady();
  const dead = () =>
    Error("Session exited. Check " + log + " and use session start.");
  if (!alive(pid)) throw dead();
  const id = join(dir, randomUUID());
  writeFileSync(id + ".tmp", JSON.stringify({ command, options, ...payload }), {
    flag: "wx",
  });
  renameSync(id + ".tmp", id + ".job");
  while (!existsSync(id + ".reply")) {
    if (!alive(pid) || !existsSync(ready)) throw dead();
    await delay(15);
  }
  const reply: Reply = JSON.parse(readFileSync(id + ".reply", "utf8"));
  rmSync(id + ".reply");
  if (reply.stopped) {
    rmSync(dir, { recursive: true, force: true });
  }
  return reply;
}
