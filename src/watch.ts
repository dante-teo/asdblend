import { randomUUID } from "node:crypto";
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
      pending: string | undefined,
      missing = false;
    while (!stopping) {
      await delay(120);
      if (stopping) break;
      process.kill(pid, 0);
      let source: string;
      try {
        source = readFileSync(path, "utf8");
        missing = false;
      } catch (error) {
        if (!missing) report(error);
        missing = true;
        pending = undefined;
        continue;
      }
      if (source !== pending) {
        pending = source;
        continue;
      }
      if (source === previous) continue;
      previous = source;
      revision++;
      const edit: Options = { ...settings, atomic: true };
      if (options.preview && revision > 1)
        edit.preview =
          String(options.preview).slice(0, -4) +
          "-" +
          String(revision).padStart(4, "0") +
          ".png";
      let compiled;
      try {
        compiled = compileEdit(path, source, edit);
      } catch (error) {
        report(error);
        continue;
      }
      const reply = await request("exec", edit, blender, {
        ...compiled,
        ...token,
        revision,
      });
      if (reply.superseded) {
        active = false;
        throw Error(reply.error);
      }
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
