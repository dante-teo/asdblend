import { createHash, randomUUID } from "node:crypto";
import { readFileSync, statSync } from "node:fs";
import { resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import {
  compileEdit,
  display,
  request,
  session,
  type Options,
} from "./session.js";
import { moduleSnapshot, type Dependencies } from "./compiler.js";

function fingerprint(path: string) {
  try {
    return createHash("sha256").update(readFileSync(path)).digest("hex");
  } catch (error) {
    if (
      ["ENOENT", "ENOTDIR"].includes(
        (error as NodeJS.ErrnoException).code ?? "",
      )
    )
      return null;
    throw error;
  }
}

function refresh(files: Dependencies, read: (file: string) => string | null) {
  return Object.fromEntries(
    Object.keys(files).map((file) => [file, read(file)]),
  );
}

// Poll the file's contents so editor rename-on-save and timestamp granularity
// don't matter. At most one request is in flight. Coalesce edits while busy.
export async function watch(file: string, options: Options, blender: string) {
  const path = resolve(file);
  if (!statSync(path).isFile()) throw Error("Expected a source file");
  const { start, stop, ...settings } = options;
  const control = { session: options.session, json: options.json };
  const token = { watch: randomUUID() };
  let stopping = false;
  const cancel = () => {
    stopping = true;
  };
  const signals = ["SIGINT", "SIGTERM", "SIGHUP"] as const;
  for (const signal of signals) process.on(signal, cancel);
  let active = false;
  let revision = 0;
  function report(error: unknown) {
    const message = error instanceof Error ? error.message : String(error);
    console.error(
      options.json
        ? JSON.stringify({ file: path, revision, error: message })
        : path + ": " + message,
    );
  }
  try {
    if (start) await session("start", options, blender);
    const opened = await request("beginWatch", control, blender, {
      ...token,
      file: path,
    });
    display(opened, !!options.json);
    const pid = opened.data?.pid;
    if (typeof pid !== "number" || !pid) throw Error("No worker PID");
    active = true;
    let previous: string | undefined,
      imports: Dependencies = {},
      modules: Dependencies = {},
      pending: string | undefined,
      missing = false;
    while (!stopping) {
      await delay(120);
      if (stopping) break;
      process.kill(pid, 0);
      let source: string, inputs: Dependencies, libraries: Dependencies;
      try {
        source = readFileSync(path, "utf8");
        inputs = refresh(imports, fingerprint);
        libraries = refresh(
          modules,
          (file) => moduleSnapshot(file)?.digest ?? null,
        );
        missing = false;
      } catch (error) {
        if (!missing) report(error);
        missing = true;
        pending = undefined;
        continue;
      }
      const snapshot = JSON.stringify([source, inputs, libraries]);
      if (snapshot !== pending) {
        pending = snapshot;
        continue;
      }
      if (snapshot === previous) continue;
      revision++;
      const edit: Options = { ...settings, atomic: true };
      if (options.preview && revision > 1) {
        const preview = String(options.preview);
        const suffix = preview.lastIndexOf(".");
        edit.preview =
          preview.slice(0, suffix) +
          "-" +
          String(revision).padStart(4, "0") +
          preview.slice(suffix);
      }
      let compiled;
      const attempted: Dependencies = {};
      try {
        compiled = compileEdit(path, source, edit, attempted);
        modules = compiled.dependencies;
      } catch (error) {
        // Keep failed and missing dependencies so fixing just the module retries.
        modules = { ...libraries, ...attempted };
        previous = JSON.stringify([source, inputs, modules]);
        report(error);
        continue;
      }
      const changedImports = Object.fromEntries(
        Object.entries(inputs).filter(
          ([file, digest]) => imports[file] !== digest,
        ),
      );
      const reply = await request("exec", edit, blender, {
        ...compiled,
        ...token,
        revision,
        changedImports,
      });
      if (reply.superseded) {
        active = false;
        throw Error(reply.error);
      }
      // Compare the next poll with the bytes Blender actually compiled.
      // Saves made while the worker was busy must trigger another revision.
      imports = reply.imports ?? inputs;
      previous = JSON.stringify([source, imports, modules]);
      display(reply, !!options.json, report);
    }
  } finally {
    try {
      if (active)
        await session(stop ? "stop" : "endWatch", control, blender, token);
    } finally {
      for (const signal of signals) process.off(signal, cancel);
    }
  }
}
